"""Static viewer only. Reports and reviewed cases are never posted here."""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()


@router.get("/human-agent-scorecard.js")
def script() -> FileResponse:
    asset = Path(__file__).resolve().parents[1] / "dashboard" / "human_agent_scorecard.js"
    return FileResponse(asset, media_type="application/javascript", headers={"Cache-Control": "no-store"})
