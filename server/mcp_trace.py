from __future__ import annotations

import base64
import json
import os
import re
from datetime import datetime, timezone
from typing import Any

from shared.evidence import RAW_RICH_EVIDENCE_CONTRACT, casefold_evidence, literal_like_pattern, rich_evidence_row, trace_pagination_contract
from shared.time_utils import trace_instant_microseconds as _trace_instant
from .db import connect

_REDACTED_TOKEN_RE = re.compile(r"^(?:PERSON|EMAIL|PHONE|PERSONNUMMER|ID)_[0-9A-F]{4,}$", re.I)
def _install_trace_instant(conn: Any) -> None:
    conn.create_function("owg_trace_instant", 1, _trace_instant, deterministic=True)
    conn.create_function("owg_casefold", 1, casefold_evidence, deterministic=True)


def _current_recording_boundary() -> tuple[str, dict[str, Any]]:
    """Use durable capture state; never invent a current-run boundary."""
    try:
        from shared.capture_control import state_path
        path = state_path()
        if path.exists():
            with path.open('rb') as stream:
                raw = stream.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ValueError
            data = json.loads(raw)
            value = data.get('run_started_at') if isinstance(data, dict) else None
            generation = data.get('generation') if isinstance(data, dict) else None
            if generation is not None and (type(generation) is not int or generation < 1):
                raise ValueError
            marker = {'source': 'state', 'start': _trace_instant(value), 'generation': generation}
            env_value = os.getenv('WORKFLOW_OBSERVER_RUN_STARTED_AT') or None
            if env_value:
                if _trace_instant(env_value) is None or not isinstance(value, str) or _trace_instant(value) is None:
                    raise ValueError
                if _trace_instant(env_value) > _trace_instant(value):
                    value = env_value
        else:
            value = os.getenv('WORKFLOW_OBSERVER_RUN_STARTED_AT')
            marker = {'source': 'environment', 'start': _trace_instant(value), 'generation': None}
        if not isinstance(value, str) or not value or _trace_instant(value) is None:
            raise ValueError
        marker['effective_start'] = _trace_instant(value)
        return value, marker
    except (OSError, ValueError, TypeError, RecursionError):
        raise ValueError('current recording boundary unavailable') from None


def current_recording_start_or_none() -> str | None:
    """Return a validated durable current boundary, or deny current-run reads."""
    try:
        return _current_recording_boundary()[0]
    except ValueError:
        return None


