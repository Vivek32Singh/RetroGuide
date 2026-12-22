"""Dashboard views of supplied reactions and one-step suggestions."""
import base64
from itertools import islice
from pathlib import Path

from rdkit import Chem
from rdkit.Chem import Descriptors
from rdkit.Chem.Draw import rdMolDraw2D

from ..chemistry.formula import display_formula
from ..chemistry.prediction import predict_precursors
from ..chemistry.reaction import analyze_reaction
from ..datasets.uspto50k import SPLITS, find_training_product, iter_reactions

RAW = Path("data/reactions/uspto50k/raw")
NAMES = {"CCO": "Ethanol", "C=C": "Ethene", "O": "Water"}
COLORS = {"formed": (0.31, 0.85, 0.65), "broken": (1.0, 0.61, 0.45),
          "order changed": (0.68, 0.84, 1.0)}


def _draw_fragment(mol, changes):
    numbers = {a.GetAtomMapNum(): a.GetIdx() for a in mol.GetAtoms() if a.GetAtomMapNum()}
    highlights = {}
    for change in changes or []:
        a, b = change["atoms"]
        if a in numbers and b in numbers:
            bond = mol.GetBondBetweenAtoms(numbers[a], numbers[b])
            if bond is not None:
                highlights[bond.GetIdx()] = COLORS[change["kind"]]
    for atom in mol.GetAtoms():
        atom.SetAtomMapNum(0)
    smiles = Chem.MolToSmiles(mol)
    return {"smiles": smiles, "name": NAMES.get(smiles), "formula": display_formula(mol),
            "weight": round(Descriptors.MolWt(mol), 2),
            "image": structure_image(mol, highlights)}


def structure_image(mol, highlights=None) -> str:
    # In tiny skeletal drawings an isolated C=C otherwise looks like two bare lines.
    # Display labels affect the drawing only. Keep isotopes, charges and stereo intact.
    if mol.GetNumAtoms() <= 4:
        mol = Chem.Mol(mol)
        for atom in mol.GetAtoms():
            if (atom.GetAtomicNum() != 6 or atom.GetIsotope() or atom.GetFormalCharge()
                    or atom.GetAtomMapNum() or atom.GetNumRadicalElectrons()
                    or atom.GetChiralTag() != Chem.ChiralType.CHI_UNSPECIFIED):
                continue
            count = atom.GetTotalNumHs()
            suffix = "H" if count else ""
            if count > 1:
                suffix += f"<sub>{count}</sub>"
            atom.SetProp("_displayLabel", "C" + suffix)
            atom.SetProp("_displayLabelW", suffix + "C")
    drawer = rdMolDraw2D.MolDraw2DSVG(400, 246)
    opts = drawer.drawOptions()
    opts.clearBackground = False
    opts.bondLineWidth = 3
    opts.padding = 0.09
    opts.updateAtomPalette({6: (0.10, 0.18, 0.26), 8: (0.9, 0.18, 0.23), 7: (0.1, 0.34, 0.88)})
    if highlights is not None:
        opts.highlightBondWidthMultiplier = 6 if mol.GetNumAtoms() <= 4 else 12
        drawer.DrawMolecule(mol, highlightAtoms=[], highlightBonds=list(highlights),
                            highlightBondColors=highlights)
    else:
        drawer.DrawMolecule(mol)
    drawer.FinishDrawing()
    svg = base64.b64encode(drawer.GetDrawingText().encode()).decode()
    return "data:image/svg+xml;base64," + svg


def depict(smiles, *, auto_map=True):
    parsed = analyze_reaction(smiles, auto_map=auto_map)
    left, _, right = (parsed["mapped_reaction_smiles"] or parsed["reaction_smiles"]).split(">")
    params = Chem.SmilesParserParams()
    params.removeHs = False
    for role, side in (("reactants", left), ("products", right)):
        mol = Chem.MolFromSmiles(side.strip(), params)
        if len(Chem.GetMolFrags(mol)) > 16:
            raise ValueError("The diagram supports up to 16 molecules per side.")
        parsed[role] = [_draw_fragment(part, parsed["bond_changes"])
                        for part in Chem.GetMolFrags(mol, asMols=True)]
    return parsed


def target_reactions(info):
    if info["components"] != 1:
        return {"source": "none", "note": "Select a single connected target to see suggestions.", "steps": []}
    result = predict_precursors(info["smiles"])
    if result["suggestions"]:
        return {"source": "rule", "rule": result["rule"], "note": result["limitations"],
                "steps": [depict(step["mapped_reaction_smiles"], auto_map=False) for step in result["suggestions"]]}

    try:
        record = find_training_product(RAW, info["canonical_cxsmiles"])
    except FileNotFoundError:
        reason = "The optional USPTO-50K training file is missing."
    except (OSError, ValueError):
        reason = "The local training file could not be verified. Run dataset inspect to check it."
    else:
        if record:
            return {"source": "precedent", "row": record["row"],
                    "note": f"Exact product in USPTO-50K training record {record['row']:,} · Patent {record['id']}",
                    "steps": [depict(record["reaction_smiles"], auto_map=False)]}
        reason = "No exact product was found in the USPTO-50K training split."
    return {"source": "none", "steps": [],
            "note": f"The current alcohol rule does not cover this structure. {reason} "
                    "You can still paste a reaction SMILES to inspect its reactants."}


def training_record(row):
    record = next(islice(iter_reactions(RAW), row - 1, row))
    return {"source": "dataset", "row": row, "total": SPLITS["train"].rows,
            "note": f"Training record {row:,} · Patent {record['id']} · Class {record['class']}",
            "steps": [depict(record["reaction_smiles"], auto_map=False)]}
