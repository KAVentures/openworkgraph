"""Static local workbench modules for the prospective implementation study.

No data endpoints, persistence, provider access or model invocation are added.
The workbench processes selected local files in the browser.
"""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()
DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
MODULES = frozenset({
    "study",
    "execution",
    "operator",
    "session",
    "ui_common",
    "ui_operator",
    "ui_reviewer",
    "ui_enrollment",
    "ui_ledger",
    "ui_coordinator",
    "workbench",
    "acceptance",
    "ui_acceptance",
})


@router.get("/implementation_delivery_{name}.js", include_in_schema=False)
def implementation_study_module(name: str):
    if name not in MODULES:
        raise HTTPException(404, "Unknown implementation study module")
    return FileResponse(
        DASHBOARD / ("implementation_delivery_" + name + ".js"),
        media_type="application/javascript",
        headers={"Cache-Control": "no-store"},
    )
