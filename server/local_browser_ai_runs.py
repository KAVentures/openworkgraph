"""Consent-scoped, content-free local Web AI run reconstruction.

Reuses hosted's already-tested same-tab new-chat correlation, never captures
prompts, response text, page titles, or URLs. This is a read-only projection
over canonical browser events; deletion and history grants apply immediately.
"""
from __future__ import annotations

import json
from typing import Any

from gateway.browser_ai_run_recall import browser_ai_agent_runs


from .recent_resource_references import _exact_utc, _unique_metadata_object, lease_window


def local_web_ai_runs(
    connection: Any, *,
    lease: dict[str, Any],
    run_started_at: str | None,
    limit: int = 20,
    evidence_limit: int = 25000,
    execution_id: str = "",
    since: str | None = None,
) -> dict[str, Any]:
    mode, allowed, params = lease_window(lease, run_started_at, connection=connection)
    if allowed is None:
        return {
            "executions": [], "returned": 0, "source": "browser_ai_lifecycle",
            "saved_history_access": mode, "history_access_limited": True,
            "evidence_rows_considered": 0, "evidence_scan_truncated": False,
            "evidence_is_complete_history": False, "outcome_is_verified": False,
            "agent_execution_count_considered": 0, "agent_executions_omitted_by_limit": 0,
        }
    # all_saved does not otherwise need a UDF, but ordering and a requested
    # lower bound must use the same exact UTC clock for every access mode.
    connection.create_function("owg_history_utc", 1, _exact_utc, deterministic=True)
    page = max(1, min(50000, int(evidence_limit)))
    requested_since = _exact_utc(since)
    if since is not None and requested_since is None:
        raise ValueError("since must be timezone-aware ISO-8601")
    extra_clause = " AND owg_history_utc(observed_at) >= ?" if requested_since else ""
    if requested_since:
        params.append(requested_since)
    rows = connection.execute(
        "SELECT event_id, observed_at, source, session_id, event_type, metadata_json "
        "FROM events WHERE source='browser_extension' AND "
        "(event_type GLOB 'browser_agent_*' OR event_type='browser_resource_reference_observed') "
        f"AND ({allowed}) AND owg_history_utc(observed_at) IS NOT NULL{extra_clause} "
        "ORDER BY owg_history_utc(observed_at) DESC, rowid DESC LIMIT ?",
        tuple(params + [page + 1]),
    ).fetchall()
    truncated = len(rows) > page
    rows = rows[:page]
    events: list[dict[str, Any]] = []
    for row in reversed(rows):
        raw = dict(row)
        try:
            encoded = raw.pop("metadata_json")
            if not isinstance(encoded, str):
                continue
            meta = json.loads(encoded, object_pairs_hook=_unique_metadata_object)
        except (TypeError, ValueError, RecursionError):
            continue
        if not isinstance(meta, dict):
            continue
        # The hosted projector only reads allowlisted structural metadata.
        events.append({**raw, "metadata": meta})
    summaries = browser_ai_agent_runs(events)
    if execution_id:
        summaries = [s for s in summaries if s.get("execution_id") == execution_id]
    considered = len(summaries)
    summaries = summaries[:max(1, min(100, int(limit)))]
    return {
        "executions": summaries,
        "returned": len(summaries),
        "source": "browser_ai_lifecycle",
        "evidence_rows_considered": len(rows),
        "evidence_limit_reached": len(rows) >= page,
        "evidence_scan_truncated": truncated,
        "evidence_rows_invalid_metadata": len(rows) - len(events),
        "evidence_is_complete_history": False,
        "agent_execution_count_considered": considered,
        "agent_executions_omitted_by_limit": considered - len(summaries),
        "saved_history_access": mode,
        "history_access_limited": mode != "all_saved",
        "outcome_is_verified": False,
        "resource_refs_are_opaque": True,
        "content_captured": False,
        "read_only": True,
    }


__all__ = ["local_web_ai_runs"]
