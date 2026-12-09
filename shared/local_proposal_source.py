"""Local proposal source refusal for retained rows outside disclosure boundaries."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from shared import evidence_deletion
from shared.time_utils import normalize_optional_timestamp, normalize_timestamp


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(normalize_timestamp(value).replace("Z", "+00:00"))


def require_clean_proposal_source(
    rows: Iterable[dict[str, Any]], *, since: str | None = None, until: str | None = None,
) -> None:
    """Fail closed before workflow derivation, never silently filter rows.

    SQLite's julianday() may round a source timestamp across a boundary.
    Check actual observation start times against the exact half-open query
    interval, independently of SQL precision. The deletion classifier also
    checks duration overlap with tombstones.
    """
    try:
        start = _instant(since) if normalize_optional_timestamp(since) else None
        end = _instant(until) if normalize_optional_timestamp(until) else None
        if start is not None and end is not None and start >= end:
            raise ValueError("Invalid source window")
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Local proposal source window is invalid") from None
    try:
        state = evidence_deletion.read_state()
    except (evidence_deletion.DeletionStateUnavailable, OSError, ValueError, TypeError, KeyError, OverflowError):
        raise ValueError("Local proposal source could not be established as outside deleted ranges") from None
    if start is None and end is None and not state["intervals"]:
        return
    for row in rows:
        if start is not None or end is not None:
            try:
                observed = _instant(row["observed_at"])
                if (start is not None and observed < start) or (end is not None and observed >= end):
                    raise ValueError("Observation outside source window")
            except (ValueError, TypeError, KeyError, OverflowError):
                raise ValueError("Local proposal source could not be established as inside the authorized window") from None
        try:
            if state["intervals"] and evidence_deletion.event_intersects_deleted_range(row, state=state):
                raise ValueError("Selected source overlaps a deleted evidence range")
        except (evidence_deletion.DeletionStateUnavailable, OSError, ValueError, TypeError, KeyError, OverflowError):
            raise ValueError("Local proposal source could not be established as outside deleted ranges") from None
