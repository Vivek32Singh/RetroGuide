"""Local single-step hypotheses from the reverse of alkene hydration."""
from collections.abc import Iterator

from rdkit import Chem

from .identity import parse_smiles


RULE = "alkene-hydration-v1"
LIMITATION = "Structural hypotheses only. Selectivity and experimental feasibility are unverified."
_SITE = Chem.MolFromSmarts("[CX4;!H0]-[CX4]-[OH1]")


def _hydration_pairs(target: Chem.Mol) -> Iterator[tuple[Chem.Mol, Chem.Mol]]:
    """Yield (precursors, alcohol) with corresponding atoms at identical indices."""
    # Restrict the demonstration to simple, neutral, acyclic saturated monoalcohols.
    if len(Chem.GetMolFrags(target)) != 1 or target.GetRingInfo().NumRings():
        return
    if any(b.GetBondType() != Chem.BondType.SINGLE for b in target.GetBonds()):
        return
    if any(a.GetAtomicNum() not in (6, 8) or a.GetFormalCharge() or a.GetIsotope()
           or a.GetNumRadicalElectrons() or a.GetChiralTag() != Chem.ChiralType.CHI_UNSPECIFIED
           for a in target.GetAtoms()):
        return
    if sum(a.GetAtomicNum() == 8 for a in target.GetAtoms()) != 1:
        return

    # Normalize bracket hydrogens and atom order before changing bond orders.
    plain = Chem.Mol(target)
    for atom in plain.GetAtoms():
        atom.SetAtomMapNum(0)
    alcohol = Chem.MolFromSmiles(Chem.MolToSmiles(plain))
    seen = set()
    for neighbor, center, oxygen in alcohol.GetSubstructMatches(_SITE):
        precursors = Chem.RWMol(alcohol)
        precursors.RemoveBond(center, oxygen)
        precursors.GetBondBetweenAtoms(neighbor, center).SetBondType(Chem.BondType.DOUBLE)
        Chem.SanitizeMol(precursors)
        key = Chem.MolToSmiles(precursors)
        if key not in seen:
            seen.add(key)
            yield precursors, alcohol


def _numbered(mol: Chem.Mol) -> Chem.Mol:
    copy = Chem.Mol(mol)
    for atom in copy.GetAtoms():
        atom.SetAtomMapNum(atom.GetIdx() + 1)
    return copy


def infer_hydration_maps(left: Chem.Mol, right: Chem.Mol) -> tuple[Chem.Mol, Chem.Mol] | None:
    """Infer a representative mapping only for an exact match in either direction."""
    for alcohol, other, reverse in ((right, left, False), (left, right, True)):
        for precursors, product in _hydration_pairs(alcohol):
            if Chem.MolToSmiles(precursors) == Chem.MolToSmiles(other):
                pair = _numbered(precursors), _numbered(product)
                return pair[::-1] if reverse else pair
    return None


def predict_precursors(smiles: str) -> dict:
    """Return unique, unranked precursor sets for a single target."""
    target = parse_smiles(smiles.strip())
    if len(Chem.GetMolFrags(target)) != 1:
        raise ValueError("Provide one connected target molecule for prediction")
    suggestions = []
    for precursors, alcohol in _hydration_pairs(target):
        parts = Chem.MolToSmiles(precursors).split(".")
        suggestions.append({
            "precursors": parts,
            "reaction_smiles": f"{'.'.join(parts)}>>{Chem.MolToSmiles(alcohol)}",
            "mapped_reaction_smiles": f"{Chem.MolToSmiles(_numbered(precursors))}>>{Chem.MolToSmiles(_numbered(alcohol))}",
        })
    return {
        "input_smiles": smiles,
        "target": Chem.MolToSmiles(target),
        "method": "rule-based",
        "rule": RULE,
        "limitations": LIMITATION,
        "suggestions": suggestions,
    }
