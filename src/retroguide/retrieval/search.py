"""Exact ECFP4 similarity search over a local USearchMolecules shard."""
from dataclasses import dataclass
from heapq import nlargest
from operator import attrgetter
from pathlib import Path

import pyarrow.parquet as pq

from ..chemistry.fingerprints import WIDTHS, query_ecfp4


@dataclass(frozen=True)
class Match:
    smiles: str
    score: float


def search(smiles: str, shard: Path, top_k: int = 10) -> list[Match]:
    """Rank records by Tanimoto similarity, preserving file order for ties."""
    if top_k < 1:
        raise ValueError("--top-k must be positive")
    query = int.from_bytes(query_ecfp4(smiles), "big")
    if not shard.is_file():
        raise FileNotFoundError(f"Missing {shard}. Supply --shard or download the example shard first.")

    def candidates(file):
        for batch in file.iter_batches(batch_size=4096, columns=["smiles", "ecfp4"]):
            structures = batch.column("smiles").to_pylist()
            fingerprints = batch.column("ecfp4").to_pylist()
            for structure, packed in zip(structures, fingerprints, strict=True):
                if not isinstance(packed, bytes) or len(packed) != WIDTHS["ecfp4"]:
                    raise ValueError("Expected 256-byte ECFP4 fingerprints in the shard")
                target = int.from_bytes(packed, "big")
                score = (query & target).bit_count() / (query | target).bit_count()
                yield Match(structure, score)

    with pq.ParquetFile(shard) as file:
        if not {"smiles", "ecfp4"}.issubset(file.schema_arrow.names):
            raise ValueError("Search requires a raw Parquet shard with smiles and ecfp4 columns")
        return nlargest(top_k, candidates(file), key=attrgetter("score"))
