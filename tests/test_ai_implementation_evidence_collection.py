"""Multi-window sample inventory and ordinary packet selection regression tests."""
import copy
import itertools
import json
from hashlib import sha256

import pytest

from shared import ai_implementation_evidence_collection as c
from shared import ai_implementation_review as contract
from test_ai_implementation_review import source


def window(name="routine", start="2026-11-20T10:00:00.000Z", end="2026-11-20T12:00:00.000Z",
           ids=None, purpose="routine_examples", actor="human"):
    return {"window_id": name, "since": start, "until": end, "purpose": purpose, "expected_actor": actor,
            "execution_ids": ["execution:"+"a"*16] if ids is None else ids, "selection_note": "Explicit selected work"}


def plan(*windows):
    return c.freeze({"scope_label": "Department sample", "selection_note": "Routine and exception examples; not a census",
                     "windows": list(windows)}, True)


def raw(w, *, title="Private observed invoice", actor="human", truncated=False, empty=False, limited=False,
        duration=1, member=True, other=False):
    a = source(truncated)
    a["selector"] = {"selection_mode": "explicit_executions", "family_selection_is_ground_truth": False,
                     "execution_ids": list(w["execution_ids"]), "selected_execution_count": len(w["execution_ids"])}
    a["provenance"].update({"source": "canonical_local_event_store",
        "requested_window": {"since": w["since"], "until": w["until"]},
        "selected_execution_ids": list(w["execution_ids"]), "source_limit_reached": limited})
    template_run = a["canonical_evidence"][0]
    template_summary = a["executions"][0]
    a["executions"] = []
    a["canonical_evidence"] = []
    for i, eid in enumerate(w["execution_ids"]):
        summary = {**template_summary, "execution_id": eid, "actor_kind": actor}
        run = copy.deepcopy(template_run)
        run["execution_id"] = eid
        run["event_membership_verified"] = member
        if empty:
            run.update(events=[], observed_event_count=0, returned_event_count=0, events_truncated=False)
        else:
            run["events"][0]["window_title"] = title
            run["events"][0]["duration_seconds"] = duration
            if other:
                run["events"][0]["event_ref"] = "event:"+"d"*16
        a["executions"].append(summary)
        a["canonical_evidence"].append(run)
    return json.dumps(a, ensure_ascii=False, indent=2)+"\n"


def retrieved(w, **opts):
    return {"window_id": w["window_id"], "state": "retrieved", "source_json": raw(w, **opts), "failure_note": None}


def failed(w, state="not_attempted"):
    return {"window_id": w["window_id"], "state": state, "source_json": None, "failure_note": "No retained read"}


def selection(p, ids=None, **patch):
    return {"included_window_ids": [w["window_id"] for w in p["windows"]] if ids is None else ids,
            "omission_note": "", "confirm_omissions_reviewed": False, "confirm_actor_mismatches_reviewed": False,
            "confirm_repeated_references_reviewed": False, "max_packet_bytes": 524288, **patch}


def pin(value, field):
    assert contract._digest({k: v for k, v in value.items() if k != field}) == value[field]


def inspect(p, reads):
    return c.report(p, p["plan_sha256"], reads)


def prepare(p, reads, spec=None):
    report = inspect(p, reads)
    return c.prepare(p, p["plan_sha256"], reads, report["report_sha256"], selection(p) if spec is None else spec, True)


def test_freeze_explicit_windows_reports_temporal_and_reference_overlap():
    a = window()
    b = window("exception", "2026-11-20T11:00:00.000Z", "2026-11-20T13:00:00.000Z",
               purpose="exception_examples")
    d = window("handoff", "2026-11-21T11:00:00.000Z", "2026-11-21T13:00:00.000Z",
               purpose="cross_app_handoff_examples", ids=["execution:"+"c"*16])
    p = plan(a, b, d)
    assert p["requested_execution_occurrence_count"] == 3
    assert p["distinct_requested_execution_id_count"] == 2
    assert p["requested_overlaps"] == [{"left_window_id": "routine", "right_window_id": "exception",
                                       "declared_time_windows_overlap": True,
                                       "repeated_requested_execution_ids": a["execution_ids"]}]
    assert p["no_collection_performed_by_plan"] is True
    assert all(p[k] is False for k in c.FLAGS)
    pin(p, "plan_sha256")
    assert c.require_plan(p, p["plan_sha256"]) == p


