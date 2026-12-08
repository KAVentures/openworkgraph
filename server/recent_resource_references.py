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

_RESOURCE = re.compile(r"^owg:r:[0-9a-f]{32}$")
_FILE = re.compile(r"^owg:f:[0-9a-f]{16,64}$")
_HINT = re.compile(r"[a-zA-Z0-9._:-]{1,120}")
_MAX_SCAN_ROWS = 1600
_MIN_SCAN_ROWS = 256
_MAX_EVENT_ID = 200


def _date(value: Any) -> str | None:
    try:
        result = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return result.astimezone(timezone.utc).isoformat() if result.tzinfo else None
    except (TypeError, ValueError, OverflowError):
        return None


def _exact_utc(value: Any) -> str | None:
    try:
        if not isinstance(value, str) or not value:
            return None
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (TypeError, ValueError, OverflowError):
        return None


def lease_window(
    lease: dict[str, Any], run_started_at: str | None = None, *,
    connection: Any = None,
    _normalized_instant: bool = False,
) -> tuple[str, str | None, list[Any]]:
    """Return (mode, SQL condition, args) for rows the AI-history grant permits.

    The condition is None when nothing may be read. Malformed or unknown access
    modes fail closed and never become all_saved. Pass the executing SQLite
    connection for exact, timezone-normalized microsecond authorization.
    Without a connection, this helper can validate the scope and construct the
    same exact predicate, but executing a restricted predicate requires the
    SQLite function to have been registered. Never fall back to rounded SQL.
    The private normalized-instant mode is exclusively for a query that
    materializes the same exact UTC function as an `instant` column; it
    must never be used with raw, caller-provided, or rounded timestamps.
    """
    mode = str(lease.get("mode") or "off")
    if mode == "all_saved":
        return mode, "1=1", []
    if connection is not None:
        # SQLite julianday() rounds to milliseconds, potentially admitting
        # records just before an inclusive lower bound. Normalize both sides
        # to fixed-width UTC strings, preserving Python datetime precision.
        connection.create_function("owg_history_utc", 1, _exact_utc, deterministic=True)
    instant = "instant" if _normalized_instant else "owg_history_utc(observed_at)"
    allowed: list[str] = []
    args: list[Any] = []
    current = _exact_utc(run_started_at)
    if current:
        allowed.append(f"{instant} >= ?")
        args.append(current)
    if mode == "selected_range":
        since, until = _exact_utc(lease.get("since")), _exact_utc(lease.get("until"))
        if since and until and since < until:
            allowed.append(f"({instant} >= ? AND {instant} < ?)")
            args.extend((since, until))
    elif mode != "off":
        mode = "off"
    if not allowed:
        return mode, None, []
    return mode, " OR ".join(f"({part})" for part in allowed), args


def _unique_metadata_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("ambiguous duplicate metadata key")
        out[key] = value
    return out


