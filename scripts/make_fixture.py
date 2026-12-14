"""Synthetic, upstream-shaped fixture for offline smoke testing after uv sync."""
from pathlib import Path
from uuid import UUID
import pyarrow as pa
import pyarrow.parquet as pq
from retroguide.chemistry.identity import identify
from retroguide.chemistry.fingerprints import generate

path = Path('data/fixture/0000000000-0001000000.parquet')
path.parent.mkdir(parents=True, exist_ok=True)
if path.exists():
    raise FileExistsError(path)
rows = []
for i, smiles in [(1, 'CCO'), (1, 'OCC'), (2, 'F[C@H](Cl)Br'), (3, 'F[C@@H](Cl)Br')]:
    _, mol = identify(smiles)
    rows.append({'key': UUID(f'{i:08x}-0000-8000-8000-000000000000').bytes, 'smiles': smiles, **generate(mol)})
schema = pa.schema([('key',pa.binary(16)),('smiles',pa.string()),('ecfp4',pa.binary(256)),('fcfp4',pa.binary(256)),('maccs',pa.binary(21))], metadata={b'provenance':b'synthetic local fixture, not upstream data'})
pq.write_table(pa.Table.from_pylist(rows,schema=schema),path)
print(path)
