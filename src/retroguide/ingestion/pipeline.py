"""Streaming, transactional ingestion of current USearchMolecules 2D shards."""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import logging
import shutil
import sqlite3
import tempfile
import time

from retroguide import __version__
from retroguide.chemistry.identity import IDENTITY_VERSION, InvalidMolecule, identify, molecule_id, source_key
from retroguide.chemistry.fingerprints import FINGERPRINT_VERSION, WIDTHS, FingerprintError, validate_packed, verify_compatible
from .io import sha256_file, write_json
from .metrics import MemoryMonitor
from .sources import COLLECTIONS, check_local_shard, s3_uri

LOG = logging.getLogger(__name__)
REQUIRED = ["key", "smiles", "ecfp4", "fcfp4", "maccs"]
MAX_ROWS = 1_000_000
SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class IngestConfig:
    collection: str
    shards: tuple[Path, ...]
    output: Path
    sample_size: int = 10_000
    batch_size: int = 4096
    verify_rows_per_shard: int = 128  # -1 verifies all valid input rows

    def validate(self):
        if self.collection not in COLLECTIONS:
            raise ValueError("unsupported collection")
        if not 1 <= self.sample_size <= MAX_ROWS or not 1 <= self.batch_size <= 65536:
            raise ValueError("sample size 1–1,000,000; batch size 1–65,536")
        if self.verify_rows_per_shard != -1 and self.verify_rows_per_shard < 1:
            raise ValueError("verify at least one row per shard, or -1 for every row")
        if not 1 <= len(self.shards) <= 10 or len({p.name for p in self.shards}) != len(self.shards):
            raise ValueError("provide 1–10 uniquely named shards")
        if self.output.exists():
            raise FileExistsError(f"output already exists: {self.output}")
        for path in self.shards:
            check_local_shard(path)


def _source_info(path, collection):
    digest = sha256_file(path)
    uri = s3_uri(collection, path.name)
    sidecar = path.with_suffix(".parquet.source.json")
    info = {"shard": path.name, "collection": collection, "source_uri": uri, "sha256": digest,
            "bytes": path.stat().st_size, "provenance_status": "user_declared_local"}
    if sidecar.exists():
        meta = json.loads(sidecar.read_text())
        if (meta.get("source_uri") != uri or meta.get("sha256") != digest
                or meta.get("bytes") != info["bytes"] or meta.get("collection") != collection):
            raise ValueError(f"source sidecar mismatch: {path.name}")
        info.update(provenance_status="download_sidecar_verified", etag=meta.get("etag"),
                    last_modified=meta.get("last_modified"), downloaded_at=meta.get("downloaded_at"))
    return info


def _schemas(pa):
    meta = {b"retroguide.schema_version": SCHEMA_VERSION.encode()}
    s = pa.string()
    i = pa.int64()
    molecules = pa.schema([("row_id", i), ("molecule_id", s), ("structure_id", s), ("upstream_key", s),
        ("original_smiles", s), ("canonical_cxsmiles", s), ("inchikey", s), ("collection", s),
        ("catalogue_status", s), ("availability_status", s), ("source_shard", s), ("source_row", i),
        ("fcfp4", pa.binary(WIDTHS["fcfp4"])), ("maccs", pa.binary(WIDTHS["maccs"]))], metadata=meta)
    occurrences = pa.schema([("row_id", i), ("molecule_id", s), ("upstream_key", s), ("original_smiles", s),
        ("collection", s), ("source_shard", s), ("source_row", i), ("is_duplicate", pa.bool_())], metadata=meta)
    return molecules, occurrences


def _check_schema(pa, schema):
    missing = set(REQUIRED) - set(schema.names)
    if missing:
        raise ValueError(f"missing upstream columns: {sorted(missing)}")
    for name, width in WIDTHS.items():
        t = schema.field(name).type
        if not pa.types.is_fixed_size_binary(t) and not (pa.types.is_binary(t) or pa.types.is_large_binary(t)):
            raise ValueError(f"{name}: expected binary Arrow column, got {t}")
        if pa.types.is_fixed_size_binary(t) and t.byte_width != width:
            raise ValueError(f"{name}: invalid schema byte width {t.byte_width}")
    st = schema.field("smiles").type
    if not (pa.types.is_string(st) or pa.types.is_large_string(st)):
        raise ValueError(f"smiles: expected string Arrow column, got {st}")