@pytest.mark.parametrize("patch", [
    {"window_id": "bad id"}, {"since": "2026-02-30T00:00:00.000Z"},
    {"since": "2026-11-20T12:00:00.000Z"}, {"until": "2026-11-29T12:00:00.000Z"},
    {"since": "2026-11-20T10:00:00Z"}, {"execution_ids": []},
    {"execution_ids": ["execution:"+"a"*16]*2}, {"execution_ids": ["invalid"]},
    {"expected_actor": "employee-1"}, {"purpose": "verified_handoff"}, {"selection_note": ""},
    {"execution_authorized": True},
])
def test_bad_plan_windows_refused(patch):
    with pytest.raises(ValueError):
        plan({**window(), **patch})


def test_repeated_identical_request_refused_even_different_label_and_order():
    ids = ["execution:"+"a"*16, "execution:"+"b"*16]
    with pytest.raises(ValueError, match="Repeated identical"):
        plan(window(ids=ids), window("second", ids=list(reversed(ids)), purpose="exception_examples"))
    with pytest.raises(ValueError, match="Duplicate window"):
        plan(window(), window(start="2026-11-20T09:00:00.000Z"))
    p = plan(window())
    changed = copy.deepcopy(p)
    changed["execution_authorized"] = True
    changed.pop("plan_sha256")
    changed["plan_sha256"] = contract._digest(changed)
    with pytest.raises(ValueError):
        c.require_plan(changed, changed["plan_sha256"])


def test_inspect_preserves_exact_raw_and_canonical_digest_without_raw_payload():
    a = window()
    p = plan(a)
    d = retrieved(a, duration=1.0, truncated=True, member=False, limited=True)
    r = inspect(p, [d])
    s = r["window_rows"][0]["retained_source"]
    assert s["original_source_raw_sha256"] == sha256(d["source_json"].encode()).hexdigest()
    assert s["original_source_canonical_sha256"] == contract._digest(json.loads(d["source_json"]))
    assert s["original_source_utf8_bytes"] == len(d["source_json"].encode())
    assert r["counts"]["coverage_gap_counts"] == {"source_limit_reached": 1, "truncated_execution": 1,
                                                 "empty_execution": 0, "unverified_membership": 1}
    assert r["counts"]["reported_actor_counts"] == {"human": 1, "agent": 0, "unknown": 0}
    assert r["counts"]["retained_event_occurrence_count"] == 1
    assert r["raw_observed_payloads_in_report"] is False
    assert "Private observed invoice" not in json.dumps(r)
    assert r["actual_population_completeness_verified"] is False
    pin(r, "report_sha256")


@pytest.mark.parametrize("state", [s for s in c.STATES if s != "retrieved"])
def test_failed_read_is_not_zero_events_or_absent_work(state):
    a = window()
    r = inspect(plan(a), [failed(a, state)])
    assert r["window_rows"][0]["retained_source"] is None
    assert r["counts"]["state_counts"][state] == 1
    assert r["counts"]["requested_execution_occurrence_count"] == 1
    assert r["counts"]["retained_execution_occurrence_count"] == 0
    assert r["missing_or_refused_read_is_not_absent_work"] is True
    assert r["counts"]["retained_event_occurrence_count"] == 0


@pytest.mark.parametrize("change", ["wrong_window", "wrong_source", "wrong_selection", "wrong_ids", "missing_run",
    "wrong_count", "duplicate_event", "nonfinite", "duplicate_key", "failed_with_source", "retrieved_with_failure",
    "duplicate_disposition", "missing_disposition", "unknown_disposition"])
