"""Final release guard for AI-facing continuity evidence."""
from __future__ import annotations

import os
from typing import Any

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from shared import history_policy


def checked_continuity_response(
    payload: dict[str, Any], *,
    grant: dict[str, Any], generation: int, run_started_at: str | None,
    denial_detail: str,
) -> JSONResponse:
    """Serialize first, then recheck the atomic grant/generation snapshot.

    Preserve the stricter continuity contract of rejecting recording-boundary
    changes even under all_saved. This narrows disclosure; it never broadens
    the evidence selection performed by the calling route.

    This is a final pre-release check, not a transaction spanning the network.
    """
    response = JSONResponse(payload, headers={"Cache-Control": "no-store"})
    if (history_policy.ai_history_snapshot() != (grant, generation)
            or os.getenv("WORKFLOW_OBSERVER_RUN_STARTED_AT") != run_started_at):
        raise HTTPException(status_code=403, detail=denial_detail)
    return response
