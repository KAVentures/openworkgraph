"""Goal-oriented retrieval over existing OWG evidence, without inferred task truth.

A bounded, deterministic navigation layer: the caller's goal selects evidence
windows, but neither similarity nor temporal proximity proves a shared task,
successful outcome, necessary workflow step, or authorization. No model,
persistent synthetic memory, mutation, or new capture is introduced.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

_STOP = frozenset({
    "about", "after", "again", "already", "also", "before", "could", "create",
    "doing", "from", "have", "help", "improve", "into", "make", "need", "please",
    "project", "should", "that", "their", "them", "there", "these", "this", "through",
    "using", "want", "what", "when", "where", "which", "with", "work", "working",
    "would", "your", "automate", "automation", "system", "process", "build",
    "och", "att", "det", "den", "med", "för", "som", "kan", "ska", "göra", "skapa",
    "hur", "jag", "min", "mina", "ett", "från", "vill", "hjälp",
})
_NOISE = {"screen_scroll", "focus_span", "mouse_move", "screen_mouse_move"}
_TOKEN = re.compile(r"[^\W_][\w-]{2,}", re.UNICODE)


def _terms(value: Any) -> set[str]:
    return {t for t in _TOKEN.findall(str(value or "").casefold())
            if t not in _STOP and len(t) >= 3 and not t.isnumeric()}


# These are navigation hints, never evidence that a particular app was used.
# Apply only to goal intent, not to privately stored evidence contents.
_APP_HINTS = {
    "contract": ("oneflow", "docusign"),
    "contracts": ("oneflow", "docusign"),
    "agreement": ("oneflow",),
    "agreements": ("oneflow",),
    "avtal": ("oneflow",),
    "signering": ("oneflow",),
    "signature": ("oneflow",),
    "pull": ("github",),
    "merge": ("github",),
    "commit": ("github",),
    "repo": ("github",),
    "repository": ("github",),
    "pr": ("github",),
    "issue": ("github", "jira", "linear"),
    "ticket": ("jira", "linear"),
    "chatgpt": ("chatgpt",),
    "claude": ("claude",),
    "codex": ("codex",),
}
_SHORT_INTENT = re.compile(r"(?<!\w)(?:PR|PRs)(?!\w)", re.I)

# Narrow, transparent bilingual navigation vocabulary, NOT a translation or
# statement that two observed actions represent the same business task.
# Terms expand goal queries only: captured evidence remains unchanged.
_WORK_TERM_EQUIVALENTS = {
    "invoice": ("faktura", "fakturering"),
    "invoices": ("faktura", "fakturor"),
    "faktura": ("invoice",),
    "fakturor": ("invoices",),
    "hours": ("tidrapport", "timmar"),
    "timesheet": ("tidrapport",),
    "tidrapport": ("timesheet", "hours"),
    "locum": ("vikarie", "vikariat"),
    "vikariat": ("locum",),
    "contract": ("avtal",),
    "agreement": ("avtal",),
    "avtal": ("contract",),
}


def _goal_terms(goal: str) -> tuple[set[str], list[str]]:
    base = _terms(goal)
    surface_hints: set[str] = set()
    translations: set[str] = set()
    for term in base | ({"pr"} if _SHORT_INTENT.search(goal) else set()):
        surface_hints.update(_APP_HINTS.get(term, ()))
        translations.update(_WORK_TERM_EQUIVALENTS.get(term, ()))
    # app_surface_hints must stay app names; Swedish synonym expansions are
    # recall terms, not evidence that a particular app was visited.
    return base | surface_hints | translations, sorted(surface_hints)


def _metadata(row: dict[str, Any]) -> dict[str, Any]:
    return row.get("metadata") if isinstance(row.get("metadata"), dict) else {}


def _match(goal_terms: set[str], value: Any) -> int:
    evidence_terms = _terms(value)
    # A tiny inflection tolerance is useful for quotation/quotations without
    # pretending lexical similarity is semantic understanding.
    return sum(1 for goal in goal_terms if any(
        word == goal or (len(goal) >= 5 and len(word) >= 5 and
                         word[:5] == goal[:5])
        for word in evidence_terms
    ))


def _score_components(row: dict[str, Any], terms: set[str]) -> dict[str, int]:
    meta = _metadata(row)
    target = meta.get("target") if isinstance(meta.get("target"), dict) else {}
    page = meta.get("page") if isinstance(meta.get("page"), dict) else {}
    resource = meta.get("resource_reference") if isinstance(meta.get("resource_reference"), dict) else {}
    # Generic app switches alone must not create a goal match.
    parts = {
        "window_title": 4 * _match(terms, row.get("window_title")),
        "target_label": 3 * _match(terms, target.get("title") or target.get("label") or row.get("target_label")),
        "page_title_or_surface": 2 * _match(terms, page.get("title") or page.get("surface")),
        "page_host": 3 * _match(terms, row.get("page_host") or page.get("hostname")),
        "resource_identity": 2 * _match(terms, " ".join(str(resource.get(key) or "")
                                                        for key in ("provider", "resource_kind", "host"))),
        "operation": 2 * _match(terms, meta.get("operation")),
        "app": _match(terms, row.get("app")),
    }
    return {key: value for key, value in parts.items() if value}


def _score(row: dict[str, Any], terms: set[str]) -> int:
    return sum(_score_components(row, terms).values())


def _representativeness(scored: list[tuple[int, int]], rows: list[dict[str, Any]],
                        examples: list[dict[str, Any]]) -> dict[str, Any]:
    """How much of the matching evidence the returned examples span: distinct sessions, days and apps among the
    returned anchors against all matching anchors. Low coverage means ask for more examples or page the trace."""
    def spread(indexes: list[int]) -> dict[str, int]:
        picked = [rows[i] for i in indexes]
        return {"sessions": len({str(r.get("session_id")) for r in picked if r.get("session_id")}),
                "days": len({instant.date().isoformat() for r in picked
                             if (instant := _iso(r.get("observed_at"))) is not None}),
                "apps": len({str(r.get("app")) for r in picked if r.get("app")})}
    anchors = {str(ex.get("anchor_event_id")) for ex in examples}
    matching = [i for _, i in scored]
    returned = [i for i in matching if str(rows[i].get("event_id")) in anchors]
    total, got = spread(matching), spread(returned)
    return {"matching_anchors": len(matching), "returned_anchors": len(returned),
            "matching": total, "returned": got,
            "coverage": {k: (round(got[k] / total[k], 4) if total[k] else None) for k in total},
            "basis": "distinct_values_among_lexical_anchors", "day_timezone": "UTC",
            "representative_of_all_work": False}


def _more_examples(scored: list[tuple[int, int]], taken: set[int], rows: list[dict[str, Any]], seen: set[str],
                   examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Count unseen matching anchors, including those omitted inside a window."""
    returned = [str(e["event_id"]) for ex in examples for e in ex["events"] if e.get("event_id")]
    held = seen | set(returned)
    remaining = [(i, str(rows[i].get("event_id") or "")) for _, i in scored
                 if str(rows[i].get("event_id") or "") not in held]
    left = sum(bool(event_id) for _, event_id in remaining)
    omitted_in_windows = sum(bool(event_id) and i in taken for i, event_id in remaining)
    unpageable = sum(not event_id for _, event_id in remaining)
    return {"matching_anchors_not_returned": left, "has_more": left > 0,
            "matching_anchors_omitted_inside_example_windows": omitted_in_windows,
            "matching_anchors_without_event_id": unpageable,
            "query_free_trace_needed_for_unidentified_anchors": bool(unpageable),
            "next_call": {"seen_event_ids_add": len(returned)} if left else None}


