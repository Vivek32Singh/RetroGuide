"""Explicit bounded shard selection and provenance."""
from pathlib import Path
import re

BUCKET = "usearch-molecules"
COLLECTIONS = {"example": "mixed_example", "pubchem": "pubchem", "real": "enamine_real_make_on_demand"}
SHARD_PATTERN = re.compile(r"^\d{10}-\d{10}\.parquet$")
SHARD_ROWS = 1_000_000


def shard_name(index: int) -> str:
    if index < 0 or index >= 9999:
        raise ValueError("shard index outside supported range 0–9998")
    start = index * SHARD_ROWS
    return f"{start:010d}-{start + SHARD_ROWS:010d}.parquet"


DEFAULT_SEARCH_SHARD = Path("data/raw/example/parquet") / shard_name(0)


def object_key(collection: str, name: str) -> str:
    if collection not in COLLECTIONS or not SHARD_PATTERN.fullmatch(name):
        raise ValueError("invalid collection or 2D shard filename")
    return f"data/{collection}/parquet/{name}"


def s3_uri(collection: str, name: str) -> str:
    return f"s3://{BUCKET}/{object_key(collection, name)}"


def check_local_shard(path: Path) -> None:
    if not SHARD_PATTERN.fullmatch(path.name):
        raise ValueError(f"expected a named 2D shard: {path.name}")
    if not path.is_file():
        raise FileNotFoundError(path)
