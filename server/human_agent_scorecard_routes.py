"""Local page for the paired human baseline versus agent scorecard.

The owner chooses a reviewed-pairs packet in the browser. The endpoint scores
it with ``shared.human_agent_scorecard`` and returns only the aggregate report.
Nothing is stored, logged or sent anywhere, and error messages never echo the
packet. See docs/HUMAN_AGENT_SCORECARD.md for the packet format.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared.human_agent_scorecard import MAX_INPUT_BYTES, scorecard
from .local_auth import dashboard_session_valid
from .route_json import read_json_body

router = APIRouter()
_DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
_NO_STORE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
_PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; "
             "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def _require_dashboard(request: Request) -> None:
    auth = str(request.headers.get("authorization") or "")
    prefix = "owg-session "
    if not auth.lower().startswith(prefix) or not dashboard_session_valid(auth[len(prefix):].strip()):
        raise HTTPException(403, "Local dashboard session required")


@router.get("/human-agent-scorecard")
def human_agent_scorecard_page() -> FileResponse:
    return FileResponse(_DASHBOARD / "human_agent_scorecard.html", media_type="text/html",
                        headers={**_NO_STORE, "Content-Security-Policy": _PAGE_CSP})


@router.get("/scorecard-packet.js")
def scorecard_packet_script() -> FileResponse:
    return FileResponse(_DASHBOARD / "scorecard_packet.js", media_type="application/javascript",
                        headers=_NO_STORE)


@router.get("/human-agent-scorecard.js")
def human_agent_scorecard_script() -> FileResponse:
    return FileResponse(_DASHBOARD / "human_agent_scorecard.js", media_type="application/javascript",
                        headers=_NO_STORE)


@router.post("/v1/evaluations/human-agent-scorecard")
async def human_agent_scorecard_report(request: Request) -> JSONResponse:
    _require_dashboard(request)
    packet = await read_json_body(request, "Scorecard packet", strict=True, limit=MAX_INPUT_BYTES)
    try:
        report = await run_in_threadpool(scorecard, packet)
    except ValueError as exc:
        # The scorer raises fixed messages that name the failed rule and never
        # contain packet values, so they are safe and useful to show.
        raise HTTPException(422, f"No report produced: {exc}") from None
    except (TypeError, KeyError, RecursionError):
        raise HTTPException(422, "No report produced: invalid paired scorecard packet") from None
    return JSONResponse(report, headers=_NO_STORE)
