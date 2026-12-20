"""Always-available signed report transport and owner channel controls.

Independent of the optional monitoring dashboard. Existing API-token and
channel HMAC checks remain in the secure composition root and ingest service.
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import automation_incidents as incidents
from . import automation_monitoring as monitoring
from . import automation_report_channels as channels
from .local_auth import dashboard_session_valid

router = APIRouter()


def _require_dashboard(request: Request) -> None:
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for automation monitoring")



def _channel_call(operation: Callable[..., Any], *args: Any) -> JSONResponse:
    try:
        return JSONResponse(operation(*args), headers={"Cache-Control": "no-store"})
    except channels.ChannelError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except incidents.IncidentError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/v1/automation-monitoring/deployments/{deployment_id}/channel")
async def create_report_channel(request: Request, deployment_id: str):
    _require_dashboard(request)
    return await run_in_threadpool(_channel_call, channels.create, deployment_id)


@router.get("/v1/automation-monitoring/channels")
async def list_report_channels(request: Request, deployment_id: str | None = Query(default=None, max_length=40)):
    _require_dashboard(request)
    return await run_in_threadpool(_channel_call, channels.listing, deployment_id)


@router.post("/v1/automation-monitoring/channels/{channel_id}/rotate")
async def rotate_report_channel(request: Request, channel_id: str):
    _require_dashboard(request)
    return await run_in_threadpool(_channel_call, channels.rotate, channel_id)


@router.post("/v1/automation-monitoring/channels/{channel_id}/revoke")
async def revoke_report_channel(request: Request, channel_id: str):
    _require_dashboard(request)
    return await run_in_threadpool(_channel_call, channels.revoke, channel_id)


@router.post("/v1/automation-monitoring/channels/{channel_id}/reports")
async def receive_signed_report(request: Request, channel_id: str):
    """For the automation itself: local API token plus the channel signature; no dashboard session."""
    if not str(request.headers.get("content-type") or "").startswith("application/json"):
        raise HTTPException(415, "request must be JSON")
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > monitoring.MAX_REPORT_BYTES - len(body):
            raise HTTPException(413, "report is larger than the supported limit")
        body.extend(chunk)
    return await run_in_threadpool(_channel_call, channels.ingest, channel_id,
                                   request.headers.get("x-owg-report-timestamp", ""),
                                   request.headers.get("x-owg-report-sequence", ""),
                                   request.headers.get("x-owg-report-signature", ""), bytes(body))


