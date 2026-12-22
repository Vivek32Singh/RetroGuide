import json
import uuid
import pytest
import numpy as np
pa = pytest.importorskip('pyarrow')
import pyarrow.parquet as pq
from retroguide.chemistry.identity import identify
from retroguide.chemistry.fingerprints import generate, FingerprintError
from retroguide.ingestion.pipeline import ingest, IngestConfig
from retroguide.ingestion.reader import open_fingerprints, iter_metadata


def key(i):
    return uuid.UUID(f'{i:08x}-0000-8000-8000-000000000000').bytes


def row(smiles, i):
    _, mol = identify(smiles)
    return {'key': key(i), 'smiles': smiles, **generate(mol)}


def shard(tmp_path, rows):
    path = tmp_path / '0000000000-0001000000.parquet'
    schema = pa.schema([('key', pa.binary(16)), ('smiles', pa.string()), ('ecfp4',pa.binary(256)),
                        ('fcfp4',pa.binary(256)), ('maccs',pa.binary(21))])
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path, row_group_size=2)
    return path


def test_ingestion_alignment_duplicates_and_rejects(tmp_path):
    rows = [row('CCO',1), row('OCC',1), row('F[C@H](Cl)Br',2), row('F[C@@H](Cl)Br',3),
            row('CCO',5) | {'smiles':'invalid'}, row('CCO',6) | {'ecfp4':bytes(256)}]
    p = shard(tmp_path, rows)
    out = tmp_path / 'output'
    report = ingest(IngestConfig('pubchem',(p,),out,6,2,-1))
    assert report['counts'] == dict(rows_scanned=6,unique_molecules=3,invalid_molecules=1,
        invalid_source_keys=0,invalid_fingerprints=1,duplicate_rows=1,fingerprint_rows_verified=4)
    meta = pq.read_table(out/'molecules.parquet').to_pylist()
    assert [r['row_id'] for r in meta] == [0,1,2]
    assert all(r['availability_status'] == 'unknown' for r in meta)
    assert pq.read_table(out/'occurrences.parquet').num_rows == 4
    fp = open_fingerprints(out,verify_checksum=True)
    assert fp.shape == (3,256)
    for r in meta:
        assert fp[r['row_id']].tobytes() == generate(identify(r['original_smiles'])[1])['ecfp4']
    assert sum(b.num_rows for b in iter_metadata(out,batch_size=2)) == 3
    assert len((out/'rejects.jsonl').read_text().splitlines()) == 2
    assert report['sources'][0]['provenance_status'] == 'user_declared_local'
    assert json.loads((out/'manifest.json').read_text())['dataset_version'] == report['dataset_version']
    with pytest.raises(FileExistsError):
        ingest(IngestConfig('pubchem',(p,),out))


def test_scan_limit_and_deterministic_version(tmp_path):
    p = shard(tmp_path,[row('CCO',1),row('CCC',2),row('CCN',3)])
    a = ingest(IngestConfig('pubchem',(p,),tmp_path/'a',2,1,-1))
    b = ingest(IngestConfig('pubchem',(p,),tmp_path/'b',2,2,-1))
    assert a['counts']['rows_scanned'] == 2
    assert a['dataset_version'] == b['dataset_version']
    assert a['files']['ecfp4.bin']['sha256'] == b['files']['ecfp4.bin']['sha256']


def test_fingerprint_mismatch_never_publishes_partial_output(tmp_path):
    r = row('CCO',1)
    r['ecfp4'] = r['ecfp4'][::-1]
    p = shard(tmp_path,[r])
    out = tmp_path/'failed'
    with pytest.raises(FingerprintError):
        ingest(IngestConfig('pubchem',(p,),out,1,1,-1))
    assert not out.exists()
    assert not list(tmp_path.glob('.failed.*'))
