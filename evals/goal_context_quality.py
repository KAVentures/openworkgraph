"""Deterministic goal-context quality vs cost benchmark against unrestricted raw retrieval.

Run with: python -m evals.goal_context_quality

Each synthetic scenario labels which raw events are relevant to the goal and which are exceptions
(rejections, failures, escalations). Three retrieval policies are scored on the same rows:

- ``raw``: hand the model every raw row, core fields only (the unrestricted baseline, recall 1 by construction).
- ``raw_all_fields``: every raw row with every field, metadata included (what unfiltered rich traces cost).
- ``goal_context``: only the events cited in ``build_goal_context`` examples.
- ``goal_context_paged_until_no_more``: repeat the call with ``seen_event_ids`` while ``more_examples.has_more``.
- ``goal_context_with_exception_drilldown``: the cited events plus the rows that
  ``context_budget`` lists as omitted exception-like rows (what a client gets by following that list).

Metrics are recall of relevant events, recall of exceptions, precision of the returned set, and the
compact-JSON bytes and labelled token estimate of what each policy hands the model. The fixtures are
synthetic: the scores measure this ranking policy on these fixtures, not semantic correctness or how a
real ChatGPT/Claude client behaves.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from gateway.goal_context import CHARS_PER_TOKEN_ESTIMATE, _iso, build_goal_context

_BASE = datetime(2026, 9, 30, 12, 0, tzinfo=timezone.utc)
_MINIMAL = ("event_id", "observed_at", "app", "event_type", "window_title")


def _event(event_id: str, title: str, minute: int, *, app: str = "Google Chrome",
           session_id: str = "s1") -> dict[str, Any]:
    return {"event_id": event_id, "observed_at": (_BASE + timedelta(minutes=minute)).isoformat(),
            "app": app, "event_type": "screen_click", "window_title": title,
            "session_id": session_id,
            # Typical structural capture metadata, so the all-fields baseline is not artificially small.
            "metadata": {"page_host": "app.example.com", "target": {"role": "button", "label": "Open"},
                         "capture": {"source": "browser", "sensor": "extension", "schema": 3}}}


def _noise(prefix: str, count: int, start: int) -> list[dict[str, Any]]:
    topics = ("Sports scores", "Weather forecast", "Music playlist", "News headlines", "Recipe ideas")
    return [_event(f"{prefix}{i}", f"{topics[i % len(topics)]} {i}", start + i, session_id=f"n{i % 4}")
            for i in range(count)]


def scenarios() -> list[dict[str, Any]]:
    """Synthetic labelled scenarios: goal, rows, relevant ids and exception ids."""
    quotation = [
        _event("q1", "Customer quotation preparation - Excel", 1, app="Microsoft Excel"),
        _event("q2", "Salesforce opportunity Acme quotation", 2),
        _event("q3", "Quotation approval request - Outlook", 3, app="Microsoft Outlook"),
        _event("q4", "Quotation rejected by approver - Outlook", 40, app="Microsoft Outlook", session_id="s2"),
        _event("q5", "Revised customer quotation - Excel", 42, app="Microsoft Excel", session_id="s2"),
        # No goal terms: ranking alone misses it; the omitted-exception list is what surfaces it.
        _event("q6", "Upload failed - Drive", 75, session_id="s3"),
    ]
    invoice = [
        _event("i1", "Supplier invoice inbox - Outlook", 1, app="Microsoft Outlook"),
        _event("i2", "Invoice matching purchase order - SAP", 2, app="SAP GUI"),
        _event("i3", "Invoice approval - SAP", 3, app="SAP GUI"),
        _event("i4", "Invoice mismatch escalated to procurement", 30, session_id="s2"),
        _event("i5", "Payment failed - bank portal", 80, session_id="s3"),
    ]
    onboarding = [
        _event("o1", "New hire onboarding checklist - Notion", 1),
        _event("o2", "Onboarding laptop request - ServiceNow", 2),
        _event("o3", "Onboarding account provisioning - Okta", 3),
        _event("o4", "Onboarding access request denied - Okta", 20, session_id="s2"),
    ]
    dominant = [_event(f"d{i}", "Prepare customer quotation - Excel", 15 * i, app="Microsoft Excel",
                       session_id="busy") for i in range(6)]
    dominant += [_event("e1", "Customer quotation - Salesforce", 200, session_id="crm"),
                 _event("e2", "Customer quotation - Outlook", 260, app="Microsoft Outlook", session_id="mail")]
    return [
        {"name": "one_busy_session", "goal": "Prepare a customer quotation",
         "rows": dominant + _noise("dn", 80, 400),
         "relevant": {r["event_id"] for r in dominant}, "exceptions": set(),
         "relevant_sessions": {"busy", "crm", "mail"}},
        {"name": "customer_quotation", "goal": "Prepare a customer quotation",
         "rows": quotation + _noise("qn", 60, 100),
         "relevant": {r["event_id"] for r in quotation}, "exceptions": {"q4", "q6"}},
        {"name": "supplier_invoice", "goal": "Process a supplier invoice",
         "rows": invoice + _noise("in", 120, 100),
         "relevant": {r["event_id"] for r in invoice}, "exceptions": {"i4", "i5"}},
        {"name": "employee_onboarding", "goal": "Onboard a new employee",
         "rows": onboarding + _noise("on", 200, 100),
         "relevant": {r["event_id"] for r in onboarding}, "exceptions": {"o4"}},
    ]


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"))


def _score(returned: set[str], relevant: set[str], exceptions: set[str], payload_bytes: int,
           sessions: dict[str, str] | None = None) -> dict[str, Any]:
    hits = returned & relevant
    relevant_sessions = {sessions[i] for i in relevant if i in sessions} if sessions else set()
    return {
        "relevant_session_coverage": (round(len({sessions[i] for i in hits if i in sessions}) / len(relevant_sessions), 4)
                                      if relevant_sessions else None),
        "relevant_rows_without_session_id": sum(1 for i in relevant if not sessions or i not in sessions),
        "returned_rows": len(returned),
        "relevant_recall": round(len(hits) / len(relevant), 4) if relevant else None,
        "exception_recall": round(len(returned & exceptions) / len(exceptions), 4) if exceptions else None,
        "precision": round(len(hits) / len(returned), 4) if returned else None,
        "payload_bytes": payload_bytes,
        "estimated_tokens": -(-payload_bytes // CHARS_PER_TOKEN_ESTIMATE),
    }


def score_scenario(scenario: dict[str, Any], *, max_examples: int = 4) -> dict[str, Any]:
    rows = scenario["rows"]
    relevant, exceptions = set(scenario["relevant"]), set(scenario["exceptions"])
    raw_payload = [{key: row.get(key) for key in _MINIMAL} for row in rows]
    result = build_goal_context(scenario["goal"], rows, max_examples=max_examples)
    budget = result["context_budget"]
    # The client receives the entire response, including coverage and budget
    # metadata. Excluding these fields understates the real context cost.
    answer = result
    cited = {str(e["event_id"]) for ex in result["examples"] for e in ex["events"] if e.get("event_id")}
    omitted = [row for row in budget["omitted_exception_like_rows"] if row.get("event_id")]
    drilled = cited | {str(row["event_id"]) for row in omitted}
    drill_payload = [{key: row.get(key) for key in _MINIMAL} for row in rows if row["event_id"] in drilled - cited]
    paged_ids: set[str] = set()
    paged_bytes, calls, page = 0, 0, result
    while True:
        calls += 1
        paged_bytes += _size(page)
        paged_ids |= {str(e["event_id"]) for ex in page["examples"] for e in ex["events"] if e.get("event_id")}
        if not page["more_examples"]["has_more"] or calls >= 10:
            break
        page = build_goal_context(scenario["goal"], rows, max_examples=max_examples, seen_event_ids=sorted(paged_ids))
    sessions = {str(r["event_id"]): str(r["session_id"]) for r in rows if r.get("session_id")}
    policies = {
        "raw": _score({r["event_id"] for r in rows}, relevant, exceptions, _size(raw_payload), sessions),
        # Every field of every row (metadata included): what a client pays when it pulls rich traces unfiltered.
        "raw_all_fields": _score({r["event_id"] for r in rows}, relevant, exceptions, _size(rows), sessions),
        "goal_context": _score(cited, relevant, exceptions, _size(answer), sessions),
        "goal_context_with_exception_drilldown": _score(
            drilled, relevant, exceptions, _size(answer) + _size(drill_payload), sessions),
        "goal_context_paged_until_no_more": {
            **_score(paged_ids, relevant, exceptions, paged_bytes, sessions), "calls": calls,
            "traversal_complete": not page["more_examples"]["has_more"],
            "call_limit": 10,
        },
    }
    raw_bytes = policies["raw"]["payload_bytes"]
    rich_bytes = policies["raw_all_fields"]["payload_bytes"]
    for policy in policies.values():
        policy["bytes_vs_raw"] = round(policy["payload_bytes"] / raw_bytes, 4) if raw_bytes else None
        policy["bytes_vs_raw_all_fields"] = round(policy["payload_bytes"] / rich_bytes, 4) if rich_bytes else None
    return {"scenario": scenario["name"], "raw_rows": len(rows), "relevant_rows": len(relevant),
            "exception_rows": len(exceptions), "omitted_list_truncated": budget["omitted_exception_like_rows_truncated"],
            "baseline_scope": "supplied_rows_only_not_verified_complete_history",
            "declared_input_page_coverage": scenario.get("input_page_coverage"),
            "policies": policies}


def load_labelled_scenarios(path: str) -> list[dict[str, Any]]:
    """Read owner-labelled scenarios: a JSON list of {name, goal, rows, relevant, exceptions[, relevant_sessions]}
    where rows are exported trace rows (event_id, observed_at, app, event_type, window_title, session_id) and
    relevant/exceptions are event ids the owner marked. Unknown ids are an error, not a silent zero."""
    with open(path, encoding="utf-8") as handle:
        raw = json.load(handle)
    if not isinstance(raw, list) or not raw:
        raise ValueError("labels file must be a non-empty JSON list of scenarios")
    loaded = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("each scenario must be an object")
        rows = item.get("rows")
        if not isinstance(rows, list) or not rows or any(
            not isinstance(row, dict) or not isinstance(row.get("event_id"), str)
            or not row["event_id"] or _iso(row.get("observed_at")) is None for row in rows
        ):
            raise ValueError(f"scenario {item.get('name')!r} requires rows with string event IDs and timezone-aware timestamps")
        ids = {r["event_id"] for r in rows}
        if len(ids) != len(rows):
            raise ValueError(f"scenario {item.get('name')!r} has duplicate event IDs")
        labels = [item.get("relevant"), item.get("exceptions", [])]
        if any(not isinstance(group, list) or any(not isinstance(value, str) or not value for value in group)
               for group in labels):
            raise ValueError(f"scenario {item.get('name')!r} labels must be lists of event IDs")
        relevant, exceptions = map(set, labels)
        if not relevant:
            raise ValueError(f"scenario {item.get('name')!r} marks no relevant events")
        if (relevant | exceptions) - ids:
            raise ValueError(f"scenario {item.get('name')!r} labels ids not in its rows")
        goal = item.get("goal")
        if not isinstance(goal, str) or not 4 <= len(goal.strip()) <= 500:
            raise ValueError(f"scenario {item.get('name')!r} needs a goal of 4 to 500 characters")
        loaded.append({"name": str(item.get("name") or f"scenario_{len(loaded) + 1}"), "goal": goal,
                       "rows": rows, "relevant": relevant, "exceptions": exceptions,
                       "input_page_coverage": item.get("input_page_coverage")})
    return loaded


def run_benchmark(labelled: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    results = [score_scenario(s) for s in (labelled if labelled is not None else scenarios())]
    summary: dict[str, dict[str, float | None]] = {}
    for name in results[0]["policies"]:
        def mean(key: str) -> float | None:
            values = [r["policies"][name][key] for r in results if r["policies"][name][key] is not None]
            return round(sum(values) / len(values), 4) if values else None
        summary[name] = {key: mean(key) for key in ("relevant_recall", "exception_recall", "precision",
                                                       "relevant_session_coverage", "bytes_vs_raw", "bytes_vs_raw_all_fields")}
    return {
        "benchmark": "goal_context_quality_vs_raw",
        "synthetic_fixtures_only": labelled is None,
        "owner_labelled": labelled is not None,
        "token_estimate_method": f"utf8_bytes_of_compact_json / {CHARS_PER_TOKEN_ESTIMATE}",
        "scenarios": results,
        "mean_by_policy": summary,
        "not_measured": ["semantic correctness of answers", "real client tool-following behaviour",
                         "production latency"] + (["real customer data"] if labelled is None else
                                                  ["labels beyond the owner's own marking"]),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Goal-context quality vs cost against raw retrieval")
    parser.add_argument("--labels", help="owner-labelled scenarios JSON (default: bundled synthetic fixtures)")
    args = parser.parse_args()
    print(json.dumps(run_benchmark(load_labelled_scenarios(args.labels) if args.labels else None), indent=2))