def _encode_cursor(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(value: str) -> dict[str, Any]:
    try:
        padded = value + "=" * (-len(value) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _filter_clauses(
    *,
    snapshot_until: str,
    since: str | None,
    until: str | None,
    query: str | None,
    app_name: str | None,
    session_id: str | None,
) -> tuple[list[str], list[Any]]:
    # Keep SQLite's indexed coarse bound, then refine at microsecond precision.
    clauses = ["julianday(observed_at) <= julianday(?)", "owg_trace_instant(observed_at) <= owg_trace_instant(?)"]
    params: list[Any] = [snapshot_until, snapshot_until]
    if since:
        clauses.extend(["julianday(observed_at) >= julianday(?)", "owg_trace_instant(observed_at) >= owg_trace_instant(?)"])
        params.extend([since, since])
    if until:
        clauses.extend(["julianday(observed_at) <= julianday(?)", "owg_trace_instant(observed_at) <= owg_trace_instant(?)"])
        params.extend([until, until])
    if app_name:
        clauses.append("owg_casefold(app) = owg_casefold(?)")
        params.append(app_name)
    if session_id:
        clauses.append("session_id = ?")
        params.append(session_id)
    if query:
        like = literal_like_pattern(query.casefold())
        clauses.append("(owg_casefold(app) LIKE ? ESCAPE '!' OR owg_casefold(window_title) LIKE ? ESCAPE '!' OR owg_casefold(event_type) LIKE ? ESCAPE '!' OR owg_casefold(metadata_json) LIKE ? ESCAPE '!')")
        params.extend([like, like, like, like])
    return clauses, params


def _redacted_token_query(query: str | None) -> bool:
    """Whether query is an AI-visible pseudonym that does not exist at rest."""
    raw = str(query or "").strip()
    if not _REDACTED_TOKEN_RE.fullmatch(raw):
        return False
    try:
        from . import ai_context
        return (
            ai_context.ai_request_active()
            and ai_context.effective_detail()["detail_level"] == ai_context.DETAIL_REDACTED
        )
    except Exception:
        return False


def _matches_redacted_token(row: Any, token: str) -> bool:
    """Match an AI pseudonym without ever reversing it to a real identity."""
    try:
        from . import ai_context
        rich = rich_evidence_row(dict(row), include_identity=False)
        safe = ai_context.redact_contextually(rich, ai_context.user_settings())
        return token.casefold() in json.dumps(safe, ensure_ascii=False, sort_keys=True).casefold()
    except Exception:
        # Token-aware search is a privacy feature; on redaction failure do not
        # fall back to inspecting or returning literal identities.
        return False


def _ai_search_mode() -> str | None:
    """Fail closed if AI context detail cannot be established."""
    try:
        from . import ai_context
        if not ai_context.ai_request_active():
            return None
        return 'full' if ai_context.effective_detail()['detail_level'] == ai_context.DETAIL_FULL else 'redacted'
    except Exception:
        return 'redacted'


def _matches_ai_visible_evidence(row: Any, query: str | None, app_name: str | None,
                                 session_id: str | None, mode: str) -> bool:
    try:
        from . import ai_context
        from shared.core.personal_chat_privacy import suppress_personal_chat_evidence
        from shared.core.private_browsing import suppress_private_browsing
        from .privacy_pipeline import summarize_pointer_trajectories
        rich = rich_evidence_row(dict(row), include_identity=False)
        rich = summarize_pointer_trajectories(suppress_private_browsing(suppress_personal_chat_evidence(rich)))
        safe = ai_context.redact_contextually(rich, ai_context.user_settings()) if mode == 'redacted' else rich
        if app_name and str(safe.get('app') or '').casefold() != app_name.casefold():
            return False
        if session_id and str(safe.get('session_id') or '') != session_id:
            return False
        return not query or query.casefold() in json.dumps(safe, ensure_ascii=False, sort_keys=True).casefold()
    except Exception:
        # A failed projection is not evidence that the query had no matches.
        raise ValueError('AI evidence search unavailable') from None


def workflow_trace(
    *,
    since: str | None = None,
    until: str | None = None,
    cursor: str | None = None,
    limit: int = 100,
    scope: str | None = None,
    query: str | None = None,
    app_name: str | None = None,
    session_id: str | None = None,
    order: str = "oldest",
    _permission_since: str | None = None,
    _permission_until_exclusive: str | None = None,
) -> dict[str, Any]:
    """Return a time-bounded page of canonical rich local evidence.

    The event metadata is intentionally preserved so an AI can reconstruct work
    directly from observed evidence rather than being limited by OpenWorkGraph's
    current deterministic task inference. Internal actor/device/sensor IDs and
    local screenshot paths remain outside the local MCP trace.

    In Redacted AI mode, stable pseudonyms such as ``PERSON_ABC123`` are also
    valid queries. They are matched against the redacted representation locally;
    the real identity is never returned to or supplied by the caller.
    """
    page_limit = max(1, min(int(limit), 500))
    if order not in {"oldest", "newest"}:
        raise ValueError("order must be oldest or newest")
    if scope not in {None, '', 'current', 'all'}:
        raise ValueError('scope must be current or all')
    state = _decode_cursor(cursor or "") if cursor else {}
    current_marker = None
    # Earlier bookmarks lack the append watermark and cannot safely resume.
    if cursor and (not state or state.get("version") != 3 or not state.get("after_at")
                   or not isinstance(state.get("after_id"), int) or state["after_id"] <= 0
                   or type(state.get("max_event_row_id")) is not int or state["max_event_row_id"] < 0
                   or state["after_id"] > state["max_event_row_id"]
                   or not state.get("snapshot_until")):
        raise ValueError("invalid or obsolete workflow-trace cursor; restart pagination")

    if state:
        max_event_row_id = state["max_event_row_id"]
        snapshot_until = str(state.get("snapshot_until") or "")
        effective_since = str(state.get("since") or "") or None
        effective_until = str(state.get("until") or "") or None
        effective_query = str(state.get("query") or "") or None
        effective_app = str(state.get("app_name") or "") or None
        effective_session = str(state.get("session_id") or "") or None
        after_at = str(state.get("after_at") or "") or None
        try:
            after_id = int(state.get("after_id") or 0)
        except Exception:
            after_id = 0
        effective_scope = str(state.get("scope") or "current")
        if effective_scope not in {'current', 'all'}:
            raise ValueError('invalid workflow-trace cursor scope')
        if scope and scope != effective_scope:
            raise ValueError('changed workflow-trace scope; restart pagination')
        if effective_scope == 'current':
            current_start, current_marker = _current_recording_boundary()
            if state.get('current_marker') != current_marker:
                raise ValueError('current recording boundary changed; restart pagination')
            boundary = _trace_instant(current_start)
            previous = _trace_instant(effective_since) if effective_since else None
            if boundary is None:
                raise ValueError('invalid current recording boundary')
            if previous is None or boundary > previous:
                raise ValueError('current recording boundary changed; restart pagination')
        # Cursor records its direction. An old cursor remains oldest-first.
        effective_order = str(state.get("order") or "oldest")
        if effective_order not in {"oldest", "newest"}:
            raise ValueError("invalid workflow-trace order cursor")
    else:
        # events.id is AUTOINCREMENT in the local store. Capture the maximum
        # before fetching the first page so later appends cannot join this
        # page sequence, even if their observed timestamp is backdated.
        with connect() as conn:
            max_event_row_id = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0])
        snapshot_until = until or datetime.now(timezone.utc).isoformat()
        effective_since = since
        effective_until = until
        effective_query = query
        effective_app = app_name
        effective_session = session_id
        after_at = None
        after_id = 0
        effective_scope = scope if scope in {"current", "all"} else "current"
        effective_order = order
        if effective_scope == 'current':
            current_start, current_marker = _current_recording_boundary()
            boundary = _trace_instant(current_start)
            requested = _trace_instant(effective_since) if effective_since else None
            if boundary is None or (effective_since and requested is None):
                raise ValueError('invalid current recording boundary or date')
            if requested is None or boundary > requested:
                effective_since = current_start

    if any(value and _trace_instant(value) is None for value in
           (snapshot_until, effective_since, effective_until, since, until, after_at,
            _permission_since, _permission_until_exclusive)):
        raise ValueError("invalid workflow-trace timestamp")

    # Cursor filters are bookmarks, not authorization. Intersect explicit bounds
    # on every page so a narrower/revoked MCP history grant cannot be bypassed.
    def instant(value):
        return _trace_instant(value)
    if since:
        effective_since = max(filter(None, [effective_since, since]), key=instant)
    if _permission_since:
        effective_since = max(filter(None, [effective_since, _permission_since]), key=instant)
    if until:
        effective_until = min(filter(None, [effective_until, until]), key=instant)

    newest = effective_order == "newest"
    direction = "DESC" if newest else "ASC"
    comparison = "<" if newest else ">"
    token_query = _redacted_token_query(effective_query)
    ai_mode = _ai_search_mode() if effective_query or effective_app or effective_session else None
    ai_scan = ai_mode is not None
    visible_scan = token_query or ai_scan
    clauses, params = _filter_clauses(
        snapshot_until=snapshot_until,
        since=effective_since,
        until=effective_until,
        query=None if visible_scan else effective_query,
        app_name=None if ai_scan else effective_app,
        session_id=None if ai_scan else effective_session,
    )
    if _permission_until_exclusive:
        clauses.append("owg_trace_instant(observed_at) < owg_trace_instant(?)")
        params.append(_permission_until_exclusive)
    clauses.append("id <= ?")
    params.append(max_event_row_id)

    search_coverage = None
    last_scanned = None
    scan_limit_reached = False
    if visible_scan:
        # Bound unfiltered scans and match only the redacted projection. The
        # time bound and original append watermark still apply on every page.
        if after_at:
            clauses.append(f"julianday(observed_at) {'<=' if newest else '>='} julianday(?)")
            params.append(after_at)
            clauses.append(f"(owg_trace_instant(observed_at) {comparison} owg_trace_instant(?) OR (owg_trace_instant(observed_at) = owg_trace_instant(?) AND id {comparison} ?))")
            params.extend([after_at, after_at, after_id])
        with connect() as conn:
            _install_trace_instant(conn)
            candidates = conn.execute(
                f"SELECT * FROM events WHERE {' AND '.join(clauses)} ORDER BY julianday(observed_at) {direction}, owg_trace_instant(observed_at) {direction}, id {direction} LIMIT ?",
                tuple(params + [2001]),
            ).fetchall()
        matches = []
        examined = 0
        for row in candidates[:2000]:
            examined += 1
            last_scanned = row
            matches_row = (_matches_ai_visible_evidence(row, effective_query, effective_app, effective_session, ai_mode)
                           if ai_scan else _matches_redacted_token(row, str(effective_query)))
            if matches_row:
                matches.append(row)
                if len(matches) > page_limit:
                    break
        scan_limit_reached = examined == 2000 and len(candidates) > 2000 and len(matches) <= page_limit
        has_more = len(matches) > page_limit or scan_limit_reached
        visible = matches[:page_limit]
        total = len(matches) if not after_at and not has_more else None
        search_coverage = {'candidate_rows_scanned': examined, 'scan_limit_reached': scan_limit_reached,
                           'matching_uses_visible_values': True, 'matching_uses_redacted_values': ai_mode != 'full',
                           'total_is_exact': total is not None}
    else:
        count_clauses = list(clauses)
        count_params = list(params)
        if after_at:
            clauses.append(f"julianday(observed_at) {'<=' if newest else '>='} julianday(?)")
            params.append(after_at)
            clauses.append(f"(owg_trace_instant(observed_at) {comparison} owg_trace_instant(?) OR (owg_trace_instant(observed_at) = owg_trace_instant(?) AND id {comparison} ?))")
            params.extend([after_at, after_at, after_id])

        with connect() as conn:
            _install_trace_instant(conn)
            total = int(conn.execute(
                f"SELECT COUNT(*) FROM events WHERE {' AND '.join(count_clauses)}",
                tuple(count_params),
            ).fetchone()[0])
            db_rows = conn.execute(
                f"SELECT * FROM events WHERE {' AND '.join(clauses)} ORDER BY julianday(observed_at) {direction}, owg_trace_instant(observed_at) {direction}, id {direction} LIMIT ?",
                tuple(params + [page_limit + 1]),
            ).fetchall()
        has_more = len(db_rows) > page_limit
        visible = db_rows[:page_limit]

    rows = [rich_evidence_row(dict(row), include_identity=False) for row in visible]
    if effective_scope == 'current' and _current_recording_boundary()[1] != current_marker:
        raise ValueError('current recording boundary changed; restart pagination')
    next_cursor = None
    if has_more and (visible or last_scanned):
        last = dict(last_scanned if scan_limit_reached else visible[-1])
        next_cursor = _encode_cursor({
            "version": 3,
            "max_event_row_id": max_event_row_id,
            "current_marker": current_marker,
            "snapshot_until": snapshot_until,
            "since": effective_since or "",
            "until": effective_until or "",
            "query": effective_query or "",
            "app_name": effective_app or "",
            "session_id": effective_session or "",
            "scope": effective_scope,
            "order": effective_order,
            "after_at": last.get("observed_at"),
            "after_id": last.get("id"),
        })

    return {
        "rows": rows,
        "returned": len(rows),
        "total": total,
        "has_more": has_more,
        "next_cursor": next_cursor,
        "snapshot_until": snapshot_until,
        "pagination_contract": trace_pagination_contract(append_watermark=True),
        "search_coverage": search_coverage,
        "scope": effective_scope,
        "order": effective_order,
        "since": effective_since,
        "until": effective_until,
        **({"access_until_exclusive": _permission_until_exclusive} if _permission_until_exclusive else {}),
        "query_applied": bool(effective_query),
        "query_mode": "redacted_token" if token_query else (f"{ai_mode}_visible" if ai_scan else ("stored_evidence" if effective_query else None)),
        "app_filter": effective_app,
        "session_id": effective_session,
        "data_layer": "privacy_hardened_raw_rich_evidence",
        "evidence_contract": dict(RAW_RICH_EVIDENCE_CONTRACT),
        "derived_task_inference_authoritative": False,
        **_interaction_candidates(rows),
    }


def _interaction_candidates(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Friction candidates among this page's rows, when the user turned them on (#634).

    They are inferred patterns for a person to review, never observed facts, workflow steps or a
    reason for an agent to act, and they carry no judgement of attention, intent or performance.
    """
    from . import capture_depth
    if not capture_depth.load()["signals"]["friction_candidates"]:
        return {}
    from .interaction_evidence import CLAIMS, friction_candidates
    page_ids = {r.get("event_id") for r in rows}
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        if str(r.get("event_type") or "").startswith("browser_"):
            meta = r.get("metadata") or {}
            groups.setdefault(str(meta.get("tab_id") if meta.get("tab_id") is not None else r.get("session_id") or ""), []).append(r)
    found = [c for group in groups.values() for c in friction_candidates(group)
             if all(i in page_ids for i in c.get("event_ids", []))]
    return {"interaction_candidates": [{**c, "basis": "inferred_candidate", "requires_review": True,
                                        "workflow_step": False} for c in sorted(found, key=lambda c: c["at"])[:50]],
            "interaction_candidates_scope": "rows_on_this_page", **{f"interaction_{k}": v for k, v in CLAIMS.items()}}
