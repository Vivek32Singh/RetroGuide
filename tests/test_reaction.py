import json

import pytest

from retroguide.chemistry.reaction import analyze_reaction
from retroguide.cli import main


ETHENE_WATER = "[CH2:1]=[CH2:2].[OH2:3]"
ETHANOL = "[CH3:1][CH2:2][OH:3]"
REACTION = f"{ETHENE_WATER}>>{ETHANOL}"


def test_unmapped_roles_and_multiple_products():
    result = analyze_reaction("CCO>[Na+].[Cl-]>C=C.O", auto_map=False)
    assert result["reactants"] == ["CCO"]
    assert result["agents"] == ["[Na+]", "[Cl-]"]
    assert result["products"] == ["C=C", "O"]
    assert result["mapping"] == "unavailable"
    assert result["bond_changes"] is None


def test_mapped_reaction_preserves_record_and_compares_atom_pairs():
    result = analyze_reaction(REACTION)
    assert result["reaction_smiles"] == REACTION
    assert result["reactants"] == ["C=C", "O"]
    assert result["agents"] == []
    assert result["products"] == ["CCO"]
    assert result["mapping"] == "complete"
    assert result["shared_atoms"] == {"1": "C", "2": "C", "3": "O"}
    assert result["bond_changes"] == [
        {"atoms": [1, 2], "kind": "order changed", "before": "double", "after": "single"},
        {"atoms": [2, 3], "kind": "formed", "before": None, "after": "single"},
    ]


def test_reverse_record_bond_cleavage():
    result = analyze_reaction(f"{ETHANOL}>>{ETHENE_WATER}")
    assert result["bond_changes"][1] == {
        "atoms": [2, 3], "kind": "broken", "before": "single", "after": None,
    }


def test_reordered_atoms_and_agents_produce_no_bond_edits():
    result = analyze_reaction(f"{ETHANOL}>O>[OH:3][CH2:2][CH3:1]")
    assert result["mapping"] == "complete"
    assert result["bond_changes"] == []


def test_partial_mapping_only_compares_shared_pairs():
    result = analyze_reaction(f"{ETHENE_WATER}>>[CH3:1][CH2:2]O")
    assert result["mapping"] == "partial"
    assert result["bond_changes"] == [
        {"atoms": [1, 2], "kind": "order changed", "before": "double", "after": "single"},
    ]
    assert analyze_reaction(f"{ETHANOL}>>[CH3:1]CO")["bond_changes"] is None


@pytest.mark.parametrize(("reaction", "message"), [
    ("CCO", "Expected reactants"),
    ("CCO>>>CC", "Expected reactants"),
    (">>CCO", "Missing reactants"),
    ("CCO>>", "Missing products"),
    ("C..O>>CO", "Invalid SMILES in reactants"),
    ("C>C1>C", "Invalid SMILES in agents"),
    ("C>>C(C)(C)(C)(C)C", "Invalid SMILES in products"),
    ("[CH4:1].[CH4:1]>>C", "Duplicate atom map 1 in reactants"),
    ("C>>[CH3:1][CH3:1]", "Duplicate atom map 1 in products"),
    ("[CH4:1]>>[OH2:1]", "changes element"),
])
def test_rejects_invalid_reactions(reaction, message):
    with pytest.raises(ValueError, match=message):
        analyze_reaction(reaction)


def test_reaction_cli(capsys):
    assert main(["reaction", REACTION]) == 0
    output = capsys.readouterr().out
    assert "C:1 - C:2  double -> single (order changed)" in output
    assert "C:2 - O:3  none -> single (formed)" in output
    assert main(["reaction", "C=C.O>>CCO", "--no-auto-map"]) == 0
    assert "Bond changes: unavailable" in capsys.readouterr().out
    assert main(["reaction", REACTION, "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == analyze_reaction(REACTION)
    assert main(["reaction", "CCO"]) == 1


def test_automatic_mapping_matches_supplied_bond_changes():
    result = analyze_reaction("O.C=C>>OCC")
    assert result["reactants"] == ["O", "C=C"]
    assert result["reaction_smiles"] == "O.C=C>>OCC"
    assert result["mapping_source"] == "alkene-hydration-v1"
    assert result["mapped_reaction_smiles"] == REACTION
    assert result["bond_changes"] == analyze_reaction(REACTION)["bond_changes"]


def test_reverse_automatic_mapping_keeps_agents():
    result = analyze_reaction("CCO>[Na+].[Cl-]>C=C.O")
    assert result["mapped_reaction_smiles"] == f"{ETHANOL}>[Na+].[Cl-]>{ETHENE_WATER}"
    assert result["bond_changes"][1]["kind"] == "broken"


def test_unrelated_record_and_incomplete_input_maps_are_never_filled():
    assert analyze_reaction("CC.O>>CCO")["bond_changes"] is None
    result = analyze_reaction("[CH2:7]=C.O>>[CH3:7]CO")
    assert result["mapping_source"] == "supplied"
    assert result["mapping"] == "partial"
    assert result["shared_atoms"] == {"7": "C"}
    assert result["bond_changes"] is None
