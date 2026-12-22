"""Exercise the dashboard API in process without a browser or network socket."""
import asyncio
import json

import pytest

from retroguide.api.dashboard import create_app


def post(app, payload, path="/api/target"):
    async def request():
        events = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(payload).encode()}

        async def send(message):
            events.append(message)

        await app({"type": "http", "method": "POST", "path": path,
                   "query_string": b"", "headers": [(b"content-type", b"application/json")]},
                  receive, send)
        return events[0]["status"], json.loads(events[1]["body"])

    return asyncio.run(request())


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


def test_target_preserves_components_and_stereochemistry():
    app = create_app()
    first, second = [post(app, {"smiles": s})[1]
                     for s in ("F[C@H](Cl)Br.O", "F[C@@H](Cl)Br.O")]
    assert first["components"] == second["components"] == 2
    assert first["canonical_cxsmiles"] != second["canonical_cxsmiles"]
