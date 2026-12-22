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


def _print_reaction(result):
    for role in ("reactants", "agents", "products"):
        print(f"{role.title()}: {' + '.join(result[role]) or 'none listed'}")
    print(f"Atom mapping: {result['mapping']}")
    if result["mapping_source"] not in ("supplied", "unavailable"):
        print(f"Inferred by: {result['mapping_source']}")
        print(f"Mapped reaction: {result['mapped_reaction_smiles']}")
    if result["mapping"] == "partial":
        print("Only atoms mapped on both sides can be compared.")
    changes = result["bond_changes"]
    if changes is None:
        print("Bond changes: unavailable. Supply matching atom maps on both sides.")
    elif not changes:
        print("Bond changes: none among the compared atoms")
    else:
        print("Bond changes (reactants -> products):")
        symbols = result["shared_atoms"]
        for change in changes:
            a, b = (f"{symbols[str(n)]}:{n}" for n in change["atoms"])
            print(f"  {a} - {b}  {change['before'] or 'none'} -> {change['after'] or 'none'} ({change['kind']})")


def _print_prediction(result):
    print(f"Target: {result['target']}")
    print(f"Method: {result['method']} ({result['rule']})")
    if not result["suggestions"]:
        print("No matching rule. This version covers only simple acyclic alcohols.")
        return
    for step in result["suggestions"]:
        print(f"Proposed precursors: {' + '.join(step['precursors'])}")
        print(f"Reaction: {step['reaction_smiles']}")
    print(result["limitations"])


def parser():
    from .datasets.commands import add_commands
    p = argparse.ArgumentParser(prog="retroguide")
    sub = p.add_subparsers(dest="command", required=True)
    add_commands(sub)
    d = sub.add_parser("download", help="download explicit public 2D shards")
    d.add_argument("--collection", choices=COLLECTIONS, default="pubchem")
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
    target = sub.add_parser("target", help="prepare a retrosynthesis target locally from SMILES")
    target.add_argument("smiles")
    predict = sub.add_parser("predict", help="suggest precursors for simple alcohols using a local rule")
    predict.add_argument("smiles", help="one target molecule")
    predict.add_argument("--json", action="store_true", help="include mapped reactions in JSON")
    reaction = sub.add_parser("reaction", help="inspect a recorded reaction and its mapped bond changes")
    reaction.add_argument("smiles", help="quoted 'reactants>agents>products' or 'reactants>>products'")
    reaction.add_argument("--no-auto-map", action="store_true", help="use only supplied atom maps")
    reaction.add_argument("--json", action="store_true", help="print the full reaction record as JSON")
    f = sub.add_parser("fingerprint", help="generate a query fingerprint")
    f.add_argument("smiles")
    dashboard = sub.add_parser("dashboard", help="inspect a retrosynthesis target locally")
    dashboard.add_argument("--host", default="127.0.0.1", help="bind address (default: %(default)s)")
    dashboard.add_argument("--port", type=int, default=8000, help="HTTP port (default: %(default)s)")
    return p


def main(argv=None):
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    args = parser().parse_args(argv)
    try:
        if args.command == "dataset":
            from .datasets.commands import run
            run(args)
        elif args.command == "download":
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
        elif args.command == "target":
            from .chemistry.target import prepare_target
            target, _ = prepare_target(args.smiles)
            print(json.dumps(target, ensure_ascii=False, indent=2))
        elif args.command == "predict":
            from .chemistry.prediction import predict_precursors
            result = predict_precursors(args.smiles)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                _print_prediction(result)
        elif args.command == "reaction":
            from .chemistry.reaction import analyze_reaction
            result = analyze_reaction(args.smiles, auto_map=not args.no_auto_map)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                _print_reaction(result)
        elif args.command == "fingerprint":
            from .chemistry.fingerprints import query_ecfp4
            print(query_ecfp4(args.smiles).hex())
        elif args.command == "dashboard":
            import uvicorn
            from .api.dashboard import create_app
            uvicorn.run(create_app(), host=args.host, port=args.port)
    except Exception as exc:
        logging.getLogger(__name__).error("command_failed", extra={"details": {"error": str(exc), "type": type(exc).__name__}})
        return 1
    return 0
