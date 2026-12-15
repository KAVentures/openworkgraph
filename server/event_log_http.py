"""Shared event-log HTTP session boundary, independent of feature routers."""
from __future__ import annotations

from collections.abc import Callable

from fastapi import HTTPException, Request


def require_event_log_dashboard(request: Request, session_valid: Callable[[str], bool]) -> None:
    """Require the current local dashboard session; bearer tokens never suffice.

    The caller supplies the existing live validator, not a cached decision.
    Long-running handlers can invoke this same guard again before release.
    """
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for event logs")