def _exact_event_id(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= _MAX_EVENT_ID:
        return ""
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        return ""
    return value


def sanitized_pointers(metadata_json: Any) -> dict[str, Any]:
    """Project only unambiguous, already-observed opaque resource/file pointers.

    Never coerce nonstrings or truncate malformed hints into valid identities.
    Duplicate JSON keys have no unique interpretation; deep malformed metadata
    must not abort an otherwise usable reference scan.
    """
    if not isinstance(metadata_json, str):
        return {}
    try:
        meta = json.loads(metadata_json, object_pairs_hook=_unique_metadata_object)
    except (TypeError, ValueError, RecursionError):
        return {}
    if not isinstance(meta, dict):
        return {}
    sanitized: dict[str, Any] = {}
    reference = meta.get("resource_reference")
    if isinstance(reference, dict):
        ref = reference.get("resource_ref")
        if isinstance(ref, str) and _RESOURCE.fullmatch(ref):
            sanitized["resource_reference"] = {"resource_ref": ref}
            for field in ("provider", "resource_kind", "host", "resolution"):
                value = reference.get(field)
                # Validate the full string before retaining it. A safe prefix
                # of a malformed hint is not an observed provider/kind/host.
                if isinstance(value, str) and _HINT.fullmatch(value):
                    sanitized["resource_reference"][field] = value
    file_ref = meta.get("file_reference")
    if isinstance(file_ref, dict):
        token = file_ref.get("file_ref")
        if isinstance(token, str) and _FILE.fullmatch(token):
            sanitized["file_reference"] = {"file_ref": token}
    return sanitized


POINTER_FILTER = (
    "(metadata_json LIKE '%\"resource_reference\"%' "
    "OR metadata_json LIKE '%\"file_reference\"%')"
)


def _pointer_ids(metadata: dict[str, Any]) -> set[str]:
    return {
        value[field]
        for key, field in (("resource_reference", "resource_ref"), ("file_reference", "file_ref"))
        if isinstance(value := metadata.get(key), dict) and value.get(field)
    }


def reference_tail(
    connection: Any, *,
    lease: dict[str, Any],
    run_started_at: str | None = None,
    limit: int = 24,
    snapshot_at: str | None = None,
) -> dict[str, Any]:
    """Retrieve a bounded, diverse tail of permitted opaque references.

    An optional inclusive snapshot boundary intersects the grant before
    LIMIT. It is an observation-time fence, not a transactional snapshot:
    backdated inserts can still appear in a later request.

    Repeated observations of one record must not starve other records. Scan
    a bounded recent candidate window, prefer rows introducing distinct
    pointers, then fill spare output slots with recent repeated observations.
    Neither the scan nor the output is a complete history.
    """
    snapshot = _exact_utc(snapshot_at)
    if snapshot_at is not None and snapshot is None:
        raise ValueError("Invalid timezone-aware reference snapshot")
    mode, where, args = lease_window(lease, run_started_at, connection=connection)
    if snapshot is not None and where is not None:
        connection.create_function("owg_history_utc", 1, _exact_utc, deterministic=True)
        where = f"({where}) AND owg_history_utc(observed_at) <= ?"
        args.append(snapshot)
    bounded = max(1, min(100, int(limit)))
    scan_budget = min(_MAX_SCAN_ROWS, max(_MIN_SCAN_ROWS, bounded * 16))
    coverage = {
        "reference_scan_budget": scan_budget,
        "reference_rows_examined": 0,
        "reference_rows_invalid": 0,
        "reference_rows_without_exact_event_id": 0,
        "reference_rows_unexamined": False,
        "reference_scan_budget_reached": False,
        "distinct_references_returned": 0,
        "reference_tail_is_complete_history": False,
        "reference_snapshot_at": snapshot,
        "reference_snapshot_is_transactional": False,
    }
    if where is None:
        return {"recent_evidence": [], "returned": 0, "saved_history_access": mode,
                "history_access_limited": True, "references_are_observed_only": True, **coverage}
    sql = (
        "SELECT event_id, observed_at, metadata_json FROM events "
        f"WHERE {POINTER_FILTER} AND ({where}) "
        "ORDER BY julianday(observed_at) DESC, id DESC LIMIT ?"
    )
    cursor = connection.execute(sql, tuple(args + [scan_budget + 1]))
    preferred: list[tuple[int, dict[str, Any]]] = []
    repeats: list[tuple[int, dict[str, Any]]] = []
    seen_refs: set[str] = set()
    for index, row in enumerate(cursor):
        if index == scan_budget:
            coverage["reference_rows_unexamined"] = True
            break
        coverage["reference_rows_examined"] += 1
        data = dict(row)
        sanitized = sanitized_pointers(data.get("metadata_json"))
        observed_at = data.get("observed_at")
        if (not sanitized or not isinstance(observed_at, str)
                or len(observed_at) > 80 or _exact_utc(observed_at) is None):
            coverage["reference_rows_invalid"] += 1
            continue
        event_id = _exact_event_id(data.get("event_id"))
        if not event_id:
            # Never turn a truncated identifier into a seemingly exact citation.
            coverage["reference_rows_without_exact_event_id"] += 1
            event_id = ""
        evidence = {
            "event_id": event_id,
            "observed_at": observed_at,
            "metadata": sanitized,
        }
        refs = _pointer_ids(sanitized)
        if refs - seen_refs:
            preferred.append((index, evidence))
            seen_refs.update(refs)
            if len(preferred) == bounded:
                coverage["reference_rows_unexamined"] = cursor.fetchone() is not None
                break
        elif len(repeats) < bounded:
            repeats.append((index, evidence))
    selected = preferred + repeats[:bounded - len(preferred)]
    evidence_rows = [item for _, item in sorted(selected, key=lambda pair: pair[0])]
    coverage["reference_scan_budget_reached"] = (
        coverage["reference_rows_unexamined"] and coverage["reference_rows_examined"] == scan_budget
    )
    coverage["distinct_references_returned"] = len({
        ref for row in evidence_rows for ref in _pointer_ids(row["metadata"])
    })
    return {
        "recent_evidence": evidence_rows,
        "returned": len(evidence_rows),
        "saved_history_access": mode,
        "history_access_limited": mode != "all_saved",
        "references_are_observed_only": True,
        **coverage,
    }


__all__ = ["POINTER_FILTER", "lease_window", "reference_tail", "sanitized_pointers"]
