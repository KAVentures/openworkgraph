"""Final release guard for AI-facing continuity evidence."""
from __future__ import annotations

import hashlib
import json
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


def history_state_fingerprint(grant: dict[str, Any], generation: int, run_started_at: str | None) -> str:
    """Opaque equality marker for one history grant, generation and run.

    This is not a credential, authorization token, or database snapshot.
    Include renewal fields as well as range/mode, so renewed grants and
    deletion generations cannot silently mix with earlier retrievals.
    """
    raw = json.dumps(
        {"version": 1, "grant": grant, "generation": generation, "run_started_at": run_started_at},
        sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False,
    ).encode("ascii")
    return hashlib.sha256(raw).hexdigest()
