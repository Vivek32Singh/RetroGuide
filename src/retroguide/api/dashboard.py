"""Local web interface for the same exact search used by retroguide search."""
import base64
from pathlib import Path

import pyarrow.parquet as pq
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from rdkit.Chem import Descriptors
from rdkit.Chem.Draw import rdMolDraw2D

from ..chemistry.formula import display_formula
from ..chemistry.identity import InvalidMolecule, parse_smiles
from ..ingestion.sources import DEFAULT_SEARCH_SHARD
from ..retrieval.search import search

STATIC = Path(__file__).with_name("static")


class SearchRequest(BaseModel):
    smiles: str = Field(min_length=1, max_length=2048)
    top_k: int = Field(default=10, ge=1, le=50)


def describe(smiles: str) -> dict:
    mol = parse_smiles(smiles)
    drawer = rdMolDraw2D.MolDraw2DSVG(400, 246)
    opts = drawer.drawOptions()
    opts.clearBackground = False
    opts.bondLineWidth = 3
    opts.padding = 0.09
    opts.updateAtomPalette({6: (0.10, 0.18, 0.26), 8: (0.9, 0.18, 0.23), 7: (0.1, 0.34, 0.88)})
    drawer.DrawMolecule(mol)
    drawer.FinishDrawing()
    svg = base64.b64encode(drawer.GetDrawingText().encode()).decode()
    return {
        "smiles": smiles,
        "formula": display_formula(mol),
        "weight": round(Descriptors.MolWt(mol), 2),
        "image": "data:image/svg+xml;base64," + svg,
    }


def create_app(shard: Path = DEFAULT_SEARCH_SHARD) -> FastAPI:
    app = FastAPI(title="RetroX", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.post("/api/search")
    def run_search(request: SearchRequest):
        smiles = request.smiles.strip()
        try:
            query = describe(smiles)
        except InvalidMolecule as exc:
            raise HTTPException(400, "Check the SMILES string or try an example below.") from exc
        try:
            count = pq.read_metadata(shard).num_rows
            matches = search(smiles, shard, request.top_k)
            results = [dict(describe(m.smiles), score=m.score) for m in matches]
        except FileNotFoundError as exc:
            raise HTTPException(503, "Missing dataset. Download the example shard or start the dashboard with --shard.") from exc
        except (ValueError, OSError) as exc:
            raise HTTPException(422, "Could not read the dataset. Check that the shard contains valid SMILES and ECFP4 fingerprints.") from exc
        return {"query": query, "count": count, "matches": results}

    return app