def test_original_read_population_and_exact_provenance_required(change):
    a = window()
    p = plan(a)
    d = retrieved(a)
    v = json.loads(d["source_json"])
    if change == "wrong_window":
        v["provenance"]["requested_window"]["since"] = "2026-11-20T09:00:00.000Z"
    elif change == "wrong_source":
        v["provenance"]["source"] = "fabricated"
    elif change == "wrong_selection":
        v["selector"]["selection_mode"] = "derived_family_candidate"
    elif change == "wrong_ids":
        v["selector"]["execution_ids"] = ["execution:"+"c"*16]
    elif change == "missing_run":
        v["canonical_evidence"] = []
    elif change == "wrong_count":
        v["canonical_evidence"][0]["returned_event_count"] = 2
    elif change == "duplicate_event":
        run = v["canonical_evidence"][0]
        run["events"] *= 2
        run["observed_event_count"] = run["returned_event_count"] = 2
    elif change == "failed_with_source":
        d["state"] = "request_refused"
        d["failure_note"] = "Refused"
    elif change == "retrieved_with_failure":
        d["failure_note"] = "Unexpected"
    elif change == "unknown_disposition":
        d["window_id"] = "unknown"
    if change == "duplicate_key":
        d["source_json"] = '{"format":"a","format":"b"}'
    elif change == "nonfinite":
        v["canonical_evidence"][0]["events"][0]["duration_seconds"] = float("nan")
        d["source_json"] = json.dumps(v)
    else:
        d["source_json"] = json.dumps(v)
    reads = [d, d] if change == "duplicate_disposition" else [] if change == "missing_disposition" else [d]
    with pytest.raises(ValueError):
        inspect(p, reads)


def test_overlap_keeps_every_repeated_reference_and_changed_payload_occurrence():
    a = window()
    b = window("exceptions", "2026-11-20T11:00:00.000Z", "2026-11-20T13:00:00.000Z",
               purpose="exception_examples")
    p = plan(a, b)
    reads = [retrieved(a, duration=1), retrieved(b, duration=1.0)]
    r = inspect(p, reads)
    assert r["counts"]["retained_execution_occurrence_count"] == 2
    assert r["counts"]["retained_event_occurrence_count"] == 2
    overlap = r["overlap"]
    assert overlap["distinct_reported_execution_ids"] == 1
    assert overlap["distinct_reported_run_event_reference_pairs"] == 1
    assert len(overlap["repeated_execution_reference_groups"][0]["occurrences"]) == 2
    event = overlap["repeated_run_event_reference_groups"][0]
    assert event["reported_payload_state"] == "different_selected_payload"
    assert event["occurrences"][0]["selected_payload_sha256"] != event["occurrences"][1]["selected_payload_sha256"]
    assert overlap["duplicate_occurrences_not_silently_removed"] is True
    with pytest.raises(ValueError, match="repeated references"):
        prepare(p, reads)
    receipt, packet = prepare(p, reads, selection(p, confirm_repeated_references_reviewed=True))
    assert packet["event_count"] == 2
    assert receipt["all_selected_canonical_event_occurrences_preserved"] is True
    assert receipt["all_planned_windows_included"] is True
    assert len(receipt["included_source_lineage"]) == 2
    assert receipt["included_source_lineage"][0]["packet_bundle_ref"] == "b1"
    assert receipt["included_source_lineage"][1]["packet_bundle_ref"] == "b2"
    assert receipt["cross_bundle_membership_verified"] is False
    pin(receipt, "selection_sha256")