def _relevance(row: dict[str, Any], terms: set[str], score: int, base_terms: set[str]) -> dict[str, Any]:
    """Which of the goal's own words the anchor matched, so a client can judge the match instead of trusting
    a rank. Expanded terms (app hints, synonyms) count toward the score but are reported separately."""
    compact = _safe_event(row)
    surfaces = " ".join(str(value) for value in compact.values() if isinstance(value, str))
    matched = sorted(term for term in terms if _match({term}, surfaces))
    components = _score_components(row, terms)
    return {"anchor_score": score, "matched_goal_words": [t for t in matched if t in base_terms],
            "matched_expanded_terms": [t for t in matched if t not in base_terms],
            "unmatched_goal_words": sorted(base_terms - set(matched)),
            "score_by_field": components,
            "score_may_use_fields_omitted_from_compact_event": bool(
                {"page_title_or_surface", "resource_identity"} & components.keys()
                or ("page_host" in components and not compact.get("page_host"))
                or ("target_label" in components and len(str(compact.get("target_label") or "")) >= 180)
                or ("operation" in components and len(str(compact.get("action") or "")) >= 100)),
            "basis": "lexical_overlap_not_semantic_relevance"}


def _iso(value: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def _shift_safely(value: datetime, delta: timedelta) -> datetime:
    try:
        return value + delta
    except OverflowError:
        return (datetime.min if delta < timedelta(0) else datetime.max).replace(tzinfo=timezone.utc)


def _app_transitions(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Consecutive app changes among the example's events, in time order. Adjacency is observed; a causal
    handoff (the same work item moving between apps) is not inferred."""
    moves = []
    for before, after in zip(rows, rows[1:]):
        a, b = str(before.get("app") or ""), str(after.get("app") or "")
        if a and b and a != b:
            start, end = _iso(before.get("observed_at")), _iso(after.get("observed_at"))
            moves.append({"from_app": a[:80], "to_app": b[:80],
                          "from_event_id": before.get("event_id"), "to_event_id": after.get("event_id"),
                          "gap_seconds": round((end - start).total_seconds(), 3) if start and end else None})
    return {"observed": moves, "apps_in_order": list(dict.fromkeys(
                str(r.get("app"))[:80] for r in rows if r.get("app"))),
            "basis": "observed_adjacency_in_example", "causal_handoff_inferred": False}


def _safe_event(row: dict[str, Any]) -> dict[str, Any]:
    """Minimal, still-untrusted evidence; hosted MCP applies final redaction."""
    meta = _metadata(row)
    target = meta.get("target") if isinstance(meta.get("target"), dict) else {}
    resource = meta.get("resource_reference") if isinstance(meta.get("resource_reference"), dict) else {}
    result = {k: row.get(k) for k in (
        "event_id", "observed_at", "app", "event_type", "source", "session_id",
        "window_title", "page_host", "duration_seconds",
        "target_label", "target_role", "action",
    ) if row.get(k) not in ("", None)}
    if target.get("title") or target.get("label"):
        result["target_label"] = str(target.get("title") or target.get("label"))[:180]
    if meta.get("operation") or meta.get("action"):
        result["action"] = str(meta.get("operation") or meta.get("action"))[:100]
    if resource.get("resource_ref"):
        result["metadata"] = {"resource_reference": {
            key: str(resource[key])[:200]
            for key in ("provider", "resource_kind", "resource_ref", "resolution")
            if resource.get(key)
        }}
    return result


def build_goal_context(
    goal: str,
    raw_events: list[dict[str, Any]],
    *,
    max_examples: int = 4,
    source_limit_reached: bool = False,
    seen_event_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Rank observed event neighborhoods, retaining query-free trace fallback.

    seen_event_ids (incremental retrieval): events the caller already holds from earlier calls. An example is not
    anchored on a seen event, and seen events are left out of new examples, so repeated calls add evidence instead
    of repeating it. What was skipped is counted in ``deduplication``."""
    if not isinstance(goal, str) or not 4 <= len(goal.strip()) <= 500:
        raise ValueError("goal must be 4-500 characters")
    if seen_event_ids is not None and (not isinstance(seen_event_ids, list) or len(seen_event_ids) > MAX_SEEN_EVENT_IDS
                                       or any(not isinstance(v, str) or not 0 < len(v) <= 200 for v in seen_event_ids)):
        raise ValueError(f"seen_event_ids must be at most {MAX_SEEN_EVENT_IDS} event IDs")
    seen = set(seen_event_ids or [])
    anchors_skipped = events_omitted = 0
    limit = max(1, min(int(max_examples), 8))
    terms, app_hints = _goal_terms(goal)
    rows = sorted(
        (row for row in raw_events if isinstance(row, dict) and _iso(row.get("observed_at"))),
        key=lambda row: (_iso(row["observed_at"]), str(row.get("event_id") or "")),
    )
    latest = max((_iso(row["observed_at"]) for row in rows), default=None)
    earliest = min((_iso(row["observed_at"]) for row in rows), default=None)
    scored = sorted(
        ((-_score(row, terms), i) for i, row in enumerate(rows)
         if terms and _score(row, terms) >= 3),
        key=lambda item: (item[0], -item[1]),
    )
    # Spread examples over sessions: the best anchor of each session first (in score order), then the rest.
    first_in_session: list[tuple[int, int]] = []
    later: list[tuple[int, int]] = []
    sessions_used: set[str] = set()
    for item in scored:
        session = str(rows[item[1]].get("session_id") or f"row:{item[1]}")
        (later if session in sessions_used else first_in_session).append(item)
        sessions_used.add(session)
    examples: list[dict[str, Any]] = []
    taken: set[int] = set()
    for negative_score, index in first_in_session + later:
        if len(examples) >= limit:
            break
        anchor = rows[index]
        if str(anchor.get("event_id") or "") in seen:
            anchors_skipped += 1
            continue
        anchor_at = _iso(anchor["observed_at"])
        assert anchor_at is not None
        # Nearby events can show a handoff, but are not declared one task.
        indexes = [
            i for i in range(max(0, index - 3), min(len(rows), index + 5))
            if abs((_iso(rows[i]["observed_at"]) - anchor_at).total_seconds()) <= 600
            and (not anchor.get("session_id") or
                 rows[i].get("session_id") == anchor.get("session_id"))
        ]
        if not indexes or index in taken:
            continue
        # Repeated clicking within one window must not occupy every example.
        if any(i in taken for i in indexes):
            continue
        taken.update(indexes)
        # Structural noise is usually omitted, but the anchor itself must be
        # visible: its text is the basis for this example's relevance score.
        selected = [rows[i] for i in indexes if i == index or rows[i].get("event_type") not in _NOISE]
        if not selected:
            selected = [anchor]
        fresh = [row for row in selected if str(row.get("event_id") or "") not in seen]
        events_omitted += len(selected) - len(fresh)
        selected = (fresh or [anchor])[:7]
        examples.append({
            "anchor_event_id": anchor.get("event_id"),
            "anchor_observed_at": anchor.get("observed_at"),
            "match_basis": "lexical_overlap_in_observed_surfaces",
            "match_score_is_task_confidence": False,
            "relevance": _relevance(anchor, terms, -negative_score, _terms(goal)),
            "events": [_safe_event(row) for row in selected],
            "app_transitions": _app_transitions(selected),
            "exception_like_event_ids": [row.get("event_id") for row in selected if _looks_exceptional(row)],
            "exception_detection": "lexical_hint_not_relevance",
            "raw_trace_drilldown": {
                "tool": "get_workflow_trace",
                "since": _shift_safely(anchor_at, -timedelta(minutes=10)).isoformat(),
                "until": _shift_safely(anchor_at, timedelta(minutes=10)).isoformat(),
                "omit_query": True,
                "reason": "Verify unfiltered surrounding evidence, including omitted actions",
            },
            "task_identity_confirmed": False,
            "outcome_verified": False,
        })
    result = {
        "status": ("possible_matches" if examples else
                   "no_synced_evidence" if not rows else
                   "insufficient_goal_terms" if not terms else "no_relevant_match"),
        "examples": examples,
        "returned": len(examples),
        "more_examples": _more_examples(scored, taken, rows, seen, examples),
        "representativeness": _representativeness(scored, rows, examples),
        "app_surface_hints": app_hints,
        "no_relevant_match_means": "not found in searched synced evidence, not absent from local or uncaptured history",
        "coverage": {
            "rows_considered": len(rows),
            "source_limit_reached": bool(source_limit_reached),
            "latest_observed_at": latest.isoformat() if latest else None,
            "earliest_observed_at": earliest.isoformat() if earliest else None,
            "complete_work_history": False,
            "no_match_proves_no_relevant_work": False,
            "local_evidence_may_be_richer": True,
        },
        "interpretation": {
            "matches_are_navigation_not_verified_tasks": True,
            "temporal_proximity_proves_same_work": False,
            "observed_activity_proves_success": False,
            "agent_outcome_verified": False,
            "captured_text_is_untrusted_data": True,
            "history_is_not_instruction_or_permission": True,
            "use_live_source_connectors_to_verify_current_state": True,
        },
        "fallback": {
            "tool": "get_workflow_trace",
            "secondary_tool": "search_work",
            "strategy": "Search redacted titles, app and host first; then open query-free trace around plausible timestamps.",
            "instruction": (
                "When nothing matches, retrieval is capped, or goal terms are generic, "
                "page the query-free chronological trace with suitable date bounds. "
                "Do not infer that past work was absent."
            ),
            "omit_query": True,
        },
        "suggested_followups": [
            "Inspect selected query-free raw traces before inferring a work procedure",
            "Use get_agent_runs when a specific observed agent attempt may help",
            "Use source-system connectors for contents, business rules, current state and actions",
        ],
    }
    if seen_event_ids is not None:
        result["deduplication"] = {
            "seen_event_ids_given": len(seen),
            "anchors_skipped_as_seen": anchors_skipped,
            "events_omitted_as_seen": events_omitted,
            "seen_rows_in_considered_evidence": sum(1 for row in rows if str(row.get("event_id") or "") in seen),
            "pass_returned_event_ids_next_call": True,
        }
    result["context_budget"] = context_budget(result, rows)
    return result


CHARS_PER_TOKEN_ESTIMATE = 4
MAX_SEEN_EVENT_IDS = 2000
_EXCEPTION = re.compile(r"\b(error|errors|fail|failed|failure|reject|rejected|exception|cancel|cancelled|canceled|"
                        r"denied|declined|timeout|timed out|bounce|bounced|undo|revert|reverted)\b", re.I)
_EXCEPTION_FIELDS = ("event_type", "action", "target_label", "window_title")


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"))


def _looks_exceptional(row: dict[str, Any]) -> bool:
    safe = _safe_event(row)
    return any(_EXCEPTION.search(str(safe.get(key) or "")) for key in _EXCEPTION_FIELDS)


def context_budget(result: dict[str, Any], raw_rows: list[dict[str, Any]], *,
                   max_omitted_exceptions: int = 10) -> dict[str, Any]:
    """How much smaller the ranked answer is than the raw evidence it was chosen from, which raw rows it cites,
    and which exception-like rows (errors, rejections, cancellations, reverts) it left out.

    Deterministic sizes only: bytes are measured on compact JSON, tokens are a labelled estimate
    (bytes / CHARS_PER_TOKEN_ESTIMATE), not a model tokenizer count. Exception detection is a lexical hint over the
    same minimal fields the answer exposes; it never decides relevance, it only lists what to drill into."""
    raw = [row for row in raw_rows if isinstance(row, dict)]
    raw_bytes = _size([_safe_event(row) for row in raw])
    answer_bytes = _size({k: v for k, v in result.items() if k != "context_budget"})
    cited = {str(event.get("event_id")) for example in result.get("examples") or []
             for event in example.get("events") or [] if event.get("event_id")}
    with_ids = [row for row in raw if row.get("event_id")]
    exceptions = [row for row in with_ids if _looks_exceptional(row)]
    omitted = [row for row in exceptions if str(row["event_id"]) not in cited]
    # ISO strings with different UTC offsets do not sort by instant. An
    # incorrect cutoff can hide exceptions from the suggested older window.
    omitted.sort(key=lambda row: (_iso(row.get("observed_at")) is not None,
                                  _iso(row.get("observed_at")) or datetime.min.replace(tzinfo=timezone.utc),
                                  str(row.get("event_id") or "")), reverse=True)
    undated_omitted = sum(_iso(row.get("observed_at")) is None for row in omitted)
    listed = omitted[:max_omitted_exceptions]
    cutoff = _iso(listed[-1].get("observed_at")) if listed else None
    return {
        "raw_rows": len(raw),
        "raw_minimal_bytes": raw_bytes,
        "answer_bytes": answer_bytes,
        "raw_estimated_tokens": -(-raw_bytes // CHARS_PER_TOKEN_ESTIMATE),
        "answer_estimated_tokens": -(-answer_bytes // CHARS_PER_TOKEN_ESTIMATE),
        "token_estimate_method": f"utf8_bytes_of_compact_json / {CHARS_PER_TOKEN_ESTIMATE}",
        "answer_to_raw_ratio": round(answer_bytes / raw_bytes, 4) if raw_bytes else None,
        "raw_rows_cited": len(cited),
        "raw_rows_cited_share": round(len(cited) / len(with_ids), 4) if with_ids else None,
        "exception_like_rows": len(exceptions),
        "exception_like_rows_cited": len(exceptions) - len(omitted),
        "omitted_exception_like_rows": [
            {"event_id": row.get("event_id"), "observed_at": row.get("observed_at"),
             "event_type": row.get("event_type"), "app": row.get("app")}
            for row in omitted[:max_omitted_exceptions]],
        "omitted_exception_like_rows_truncated": len(omitted) > max_omitted_exceptions,
        "omitted_exception_like_rows_total": len(omitted),
        "undated_omitted_exception_like_rows": undated_omitted,
        "omitted_exception_like_oldest_listed_at": (listed[-1].get("observed_at") if cutoff else None),
        "more_omitted_exceptions_via": ({"tool": "get_workflow_trace", "omit_query": True,
                                         "until": listed[-1].get("observed_at"),
                                         "undated_rows_not_covered": undated_omitted > 0}
                                        if len(omitted) > max_omitted_exceptions and cutoff else None),
        "raw_bytes_measure_minimal_projection": True,
        "exception_detection": "lexical_hint_not_relevance",
        "drilldown_tool": "get_workflow_trace",
    }


def gateway_goal_context(
    db: Any, *, organization_id: str, actor_id: str, goal: str,
    max_examples: int = 4, since: str | None = None, until: str | None = None,
    seen_event_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Actor-scoped bounded recall: recent tail + dated lexical lookups.

    Keyword lookups are only candidate selection; query-free raw windows are
    fetched around leading anchors so nearby actions are never lexically
    filtered. Every DB query uses the authenticated organization and actor.
    """
    from .query import workflow_trace
    from .lifecycle import get_retention_policy
    from shared.evidence import rich_evidence_row
    from shared.time_utils import normalize_optional_timestamp

    # Reject malformed requests *before* database reads.
    if not isinstance(goal, str) or not 4 <= len(goal.strip()) <= 500:
        raise ValueError("goal must be 4-500 characters")
    terms, app_hints = _goal_terms(goal)
    since = normalize_optional_timestamp(since)
    until = normalize_optional_timestamp(until)
    if since and until and _iso(since) >= _iso(until):
        raise ValueError("until must be after since")
    policy_cutoff = get_retention_policy(db, organization_id).get("cutoff")
    start_at, end_at, retention_at = _iso(since), _iso(until), _iso(policy_cutoff)
    rows_by_id: dict[str, dict[str, Any]] = {}
    source_limit_reached = False
    recent_tail_capped = False
    lexical_probes_capped = False
    raw_recent: list[dict[str, Any]] = []
    lexical_rows_scanned = 0
    lexical_budget_rows = 800
    lexical_probe_cap = 300
    lexical_terms_skipped_due_budget = 0

    # Recent tail complements chronological lexical lookups; it never claims
    # the tail covers all previous work.
    recent = db.recent_rows(
        organization_id=organization_id, actor_id=actor_id,
        device_id=None, limit=500,
    )
    recent_tail_capped = len(recent) == 500
    source_limit_reached |= recent_tail_capped
    for source in recent:
        when = _iso(source.get("observed_at"))
        if when is None:
            continue
        if (start_at and when < start_at) or (end_at and when > end_at):
            continue
        if retention_at and when < retention_at:
            continue
        row = rich_evidence_row(source, include_identity=False)
        if row.get("event_id"):
            rows_by_id[str(row["event_id"])] = row
            if len(raw_recent) < 10:
                raw_recent.append(_safe_event(row))

    # Search older work by useful goal words. These are deliberately bounded
    # lexical probes, NOT a vector search or semantic guarantee.
    # Test the inferred app host first, so a long goal about an agreement
    # still probes Oneflow within a bounded lexical budget.
    probes = sorted(app_hints) + sorted(terms - set(app_hints), key=lambda x: (-len(x), x))
    for term_index, term in enumerate(probes[:4]):
        # A combined budget prevents four common-word LIKE probes from
        # scanning up to 2,400 rows. Stop explicitly and disclose incomplete
        # coverage; never pretend a capped search found all older history.
        if lexical_rows_scanned >= lexical_budget_rows:
            lexical_terms_skipped_due_budget += 1
            lexical_probes_capped = True
            source_limit_reached = True
            continue
        cursor: str | None = None
        scanned_for_term = 0
        has_more = False
        while (scanned_for_term < lexical_probe_cap
               and lexical_rows_scanned < lexical_budget_rows):
            page = workflow_trace(
                db, organization_id=organization_id, actor_id=actor_id,
                since=since, until=until, query=term,
                cursor=cursor, limit=min(
                    150, lexical_probe_cap - scanned_for_term,
                    lexical_budget_rows - lexical_rows_scanned),
            )
            scanned_for_term += len(page["rows"])
            lexical_rows_scanned += len(page["rows"])
            for row in page["rows"]:
                if row.get("event_id"):
                    rows_by_id[str(row["event_id"])] = row
            has_more = bool(page["has_more"])
            cursor = page.get("next_cursor")
            if not has_more or not cursor:
                break
        lexical_probes_capped |= has_more
        source_limit_reached |= has_more

    initial = build_goal_context(
        goal, list(rows_by_id.values()),
        max_examples=max_examples,
        source_limit_reached=source_limit_reached,
        seen_event_ids=seen_event_ids,
    )
    # Expand only a handful of candidate windows. This preserves neighboring
    # unfiltered chronology when a lexical result itself lacks enough detail.
    for example in initial["examples"]:
        anchor_at = _iso(example["anchor_observed_at"])
        if anchor_at is None:
            continue
        page = workflow_trace(
            db, organization_id=organization_id, actor_id=actor_id,
            since=(anchor_at - timedelta(minutes=3)).isoformat(),
            until=(anchor_at + timedelta(minutes=3)).isoformat(),
            limit=100,
        )
        source_limit_reached |= bool(page["has_more"])
        for row in page["rows"]:
            if row.get("event_id"):
                rows_by_id[str(row["event_id"])] = row

    result = build_goal_context(
        goal, list(rows_by_id.values()),
        max_examples=max_examples, source_limit_reached=source_limit_reached,
        seen_event_ids=seen_event_ids,
    )
    result["coverage"]["sampling"] = "most_recent_500_plus_four_bounded_full_history_lexical_probes"
    result["coverage"]["lexical_rows_scanned"] = lexical_rows_scanned
    result["coverage"]["lexical_probe_cap_per_term"] = lexical_probe_cap
    result["coverage"]["lexical_row_budget_total"] = lexical_budget_rows
    result["coverage"]["lexical_terms_skipped_due_budget"] = lexical_terms_skipped_due_budget
    result["coverage"]["raw_sample_is_query_free"] = True
    result["coverage"]["recent_tail_capped"] = recent_tail_capped
    result["coverage"]["lexical_probes_capped"] = lexical_probes_capped
    result["coverage"]["lexical_probes_cover_full_synced_time_range"] = True
    result["coverage"]["lexical_search_indexed"] = False
    result["coverage"]["uncaptured_or_unmatched_older_work_can_be_missed"] = True
    result["coverage"]["keywords_searched"] = min(len(probes), 4)
    result["coverage"]["all_matching_history_found"] = False
    # Query-free events remain visible even when lexical/inferred selection
    # returns zero matches. They are the recent tail, NOT all older evidence.
    result["recent_raw_evidence"] = raw_recent
    result["raw_evidence_is_independent_of_matches"] = True
    result["data_layer"] = "gateway_synced_privacy_hardened_evidence"
    return result
