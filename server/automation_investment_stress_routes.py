"""Static client asset for optional investment stress review."""
from pathlib import Path
from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()
_SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "investment_stress.js"


@router.get("/investment-stress.js")
def script():
    return FileResponse(_SCRIPT, media_type="application/javascript")
