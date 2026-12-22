"""Exercise the dashboard API in process without a browser or network socket."""
import asyncio
import json

import pytest

from retroguide.api.dashboard import create_app


def request_api(app, payload=None, path="/api/target", query=""):
    async def request():
        events = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(payload).encode()}

        async def send(message):
            events.append(message)

        await app({"type": "http", "method": "GET" if payload is None else "POST", "path": path,
                   "query_string": query.encode(), "headers": [(b"content-type", b"application/json")]},
                  receive, send)
        return events[0]["status"], json.loads(events[1]["body"])

    return asyncio.run(request())


def post(app, payload, path="/api/target"):
    return request_api(app, payload, path)


@pytest.mark.parametrize("smiles,expected", [
    ("not-a-molecule", 400),
    ("", 422),
    ("C" * 2049, 422),
])
def test_dashboard_errors(smiles, expected):
    status, data = post(create_app(), {"smiles": smiles})
    assert status == expected
    assert data["detail"]


def test_removed_search_endpoint():
    assert post(create_app(), {"smiles": "CCO"}, "/api/search")[0] == 404


def test_target_without_shards(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = create_app()
    status, data = post(app, {"smiles": " OCC "})
    assert status == 200
    assert data["canonical_cxsmiles"] == "CCO"
    assert data["formula"] == "C₂H₆O"
    assert data["components"] == 1
    assert data["image"].startswith("data:image/svg+xml;base64,")
    assert "matches" not in data
    assert "reactions" not in data


def test_target_preserves_components_and_stereochemistry():
    app = create_app()
    first, second = [post(app, {"smiles": s})[1]
                     for s in ("F[C@H](Cl)Br.O", "F[C@@H](Cl)Br.O")]
    assert first["components"] == second["components"] == 2
    assert first["canonical_cxsmiles"] != second["canonical_cxsmiles"]


@pytest.mark.parametrize("smiles,source,count", [
    ("CCO", "rule", 1), ("CCC(C)O", "rule", 2), ("CC", "none", 0), ("CCO.O", "none", 0),
])
def test_reaction_suggestions_for_target(smiles, source, count):
    status, data = request_api(create_app(), {"smiles": smiles}, query="include_reactions=true")
    assert status == 200
    assert data["reactions"]["source"] == source
    assert len(data["reactions"]["steps"]) == count


def test_pasted_reaction_and_errors():
    app = create_app()
    status, data = post(app, {"smiles": "C=C.O>>CCO"}, "/api/reaction")
    assert status == 200 and data["source"] == "input"
    step, = data["steps"]
    assert step["mapping"] == "complete"
    assert step["products"][0]["name"] == "Ethanol"
    assert post(app, {"smiles": "C>>"}, "/api/reaction")[0] == 400
    assert post(app, {"smiles": "CC.O>>CCO"}, "/api/reaction")[1]["steps"][0]["bond_changes"] is None


def test_optional_training_records(tmp_path, monkeypatch):
    from retroguide.api import reactions
    monkeypatch.chdir(tmp_path)
    app = create_app()
    assert request_api(app, path="/api/training")[0] == 404
    assert request_api(app, path="/api/training", query="row=0")[0] == 422
    rows = [{"id": str(i), "class": 1, "reaction_smiles": "C=C.O>>CCO"} for i in (1, 2)]
    monkeypatch.setattr(reactions, "iter_reactions", lambda raw: iter(rows))
    status, data = request_api(app, path="/api/training", query="row=2")
    assert status == 200 and data["source"] == "dataset" and data["row"] == 2
    assert data["steps"][0]["mapping"] == "unavailable"


@pytest.mark.parametrize("smiles", [
    "O=C(O)c1ccccc1OC(C)=O", "CC(=O)Nc1ccc(O)cc1",
    "Cn1c(=O)c2c(ncn2C)n(C)c1=O", "CC(C)Cc1ccc(C(C)C(=O)O)cc1",
])
def test_compound_examples_have_no_preset_reaction(smiles, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    status, data = request_api(create_app(), {"smiles": smiles}, query="include_reactions=true")
    assert status == 200
    result = data["reactions"]
    assert result["source"] == "none" and result["steps"] == []
    assert "citation" not in result and "url" not in result


def test_ethene_has_two_explicit_atom_labels():
    from base64 import b64decode
    _, data = request_api(create_app(), {"smiles": "CCO"}, query="include_reactions=true")
    ethene = data["reactions"]["steps"][0]["reactants"][0]
    svg = b64decode(ethene["image"].split(",")[1]).decode()
    assert ethene["smiles"] == "C=C"
    assert "class='atom-0'" in svg and "class='atom-1'" in svg


def test_exact_training_product_matches_only_correct_stereoisomer(monkeypatch):
    from retroguide.datasets import uspto50k
    def training_only(raw, split):
        assert split == "train"
        yield {"id": "US1", "row": 10, "reaction_smiles": "CC>>[F:3][C@H:4]([Cl:5])[Br:6]"}
    monkeypatch.setattr(uspto50k, "iter_reactions", training_only)
    app = create_app()
    def reaction(smiles):
        return request_api(app, {"smiles": smiles}, query="include_reactions=true")[1]["reactions"]
    result = reaction("F[C@H](Cl)Br")
    assert result["source"] == "precedent" and result["row"] == 10
    assert result["steps"][0]["reactants"][0]["smiles"] == "CC"
    assert reaction("F[C@@H](Cl)Br")["source"] == "none"
    assert reaction("FC(Cl)Br")["source"] == "none"
