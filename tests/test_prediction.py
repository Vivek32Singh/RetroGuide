import json

import pytest

from retroguide.chemistry.prediction import predict_precursors
from retroguide.chemistry.reaction import analyze_reaction
from retroguide.cli import main


def test_predict_and_inspect_ethanol(capsys):
    assert main(["predict", "CCO"]) == 0
    text = capsys.readouterr().out
    assert "Method: rule-based" in text
    assert "Proposed precursors: C=C + O" in text
    assert "unverified" in text
    assert main(["predict", "OCC", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["target"] == "CCO"
    assert result["input_smiles"] == "OCC"
    step, = result["suggestions"]
    assert step["reaction_smiles"] == "C=C.O>>CCO"
    assert main(["reaction", step["reaction_smiles"]]) == 0
    output = capsys.readouterr().out
    assert step["mapped_reaction_smiles"] in output
    assert "double -> single" in output and "none -> single" in output


@pytest.mark.parametrize(("smiles", "expected"), [
    ("[CH3][CH2][OH]", ["C=C"]),
    ("CC(O)C", ["C=CC"]),
    ("CC(C)(C)O", ["C=C(C)C"]),
    ("CCC(C)O", ["C=CCC", "CC=CC"]),
])
def test_unique_sets_round_trip_through_reaction_parser(smiles, expected):
    result = predict_precursors(smiles)
    assert sorted(s["precursors"] for s in result["suggestions"]) == [[s, "O"] for s in expected]
    for step in result["suggestions"]:
        mapped = analyze_reaction(step["mapped_reaction_smiles"], auto_map=False)
        assert mapped["mapping"] == "complete"
        assert mapped["products"] == [result["target"]]
        assert mapped["bond_changes"] == analyze_reaction(step["reaction_smiles"])["bond_changes"]


@pytest.mark.parametrize("smiles", [
    "CC(=O)Oc1ccccc1C(=O)O", "CC", "CO", "COC", "OC1CCCCC1", "C=C(O)C",
    "OCCO", "C[C@H](O)CC", "CC[O-]", "[13CH3]CO", "CC(C)(C)CO",
])
def test_unsupported_structures_have_no_proposals(smiles):
    assert predict_precursors(smiles)["suggestions"] == []


def test_no_match_is_distinct_from_invalid_target(capsys):
    assert main(["predict", "CC"]) == 0
    assert "No matching rule" in capsys.readouterr().out
    assert main(["predict", "CCO.O"]) == 1
    assert main(["predict", "C1"]) == 1
    assert main(["predict", "C=C.O>>CCO"]) == 1
