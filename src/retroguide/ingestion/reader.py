"""Read Phase 1 artifacts in future retrieval/ranking modules without loading all vectors."""
from pathlib import Path
import json
import numpy as np
from .io import sha256_file


def open_fingerprints(directory: Path, *, verify_checksum: bool = False) -> np.memmap:
    manifest = json.loads((directory / "manifest.json").read_text())
    shape = tuple(manifest["fingerprint_layout"]["shape"])
    if len(shape) != 2 or shape[0] < 1 or shape[1] != 256:
        raise ValueError("unexpected ECFP4 matrix shape")
    path = directory / "ecfp4.bin"
    if path.stat().st_size != shape[0] * shape[1]:
        raise ValueError("fingerprint file size mismatch")
    if verify_checksum and sha256_file(path) != manifest["files"]["ecfp4.bin"]["sha256"]:
        raise ValueError("fingerprint checksum mismatch")
    return np.memmap(path, dtype=np.uint8, mode="r", shape=shape)


def iter_metadata(directory: Path, *, batch_size: int = 4096, columns=None):
    import pyarrow.parquet as pq
    if not 1 <= batch_size <= 65536:
        raise ValueError("batch size outside bounds")
    with pq.ParquetFile(directory / "molecules.parquet") as file:
        yield from file.iter_batches(batch_size=batch_size, columns=columns)
