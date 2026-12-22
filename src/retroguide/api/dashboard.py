"""Local target and reaction explorer."""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..chemistry.identity import InvalidMolecule
from ..chemistry.target import prepare_target
from . import reactions

STATIC = Path(__file__).with_name("static")


class TargetRequest(BaseModel):
    smiles: str = Field(min_length=1, max_length=2048)


class ReactionRequest(BaseModel):
    smiles: str = Field(min_length=1, max_length=8192)


def create_app() -> FastAPI:
    app = FastAPI(title="RetroGuide", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.post("/api/target")
    def target(request: TargetRequest, include_reactions: bool = False):
        try:
            info, mol = prepare_target(request.smiles)
        except InvalidMolecule as exc:
            raise HTTPException(400, "Check the SMILES string or try an example below.") from exc
        result = {**info, "image": reactions.structure_image(mol)}
        if include_reactions:
            result["reactions"] = reactions.target_reactions(info)
        return result

    @app.post("/api/reaction")
    def reaction(request: ReactionRequest):
        try:
            return {"source": "input", "note": "Reaction supplied in the input.",
                    "steps": [reactions.depict(request.smiles)]}
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/training")
    def training(row: int = Query(1, ge=1, le=reactions.SPLITS["train"].rows)):
        try:
            return reactions.training_record(row)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Run uv run retroguide dataset download --name uspto50k first.") from exc
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    return app
