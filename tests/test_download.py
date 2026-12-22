from io import BytesIO
import json
import pytest
from retroguide.ingestion.download import download_shard
from retroguide.ingestion.sources import COLLECTIONS, shard_name, s3_uri


class Response(BytesIO):
    def __init__(self, data, declared=None):
        super().__init__(data)
        self.headers = {'Content-Length': str(len(data) if declared is None else declared), 'ETag': 'fixture'}


def test_source_paths():
    assert set(COLLECTIONS) == {"pubchem"}
    assert shard_name(1) == '0001000000-0002000000.parquet'
    assert s3_uri('pubchem', shard_name(0)) == 's3://usearch-molecules/data/pubchem/parquet/0000000000-0001000000.parquet'
    with pytest.raises(ValueError):
        shard_name(-1)
    with pytest.raises(ValueError):
        s3_uri('../other', shard_name(0))


def test_unsupported_collection_never_downloads(tmp_path):
    with pytest.raises(ValueError, match="invalid collection"):
        download_shard("unsupported", 0, tmp_path, opener=lambda *_: pytest.fail("unexpected download"))
    assert not list(tmp_path.iterdir())


def test_download_cache_checksum_and_url(tmp_path):
    # Magic-byte fixture exercises the HTTP transport, not Parquet parsing.
    data = b'PAR1test payloadPAR1'
    requests = []
    def opener(req, timeout):
        requests.append(req.full_url)
        return Response(data)
    p = download_shard('pubchem', 0, tmp_path, opener=opener)
    assert p.read_bytes() == data
    meta = json.loads(p.with_suffix('.parquet.source.json').read_text())
    assert meta['bytes'] == len(data)
    assert requests == ['https://usearch-molecules.s3.amazonaws.com/data/pubchem/parquet/0000000000-0001000000.parquet']
    assert download_shard('pubchem', 0, tmp_path, opener=opener) == p
    assert len(requests) == 1
    p.write_bytes(b'corrupt')
    with pytest.raises(ValueError, match='corrupt cache'):
        download_shard('pubchem', 0, tmp_path, opener=opener)


@pytest.mark.parametrize('payload,limit', [(b'not parquet',100), (b'PAR1dataPAR1',8)])
def test_download_rejects_invalid(tmp_path, payload, limit):
    with pytest.raises(ValueError):
        download_shard('pubchem', 0, tmp_path, max_bytes=limit, opener=lambda *a, **kw: Response(payload))
    assert not list(tmp_path.rglob('*.parquet'))


def test_truncated_download(tmp_path):
    with pytest.raises(OSError, match='truncated'):
        download_shard('pubchem', 0, tmp_path, retries=1, opener=lambda *a, **kw: Response(b'PAR1aPAR1',100))
    assert not list(tmp_path.rglob('*.parquet'))
