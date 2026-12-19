"""Exercise the dashboard API in process without a browser or network socket."""
import asyncio
import json

import pytest
import pyarrow as pa
import pyarrow.parquet as pq

from retroguide.api.dashboard import create_app
from retroguide.chemistry.fingerprints import query_ecfp4


def post_search(app, payload):
    async def request():
        events = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(payload).encode()}

        async def send(message):
            events.append(message)

        await app({"type": "http", "method": "POST", "path": "/api/search",
                   "query_string": b"", "headers": [(b"content-type", b"application/json")]},
                  receive, send)
        return events[0]["status"], json.loads(events[1]["body"])

    return asyncio.run(request())


def test_dashboard_ranks_and_draws_matches(tmp_path):
    shard = tmp_path / "test.parquet"
    aspirin = "CC(=O)Oc1ccccc1C(=O)O"
    smiles = ["CCO", aspirin + ".O.[Al]"]
    pq.write_table(pa.table({"smiles": smiles, "ecfp4": [query_ecfp4(s) for s in smiles]}), shard)
    status, data = post_search(create_app(shard), {"smiles": aspirin, "top_k": 1})
    assert status == 200
    assert data["count"] == 2
    assert data["query"]["formula"] == "C₉H₈O₄"
    assert data["query"]["weight"] == pytest.approx(180.16)
    match, = data["matches"]
    assert match["score"] == pytest.approx(24 / 26)
    assert match["formula"] == "C₉H₁₀AlO₅"
    assert match["image"].startswith("data:image/svg+xml;base64,")


@pytest.mark.parametrize("payload,expected", [
    ({"smiles": "not-a-molecule"}, 400),
    ({"smiles": "CCO", "top_k": 51}, 422),
    ({"smiles": "CCO"}, 503),
])
def test_dashboard_errors(tmp_path, payload, expected):
    status, data = post_search(create_app(tmp_path / "missing.parquet"), payload)
    assert status == expected
    assert data["detail"]
