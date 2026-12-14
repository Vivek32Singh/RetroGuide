"""Reproducible command-line interface."""
import argparse
from pathlib import Path
from datetime import datetime, timezone
import json
import logging
import sys
from .ingestion.sources import COLLECTIONS


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"time": datetime.now(timezone.utc).isoformat(), "level": record.levelname,
                           "event": record.getMessage(), **getattr(record, "details", {})}, default=str)


def parser():
    p = argparse.ArgumentParser(prog="retroguide")
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("download", help="download explicit public 2D shards")
    d.add_argument("--collection", choices=COLLECTIONS, required=True)
    d.add_argument("--shard", type=int, action="append", required=True, help="zero-based shard index; repeat at most 10 times")
    d.add_argument("--root", type=Path, default=Path("data/raw"))
    d.add_argument("--max-bytes", type=int, default=1 << 30)
    i = sub.add_parser("inspect", help="inspect a local Parquet footer")
    i.add_argument("shard", type=Path)
    g = sub.add_parser("ingest", help="build an immutable local dataset")
    g.add_argument("--collection", choices=COLLECTIONS, required=True)
    g.add_argument("--shard", type=Path, action="append", required=True)
    g.add_argument("--output", type=Path, required=True)
    g.add_argument("--sample-size", type=int, default=10000, help="maximum input rows (up to 1 million)")
    g.add_argument("--batch-size", type=int, default=4096)
    g.add_argument("--verify-rows-per-shard", type=int, default=128, help="-1 verifies all structurally valid rows")
    f = sub.add_parser("fingerprint", help="generate a query fingerprint")
    f.add_argument("smiles")
    return p


def main(argv=None):
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    args = parser().parse_args(argv)
    try:
        if args.command == "download":
            from .ingestion.download import download_shard
            if len(args.shard) > 10 or len(set(args.shard)) != len(args.shard):
                raise ValueError("select 1–10 distinct shards")
            for shard in args.shard:
                print(download_shard(args.collection, shard, args.root, max_bytes=args.max_bytes))
        elif args.command == "inspect":
            import pyarrow.parquet as pq
            with pq.ParquetFile(args.shard) as file:
                print(file.schema_arrow)
                print(f"Rows: {file.metadata.num_rows}")
        elif args.command == "ingest":
            from .ingestion.pipeline import IngestConfig, ingest
            report = ingest(IngestConfig(args.collection, tuple(args.shard), args.output,
                args.sample_size, args.batch_size, args.verify_rows_per_shard))
            print(json.dumps(report, indent=2))
        elif args.command == "fingerprint":
            from .chemistry.fingerprints import query_ecfp4
            print(query_ecfp4(args.smiles).hex())
    except Exception as exc:
        logging.getLogger(__name__).error("command_failed", extra={"details": {"error": str(exc), "type": type(exc).__name__}})
        return 1
    return 0
