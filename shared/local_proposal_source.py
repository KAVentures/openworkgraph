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


def sqlite_proposal_instant_us(value: Any) -> int | None:
    """SQLite scalar returning an exact integer instant, or NULL if invalid."""
    try:
        instant = _instant(value)
        return ((instant.toordinal() * 86400 + instant.hour * 3600
                 + instant.minute * 60 + instant.second) * 1_000_000
                + instant.microsecond)
    except (ValueError, TypeError, OverflowError):
        return None


def proposal_source_sql(
    *, since: str | None, until: str | None, limit: int, agent_only: bool = False,
    stored_through: int | None = None,
) -> tuple[str, tuple[Any, ...]]:
    """Select an exact bounded observation window before applying the row cap.

    Keep an indexed julianday prefilter, widened by one second on each side
    to accommodate SQLite's fractional-second rounding. The integer predicate
    is authoritative for inclusion and ordering. The caller must register
    owg_proposal_instant_us on its read connection. Legacy timestamp formats
    unsupported by SQLite's julianday remain outside bounded source coverage.
    """
    clauses, params = [], []
    start = normalize_optional_timestamp(since)
    end = normalize_optional_timestamp(until)
    if start and end and _instant(start) >= _instant(end):
        raise ValueError("Invalid proposal source window")
    if not start and not end:
        raise ValueError("Exact proposal source query requires a time bound")
    if type(limit) is not int or not 1 <= limit <= 100_000:
        raise ValueError("Invalid proposal source limit")
    if agent_only:
        clauses.append("(source = 'agent' OR event_type GLOB 'agent_*')")
    if start:
        clauses.append("julianday(observed_at) >= julianday(?) - 1.0/86400")
        clauses.append("owg_proposal_instant_us(observed_at) >= ?")
        params.extend((start, sqlite_proposal_instant_us(start)))
    if end:
        clauses.append("julianday(observed_at) <= julianday(?) + 1.0/86400")
        clauses.append("owg_proposal_instant_us(observed_at) < ?")
        params.extend((end, sqlite_proposal_instant_us(end)))
    if stored_through is not None:
        clauses.append("id <= ?")
        params.append(stored_through)
    return ("SELECT * FROM events WHERE " + " AND ".join(clauses)
            + " ORDER BY owg_proposal_instant_us(observed_at) DESC, event_id DESC LIMIT ?",
            tuple(params + [limit]))
