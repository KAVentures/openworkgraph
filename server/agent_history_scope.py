"""Exact, grant-scoped structural agent evidence retrieval for AI clients."""
from __future__ import annotations

from typing import Any

from .recent_resource_references import _exact_utc, lease_window


def scoped_agent_rows(
    connection: Any, *, lease: dict[str, Any], run_started_at: str | None,
    since: str | None, until: str | None, limit: int,
) -> tuple[list[dict[str, Any]], bool, str]:
    """Apply both the live saved-history grant and the requested half-open range.

    Apply both fences before the row limit. Do not rely on rounded Julian-day
    authorization or on the client's own range clamping. The caller must
    revalidate the grant and deletion generation before releasing projections.
    """
    mode, allowed, args = lease_window(lease, run_started_at, connection=connection)
    if allowed is None:
        raise PermissionError("No current recording or saved-history grant")
    connection.create_function("owg_history_utc", 1, _exact_utc, deterministic=True)
    start, end = _exact_utc(since), _exact_utc(until)
    if (since is not None and start is None) or (until is not None and end is None):
        raise ValueError("Invalid timezone-aware agent evidence range")
    if start is not None and end is not None and end <= start:
        return [], False, mode
    clauses = [
        "(source = 'agent' OR event_type GLOB 'agent_*')",
        "(" + allowed + ")",
        "owg_history_utc(observed_at) IS NOT NULL",
    ]
    if start is not None:
        clauses.append("owg_history_utc(observed_at) >= ?")
        args.append(start)
    if end is not None:
        clauses.append("owg_history_utc(observed_at) < ?")
        args.append(end)
    bounded = max(1, min(int(limit), 100_000))
    raw = connection.execute(
        "SELECT * FROM events WHERE " + " AND ".join(clauses)
        + " ORDER BY owg_history_utc(observed_at) DESC, id DESC LIMIT ?",
        tuple(args + [bounded + 1]),
    ).fetchall()
    return [dict(row) for row in reversed(raw[:bounded])], len(raw) > bounded, mode
