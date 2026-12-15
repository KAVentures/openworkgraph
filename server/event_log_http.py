"""Shared event-log HTTP session boundary, independent of feature routers."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


def require_event_log_dashboard(request: Request, session_valid: Callable[[str], bool]) -> None:
    """Require the current local dashboard session; bearer tokens never suffice.

    The caller supplies the existing live validator, not a cached decision.
    Long-running handlers can invoke this same guard again before release.
    """
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for event logs")


def respond(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> JSONResponse:
    # Lazy domain imports keep the session guard independent of feature initialization.
    from . import event_log_domain_packs as domain_packs
    from . import event_log_workspace as workspace

    try:
        return JSONResponse(operation(*args, **kwargs), headers={"Cache-Control": "no-store"})
    except domain_packs.DomainPackConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
