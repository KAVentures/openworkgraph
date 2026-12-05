from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from typing import Any, Callable

from shared.evidence import RAW_RICH_EVIDENCE_CONTRACT, rich_evidence_row, trace_pagination_contract
from shared.time_utils import normalize_optional_timestamp, normalize_timestamp
from .db import GatewayDB
from .lifecycle import effective_since


def _encode_cursor(value: dict[str, Any]) -> str:
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(value: str) -> dict[str, Any]:
    try:
        padded = value + "=" * (-len(value) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        return decoded if isinstance(decoded, dict) else {}
    except Exception:
        return {}


def _cursor_filter(state: dict[str, Any], key: str, requested: str | None) -> str | None:
    """Resolve cursor state without allowing it to widen an explicit request."""
    requested_value = str(requested or "").strip()
    if requested is not None:
        return requested_value or None
    cursor_value = str(state.get(key) or "").strip()
    return cursor_value or None


def workflow_trace(
    db: GatewayDB,
    *,
    organization_id: str,
    since: str | None = None,
    until: str | None = None,
    cursor: str | None = None,
    limit: int = 100,
    query: str | None = None,
    actor_id: str | None = None,
    device_id: str | None = None,
    session_id: str | None = None,
    event_type: str | None = None,
    row_matcher: Callable[[dict[str, Any]], bool] | None = None,
    protect_excluded: bool = False,
) -> dict[str, Any]:
    page_limit = max(1, min(int(limit), 500))
    state = _decode_cursor(cursor or "") if cursor else {}
    if cursor and not state:
        raise ValueError("invalid workflow-trace cursor")
    if state and state.get("version") != 2:
        raise ValueError("obsolete workflow-trace cursor; restart pagination")
    if protect_excluded and not state:
        # Match the cursor's canonical filter handling on the first page too.
        query = str(query).strip() if query is not None else None
        device_id = str(device_id).strip() if device_id is not None else None
        session_id = str(session_id).strip() if session_id is not None else None
    if state:
        if protect_excluded:
            for name, requested in (('query', query), ('device_id', device_id), ('session_id', session_id)):
                original = str(state.get(name) or '').strip() or None
                if requested is not None and (str(requested).strip() or None) != original:
                    raise ValueError('changed evidence filter; restart pagination')
        snapshot_until_raw = str(state.get("snapshot_until") or "")
        if not snapshot_until_raw:
            raise ValueError("invalid workflow-trace cursor")
        snapshot_until = normalize_timestamp(snapshot_until_raw)
        since = _cursor_filter(state, "since", since)
        until = _cursor_filter(state, "until", until)
        query = _cursor_filter(state, "query", query)
        actor_id = _cursor_filter(state, "actor_id", actor_id)
        device_id = _cursor_filter(state, "device_id", device_id)
        session_id = _cursor_filter(state, "session_id", session_id)
        event_type = _cursor_filter(state, "event_type", event_type)
        after_at_raw = str(state.get("after_at") or "")
        after_event_id = str(state.get("after_event_id") or "") or None
        if not after_at_raw or not after_event_id:
            raise ValueError("invalid workflow-trace cursor")
        after_at = normalize_timestamp(after_at_raw)
    else:
        since = normalize_optional_timestamp(since)
        until = normalize_optional_timestamp(until)
        snapshot_until = until or normalize_timestamp(datetime.now(timezone.utc).isoformat())
        after_at = None
        after_event_id = None

    # Cursor copies of filters are not trusted as authorization state, but their
    # timestamp values still need the same canonical validation as first-page input.
    if state:
        since = normalize_optional_timestamp(since)
        until = normalize_optional_timestamp(until)

    # Retention is a server-side visibility floor, not caller-controlled state.
    # Re-apply it on every page so a policy tightened during pagination cannot be
    # bypassed by an older cursor. With retention disabled this is a no-op and
    # preserves the v0.53.1 query contract exactly.
    since = effective_since(db, organization_id, since)

    trace_until = min(snapshot_until, until) if until else snapshot_until

    # Raw SQL text/session/device filters can reveal the content or linkage of
    # legacy never-capture rows even when the returned event is suppressed.
    # Public boundaries match those filters only after the shared projection.
    sql_query, sql_session, sql_device = query, session_id, device_id
    if protect_excluded and (query or session_id or device_id):
        prior_matcher = row_matcher
        def permitted_match(row: dict[str, Any]) -> bool:
            safe = rich_evidence_row(row, include_identity=True)
            if session_id and str(safe.get('session_id') or '') != session_id:
                return False
            if device_id and str(safe.get('device_id') or '') != device_id:
                return False
            if query:
                values = (safe.get('app') or '', safe.get('window_title') or '', safe.get('event_type') or '',
                          json.dumps(safe.get('metadata') or {}, ensure_ascii=False, sort_keys=True))
                if not any(query.casefold() in str(value).casefold() for value in values):
                    return False
            return prior_matcher(row) if prior_matcher is not None else True
        row_matcher = permitted_match
        sql_query = sql_session = sql_device = None

    rows = db.trace_rows(
        organization_id=organization_id,
        since=since,
        until=trace_until,
        after_at=after_at,
        after_event_id=after_event_id,
        query=sql_query,
        actor_id=actor_id,
        device_id=sql_device,
        session_id=sql_session,
        event_type=event_type,
        limit=page_limit + 1,
    )
    scanned = len(rows)
    scan_exhausted = False
    last_scanned = rows[-1] if rows else None
    if row_matcher is not None:
        candidates = rows
        rows = [row for row in candidates if row_matcher(row)]
        while len(rows) <= page_limit and len(candidates) == page_limit + 1 and scanned < 2000:
            last = candidates[-1]
            candidates = db.trace_rows(
                organization_id=organization_id, since=since, until=trace_until,
                after_at=last["observed_at"], after_event_id=last["event_id"],
                query=sql_query, actor_id=actor_id, device_id=sql_device,
                session_id=sql_session, event_type=event_type,
                limit=min(page_limit + 1, 2000 - scanned),
            )
            scanned += len(candidates)
            if candidates:
                last_scanned = candidates[-1]
            rows.extend(row for row in candidates if row_matcher(row))
        scan_exhausted = scanned >= 2000 and len(rows) <= page_limit
    has_more = len(rows) > page_limit
    has_more = has_more or scan_exhausted
    visible = rows[:page_limit]
    rich = [rich_evidence_row(row, include_identity=True) for row in visible]
    next_cursor = None
    if has_more and (visible or last_scanned):
        # When the scan budget is reached every match found so far is in the
        # response, so resume after the last examined candidate. Otherwise an
        # extra match was withheld and must remain after the visible cursor.
        last = last_scanned if scan_exhausted else (visible[-1] if visible else last_scanned)
        next_cursor = _encode_cursor({
            "version": 2,
            "snapshot_until": snapshot_until,
            "since": since or "",
            "until": until or "",
            "query": query or "",
            "actor_id": actor_id or "",
            "device_id": device_id or "",
            "session_id": session_id or "",
            "event_type": event_type or "",
            "after_at": last.get("observed_at") or "",
            "after_event_id": last.get("event_id") or "",
        })
    return {
        "rows": rich,
        "returned": len(rich),
        "has_more": has_more,
        "next_cursor": next_cursor,
        "snapshot_until": snapshot_until,
        "since": since,
        "until": trace_until,
        "pagination_contract": trace_pagination_contract(),
        "data_layer": "privacy_hardened_raw_rich_evidence",
        "evidence_contract": dict(RAW_RICH_EVIDENCE_CONTRACT),
        "derived_task_inference_authoritative": False,
        "search_coverage": {"candidate_rows_scanned": scanned, "scan_limit_reached": scan_exhausted} if row_matcher else None,
    }
