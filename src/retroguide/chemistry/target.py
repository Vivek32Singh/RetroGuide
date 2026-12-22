"""Prepare a specific target independently of any compound or reaction library."""
from rdkit import Chem
from rdkit.Chem import Descriptors

from .formula import display_formula
from .identity import identify


def prepare_target(smiles: str) -> tuple[dict, Chem.Mol]:
    identity, mol = identify(smiles.strip())
    return {
        "smiles": identity.original_smiles,
        "canonical_cxsmiles": identity.canonical_cxsmiles,
        "inchikey": identity.inchikey,
        "components": len(Chem.GetMolFrags(mol)),
        "formula": display_formula(mol),
        "weight": round(Descriptors.MolWt(mol), 2),
    }, mol
