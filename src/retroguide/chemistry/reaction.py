"""Inspect a supplied reaction SMILES and compare mapped bonds."""
from rdkit import Chem

from .prediction import RULE, infer_hydration_maps


def _parse_side(text: str, role: str) -> Chem.Mol:
    if not text:
        raise ValueError(f"Missing {role} in reaction SMILES")
    params = Chem.SmilesParserParams()
    params.parseName = False
    params.allowCXSMILES = False
    params.removeHs = False  # An explicit hydrogen may carry its own map number.
    mol = Chem.MolFromSmiles(text, params)
    if mol is None or not mol.GetNumAtoms():
        raise ValueError(f"Invalid SMILES in {role}")
    return mol


def _components(mol: Chem.Mol) -> list[str]:
    # Remove labels only from the display copy. Keep the original for comparison.
    plain = Chem.Mol(mol)
    for atom in plain.GetAtoms():
        atom.SetAtomMapNum(0)
    return [Chem.MolToSmiles(part) for part in Chem.GetMolFrags(plain, asMols=True)]


def _mapped_atoms(mol: Chem.Mol, role: str) -> dict[int, str]:
    atoms = {}
    for atom in mol.GetAtoms():
        number = atom.GetAtomMapNum()
        if not number:
            continue
        if number in atoms:
            raise ValueError(f"Duplicate atom map {number} in {role}")
        atoms[number] = atom.GetSymbol()
    return atoms


def _bonds(mol: Chem.Mol, shared: set[int]) -> dict[tuple[int, int], str]:
    bonds = {}
    for bond in mol.GetBonds():
        a = bond.GetBeginAtom().GetAtomMapNum()
        b = bond.GetEndAtom().GetAtomMapNum()
        if a in shared and b in shared:
            # A different SMILES traversal can reverse the same bond.
            bonds[min(a, b), max(a, b)] = str(bond.GetBondType()).lower()
    return bonds


def analyze_reaction(smiles: str, *, auto_map: bool = True) -> dict:
    """Read one recorded reaction. Only compare atom pairs tracked on both sides."""
    smiles = smiles.strip()
    if smiles.count(">") != 2:
        raise ValueError("Expected reactants>agents>products or reactants>>products")
    left, middle, right = (field.strip() for field in smiles.split(">"))
    reactants = _parse_side(left, "reactants")
    products = _parse_side(right, "products")
    agents = _parse_side(middle, "agents") if middle else None
    # An inferred map can use a different traversal. Preserve the supplied order.
    input_reactants = _components(reactants)
    input_products = _components(products)

    mapping_source = "unavailable"
    mapped_smiles = None
    if any(a.GetAtomMapNum() for mol in (reactants, products) for a in mol.GetAtoms()):
        mapping_source = "supplied"
        mapped_smiles = smiles
    elif auto_map and (agents is None or not any(a.GetAtomMapNum() for a in agents.GetAtoms())):
        inferred = infer_hydration_maps(reactants, products)
        if inferred:
            reactants, products = inferred
            mapping_source = RULE
            mapped_smiles = f"{Chem.MolToSmiles(reactants)}>{middle}>{Chem.MolToSmiles(products)}"

    source = _mapped_atoms(reactants, "reactants")
    target = _mapped_atoms(products, "products")
    shared = source.keys() & target.keys()
    for number in sorted(shared):
        if source[number] != target[number]:
            raise ValueError(f"Atom map {number} changes element from {source[number]} to {target[number]}")

    # Missing labels are unknown correspondences, never evidence of bond cleavage.
    mapping = "complete" if len(shared) == reactants.GetNumAtoms() == products.GetNumAtoms() else "partial"
    changes = None
    if not shared:
        mapping = "unavailable"
    elif len(shared) >= 2 or mapping == "complete":
        before = _bonds(reactants, shared)
        after = _bonds(products, shared)
        changes = []
        for pair in sorted(before.keys() | after.keys()):
            old, new = before.get(pair), after.get(pair)
            if old == new:
                continue
            kind = "formed" if old is None else "broken" if new is None else "order changed"
            changes.append({"atoms": list(pair), "kind": kind, "before": old, "after": new})

    return {
        "reaction_smiles": smiles,
        "mapped_reaction_smiles": mapped_smiles,
        "mapping_source": mapping_source,
        "reactants": input_reactants,
        "agents": _components(agents) if agents is not None else [],
        "products": input_products,
        "mapping": mapping,
        "shared_atoms": {str(n): source[n] for n in sorted(shared)},
        "bond_changes": changes,
    }
