"""Reproducible command-line interface."""
import argparse
from pathlib import Path
from datetime import datetime, timezone
import json
import logging
import os
import sys
from .ingestion.sources import COLLECTIONS, DEFAULT_SEARCH_SHARD


def _print_matches(matches):
    from .chemistry.formula import display_formula
    from .chemistry.identity import parse_smiles

    if not matches:
        print("No records in this shard.")
        return
    formulas = [display_formula(parse_smiles(m.smiles)) for m in matches]
    rank_width = max(len("Rank"), len(str(len(matches))))
    width = max(len("Molecular formula"), *map(len, formulas))
    bold = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    print(f"| {'Rank':<{rank_width}} | {'Molecular formula':<{width}} | Similarity score |")
    print(f"| {'-' * rank_width} | {'-' * width} | ---------------- |")
    for rank, (formula, match) in enumerate(zip(formulas, matches), 1):
        score = f"{match.score:.2%}"
        padding = " " * (len("Similarity score") - len(score))
        if bold:
            score = f"\033[1m{score}\033[0m"
        print(f"| {rank:<{rank_width}} | {formula:<{width}} | {score}{padding} |")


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
    s = sub.add_parser("search", help="rank molecules by ECFP4 Tanimoto similarity")
    s.add_argument("smiles", nargs="?", help="query SMILES (prompt if omitted)")
    s.add_argument("--top-k", type=int, default=10, help="number of results (default: 10)")
    dashboard = sub.add_parser("dashboard", help="serve the local similarity search dashboard")
    dashboard.add_argument("--host", default="127.0.0.1", help="bind address (default: %(default)s)")
    dashboard.add_argument("--port", type=int, default=8000, help="HTTP port (default: %(default)s)")
    for command in (s, dashboard):
        command.add_argument("--shard", type=Path, default=DEFAULT_SEARCH_SHARD,
                             help="raw Parquet shard (default: %(default)s)")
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
        elif args.command == "search":
            from .retrieval.search import search
            smiles = args.smiles if args.smiles is not None else input("Enter SMILES: ").strip()
            _print_matches(search(smiles, args.shard, args.top_k))
        elif args.command == "dashboard":
            import uvicorn
            from .api.dashboard import create_app
            uvicorn.run(create_app(args.shard), host=args.host, port=args.port)
    except Exception as exc:
        logging.getLogger(__name__).error("command_failed", extra={"details": {"error": str(exc), "type": type(exc).__name__}})
        return 1
    return 0
