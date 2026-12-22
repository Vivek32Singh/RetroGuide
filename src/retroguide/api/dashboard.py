"""Local retrosynthesis target preparation."""
import base64
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from rdkit.Chem.Draw import rdMolDraw2D

from ..chemistry.identity import InvalidMolecule
from ..chemistry.target import prepare_target

STATIC = Path(__file__).with_name("static")


class TargetRequest(BaseModel):
    smiles: str = Field(min_length=1, max_length=2048)


def structure_image(mol) -> str:
    drawer = rdMolDraw2D.MolDraw2DSVG(400, 246)
    opts = drawer.drawOptions()
    opts.clearBackground = False
    opts.bondLineWidth = 3
    opts.padding = 0.09
    opts.updateAtomPalette({6: (0.10, 0.18, 0.26), 8: (0.9, 0.18, 0.23), 7: (0.1, 0.34, 0.88)})
    drawer.DrawMolecule(mol)
    drawer.FinishDrawing()
    svg = base64.b64encode(drawer.GetDrawingText().encode()).decode()
    return "data:image/svg+xml;base64," + svg


def create_app() -> FastAPI:
    app = FastAPI(title="RetroX", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.post("/api/target")
    def target(request: TargetRequest):
        try:
            info, mol = prepare_target(request.smiles)
        except InvalidMolecule as exc:
            raise HTTPException(400, "Check the SMILES string or try an example below.") from exc
        return {**info, "image": structure_image(mol)}

    return app