def test_partial_packet_requires_explicit_review_and_keeps_excluded_denominator():
    a = window()
    b = window("missing", "2026-11-21T10:00:00.000Z", "2026-11-21T12:00:00.000Z",
               ids=["execution:"+"c"*16], purpose="different_actor_examples")
    p = plan(a, b)
    reads = [retrieved(a), failed(b, "request_refused")]
    with pytest.raises(ValueError):
        prepare(p, reads)
    with pytest.raises(ValueError):
        prepare(p, reads, selection(p, ["routine"], omission_note="Source refused"))
    with pytest.raises(ValueError):
        prepare(p, reads, selection(p, ["routine"], confirm_omissions_reviewed=True))
    receipt, packet = prepare(p, reads, selection(p, ["routine"], omission_note="Source refused; not representative",
                                                 confirm_omissions_reviewed=True))
    assert packet["event_count"] == 1
    assert receipt["all_planned_windows_included"] is False
    assert receipt["excluded_window_rows"] == [{"window_id": "missing", "state": "request_refused",
                                                "purpose": "different_actor_examples",
                                                "requested_execution_occurrence_count": 1}]
    assert receipt["representative_sample_verified"] is False
    assert receipt["selected_counts"]["requested_execution_occurrence_count"] == 1


def test_actor_expectation_mismatch_unknown_and_any_preserved():
    a = window(actor="agent")
    b = window("any", "2026-11-21T10:00:00.000Z", "2026-11-21T12:00:00.000Z",
               ids=["execution:"+"c"*16], actor="any")
    p = plan(a, b)
    reads = [retrieved(a, actor="human"), retrieved(b, actor="external_actor", empty=True)]
    r = inspect(p, reads)
    assert r["counts"]["actor_mismatch_occurrence_count"] == 1
    assert r["counts"]["reported_actor_counts"] == {"human": 1, "agent": 0, "unknown": 1}
    assert r["window_rows"][1]["retained_source"]["execution_rows"][0]["expected_actor_matches_report"] is None
    assert r["counts"]["coverage_gap_counts"]["empty_execution"] == 1
    with pytest.raises(ValueError, match="actor expectation"):
        prepare(p, reads)
    receipt, packet = prepare(p, reads, selection(p, confirm_actor_mismatches_reviewed=True))
    assert receipt["actual_actor_identity_verified"] is False
    assert packet["event_count"] == 1


def test_reorder_refusal_independent_report_pin_and_budget():
    a = window()
    b = window("next", "2026-11-21T10:00:00.000Z", "2026-11-21T12:00:00.000Z", ids=["execution:"+"c"*16])
    p = plan(a, b)
    reads = [retrieved(a), retrieved(b)]
    r = inspect(p, reads)
    assert inspect(p, list(reversed(reads))) == r
    with pytest.raises(ValueError, match="frozen plan order"):
        prepare(p, reads, selection(p, ["next", "routine"]))
    with pytest.raises(ValueError, match="inspection changed"):
        c.prepare(p, p["plan_sha256"], reads, "0"*64, selection(p), True)
    with pytest.raises(ValueError):
        prepare(p, reads, selection(p, max_packet_bytes=1024))
    with pytest.raises(ValueError):
        c.prepare(p, p["plan_sha256"], reads, r["report_sha256"], selection(p), False)


def test_no_events_and_no_silent_packet_truncation():
    a = window()
    p = plan(a)
    with pytest.raises(ValueError, match="No canonical events"):
        prepare(p, [retrieved(a, empty=True)])
    with pytest.raises(ValueError, match="packet exceeds"):
        prepare(p, [retrieved(a, title="x"*150000)], selection(p, max_packet_bytes=131072))


def test_exhaustive_selected_window_subsets_preserve_occurrence_counts():
    windows = [window("w"+str(i), f"2026-11-{20+i}T10:00:00.000Z",
                      f"2026-11-{20+i}T12:00:00.000Z", ids=["execution:"+str(i)*16]) for i in range(3)]
    p = plan(*windows)
    reads = [retrieved(w) for w in windows]
    for n in range(1, len(windows)+1):
        for chosen in itertools.combinations([w["window_id"] for w in windows], n):
            receipt, packet = prepare(p, reads, selection(p, list(chosen), omission_note="Explicit scope",
                                                         confirm_omissions_reviewed=True))
            assert packet["event_count"] == n
            assert receipt["selected_counts"]["retained_execution_occurrence_count"] == n
            assert len(receipt["excluded_window_rows"]) == 3-n
