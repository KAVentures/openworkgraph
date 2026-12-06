"""Reference-only continuity tail, scoped to existing local AI-history consent.

This is NOT a new stored memory: query canonical events and project only
already observed opaque references. Never expose window text, URL paths,
labels, arbitrary metadata, message contents, or deleted events.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from typing import Any

from shared.time_utils import trace_instant_microseconds

_RESOURCE = re.compile(r"^owg:r:[0-9a-f]{32}$")
_FILE = re.compile(r"^owg:f:[0-9a-f]{16,64}$")
_REFERENCE_SCAN_LIMIT = 1000


def _date(value: Any) -> str | None:
    try:
        result = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return result.astimezone(timezone.utc).isoformat() if result.tzinfo else None
    except (TypeError, ValueError, OverflowError):
        return None


def lease_window(
    lease: dict[str, Any], run_started_at: str | None = None,
) -> tuple[str, str | None, list[Any]]:
    """Return (mode, SQL condition, args) for rows the AI-history grant permits.

    The condition is None when nothing may be read. Malformed or unknown access
    modes fail closed and never become all_saved.
    """
    mode = str(lease.get("mode") or "off")
    allowed: list[str] = []
    args: list[Any] = []
    current = _date(run_started_at)
    if current:
        allowed.append("owg_trace_instant(observed_at) >= owg_trace_instant(?)")
        args.append(current)
    if mode == "all_saved":
        return mode, "1=1", []
    if mode == "selected_range":
        since, until = _date(lease.get("since")), _date(lease.get("until"))
        if since and until and since < until:
            allowed.append("(owg_trace_instant(observed_at) >= owg_trace_instant(?) AND owg_trace_instant(observed_at) < owg_trace_instant(?))")
            args.extend((since, until))
    elif mode != "off":
        mode = "off"
    if not allowed:
        return mode, None, []
    return mode, " OR ".join(f"({part})" for part in allowed), args


def sanitized_pointers(metadata_json: Any) -> dict[str, Any]:
    """Project one row's metadata to opaque resource/file pointers only."""
    try:
        meta = json.loads(str(metadata_json or "{}"))
    except (TypeError, ValueError, RecursionError):
        return {}
    if not isinstance(meta, dict):
        return {}
    sanitized: dict[str, Any] = {}
    reference = meta.get("resource_reference")
    if isinstance(reference, dict):
        ref = str(reference.get("resource_ref") or "")
        if _RESOURCE.fullmatch(ref):
            sanitized["resource_reference"] = {"resource_ref": ref}
            for field in ("provider", "resource_kind", "host", "resolution"):
                value = str(reference.get(field) or "")[:120]
                # No path/query/credentials or arbitrary content enters the
                # AI-visible pointer projection.
                if value and re.fullmatch(r"[a-zA-Z0-9._:-]{1,120}", value):
                    sanitized["resource_reference"][field] = value
    file_ref = meta.get("file_reference")
    if isinstance(file_ref, dict) and _FILE.fullmatch(str(file_ref.get("file_ref") or "")):
        sanitized["file_reference"] = {"file_ref": str(file_ref["file_ref"])}
    return sanitized


POINTER_FILTER = (
    "(metadata_json LIKE '%\"resource_reference\"%' "
    "OR metadata_json LIKE '%\"file_reference\"%')"
)


def reference_tail(
    connection: Any, *,
    lease: dict[str, Any],
    run_started_at: str | None = None,
    limit: int = 24,
) -> dict[str, Any]:
    """Retrieve only permitted resource pointers; fail closed on unknown grants."""
    mode, where, args = lease_window(lease, run_started_at)
    if where is None:
        return {"recent_evidence": [], "returned": 0, "saved_history_access": mode,
                "history_access_limited": True, "references_are_observed_only": True}
    connection.create_function("owg_trace_instant", 1, trace_instant_microseconds, deterministic=True)
    snapshot_at = datetime.now(timezone.utc).isoformat()
    future_exists = connection.execute(
        f"SELECT 1 FROM events WHERE {POINTER_FILTER} AND ({where}) "
        "AND owg_trace_instant(observed_at) > owg_trace_instant(?) LIMIT 1",
        tuple(args + [snapshot_at]),
    ).fetchone() is not None
    bounded = max(1, min(100, int(limit)))
    sql = (
        "SELECT event_id, observed_at, metadata_json FROM events "
        f"WHERE {POINTER_FILTER} AND ({where}) "
        "AND owg_trace_instant(observed_at) <= owg_trace_instant(?) "
        "ORDER BY owg_trace_instant(observed_at) DESC, id DESC LIMIT ?"
    )
    rows = connection.execute(sql, tuple(args + [snapshot_at, _REFERENCE_SCAN_LIMIT + 1])).fetchall()
    evidence: list[dict[str, Any]] = []
    seen: set[tuple[str, ...]] = set()
    duplicate_rows = 0
    scanned = 0
    more_matching = False
    for row in rows[:_REFERENCE_SCAN_LIMIT]:
        scanned += 1
        data = dict(row)
        sanitized = sanitized_pointers(data.get("metadata_json"))
        if sanitized:
            resource = sanitized.get("resource_reference") or {}
            file_ref = sanitized.get("file_reference") or {}
            identities: set[tuple[str, ...]] = set()
            if resource:
                identities.add(("resource", str(resource.get("provider") or "").casefold(),
                                str(resource.get("resource_kind") or "").casefold(),
                                str(resource.get("resource_ref") or "")))
            if file_ref:
                identities.add(("file", str(file_ref.get("file_ref") or "")))
            if not identities - seen:
                duplicate_rows += 1
                continue
            if len(evidence) >= bounded:
                more_matching = True
                break
            seen.update(identities)
            evidence.append({
                "event_id": str(data.get("event_id") or "")[:120],
                "observed_at": str(data.get("observed_at") or "")[:80],
                "metadata": sanitized,
            })
    return {
        "recent_evidence": evidence,
        "returned": len(evidence),
        "saved_history_access": mode,
        "history_access_limited": mode != "all_saved",
        "references_are_observed_only": True,
        "snapshot_at": snapshot_at,
        "future_dated_pointer_rows_excluded": future_exists,
        "source_rows_scanned": scanned,
        "duplicate_reference_rows_omitted": duplicate_rows,
        "reference_deduplication": "omit_rows_without_new_provider_kind_or_opaque_pointer",
        "source_scan_limit": _REFERENCE_SCAN_LIMIT,
        "source_scan_limit_reached": scanned == _REFERENCE_SCAN_LIMIT and len(rows) > _REFERENCE_SCAN_LIMIT,
        "more_matching_references": more_matching,
        "older_references_may_be_omitted": bool(more_matching or (scanned == _REFERENCE_SCAN_LIMIT and len(rows) > _REFERENCE_SCAN_LIMIT)),
    }


__all__ = ["POINTER_FILTER", "lease_window", "reference_tail", "sanitized_pointers"]
