"""Goal-oriented retrieval over existing OWG evidence, without inferred task truth.

A bounded, deterministic navigation layer: the caller's goal selects evidence
windows, but neither similarity nor temporal proximity proves a shared task,
successful outcome, necessary workflow step, or authorization. No model,
persistent synthetic memory, mutation, or new capture is introduced.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from shared.exception_hint import looks_exceptional as _looks_exceptional
from shared.work_text_context import cut_at_word

from .goal_numbers import numbers_in
from .name_check import name_check, named_words

_STOP = frozenset({
    "about", "after", "again", "already", "also", "before", "could", "create",
    "doing", "from", "have", "help", "improve", "into", "make", "need", "please",
    "project", "should", "that", "their", "them", "there", "these", "this", "through",
    "using", "want", "what", "when", "where", "which", "with", "work", "working",
    "would", "your", "the", "and", "for", "how", "did", "was", "are", "our", "automate", "automation", "system", "process", "build",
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
    "merge": ("github", "gitlab", "azure_devops"),
    "commit": ("github",),
    "repo": ("github",),
    "repository": ("github",),
    "pr": ("github", "gitlab", "azure_devops"),
    "issue": ("github", "jira", "linear", "gitlab"),
    "ticket": ("jira", "linear", "zendesk", "servicenow", "freshdesk", "azure_devops", "clickup"),
    "incident": ("servicenow",),
    "crm": ("salesforce", "hubspot"),
    "deal": ("hubspot", "salesforce", "pipedrive"),
    "deals": ("hubspot", "salesforce", "pipedrive"),
    "wiki": ("notion", "confluence"),
    "hubspot": ("hubspot",),
    "zendesk": ("zendesk",),
    "servicenow": ("servicenow",),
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
    # "Offer_Contoso_v2.docx" and "iMAD_Vehicle_Vibrations" hold several words; people name files like this.
    evidence_terms |= _terms(" ".join(word for word in evidence_terms if "_" in word or "-" in word).replace("_", " ").replace("-", " "))
    # A tiny inflection tolerance is useful for quotation/quotations without
    # pretending lexical similarity is semantic understanding.
    return sum(1 for goal in goal_terms if any(
        word == goal or (len(goal) >= 5 and len(word) >= 5 and
                         word[:5] == goal[:5])
        for word in evidence_terms
    ))


def _score(row: dict[str, Any], terms: set[str]) -> int:
    meta = _metadata(row)
    target = meta.get("target") if isinstance(meta.get("target"), dict) else {}
    page = meta.get("page") if isinstance(meta.get("page"), dict) else {}
    resource = meta.get("resource_reference") if isinstance(meta.get("resource_reference"), dict) else {}
    # Generic app switches alone must not create a goal match.
    return (
        4 * _match(terms, row.get("window_title"))
        + 3 * _match(terms, target.get("title") or target.get("label") or row.get("target_label"))
        + 2 * _match(terms, page.get("title") or page.get("surface"))
        + 3 * _match(terms, row.get("page_host") or page.get("hostname"))
        + 2 * _match(terms, " ".join(str(resource.get(key) or "")
                                    for key in ("provider", "resource_kind", "host")))
        + 2 * _match(terms, meta.get("operation"))
        + _match(terms, row.get("app"))
    )


def goal_names(goal: str) -> set[str]:
    """Words written with a capital inside a sentence: a customer, a person or an app."""
    return _terms(" ".join(word for sentence in re.split(r"[.!?]\s+", goal)
                           for word in re.findall(r"\w[\w-]*", sentence)[1:] if word[0].isupper()))


def _named_text(row: dict[str, Any]) -> str:
    meta = _metadata(row)
    target = meta.get("target") if isinstance(meta.get("target"), dict) else {}
    return " ".join(str(value or "") for value in (
        row.get("window_title"), row.get("app"), row.get("target_label"), target.get("title"), target.get("label")))


def _own_words_named(row: dict[str, Any], own: set[str]) -> int:
    return _match(own, _named_text(row))


def _representativeness(scored: list[tuple[int, int]], rows: list[dict[str, Any]],
                        examples: list[dict[str, Any]]) -> dict[str, Any]:
    """How much of the matching evidence the returned examples span: distinct sessions, days and apps among the
    returned anchors against all matching anchors. Low coverage means ask for more examples or page the trace."""
    def spread(indexes: list[int]) -> dict[str, int]:
        picked = [rows[i] for i in indexes]
        return {"sessions": len({str(r.get("session_id")) for r in picked if r.get("session_id")}),
                "days": len({str(r.get("observed_at"))[:10] for r in picked}),
                "apps": len({str(r.get("app")) for r in picked if r.get("app")})}
    anchors = {str(ex.get("anchor_event_id")) for ex in examples}
    matching = [i for _, i in scored]
    returned = [i for i in matching if str(rows[i].get("event_id")) in anchors]
    total, got = spread(matching), spread(returned)
    return {"matching_anchors": len(matching), "returned_anchors": len(returned),
            "matching": total, "returned": got,
            "coverage": {k: (round(got[k] / total[k], 4) if total[k] else None) for k in total},
            "basis": "distinct_values_among_lexical_anchors", "representative_of_all_work": False}


def _more_examples(scored: list[tuple[int, int]], taken: set[int], rows: list[dict[str, Any]], seen: set[str],
                   examples: list[dict[str, Any]]) -> dict[str, Any]:
    """How many matching anchors this call did not return, and how to get them: pass every returned event id as
    seen_event_ids on the next call. Anchors inside an already-returned window are not counted."""
    left = sum(1 for _, i in scored if i not in taken and str(rows[i].get("event_id") or "") not in seen)
    returned = [e.get("event_id") for ex in examples for e in ex["events"] if e.get("event_id")]
    return {"matching_anchors_not_returned": left, "has_more": left > 0,
            "next_call": {"seen_event_ids_add": len(returned)} if left else None}


def _relevance(row: dict[str, Any], terms: set[str], score: int, base_terms: set[str],
               numbers: list[str]) -> dict[str, Any]:
    """Which of the goal's own words the anchor matched, so a client can judge the match instead of trusting
    a rank. Expanded terms (app hints, synonyms) count toward the score but are reported separately."""
    surfaces = " ".join(str(value) for value in _safe_event(row).values() if isinstance(value, str))
    matched = sorted(term for term in terms if _match({term}, surfaces))
    return {"anchor_score": score, "matched_goal_words": [*(found := sorted(numbers_in(numbers, _named_text(row)))),
                                                               *(t for t in matched if t in base_terms)],
            "matched_expanded_terms": [t for t in matched if t not in base_terms],
            "unmatched_goal_words": sorted((base_terms - set(matched)) | (set(numbers) - set(found))),
            "basis": "lexical_overlap_not_semantic_relevance"}


def _iso(value: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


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


CAPTURE_GAP_SECONDS = 2 * 3600
MAX_CAPTURE_GAPS = 10


def _capture_gaps(rows: list[dict[str, Any]], *, min_seconds: int = CAPTURE_GAP_SECONDS,
                  limit: int = MAX_CAPTURE_GAPS, sampled: bool = False) -> dict[str, Any]:
    """Longest silent stretches between consecutive considered rows. A gap is missing evidence (the observer may
    have been off, paused or filtered), never proof that no work happened; it says where to look elsewhere."""
    stamps = sorted(t for t in (_iso(row.get("observed_at")) for row in rows) if t is not None)
    gaps = [(b - a, a, b) for a, b in zip(stamps, stamps[1:]) if (b - a).total_seconds() >= min_seconds]
    gaps.sort(key=lambda g: g[0], reverse=True)
    return {
        "min_gap_seconds": min_seconds,
        "gaps_total": len(gaps),
        "gaps": [{"from": a.isoformat(), "until": b.isoformat(), "seconds": round(d.total_seconds(), 3)}
                 for d, a, b in gaps[:limit]],
        "truncated": len(gaps) > limit,
        "silent_seconds_total": round(sum(d.total_seconds() for d, _a, _b in gaps), 3),
        "gap_means": "no considered evidence in this window; not that no work happened",
        "considered_rows_are_a_sample": bool(sampled),
        "gaps_may_be_sampling_artifacts": bool(sampled),
        "inspect_via": {"tool": "get_workflow_trace", "omit_query": True, "bounds": "from/until of a gap"},
    }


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
        result["target_label"] = cut_at_word(str(target.get("title") or target.get("label")), 180)
    if meta.get("operation") or meta.get("action"):
        result["action"] = str(meta.get("operation") or meta.get("action"))[:100]
    if resource.get("resource_ref"):
        result["metadata"] = {"resource_reference": {
            key: str(resource[key])[:200]
            for key in ("provider", "resource_kind", "resource_ref", "resolution")
            if resource.get(key)
        }}
    return result


def _validated_seen_ids(seen_event_ids: list[str] | None) -> set[str]:
    if seen_event_ids is not None and (
        not isinstance(seen_event_ids, list) or len(seen_event_ids) > MAX_SEEN_EVENT_IDS
        or any(not isinstance(v, str) or not 0 < len(v) <= 200 for v in seen_event_ids)
    ):
        raise ValueError(f"seen_event_ids must be at most {MAX_SEEN_EVENT_IDS} event IDs")
    return set(seen_event_ids or ())


def build_goal_context(
    goal: str,
    raw_events: list[dict[str, Any]],
    *,
    max_examples: int = 4,
    source_limit_reached: bool = False,
    seen_event_ids: list[str] | None = None,
    related_words: list[str] | None = None,
    numbers: list[str] | None = None,
) -> dict[str, Any]:
    """Rank observed event neighborhoods, retaining query-free trace fallback.

    seen_event_ids (incremental retrieval): events the caller already holds from earlier calls. An example is not
    anchored on a seen event, and seen events are left out of new examples, so repeated calls add evidence instead
    of repeating it. What was skipped is counted in ``deduplication``.

    related_words are the caller's other names for the same work and count as much as the goal's own words.

    numbers name one thing in the goal, such as an order: a row that names one comes before every other row."""
    if not isinstance(goal, str) or not 4 <= len(goal.strip()) <= 500:
        raise ValueError("goal must be 4-500 characters")
    seen = _validated_seen_ids(seen_event_ids)
    anchors_skipped = events_omitted = 0
    limit = max(1, min(int(max_examples), 8))
    terms, app_hints = _goal_terms(goal)
    also = _terms(" ".join(related_words or []))
    terms = terms | also
    rows = sorted(
        (row for row in raw_events if isinstance(row, dict) and _iso(row.get("observed_at"))),
        key=lambda row: (_iso(row["observed_at"]), str(row.get("event_id") or "")),
    )
    latest = max((_iso(row["observed_at"]) for row in rows), default=None)
    earliest = min((_iso(row["observed_at"]) for row in rows), default=None)
    # A row with more of the goal's own words comes first, and a name counts twice. Score alone counts a web page's title, address and app
    # hint again and again, so a page about contracts outranked the one document that also names the customer.
    own, names = _terms(goal) | also, goal_names(goal)
    numbers = list(numbers or [])
    exact = {i: found for i, row in enumerate(rows) if numbers and (found := len(numbers_in(numbers, _named_text(row))))}
    scored = [(-score, i) for i, row in enumerate(rows) if (terms or exact) and (score := _score(row, terms) + 8 * exact.get(i, 0)) >= 3]
    named = {i: _own_words_named(rows[i], own) + _own_words_named(rows[i], names) for _, i in scored}
    scored.sort(key=lambda item: (-exact.get(item[1], 0), -named[item[1]], item[0], -item[1]))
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
    in_turn = first_in_session + later
    in_turn.sort(key=lambda item: -exact.get(item[1], 0))  # another session is not worth more than the thing itself
    for negative_score, index in in_turn:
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
        selected = [rows[i] for i in indexes if rows[i].get("event_type") not in _NOISE]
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
            "relevance": _relevance(anchor, terms, -negative_score, own, numbers),
            "events": [_safe_event(row) for row in selected],
            "app_transitions": _app_transitions(selected),
            "exception_like_event_ids": [row.get("event_id") for row in selected if _looks_exceptional(row)],
            "exception_detection": "lexical_hint_not_relevance",
            "raw_trace_drilldown": {
                "tool": "get_workflow_trace",
                "since": (anchor_at - timedelta(minutes=10)).isoformat(),
                "until": (anchor_at + timedelta(minutes=10)).isoformat(),
                "omit_query": True,
                "reason": "Verify unfiltered surrounding evidence, including omitted actions",
            },
            "task_identity_confirmed": False,
            "outcome_verified": False,
        })
    result = {
        "status": ("possible_matches" if examples else
                   "no_synced_evidence" if not rows else
                   "insufficient_goal_terms" if not terms and not numbers else "no_relevant_match"),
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
            "capture_gaps": _capture_gaps(rows, sampled=bool(source_limit_reached)),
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


VISIBLE_HISTORY = "the synced history you can see (some names are hidden)"
CHARS_PER_TOKEN_ESTIMATE = 4
MAX_SEEN_EVENT_IDS = 2000


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"))


def context_budget(result: dict[str, Any], raw_rows: list[dict[str, Any]], *,
                   max_omitted_exceptions: int = 10) -> dict[str, Any]:
    """How much smaller the ranked answer is than the raw evidence it was chosen from, which raw rows it cites,
    and which exception-like rows (errors, rejections, cancellations, reverts) it left out.

    Deterministic sizes only: bytes are measured on compact JSON, tokens are a labelled estimate
    (bytes / CHARS_PER_TOKEN_ESTIMATE), not a model tokenizer count. Exception detection is a lexical hint over the
    same minimal fields the answer exposes; it never decides relevance, it only lists what to drill into."""
    max_omitted_exceptions = max(0, int(max_omitted_exceptions))
    raw = [row for row in raw_rows if isinstance(row, dict)]
    raw_bytes = _size([_safe_event(row) for row in raw])
    answer_bytes = _size({k: v for k, v in result.items() if k != "context_budget"})
    with_ids = [row for row in raw if row.get("event_id")]
    raw_ids = {str(row["event_id"]) for row in with_ids}
    example_ids = {str(event.get("event_id")) for example in result.get("examples") or []
                   for event in example.get("events") or [] if event.get("event_id")} & raw_ids
    recent_ids = {str(event.get("event_id")) for event in result.get("recent_raw_evidence") or []
                  if event.get("event_id")} & raw_ids
    cited = example_ids | recent_ids
    exceptions = [row for row in with_ids if _looks_exceptional(row)]
    omitted = [row for row in exceptions if str(row["event_id"]) not in cited]
    omitted.sort(key=lambda row: str(row.get("observed_at") or ""), reverse=True)
    more_exceptions = None
    if len(omitted) > max_omitted_exceptions and max_omitted_exceptions > 0:
        more_exceptions = {"tool": "get_workflow_trace", "omit_query": True,
                           "until": omitted[max_omitted_exceptions - 1].get("observed_at")}
        effective_window = (result.get("coverage") or {}).get("effective_window") or {}
        if effective_window.get("since"):
            more_exceptions["since"] = effective_window["since"]
    return {
        "raw_rows": len(raw),
        "raw_minimal_bytes": raw_bytes,
        "answer_bytes": answer_bytes,
        "answer_size_basis": "compact_json_before_presentation_excluding_budget_metadata",
        "raw_estimated_tokens": -(-raw_bytes // CHARS_PER_TOKEN_ESTIMATE),
        "answer_estimated_tokens": -(-answer_bytes // CHARS_PER_TOKEN_ESTIMATE),
        "token_estimate_method": f"utf8_bytes_of_compact_json / {CHARS_PER_TOKEN_ESTIMATE}",
        "answer_to_raw_ratio": round(answer_bytes / raw_bytes, 4) if raw_bytes else None,
        "raw_rows_cited": len(cited),
        "example_evidence_ids_cited": len(example_ids),
        "recent_raw_evidence_ids_cited": len(recent_ids),
        "raw_rows_cited_share": round(len(cited) / len(raw_ids), 4) if raw_ids else None,
        "exception_like_rows": len(exceptions),
        "exception_like_rows_cited": len(exceptions) - len(omitted),
        "omitted_exception_like_rows": [
            {"event_id": row.get("event_id"), "observed_at": row.get("observed_at"),
             "event_type": row.get("event_type"), "app": row.get("app")}
            for row in omitted[:max_omitted_exceptions]],
        "omitted_exception_like_rows_truncated": len(omitted) > max_omitted_exceptions,
        "omitted_exception_like_rows_total": len(omitted),
        "omitted_exception_like_oldest_listed_at": (omitted[:max_omitted_exceptions][-1].get("observed_at")
                                                     if omitted and max_omitted_exceptions else None),
        "more_omitted_exceptions_via": more_exceptions,
        # Only the considered rows were looked at. Past a reached source limit, an empty list says nothing.
        "exception_search_complete": not (result.get("coverage") or {}).get("source_limit_reached", False),
        "raw_bytes_measure_minimal_projection": True,
        "exception_detection": "lexical_hint_not_relevance",
        "drilldown_tool": "get_workflow_trace",
    }


def gateway_goal_context(
    db: Any, *, organization_id: str, actor_id: str, goal: str,
    max_examples: int = 4, since: str | None = None, until: str | None = None,
    seen_event_ids: list[str] | None = None,
    visible: Callable[[list[dict[str, Any]]], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Actor-scoped, bounded recall inside one permitted observation window.

    Keyword lookups select candidates; query-free neighborhoods preserve
    nearby actions without claiming that temporal adjacency is task identity.
    ``visible`` returns rows as the caller may see them; ``name_check`` uses nothing else, so that it cannot
    reveal that a hidden name was recorded.
    """
    from .query import workflow_trace
    from .lifecycle import get_retention_policy
    from shared.time_utils import normalize_query_bound

    # Reject malformed requests before any evidence or retention lookup.
    if not isinstance(goal, str) or not 4 <= len(goal.strip()) <= 500:
        raise ValueError("goal must be 4-500 characters")
    _validated_seen_ids(seen_event_ids)
    max_examples = max(1, min(int(max_examples), 8))
    terms, app_hints = _goal_terms(goal)
    since = normalize_query_bound(since)
    until = normalize_query_bound(until, end=True)
    lower, upper = _iso(since), _iso(until)
    if lower and upper and lower >= upper:
        raise ValueError("until must be after since")

    rows_by_id: dict[str, dict[str, Any]] = {}
    recent_ids: list[str] = []
    source_limit_reached = False
    recent_tail_capped = False
    lexical_probes_capped = False
    lexical_rows_scanned = 0
    lexical_budget_rows = 800
    lexical_probe_cap = 300
    lexical_terms_skipped_due_budget = 0
    keywords_searched = 0
    retention_rows_removed = 0
    neighborhood_queries = 0

    def within(when: datetime | None) -> bool:
        return bool(when is not None
                    and (lower is None or when >= lower)
                    and (upper is None or when <= upper))

    def tighten_floor(value: Any) -> None:
        nonlocal lower, retention_rows_removed
        floor = _iso(value)
        if floor is None or (lower is not None and floor <= lower):
            return
        lower = floor
        expired = [key for key, row in rows_by_id.items() if not within(_iso(row.get("observed_at")))]
        for key in expired:
            del rows_by_id[key]
        retention_rows_removed += len(expired)

    def absorb(page: dict[str, Any]) -> list[str]:
        nonlocal upper, source_limit_reached
        ceiling = _iso(page.get("snapshot_until"))
        # A page may be a deliberately narrower neighborhood. Only the
        # first page establishes the common observation-time ceiling.
        if upper is None:
            upper = ceiling
        tighten_floor(page.get("effective_since"))
        source_limit_reached |= bool(page["has_more"])
        accepted = []
        for row in page["rows"]:
            if row.get("event_id") and within(_iso(row.get("observed_at"))):
                key = str(row["event_id"])
                rows_by_id[key] = row
                accepted.append(key)
        return accepted

    def bounds() -> dict[str, str | None]:
        return {"since": lower.isoformat() if lower else None,
                "until": upper.isoformat() if upper else None}

    def nonempty() -> bool:
        return lower is None or upper is None or lower <= upper

    # Select the actual recent tail INSIDE the requested and permitted
    # window, instead of selecting the newest 500 globally and discarding
    # everything outside an older requested date range.
    recent = workflow_trace(
        db, organization_id=organization_id, actor_id=actor_id,
        since=since, until=until, limit=500, descending=True,
    )
    recent_tail_capped = bool(recent["has_more"])
    recent_ids = absorb(recent)
    recent_rows_considered = len(recent["rows"])

    # Search older work by useful goal words. These are deliberately bounded
    # lexical probes, NOT a vector search or semantic guarantee.
    names, each = named_words(goal)
    probes = sorted(app_hints) + sorted(terms - set(app_hints), key=lambda x: (x not in names, -len(x), x))
    searched_names = {name for name in names if name in probes[:4]}
    for term in probes[:4]:
        if not nonempty():
            break
        if lexical_rows_scanned >= lexical_budget_rows:
            lexical_terms_skipped_due_budget += 1
            lexical_probes_capped = True
            source_limit_reached = True
            continue
        cursor: str | None = None
        scanned_for_term = 0
        has_more = False
        keywords_searched += 1
        while (nonempty() and scanned_for_term < lexical_probe_cap
               and lexical_rows_scanned < lexical_budget_rows):
            page = workflow_trace(
                db, organization_id=organization_id, actor_id=actor_id,
                **bounds(), query=term, cursor=cursor, limit=min(
                    150, lexical_probe_cap - scanned_for_term,
                    lexical_budget_rows - lexical_rows_scanned),
            )
            scanned_for_term += len(page["rows"])
            lexical_rows_scanned += len(page["rows"])
            absorb(page)
            has_more = bool(page["has_more"])
            if not has_more:
                break
            following = page.get("next_cursor")
            if not page["rows"] or not following or following == cursor:
                raise RuntimeError("Goal evidence pagination did not advance")
            cursor = following
        lexical_probes_capped |= has_more
        source_limit_reached |= has_more

    initial = build_goal_context(
        goal, list(rows_by_id.values()),
        max_examples=max_examples,
        source_limit_reached=source_limit_reached,
        seen_event_ids=seen_event_ids,
    )
    # Query-free neighborhoods must not escape the user's original bounds
    # or the current retention floor. A narrower neighborhood lower bound is
    # NOT a retention floor for previously considered evidence.
    for example in initial["examples"]:
        anchor_at = _iso(example["anchor_observed_at"])
        if not within(anchor_at):
            continue
        neighborhood_start = anchor_at - timedelta(minutes=3)
        neighborhood_end = anchor_at + timedelta(minutes=3)
        if lower is not None:
            neighborhood_start = max(neighborhood_start, lower)
        if upper is not None:
            neighborhood_end = min(neighborhood_end, upper)
        if neighborhood_start > neighborhood_end:
            continue
        page = workflow_trace(
            db, organization_id=organization_id, actor_id=actor_id,
            since=neighborhood_start.isoformat(),
            until=neighborhood_end.isoformat(),
            limit=100,
        )
        neighborhood_queries += 1
        page_floor = _iso(page.get("effective_since"))
        if page_floor is not None and page_floor > neighborhood_start:
            # Only a floor stricter than the neighborhood request establishes
            # that retention was tightened by the server.
            tighten_floor(page_floor)
        # Absorb without promoting the neighborhood's own narrower lower
        # bound to the overall permitted window.
        absorb({**page, "effective_since": None})

    # A final current-policy lookup protects earlier phases if retention
    # tightened while deriving/expanding the initial candidate windows.
    tighten_floor(get_retention_policy(db, organization_id).get("cutoff"))
    result = build_goal_context(
        goal, list(rows_by_id.values()),
        max_examples=max_examples, source_limit_reached=source_limit_reached,
        seen_event_ids=seen_event_ids,
    )
    # Keep drilldown suggestions inside the same window. Adjacent work
    # outside this scope requires an explicit new request.
    for example in result["examples"]:
        drilldown = example.get("raw_trace_drilldown") or {}
        start, end = _iso(drilldown.get("since")), _iso(drilldown.get("until"))
        if start is not None and lower is not None:
            drilldown["since"] = max(start, lower).isoformat()
        if end is not None and upper is not None:
            drilldown["until"] = min(end, upper).isoformat()

    if visible is not None and names:
        shown = [(row, str(row.get("window_title") or ""), json.dumps(row, ensure_ascii=False, default=str).casefold())
                 for row in visible(list(rows_by_id.values()))]
        check = name_check({
            name: ([(row, title) for row, title, text in shown if name in text]
                   if name in searched_names or not recent_tail_capped else None) for name in names
        }, searched=VISIBLE_HISTORY, each=each)
        if check:
            result = {"name_check": check, **result}

    coverage = result["coverage"]
    coverage.update({
        "sampling": "latest_500_in_window_plus_four_bounded_lexical_probes",
        "requested_window": {"since": since, "until": until},
        "effective_window": bounds(),
        "recent_tail_rows_considered": recent_rows_considered,
        "rows_omitted_after_retention_floor_change": retention_rows_removed,
        "neighborhood_queries": neighborhood_queries,
        "lexical_rows_scanned": lexical_rows_scanned,
        "lexical_probe_cap_per_term": lexical_probe_cap,
        "lexical_row_budget_total": lexical_budget_rows,
        "lexical_terms_skipped_due_budget": lexical_terms_skipped_due_budget,
        "raw_sample_is_query_free": True,
        "recent_tail_capped": recent_tail_capped,
        "lexical_probes_capped": lexical_probes_capped,
        "lexical_probes_cover_full_synced_time_range": not bool(since or until),
        "lexical_search_indexed": False,
        "uncaptured_or_unmatched_older_work_can_be_missed": True,
        "keywords_searched": keywords_searched,
        "all_matching_history_found": False,
    })
    # Sampled candidate adjacency is never proof of a capture outage even
    # if none of the individual retrieval calls reached its row limit.
    coverage["capture_gaps"] = _capture_gaps(list(rows_by_id.values()), sampled=True)
    result["recent_raw_evidence"] = [
        _safe_event(rows_by_id[key]) for key in recent_ids if key in rows_by_id
    ][:10]
    result["raw_evidence_is_independent_of_matches"] = True
    result["data_layer"] = "gateway_synced_privacy_hardened_evidence"
    # The initial ranking budget predates hosted raw samples and coverage.
    # Measure the complete pre-presentation payload, deduplicating citations
    # across examples and the independently returned recent sample.
    result["context_budget"] = context_budget(result, list(rows_by_id.values()))
    return result
