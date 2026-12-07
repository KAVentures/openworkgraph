"""Exact, grant-scoped structural agent evidence retrieval for AI clients."""
from __future__ import annotations

import sqlite3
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
    materialize = sqlite3.sqlite_version_info >= (3, 35, 0)
    mode, allowed, args = lease_window(
        lease, run_started_at, connection=connection, _normalized_instant=materialize,
    )
    if allowed is None:
        raise PermissionError("No current recording or saved-history grant")
    connection.create_function("owg_history_utc", 1, _exact_utc, deterministic=True)
    start, end = _exact_utc(since), _exact_utc(until)
    if (since is not None and start is None) or (until is not None and end is None):
        raise ValueError("Invalid timezone-aware agent evidence range")
    if start is not None and end is not None and end <= start:
        return [], False, mode
    instant = "instant" if materialize else "owg_history_utc(observed_at)"
    clauses = ["(" + allowed + ")", f"{instant} IS NOT NULL"]
    if start is not None:
        clauses.append(f"{instant} >= ?")
        args.append(start)
    if end is not None:
        clauses.append(f"{instant} < ?")
        args.append(end)
    bounded = max(1, min(int(limit), 100_000))
    if materialize:
        # Use the existing source and event-type indexes for disjoint agent
        # row sets. Materialize only row IDs and normalized instants, exactly
        # once per candidate row. Authorize and limit before joining wide rows.
        sql = (
            "WITH agent_instants AS MATERIALIZED ("
            "SELECT id, owg_history_utc(observed_at) AS instant FROM events WHERE source = 'agent' "
            "UNION ALL SELECT id, owg_history_utc(observed_at) AS instant FROM events "
            "WHERE event_type GLOB 'agent_*' AND source IS NOT 'agent'), "
            "selected AS (SELECT id, instant FROM agent_instants WHERE "
            + " AND ".join(clauses) + " ORDER BY instant DESC, id DESC LIMIT ?) "
            "SELECT events.* FROM selected JOIN events USING (id) "
            "ORDER BY selected.instant DESC, selected.id DESC"
        )
    else:
        # Older embedded SQLite builds lack MATERIALIZED CTEs. Keep the
        # exact authorization predicate rather than using rounded SQL.
        sql = (
            "SELECT * FROM events WHERE (source = 'agent' OR event_type GLOB 'agent_*') AND "
            + " AND ".join(clauses)
            + " ORDER BY owg_history_utc(observed_at) DESC, id DESC LIMIT ?"
        )
    raw = connection.execute(sql, tuple(args + [bounded + 1])).fetchall()
    return [dict(row) for row in reversed(raw[:bounded])], len(raw) > bounded, mode