def _dedup(db, mid, canonical, key, fp_hash, new_id):
    existing = db.execute("SELECT row_id, canonical, upstream_key, fp_hash FROM identities WHERE id=?", (mid,)).fetchone()
    if existing:
        if existing[1:] != (canonical, key, fp_hash):
            raise ValueError("duplicate identity has inconsistent molecular representation or fingerprints")
        return existing[0], True
    db.execute("INSERT INTO identities VALUES (?, ?, ?, ?, ?)", (mid, new_id, canonical, key, fp_hash))
    return new_id, False


def ingest(config: IngestConfig) -> dict:
    config.validate()
    import pyarrow as pa
    import pyarrow.parquet as pq
    import numpy as np
    import rdkit

    started = time.perf_counter()
    config.output.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=f".{config.output.name}.", dir=config.output.parent))
    counts = dict(rows_scanned=0, unique_molecules=0, invalid_molecules=0, invalid_source_keys=0,
                  invalid_fingerprints=0, duplicate_rows=0, fingerprint_rows_verified=0)
    sources = []
    schema_m, schema_o = _schemas(pa)
    try:
        with MemoryMonitor() as memory:
            with closing(sqlite3.connect(temp / "dedup.sqlite")) as db:
                db.execute("PRAGMA cache_size=-8192")
                db.execute("CREATE TABLE identities (id TEXT PRIMARY KEY, row_id INTEGER, canonical TEXT, upstream_key TEXT, fp_hash TEXT)")
                with (pq.ParquetWriter(temp / "molecules.parquet", schema_m, compression="zstd") as mw,
                      pq.ParquetWriter(temp / "occurrences.parquet", schema_o, compression="zstd") as ow,
                      (temp / "ecfp4.bin").open("wb") as packed,
                      (temp / "rejects.jsonl").open("w", encoding="utf-8") as rejects):
                    for shard in sorted(config.shards, key=lambda p: p.name):
                        if counts["rows_scanned"] >= config.sample_size:
                            break
                        source = _source_info(shard, config.collection)
                        sources.append(source)
                        verified = 0
                        local_row = 0
                        with pq.ParquetFile(shard) as file:
                            _check_schema(pa, file.schema_arrow)
                            source["upstream_row_count"] = file.metadata.num_rows
                            source["upstream_schema"] = str(file.schema_arrow)
                            source["upstream_schema_metadata"] = {k.decode("utf-8", "replace"): v.decode("utf-8", "replace")
                                    for k, v in (file.schema_arrow.metadata or {}).items()}
                            for batch in file.iter_batches(batch_size=config.batch_size, columns=REQUIRED):
                                remaining = config.sample_size - counts["rows_scanned"]
                                if remaining <= 0:
                                    break
                                rows = batch.slice(0, remaining).to_pylist()
                                mol_rows, occ_rows = [], []
                                for row in rows:
                                    position = local_row
                                    local_row += 1
                                    counts["rows_scanned"] += 1
                                    category = "invalid_molecules"
                                    try:
                                        identity, mol = identify(row["smiles"])
                                        category = "invalid_source_keys"
                                        key = source_key(row["key"])
                                        category = "invalid_fingerprints"
                                        fp = validate_packed(row)
                                    except (InvalidMolecule, FingerprintError, ValueError) as exc:
                                        counts[category] += 1
                                        rejects.write(json.dumps({"shard": shard.name, "source_row": position,
                                                                  "reason": category, "error": str(exc)}) + "\n")
                                        continue
                                    # Compatibility mismatches are fatal, never silently skipped.
                                    if config.verify_rows_per_shard == -1 or verified < config.verify_rows_per_shard:
                                        try:
                                            verify_compatible(fp, mol)
                                        except FingerprintError as exc:
                                            raise FingerprintError(f"{shard.name} row {position}: {exc}") from exc
                                        verified += 1
                                        counts["fingerprint_rows_verified"] += 1
                                    mid = molecule_id(identity, key)
                                    digest = hashlib.sha256(b"".join(fp[n] for n in WIDTHS)).hexdigest()
                                    rid, duplicate = _dedup(db, mid, identity.canonical_cxsmiles, key, digest, counts["unique_molecules"])
                                    occurrence = dict(row_id=rid, molecule_id=mid, upstream_key=key,
                                        original_smiles=identity.original_smiles, collection=config.collection,
                                        source_shard=shard.name, source_row=position, is_duplicate=duplicate)
                                    occ_rows.append(occurrence)
                                    if duplicate:
                                        counts["duplicate_rows"] += 1
                                        continue
                                    mol_rows.append({k: v for k, v in occurrence.items() if k != "is_duplicate"} |
                                        dict(structure_id=identity.structure_id, canonical_cxsmiles=identity.canonical_cxsmiles,
                                             inchikey=identity.inchikey, catalogue_status=COLLECTIONS[config.collection],
                                             availability_status="unknown", fcfp4=fp["fcfp4"], maccs=fp["maccs"]))
                                    packed.write(fp["ecfp4"])
                                    counts["unique_molecules"] += 1
                                if mol_rows:
                                    mw.write_table(pa.Table.from_pylist(mol_rows, schema=schema_m))
                                if occ_rows:
                                    ow.write_table(pa.Table.from_pylist(occ_rows, schema=schema_o))
                                db.commit()
                                LOG.info("batch_ingested", extra={"details": dict(counts)})
                                if counts["rows_scanned"] >= config.sample_size:
                                    break
                        source["rows_scanned"] = local_row
                        source["fingerprint_rows_verified"] = verified
                        if local_row and not verified:
                            LOG.warning("shard_no_valid_rows", extra={"details": {"shard": shard.name}})
            (temp / "dedup.sqlite").unlink()
            if counts["unique_molecules"] == 0:
                raise ValueError("no valid molecules; no dataset published")
            if (temp / "ecfp4.bin").stat().st_size != counts["unique_molecules"] * WIDTHS["ecfp4"]:
                raise RuntimeError("fingerprint/metadata row alignment failure")
            if pq.read_metadata(temp / "molecules.parquet").num_rows != counts["unique_molecules"]:
                raise RuntimeError("metadata row count mismatch")
            if pq.read_metadata(temp / "occurrences.parquet").num_rows != counts["unique_molecules"] + counts["duplicate_rows"]:
                raise RuntimeError("occurrence row count mismatch")
            files = {p.name: {"bytes": p.stat().st_size, "sha256": sha256_file(p)} for p in temp.iterdir() if p.is_file()}
        version_inputs = dict(collection=config.collection, sources=[(x["shard"], x["sha256"]) for x in sources],
                              sample_size=config.sample_size, identity=IDENTITY_VERSION, fingerprint=FINGERPRINT_VERSION,
                              schema=SCHEMA_VERSION, rdkit=rdkit.__version__, numpy=np.__version__, pyarrow=pa.__version__,
                              retroguide=__version__, verify_rows_per_shard=config.verify_rows_per_shard)
        dataset_version = hashlib.sha256(json.dumps(version_inputs, sort_keys=True).encode()).hexdigest()
        report = {"dataset_version": dataset_version, "version_inputs": version_inputs, "created_at": datetime.now(timezone.utc).isoformat(),
                  "sources": sources, "counts": counts, "requested_input_rows": config.sample_size,
                  "input_limit_reached": counts["rows_scanned"] == config.sample_size, "batch_size": config.batch_size,
                  "elapsed_seconds": time.perf_counter() - started, "memory": memory.report(),
                  "output_bytes_excluding_manifest": sum(v["bytes"] for v in files.values()), "files": files,
                  "fingerprint_layout": {"path": "ecfp4.bin", "dtype": "uint8", "shape": [counts["unique_molecules"], 256],
                                         "order": "row-major", "bit_order": "big"},
                  "attribution": "https://github.com/unum-science/USearchMolecules",
                  "availability_note": "Collection membership does not establish commercial stock, price or lead time."}
        write_json(temp / "manifest.json", report)
        if config.output.exists():
            raise FileExistsError(config.output)
        temp.rename(config.output)
        LOG.info("ingestion_complete", extra={"details": {"output": str(config.output), "counts": counts}})
        return report
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
