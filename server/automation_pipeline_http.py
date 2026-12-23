"""Shared HTTP adapter for retained pipeline and optional analysis surfaces."""
from __future__ import annotations

from typing import Any, Callable

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from . import automation_pipeline as pipeline
from .local_auth import dashboard_session_valid
from .route_json import read_json_body


def _require_dashboard(request: Request) -> None:
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for the automation pipeline")


async def _json(request: Request, limit: int = 32768) -> Any:
    return await read_json_body(request, "request", limit=limit)


def _respond(operation: Callable[..., Any], *args: Any) -> JSONResponse:
    try:
        return JSONResponse(operation(*args), headers={"Cache-Control": "no-store"})
    except pipeline.PipelineError as exc:
        status = 409 if "changed" in str(exc) else 404 if str(exc) == "unknown idea" else 422
        raise HTTPException(status, str(exc)) from None


def _benefit(operation: Callable[..., Any], *args: Any) -> JSONResponse:
    from . import automation_benefits
    try:
        return JSONResponse(operation(*args), headers={"Cache-Control": "no-store"})
    except automation_benefits.BenefitError as exc:
        raise HTTPException(404 if str(exc) in {"unknown idea", "unknown measurement"} else 422, str(exc)) from None

