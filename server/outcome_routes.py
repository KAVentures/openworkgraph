from __future__ import annotations

"""Outcome tracking switch and status (see server/outcome_tracker.py)."""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from . import outcome_tracker

router = APIRouter()


class OutcomeTrackingChoice(BaseModel):
    enabled: bool


@router.get("/v1/outcome-tracking")
def get_outcome_tracking() -> dict[str, Any]:
    return outcome_tracker.status()


@router.put("/v1/outcome-tracking")
def set_outcome_tracking(request: OutcomeTrackingChoice) -> dict[str, Any]:
    result = outcome_tracker.set_enabled(request.enabled)
    return {"status": "saved", **result, **outcome_tracker.status()}


@router.post("/v1/outcome-tracking/check-now")
def check_outcomes_now() -> dict[str, Any]:
    return {"checked": outcome_tracker.poll_once(), **outcome_tracker.status()}


__all__ = ["router", "get_outcome_tracking", "set_outcome_tracking"]
