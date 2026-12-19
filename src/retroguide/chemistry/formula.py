"""Render atom counts and charges consistently in the CLI and dashboard."""
import re

from rdkit.Chem.rdMolDescriptors import CalcMolFormula


def display_formula(mol) -> str:
    formula = CalcMolFormula(mol)
    # RDKit appends the charge after the atom counts, e.g. SO4-2.
    charge = re.search(r"[+-]\d*$", formula)
    atoms = formula[:charge.start()] if charge else formula
    result = atoms.translate(str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉"))
    if charge:
        sign, magnitude = charge[0][0], charge[0][1:]
        result += (magnitude + sign).translate(str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻"))
    return result
