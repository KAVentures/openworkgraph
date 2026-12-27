from __future__ import annotations

import base64
import json
import os
import re
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from shared.evidence import RAW_RICH_EVIDENCE_CONTRACT, rich_evidence_row
from shared.exception_hint import STEMS, looks_exceptional
from .db import connect

_SEARCHED = ("COALESCE(app,'')", "COALESCE(window_title,'')", "event_type", "metadata_json")
# What a timeline is made of. Clicks and scrolls outnumber everything else on a busy day, and the stretch
# of time they happened in already has a row of its own.
_ONLY = {
    "time": "event_type NOT LIKE 'agent\\_%' ESCAPE '\\' AND (duration_seconds > 0 OR event_type = 'browser_submit')",
    "agents": "event_type LIKE 'agent\\_%' ESCAPE '\\'",
}
_REDACTED_TOKEN_RE = re.compile(r"^(?:PERSON|EMAIL|PHONE|PERSONNUMMER|ID)_[0-9A-F]{4,}$", re.I)


def _encode_cursor(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


class DamagedCursor(ValueError):
    """A cursor that no longer says where the caller was; starting over would repeat a page as if it were new."""


def _decode_cursor(value: str) -> dict[str, Any]:
    try:
        padded = value + "=" * (-len(value) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        for moment in (data["snapshot_until"], data["after_at"], data.get("since"), data.get("until")):
            if moment:
                datetime.fromisoformat(str(moment).replace("Z", "+00:00"))
        int(data["after_id"])
    except (ValueError, TypeError, KeyError, RecursionError) as exc:
        raise DamagedCursor("cursor is damaged. Copy next_cursor exactly as it was returned, "
                            "or leave cursor out to start from the first page") from exc
    return data


MAX_ALTERNATIVES = 100


def _query_words(query: str | None) -> list[list[str]]:
    """One of each inner list must occur somewhere in the row: ``invoice|bill`` or ``invoice OR bill`` is either word.

    Words inside double quotes stay together."""
    raw = str(query or "").strip().replace("\u201c", '"').replace("\u201d", '"')
    either = re.sub(r'"[^"]+"|(?<=\S)\s+OR\s+(?=\S)|(?<=[^\s|])\|(?=[^\s|])',
                    lambda found: found[0] if found[0][0] == '"' else "\0", raw)
    groups = []
    for found in re.findall(r'(?:"[^"]+"|[^\s"])+', either):
        parts = [(quoted or bare).strip() for quoted, bare in re.findall(r'"([^"]+)"|([^\0"]+)', found)]
        if "\0" in found:
            groups.append([part for part in parts if part])
        else:
            groups += [[part] for part in parts if part]
    groups = [group for group in groups if group] or ([[raw]] if raw else [])
    if len(groups) > 12:  # bounded, but nothing is ignored
        groups = groups[:11] + [[" ".join("|".join(group) for group in groups[11:])]]
    return groups


def too_many_alternatives(query: str) -> bool:
    return sum(map(len, _query_words(query))) > MAX_ALTERNATIVES + 12


def _any_field_like(texts: Iterable[str]) -> tuple[str, list[str]]:
    """Plain text: a searched % or _ is that character, not a wildcard."""
    likes = ["%" + re.sub(r"([\\%_])", r"\\\1", text) + "%" for text in texts]
    one = "(" + " OR ".join(f"{field} LIKE ? ESCAPE '\\'" for field in _SEARCHED) + ")"  # nested: SQLite limits the depth
    return f"({' OR '.join(one for _ in likes)})", [like for like in likes for _ in _SEARCHED]


def _filter_clauses(
    *,
    snapshot_until: str,
    since: str | None,
    until: str | None,
    words: list[list[str]],
    app_name: str | None,
    session_id: str | None,
    exceptions_only: bool = False,
    only: str | None = None,
) -> tuple[list[str], list[Any]]:
    clauses = ["julianday(observed_at) <= julianday(?)"]
    params: list[Any] = [snapshot_until]
    if since:
        clauses.append("julianday(observed_at) >= julianday(?)")
        params.append(since)
    if until:
        clauses.append("julianday(observed_at) <= julianday(?)")
        params.append(until)
    if app_name:
        clauses.append("LOWER(COALESCE(app,'')) = LOWER(?)")
        params.append(app_name)
    if session_id:
        clauses.append("session_id = ?")
        params.append(session_id)
    for texts in words:
        clause, likes = _any_field_like(texts)
        clauses.append(clause)
        params.extend(likes)
    if exceptions_only:  # candidates only; the caller still checks each row
        clause, likes = _any_field_like(STEMS)
        clauses.append(clause)
        params.extend(likes)
    if only:
        clauses.append(f"({_ONLY[only]})")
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


def workflow_trace(
    *,
    since: str | None = None,
    until: str | None = None,
    cursor: str | None = None,
    limit: int = 100,
    scope: str = "current",
    query: str | None = None,
    app_name: str | None = None,
    session_id: str | None = None,
    order: str = "oldest",
    exceptions_only: bool = False,
    with_exceptions: int = 0,
    only: str | None = None,
) -> dict[str, Any]:
    """Return a stable page of canonical rich local evidence.

    The event metadata is intentionally preserved so an AI can reconstruct work
    directly from observed evidence rather than being limited by OpenWorkGraph's
    current deterministic task inference. Internal actor/device/sensor IDs and
    local screenshot paths remain outside the local MCP trace.

    In Redacted AI mode, stable pseudonyms such as ``PERSON_ABC123`` are also
    valid queries. They are matched against the redacted representation locally;
    the real identity is never returned to or supplied by the caller.

    A device may store older rows while a caller is paging. Those still ahead
    of the caller are returned; ``rows_added_behind_cursor`` counts the ones the
    caller has already passed, so an unbroken run of pages is never mistaken
    for the whole window. ``exceptions_only`` keeps rows that
    ``shared.exception_hint`` marks: words and recorded status, not judgement.
    ``with_exceptions`` adds up to that many of those rows from the whole window
    to a first page that does not reach the end of it.
    ``only="time"`` keeps rows that took time and submitted forms; ``only="agents"`` keeps AI agents' rows.
    """
    if only and only not in _ONLY:
        raise ValueError("only must be time or agents")
    page_limit = max(1, min(int(limit), 500))
    if order not in {"oldest", "newest"}:
        raise ValueError("order must be oldest or newest")
    state = _decode_cursor(cursor or "") if cursor else {}

    if state:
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
        exceptions_only = bool(state.get("exceptions_only"))
        only = state.get("only") if state.get("only") in _ONLY else None
        rows_read = state.get("rows_read")  # absent in a cursor from before this was recorded
        rows_read = rows_read if isinstance(rows_read, int) else None
        effective_scope = str(state.get("scope") or "current")
        # Cursor records its direction. An old cursor remains oldest-first.
        effective_order = str(state.get("order") or "oldest")
        if effective_order not in {"oldest", "newest"}:
            raise DamagedCursor("cursor is damaged. Leave cursor out to start from the first page")
    else:
        snapshot_until = until or datetime.now(timezone.utc).isoformat()
        effective_since = since
        effective_until = until
        effective_query = query
        effective_app = app_name
        effective_session = session_id
        after_at = None
        after_id = 0
        rows_read = 0
        effective_scope = scope if scope in {"current", "all"} else "current"
        effective_order = order
        if effective_scope == "current" and not effective_since:
            effective_since = os.getenv("WORKFLOW_OBSERVER_RUN_STARTED_AT") or None

    # Cursor filters are bookmarks, not authorization. Intersect explicit bounds
    # on every page so a narrower/revoked MCP history grant cannot be bypassed.
    def instant(value):
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        # SQLite reads a bound without a zone as UTC; compare it the same way.
        return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    if since:
        effective_since = max(filter(None, [effective_since, since]), key=instant)
    if until:
        effective_until = min(filter(None, [effective_until, until]), key=instant)

    newest = effective_order == "newest"
    direction = "DESC" if newest else "ASC"
    comparison = "<" if newest else ">"
    words = _query_words(effective_query)
    tokens = [group for group in words if any(map(_redacted_token_query, group))]
    token_query = bool(tokens)
    clauses, params = _filter_clauses(
        snapshot_until=snapshot_until,
        since=effective_since,
        until=effective_until,
        words=[group for group in words if group not in tokens],
        app_name=effective_app,
        session_id=effective_session,
        exceptions_only=exceptions_only,
        only=only,
    )

    def passed(row: Any) -> bool:
        """Whether the caller's cursor is already at or past this row."""
        at, row_id = str(row["observed_at"]), int(row["id"])
        if at != after_at:
            return at > after_at if newest else at < after_at
        return row_id >= after_id if newest else row_id <= after_id

    up_to_cursor = 0
    if token_query or exceptions_only:
        # Pseudonyms are presentation-time values, so SQL cannot match them.
        # Scan only the already-filtered frozen snapshot, redact each candidate
        # locally, then paginate the matching canonical rows by (time,id).
        with connect() as conn:
            candidates = conn.execute(
                f"SELECT * FROM events WHERE {' AND '.join(clauses)} ORDER BY observed_at {direction}, id {direction}",
                tuple(params),
            ).fetchall()
        matches = [row for row in candidates if all(any(_matches_redacted_token(row, word) for word in group) for group in tokens)
                   and (not exceptions_only or looks_exceptional(rich_evidence_row(dict(row), include_identity=False)))]
        total = len(matches)
        if after_at:
            matches = [row for row in matches if not passed(row)]
            up_to_cursor = total - len(matches)
        has_more = len(matches) > page_limit
        visible = matches[:page_limit]
    else:
        count_clauses = list(clauses)
        count_params = list(params)
        if after_at:
            clauses.append(f"(observed_at {comparison} ? OR (observed_at = ? AND id {comparison} ?))")
            params.extend([after_at, after_at, after_id])

        with connect() as conn:
            total = int(conn.execute(
                f"SELECT COUNT(*) FROM events WHERE {' AND '.join(count_clauses)}",
                tuple(count_params),
            ).fetchone()[0])
            if after_at:
                up_to_cursor = total - int(conn.execute(
                    f"SELECT COUNT(*) FROM events WHERE {' AND '.join(clauses)}", tuple(params),
                ).fetchone()[0])
            db_rows = conn.execute(
                f"SELECT * FROM events WHERE {' AND '.join(clauses)} ORDER BY observed_at {direction}, id {direction} LIMIT ?",
                tuple(params + [page_limit + 1]),
            ).fetchall()
        has_more = len(db_rows) > page_limit
        visible = db_rows[:page_limit]

    rows = [rich_evidence_row(dict(row), include_identity=False) for row in visible]
    next_cursor = None
    if has_more and visible:
        last = dict(visible[-1])
        next_cursor = _encode_cursor({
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
            **({} if rows_read is None else {"rows_read": rows_read + len(rows)}),
            **({"exceptions_only": True} if exceptions_only else {}),
            **({"only": only} if only else {}),
        })

    return {
        "rows": rows,
        "returned": len(rows),
        "total": total,
        "has_more": has_more,
        "next_cursor": next_cursor,
        # Never below zero: rows already read may since have been deleted.
        "rows_added_behind_cursor": 0 if rows_read is None else max(0, up_to_cursor - rows_read),
        "snapshot_until": snapshot_until,
        "scope": effective_scope,
        "order": effective_order,
        "since": effective_since,
        "until": effective_until,
        "query_applied": bool(effective_query),
        "query_words": ["|".join(group) for group in words],
        "exceptions_only": exceptions_only,
        **({"only": only} if only else {}),
        "query_mode": "redacted_token" if token_query else ("stored_evidence" if effective_query else None),
        "app_filter": effective_app,
        "session_id": effective_session,
        "data_layer": "privacy_hardened_raw_rich_evidence",
        "evidence_contract": dict(RAW_RICH_EVIDENCE_CONTRACT),
        "derived_task_inference_authoritative": False,
        **_interaction_candidates(rows),
        **({"exceptions": {key: value for key, value in workflow_trace(
            since=effective_since, until=snapshot_until, limit=with_exceptions, scope=effective_scope,
            query=effective_query, app_name=effective_app, session_id=effective_session, order=effective_order,
            exceptions_only=True).items() if key in ("rows", "total", "has_more")}}
           if with_exceptions > 0 and has_more and not state else {}),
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
