"""Explicit multi-window evidence acquisition and atomic packet preparation.

The browser invokes the existing authorized workflow-evidence read path. This
module freezes a human-selected plan and reconciles every planned read against
the retained exact response or explicit failure declaration. It does not read
a store, infer representative coverage, authenticate source responses or call
a model. It uses the ordinary implementation packet producer without sampling.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re

from . import ai_implementation_review as contract
from . import ai_implementation_packet as packets

PLAN = "openworkgraph.implementation-evidence-collection-plan.v1"
REPORT = "openworkgraph.implementation-evidence-collection-report.v1"
RESULT = "openworkgraph.implementation-evidence-collection-result.v1"
MAX_WINDOWS = 8
MAX_RUNS = 12
MAX_SOURCE = 2 * 1024 * 1024
MAX_BYTES = 8 * 1024 * 1024
MAX_REPORT = 2 * 1024 * 1024
MAX_DURATION = timedelta(days=7)
MAX_EVENTS = 100
SOURCE_LIMIT = 25000
BUDGETS = (131072, 524288, 2097152, 8388608)
WINDOW_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z")
UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z\Z")
HEX = re.compile(r"[a-f0-9]{64}\Z")
PURPOSES = ("routine_examples", "exception_examples", "cross_app_handoff_examples",
            "different_actor_examples", "reference_examples", "uncertain_examples", "other")
ACTORS = ("human", "agent", "unknown", "any")
STATES = ("not_attempted", "retrieved", "request_refused", "network_error",
          "response_too_large", "invalid_response", "cancelled")
PLAN_FIELDS = {"scope_label", "selection_note", "windows"}
WINDOW_FIELDS = {"window_id", "since", "until", "purpose", "expected_actor", "execution_ids", "selection_note"}
READ_FIELDS = {"window_id", "state", "source_json", "failure_note"}
SELECT_FIELDS = {"included_window_ids", "omission_note", "confirm_omissions_reviewed", "confirm_actor_mismatches_reviewed",
                 "confirm_repeated_references_reviewed", "max_packet_bytes"}
FLAGS = {
    "source_authenticity_verified": False, "actual_business_case_identity_verified": False,
    "actual_population_completeness_verified": False, "representative_sample_verified": False,
    "cross_bundle_membership_verified": False, "actual_actor_identity_verified": False,
    "actual_cross_actor_handoff_verified": False, "actual_tenant_or_team_coverage_verified": False,
    "semantic_correctness_verified": False, "execution_authorized": False, "deployment_verified": False,
    "company_approval_granted": False, "external_model_invoked": False,
    "external_sharing_authorized": False, "portfolio_written": False, "knowledge_written": False,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(value, fields, label):
    require(isinstance(value, dict) and set(value) == set(fields), f"Invalid exact {label} fields")


def bounded_text(value, label, maximum=1000, required=True):
    require(isinstance(value, str) and len(value) <= maximum and (not required or value.strip()),
            f"Invalid {label}")
    require(not any((ord(c) < 32 and c not in "\n\t") or 0xD800 <= ord(c) <= 0xDFFF for c in value),
            f"Invalid {label} control character")
    return value


def pin(value):
    require(isinstance(value, str) and HEX.fullmatch(value), "Invalid independently retained digest")
    return value


def window_id(value):
    require(isinstance(value, str) and WINDOW_ID.fullmatch(value), "Use an opaque bounded window ID")
    return value


def utc(value):
    require(isinstance(value, str) and UTC.fullmatch(value), "Use exact UTC ISO timestamps with milliseconds")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(parsed.tzinfo == timezone.utc and parsed.isoformat(timespec="milliseconds").replace("+00:00", "Z") == value,
            "Invalid canonical UTC timestamp")
    return parsed


def execution_ids(values):
    require(isinstance(values, list) and 1 <= len(values) <= MAX_RUNS and
            all(isinstance(v, str) and contract.ID.fullmatch(v) for v in values) and
            len(set(values)) == len(values), "Select one to twelve distinct exact execution IDs per window")
    return values[:]


def normalize_window(value):
    exact(value, WINDOW_FIELDS, "collection window")
    since, until = utc(value["since"]), utc(value["until"])
    require(timedelta(0) < until - since <= MAX_DURATION, "Choose a positive window of at most seven days")
    require(isinstance(value["purpose"], str) and value["purpose"] in PURPOSES and
            isinstance(value["expected_actor"], str) and value["expected_actor"] in ACTORS,
            "Invalid declared sample purpose or actor expectation")
    return {
        "window_id": window_id(value["window_id"]), "since": value["since"], "until": value["until"],
        "purpose": value["purpose"], "expected_actor": value["expected_actor"],
        "execution_ids": execution_ids(value["execution_ids"]),
        "selection_note": bounded_text(value["selection_note"], "window selection note"),
    }


def seal(format_name, body, field, maximum=MAX_REPORT):
    result = {"format": format_name, **body}
    result[field] = contract._digest(result)
    require(len(contract._json(result)) <= maximum, "Collection artifact exceeds local byte budget")
    return result


def freeze(spec, confirmed):
    require(confirmed is True, "Explicit collection plan confirmation required")
    exact(spec, PLAN_FIELDS, "collection plan")
    require(isinstance(spec["windows"], list) and 1 <= len(spec["windows"]) <= MAX_WINDOWS,
            "Select one to eight planned work windows")
    windows = [normalize_window(row) for row in spec["windows"]]
    require(len({w["window_id"] for w in windows}) == len(windows), "Duplicate window identity")
    # Identical requests are not different evidence. Overlapping periods and
    # repeated IDs remain legitimate explicit selections and are reported.
    requests = {(w["since"], w["until"], tuple(sorted(w["execution_ids"]))) for w in windows}
    require(len(requests) == len(windows), "Repeated identical retrieval request; retain one window")
    overlaps = []
    for i, a in enumerate(windows):
        for b in windows[i+1:]:
            repeated = sorted(set(a["execution_ids"]) & set(b["execution_ids"]))
            time_overlap = max(a["since"], b["since"]) < min(a["until"], b["until"])
            if repeated or time_overlap:
                overlaps.append({"left_window_id": a["window_id"], "right_window_id": b["window_id"],
                                 "declared_time_windows_overlap": time_overlap,
                                 "repeated_requested_execution_ids": repeated})
    return seal(PLAN, {
        "scope_label": bounded_text(spec["scope_label"], "collection scope", 240),
        "selection_note": bounded_text(spec["selection_note"], "collection selection rationale", 2000),
        "windows": windows, "window_count": len(windows),
        "requested_execution_occurrence_count": sum(len(w["execution_ids"]) for w in windows),
        "distinct_requested_execution_id_count": len({x for w in windows for x in w["execution_ids"]}),
        "requested_overlaps": overlaps,
        "max_events_per_run": MAX_EVENTS, "source_event_limit": SOURCE_LIMIT,
        "max_original_source_bytes": MAX_SOURCE, "max_total_original_source_bytes": MAX_BYTES,
        "selection_purposes_are_human_declarations": True,
        "no_collection_performed_by_plan": True, **FLAGS,
    }, "plan_sha256")


def require_plan(plan, expected):
    pin(expected)
    require(isinstance(plan, dict) and plan.get("format") == PLAN and plan.get("plan_sha256") == expected,
            "Wrong retained collection plan")
    rebuilt = freeze({k: plan[k] for k in PLAN_FIELDS}, True)
    require(contract._json(rebuilt) == contract._json(plan), "Original collection plan changed")
    return rebuilt


def same_ids(values, expected, label):
    require(isinstance(values, list) and len(values) == len(expected) and
            all(isinstance(v, str) for v in values) and set(values) == set(expected),
            f"Returned {label} differs from exact requested executions")


def decode_source(raw):
    import json
    require(isinstance(raw, str) and 0 < len(raw.encode("utf-8")) <= MAX_SOURCE,
            "Original response exceeds individual source budget")
    value = json.loads(raw, object_pairs_hook=contract._unique_object)
    contract._json(value)
    return value


def inspect_source(raw, window):
    """Check exact explicit selection against the existing evidence contract.

    The response's origin and producer-reported membership are not authenticated
    by this local replay. Every exact original byte is retained outside the report.
    """
    value = decode_source(raw)
    require(isinstance(value, dict) and value.get("format") == contract.SOURCE and
            value.get("canonical_evidence_included") is True, "Expected original canonical workflow evidence")
    selector, provenance = value.get("selector"), value.get("provenance")
    require(isinstance(selector, dict) and isinstance(provenance, dict), "Missing explicit selection provenance")
    expected = window["execution_ids"]
    require(selector.get("selection_mode") == "explicit_executions" and
            selector.get("family_selection_is_ground_truth") is False and
            type(selector.get("selected_execution_count")) is int and selector["selected_execution_count"] == len(expected),
            "Returned evidence is not the exact explicit execution selection")
    require(provenance.get("source") == "canonical_local_event_store" and
            provenance.get("requested_window") == {"since": window["since"], "until": window["until"]} and
            type(provenance.get("source_limit_reached")) is bool, "Returned evidence window or coverage differs")
    same_ids(selector.get("execution_ids"), expected, "selector")
    same_ids(provenance.get("selected_execution_ids"), expected, "provenance")
    # The ordinary producer checks canonical/summary identity, coverage,
    # membership, duplicates, exact selected fields, and canonical digest.
    packet = contract.prepare([value])
    summaries = {r["execution_id"]: r for r in value["executions"]}
    same_ids(list(summaries), expected, "summary inventory")
    same_ids([r["execution_id"] for r in value["canonical_evidence"]], expected, "canonical inventory")
    rows = []
    for run in value["canonical_evidence"]:
        eid = run["execution_id"]
        require(len(run["events"]) <= MAX_EVENTS, "Returned execution exceeds exact request event budget")
        original_actor = summaries[eid].get("actor_kind")
        actor = original_actor if isinstance(original_actor, str) and original_actor in ("human", "agent") else "unknown"
        events = []
        for event in run["events"]:
            payload = {k: event[k] for k in ("observed_at", "source", "app", "window_title", "event_type", "duration_seconds", "metadata") if k in event}
            events.append({"event_ref": event["event_ref"], "selected_payload_sha256": contract._digest(payload)})
        rows.append({"execution_id": eid, "reported_actor": actor,
                     "expected_actor_matches_report": None if window["expected_actor"] == "any" else actor == window["expected_actor"],
                     "observed_event_count": run["observed_event_count"], "returned_event_count": len(events),
                     "events_truncated": run["events_truncated"],
                     "producer_reported_membership_verified": run.get("event_membership_verified") is True,
                     "events": events})
    return value, {
        "original_source_utf8_bytes": len(raw.encode("utf-8")),
        "original_source_raw_sha256": sha256(raw.encode("utf-8")).hexdigest(),
        "original_source_canonical_sha256": packet["bundles"][0]["source_sha256"],
        "selected_execution_occurrence_count": len(rows),
        "selected_event_occurrence_count": packet["event_count"],
        "source_limit_reached": provenance["source_limit_reached"],
        "coverage_gap_counts": {k: sum(g["kind"] == k for g in packet["coverage_gaps"]) for k in
                                ("source_limit_reached", "truncated_execution", "empty_execution", "unverified_membership")},
        "reported_actor_counts": {k: sum(x["reported_actor"] == k for x in rows) for k in ("human", "agent", "unknown")},
        "actor_mismatch_occurrence_count": sum(x["expected_actor_matches_report"] is False for x in rows),
        "execution_rows": rows,
    }


def inspect_reads(plan, reads):
    require(isinstance(reads, list) and len(reads) == len(plan["windows"]), "Retain every frozen read disposition")
    by = {}
    for value in reads:
        exact(value, READ_FIELDS, "collection read disposition")
        key = window_id(value["window_id"])
        require(key not in by, "Duplicate collection read disposition")
        by[key] = value
    require(set(by) == {w["window_id"] for w in plan["windows"]}, "Read disposition population differs")
    all_sources, rows, raw_bytes = {}, [], 0
    for w in plan["windows"]:
        value = by[w["window_id"]]
        state = value["state"]
        require(isinstance(state, str) and state in STATES, "Invalid declared read state")
        if state == "retrieved":
            require(value["failure_note"] is None, "Successful read cannot have a failure note")
            original, info = inspect_source(value["source_json"], w)
            raw_bytes += info["original_source_utf8_bytes"]
            require(raw_bytes <= MAX_BYTES, "Original evidence selection exceeds local aggregate budget")
            all_sources[w["window_id"]] = (original, value["source_json"])
        else:
            require(value["source_json"] is None, "Unsuccessful read cannot contain a retained source")
            bounded_text(value["failure_note"], "declared missing-read explanation")
            info = None
        rows.append({"window_id": w["window_id"], "state": state,
                     "declared_failure_note": value["failure_note"], "purpose": w["purpose"],
                     "expected_actor": w["expected_actor"], "requested_execution_occurrence_count": len(w["execution_ids"]),
                     "retained_source": info})
    return all_sources, rows


def overlaps(rows):
    runs = defaultdict(list)
    events = defaultdict(list)
    canonical = defaultdict(list)
    for row in rows:
        source = row["retained_source"]
        if source is None:
            continue
        key = row["window_id"]
        canonical[source["original_source_canonical_sha256"]].append(key)
        for run in source["execution_rows"]:
            eid = run["execution_id"]
            runs[eid].append({"window_id": key, "reported_actor": run["reported_actor"]})
            for event in run["events"]:
                events[(eid, event["event_ref"])].append({"window_id": key, "selected_payload_sha256": event["selected_payload_sha256"]})
    repeated_runs = [{"execution_id": k, "occurrences": v} for k, v in sorted(runs.items()) if len(v) > 1]
    repeated_events = []
    for (eid, ref), values in sorted(events.items()):
        if len(values) < 2:
            continue
        repeated_events.append({
            "execution_id": eid, "event_ref": ref, "occurrences": values,
            "reported_payload_state": "same_selected_payload" if len({v["selected_payload_sha256"] for v in values}) == 1
            else "different_selected_payload",
        })
    return {
        "distinct_reported_execution_ids": len(runs),
        "distinct_reported_run_event_reference_pairs": len(events),
        "repeated_execution_reference_groups": repeated_runs, "repeated_run_event_reference_groups": repeated_events,
        "repeated_canonical_source_groups": [{"source_sha256": k, "window_ids": v}
                                             for k, v in sorted(canonical.items()) if len(v) > 1],
        "repeated_references_are_not_verified_same_work": True,
        "duplicate_occurrences_not_silently_removed": True,
    }


def counts(rows):
    present = [r["retained_source"] for r in rows if r["retained_source"] is not None]
    return {
        "window_count": len(rows),
        "state_counts": {k: sum(r["state"] == k for r in rows) for k in STATES},
        "requested_execution_occurrence_count": sum(r["requested_execution_occurrence_count"] for r in rows),
        "retained_execution_occurrence_count": sum(x["selected_execution_occurrence_count"] for x in present),
        "retained_event_occurrence_count": sum(x["selected_event_occurrence_count"] for x in present),
        "retained_original_utf8_bytes": sum(x["original_source_utf8_bytes"] for x in present),
        "actor_mismatch_occurrence_count": sum(x["actor_mismatch_occurrence_count"] for x in present),
        "coverage_gap_counts": {k: sum(x["coverage_gap_counts"][k] for x in present) for k in
                                ("source_limit_reached", "truncated_execution", "empty_execution", "unverified_membership")},
        "reported_actor_counts": {k: sum(x["reported_actor_counts"][k] for x in present) for k in ("human", "agent", "unknown")},
        "declared_purpose_counts": {k: sum(r["purpose"] == k for r in rows) for k in PURPOSES},
    }


def report(plan, expected, reads):
    p = require_plan(plan, expected)
    _, rows = inspect_reads(p, reads)
    return seal(REPORT, {
        "plan_sha256": expected, "window_rows": rows, "all_planned_reads_have_disposition": True,
        "collection_scope": p["scope_label"], "counts": counts(rows), "overlap": overlaps(rows),
        "missing_or_refused_read_is_not_absent_work": True,
        "raw_observed_payloads_in_report": False, "report_is_not_atomic_store_snapshot": True,
        "human_review_required": True, **FLAGS,
    }, "report_sha256")


def prepare(plan, expected, reads, expected_report, spec, confirmed):
    require(confirmed is True, "Explicit exact selected packet preparation required")
    pin(expected_report)
    p = require_plan(plan, expected)
    all_sources, rows = inspect_reads(p, reads)
    original_report = report(p, expected, reads)
    require(original_report["report_sha256"] == expected_report, "Original collection inspection changed")
    exact(spec, SELECT_FIELDS, "selected collection packet")
    included = spec["included_window_ids"]
    require(isinstance(included, list) and 1 <= len(included) <= MAX_WINDOWS and
            all(isinstance(v, str) and v in all_sources for v in included) and len(set(included)) == len(included),
            "Select distinct successfully retrieved windows")
    # Packet order must be the frozen plan order, not accidental response timing.
    require(included == [r["window_id"] for r in rows if r["window_id"] in set(included)],
            "Retain selected windows in frozen plan order")
    excluded = [r for r in rows if r["window_id"] not in set(included)]
    omission_note = bounded_text(spec["omission_note"], "selected scope omission note", 2000, required=bool(excluded))
    for k in ("confirm_omissions_reviewed", "confirm_actor_mismatches_reviewed", "confirm_repeated_references_reviewed"):
        require(type(spec[k]) is bool, "Explicit review confirmation fields required")
    require(not excluded or spec["confirm_omissions_reviewed"] is True,
            "Explicitly review every excluded or unsuccessful planned window")
    selected = [r for r in rows if r["window_id"] in set(included)]
    summary, overlap = counts(selected), overlaps(selected)
    require(not summary["actor_mismatch_occurrence_count"] or spec["confirm_actor_mismatches_reviewed"] is True,
            "Review selected actor expectation mismatches")
    require(not overlap["repeated_canonical_source_groups"], "Identical canonical sources cannot share one ordinary packet; explicitly exclude a duplicate")
    require(not (overlap["repeated_execution_reference_groups"] or overlap["repeated_run_event_reference_groups"])
            or spec["confirm_repeated_references_reviewed"] is True, "Review selected repeated references before packet preparation")
    max_bytes = spec["max_packet_bytes"]
    require(type(max_bytes) is int and max_bytes in BUDGETS, "Choose an ordinary packet byte budget")
    sources = [all_sources[k][0] for k in included]
    preview = packets.preview(sources, max_bytes)
    require(preview["event_count"] == summary["retained_event_occurrence_count"] and
            preview["coverage_gap_count"] == sum(summary["coverage_gap_counts"].values()) and
            preview["source_count"] == len(included), "Ordinary packet selected occurrence denominator differs")
    packet = contract.prepare(sources, max_bytes=max_bytes)
    lineage = []
    for k, b, row in zip(included, packet["bundles"], selected):
        source = row["retained_source"]
        require(b["source_sha256"] == source["original_source_canonical_sha256"], "Selected source order changed")
        lineage.append({"window_id": k, "packet_bundle_ref": b["ref"], "original_source_raw_sha256": source["original_source_raw_sha256"],
                        "original_source_canonical_sha256": b["source_sha256"]})
    receipt = seal(RESULT, {
        "plan_sha256": expected, "report_sha256": expected_report, "packet_sha256": preview["packet_sha256"],
        "max_packet_bytes": max_bytes, "included_window_ids": included, "included_source_lineage": lineage,
        "excluded_window_rows": [{"window_id": r["window_id"], "state": r["state"], "purpose": r["purpose"],
                                  "requested_execution_occurrence_count": r["requested_execution_occurrence_count"]} for r in excluded],
        "omission_note": omission_note, "omissions_reviewed_declared": spec["confirm_omissions_reviewed"],
        "actor_mismatches_reviewed_declared": spec["confirm_actor_mismatches_reviewed"],
        "repeated_references_reviewed_declared": spec["confirm_repeated_references_reviewed"],
        "selected_counts": summary, "selected_overlap": overlap,
        "all_planned_windows_included": not excluded,
        "all_selected_canonical_event_occurrences_preserved": True,
        "no_silent_sampling_performed": True, "ordinary_proposal_review_required": True,
        "human_review_required": True, **FLAGS,
    }, "selection_sha256")
    return receipt, preview
