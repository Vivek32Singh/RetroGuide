"""Verified, streaming access to the original GraphRetro USPTO-50K splits."""
from collections import Counter
from collections.abc import Iterator
import csv
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from ..ingestion.io import sha256_file, write_json

REVISION = "971712b3874c178fe511daacabf3310f9340e061"
SOURCE = f"https://raw.githubusercontent.com/vsomnath/graphretro/{REVISION}/datasets/uspto-50k"
COLUMNS = ("id", "class", "reactants>reagents>production")
CLASSES = frozenset(str(n) for n in range(1, 11))


@dataclass(frozen=True)
class Split:
    filename: str
    rows: int
    size: int
    sha256: str


SPLITS = {
    "train": Split("train.csv", 40008, 16438846, "5b711f75f343a56befc83d0bb02d76e25f599623b1605fd325974669ef4a574f"),
    "val": Split("eval.csv", 5001, 2053152, "7f6ffb9fbcc4b4cc1c5778328fcf9878aefb7a3e650e4a3718322870db6bd638"),
    "test": Split("test.csv", 5007, 2050488, "4371a0588ce557b867927aa59671b9a163dafac43fdeec8879a287b452b1c860"),
}


def _verify(path: Path, spec: Split) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Missing {path}. Run 'uv run retroguide dataset download --name uspto50k'")
    if path.stat().st_size != spec.size or sha256_file(path) != spec.sha256:
        raise ValueError(f"Integrity check failed for {path}. Keep the file and download to a fresh --root.")


def iter_reactions(raw: Path, split: str = "train") -> Iterator[dict]:
    """Read one split in source order. Patent IDs can repeat across reactions."""
    if split not in SPLITS:
        raise ValueError(f"Unknown USPTO-50K split: {split}")
    spec = SPLITS[split]
    path = raw / spec.filename
    _verify(path, spec)
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if tuple(next(rows, ())) != COLUMNS:
            raise ValueError(f"Unexpected columns in {path}. Expected {COLUMNS}")
        for number, row in enumerate(rows, 1):
            if len(row) != 3 or not row[0] or row[1] not in CLASSES:
                raise ValueError(f"Invalid record in {path} at data row {number}")
            patent, label, reaction = row
            fields = reaction.split(">")
            if len(fields) != 3 or not fields[0] or not fields[2]:
                raise ValueError(f"Invalid reaction fields in {path} at data row {number}")
            yield {"split": split, "row": number, "id": patent, "class": int(label),
                   "reaction_smiles": reaction}


def inspect(raw: Path, *, check_maps: bool = False) -> dict:
    """Verify each source and count records without materializing the dataset."""
    if check_maps:
        from ..chemistry.reaction import analyze_reaction

    splits = {}
    for name, spec in SPLITS.items():
        classes = Counter()
        mappings = Counter(complete=0, partial=0, unavailable=0, rejected=0)
        errors = []
        for row in iter_reactions(raw, name):
            classes[row["class"]] += 1
            if check_maps:
                try:
                    result = analyze_reaction(row["reaction_smiles"], auto_map=False)
                    mappings[result["mapping"]] += 1
                except (ValueError, RuntimeError) as exc:
                    mappings["rejected"] += 1
                    if len(errors) < 5:
                        errors.append({"row": row["row"], "error": str(exc)})
        if classes.total() != spec.rows:
            raise ValueError(f"Expected {spec.rows} rows in {spec.filename}, found {classes.total()}")
        splits[name] = {"file": spec.filename, "url": f"{SOURCE}/{spec.filename}",
                        "sha256": spec.sha256, "bytes": spec.size, "rows": classes.total(),
                        "class_counts": dict(sorted(classes.items()))}
        if check_maps:
            splits[name]["mapping_counts"] = dict(mappings)
            splits[name]["first_errors"] = errors
    return {"dataset": "uspto50k", "revision": REVISION, "columns": list(COLUMNS),
            "rows": sum(s["rows"] for s in splits.values()), "splits": splits}


def download(raw: Path) -> dict:
    """Publish only complete verified snapshots. Never overwrite a nonempty cache."""
    if raw.exists() and any(raw.iterdir()):
        return inspect(raw)
    raw.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=raw.parent, prefix=".uspto50k-") as staging:
        temp = Path(staging)
        for spec in SPLITS.values():
            path = temp / spec.filename
            with urlopen(f"{SOURCE}/{spec.filename}", timeout=60) as response, path.open("xb") as out:
                while chunk := response.read(256 * 1024):
                    if out.tell() + len(chunk) > spec.size:
                        raise ValueError(f"{spec.filename} exceeded the expected size")
                    out.write(chunk)
        report = inspect(temp)
        write_json(temp / "manifest.json", report)
        temp.rename(raw)
    return report


def find_training_product(raw: Path, canonical_target: str) -> dict | None:
    """Find the first exact product precedent. Keep validation and test data held out."""
    from rdkit import Chem

    target = Chem.MolFromSmiles(canonical_target)
    if target is None:
        raise ValueError("Invalid target for product lookup")
    count = target.GetNumHeavyAtoms()
    for record in iter_reactions(raw, "train"):
        product = record["reaction_smiles"].rsplit(">", 1)[1]
        # All heavy atoms on the product side of this pinned split are bracketed.
        # Use the count only to skip candidates. RDKit decides exact identity.
        if "[" in product and product.count("[") != count:
            continue
        mol = Chem.MolFromSmiles(product)
        if mol is None:
            continue
        for atom in mol.GetAtoms():
            atom.SetAtomMapNum(0)
        if Chem.MolToSmiles(mol) == canonical_target:
            return record
    return None
