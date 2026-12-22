"""Terminal commands for the local USPTO-50K snapshot."""
from itertools import islice
import json
from pathlib import Path

from . import uspto50k


def add_commands(sub):
    dataset = sub.add_parser("dataset", help="download and explore reaction records")
    actions = dataset.add_subparsers(dest="action", required=True)
    for action, description in (
        ("download", "download or verify the cached splits"),
        ("inspect", "verify the local splits and show counts and columns"),
        ("sample", "read the first N records from one local split"),
    ):
        cmd = actions.add_parser(action, help=description)
        cmd.add_argument("--name", choices=["uspto50k"], default="uspto50k")
        cmd.add_argument("--root", type=Path, default=Path("data/reactions"),
                         help="directory containing the dataset folder (default: %(default)s)")
        cmd.add_argument("--json", action="store_true", help="show the full record or report as JSON")
        if action == "inspect":
            cmd.add_argument("--check-maps", action="store_true",
                             help="parse every reaction with RDKit and count supplied atom mappings (slower)")
        if action == "sample":
            cmd.add_argument("--rows", type=int, default=10, help="positive record count (default: 10)")
            cmd.add_argument("--split", choices=uspto50k.SPLITS, default="train")


def _sample(raw, args):
    if args.rows < 1:
        raise ValueError("--rows must be positive")
    records = islice(uspto50k.iter_reactions(raw, args.split), args.rows)
    if args.json:
        # Pull the first row before writing anything so a bad cache fails cleanly.
        first = next(records, None)
        print("[")
        if first is not None:
            print(json.dumps(first, indent=2), end="")
            for record in records:
                print(",")
                print(json.dumps(record, indent=2), end="")
        print("\n]")
        return

    from ..chemistry.reaction import analyze_reaction
    for record in records:
        print(f"{record['split']} #{record['row']}  |  {record['id']}  |  Class {record['class']}")
        try:
            parsed = analyze_reaction(record["reaction_smiles"], auto_map=False)
        except (ValueError, RuntimeError) as exc:
            print(f"  Cannot display structure ({exc})")
            print(f"  Original: {record['reaction_smiles']}")
        else:
            print(f"  Product:   {' + '.join(parsed['products'])}")
            print(f"  Reactants: {' + '.join(parsed['reactants'])}")
            if parsed["agents"]:
                print(f"  Agents:    {' + '.join(parsed['agents'])}")


def run(args):
    raw = args.root / args.name / "raw"
    if args.action == "sample":
        return _sample(raw, args)
    if args.action == "download":
        report = uspto50k.download(raw)
    else:
        report = uspto50k.inspect(raw, check_maps=args.check_maps)
    if args.json:
        print(json.dumps(report, indent=2))
        return
    print(f"USPTO-50K  |  {report['rows']:,} reaction records  |  {raw}")
    print("Columns: " + ", ".join(report["columns"]))
    print(f"{'Split':<9} {'Source':<12} {'Rows':>7}  {'Classes':>7}  SHA-256")
    for name, info in report["splits"].items():
        print(f"{name:<9} {info['file']:<12} {info['rows']:>7,}  {len(info['class_counts']):>7}  verified")
    if args.action == "inspect" and args.check_maps:
        print("\nSupplied atom maps (both sides)")
        print(f"{'Split':<9} {'Complete':>9} {'Partial':>9} {'Unavailable':>12} {'Rejected':>9}")
        for name, info in report["splits"].items():
            counts = info["mapping_counts"]
            print(f"{name:<9} {counts['complete']:>9,} {counts['partial']:>9,} "
                  f"{counts['unavailable']:>12,} {counts['rejected']:>9,}")
