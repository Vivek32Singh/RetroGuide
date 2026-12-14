import hashlib
import json
import pytest
from retroguide.ingestion.reader import open_fingerprints


def test_memmap_alignment_and_checksum(tmp_path):
    payload = bytes(range(256))*2
    (tmp_path/'ecfp4.bin').write_bytes(payload)
    (tmp_path/'manifest.json').write_text(json.dumps({'fingerprint_layout':{'shape':[2,256]},'files':{'ecfp4.bin':{'sha256':hashlib.sha256(payload).hexdigest()}}}))
    mm = open_fingerprints(tmp_path,verify_checksum=True)
    assert mm.shape == (2,256)
    assert mm[1].tobytes() == bytes(range(256))
    del mm
    (tmp_path/'ecfp4.bin').write_bytes(bytes(512))
    with pytest.raises(ValueError,match='checksum'):
        open_fingerprints(tmp_path,verify_checksum=True)
