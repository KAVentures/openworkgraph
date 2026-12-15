"""Collection-aware authoring preserves omitted denominators and private boundaries."""
import json

import pytest

from shared import ai_implementation_collection_authoring as a
from shared import ai_implementation_evidence_collection as c
from shared import ai_implementation_review as contract
from test_ai_implementation_evidence_collection import window, plan, retrieved, failed, selection, inspect


def fixture():
    w = window("routine")
    x = window("private-excluded-exception", "2026-11-21T10:00:00.000Z", "2026-11-21T12:00:00.000Z",
               ids=["execution:"+"c"*16], purpose="exception_examples")
    y = window("private-missing-handoff", "2026-11-22T10:00:00.000Z", "2026-11-22T12:00:00.000Z",
               ids=["execution:"+"d"*16], purpose="cross_app_handoff_examples")
    p = plan(w, x, y)
    reads = [retrieved(w, title="Selected observed example", truncated=True, member=False),
             retrieved(x, title="EXCLUDED PRIVATE PAYLOAD"), failed(y, "request_refused")]
    reads[2]["failure_note"] = "PRIVATE FAILURE NOTE"
    r = inspect(p, reads)
    s = selection(p, ["routine"], omission_note="PRIVATE DECLARED OMISSION NOTE", confirm_omissions_reviewed=True)
    receipt, packet = c.prepare(p, p["plan_sha256"], reads, r["report_sha256"], s, True)
    args = p, p["plan_sha256"], reads, r["report_sha256"], s, receipt["selection_sha256"]
    return args, r, receipt, packet


def test_original_exact_packet_and_minimized_scope_no_private_excluded_values():
    args, report, receipt, packet = fixture()
    v = a.prepare(*args, {"representation": "original", "include_declared_notes": False}, confirmed=True)
    assert v["packet_json"] == packet["packet_json"]
    assert v["packet_utf8_bytes"] == len(packet["packet_json"].encode())
    assert v["packet_sha256"] == packet["packet_sha256"]
    assert v["representation_sha256"] == packet["packet_sha256"]
    assert v["original_evidence_occurrence_count"] == 1
    assert v["original_evidence_coverage_gap_count"] == 2
    assert v["instructions"].startswith(packet["instructions"])
    assert "missing" in v["instructions"]
    assert v["external_model_invoked"] is False
    assert v["original_packet_citations_required"] is True
    ctx = v["collection_context"]
    assert ctx["planned_window_count"] == 3
    assert ctx["planned_requested_execution_occurrence_count"] == 3
    assert ctx["retained_window_count_before_selection"] == 2
    assert ctx["selected_window_count"] == 1
    assert ctx["selected_retained_event_occurrence_count"] == 1
    assert ctx["selected_bundle_context"][0]["packet_bundle_ref"] == "b1"
    assert ctx["selected_bundle_context"][0]["declared_purpose"] == "routine_examples"
    omitted = ctx["omitted_scope_summary"]
    assert omitted["omitted_planned_window_count"] == 2
    assert omitted["omitted_requested_execution_occurrence_count"] == 2
    assert omitted["omitted_retrieved_window_count"] == 1
    assert omitted["omitted_unretained_window_count"] == 1
    assert omitted["omitted_retrieved_execution_occurrence_count"] == 1
    assert omitted["omitted_retrieved_event_occurrence_count"] == 1
    assert omitted["omitted_window_state_counts"]["retrieved"] == 1
    assert omitted["omitted_window_state_counts"]["request_refused"] == 1
    assert omitted["omitted_purpose_state_cells"] == [
        {"declared_purpose": "exception_examples", "read_state": "retrieved", "window_count": 1},
        {"declared_purpose": "cross_app_handoff_examples", "read_state": "request_refused", "window_count": 1},
    ]
    assert ctx["declared_notes"] is None
    text = json.dumps(v)
    for private in ("EXCLUDED PRIVATE PAYLOAD", "private-excluded-exception", "private-missing-handoff",
                    "PRIVATE FAILURE NOTE", "PRIVATE DECLARED OMISSION NOTE", "execution:"+"c"*16, "execution:"+"d"*16):
        assert private not in text
    assert all(v[k] is False and ctx[k] is False for k in c.FLAGS)
    assert contract._digest({k: x for k, x in ctx.items() if k != "context_sha256"}) == ctx["context_sha256"]
    assert contract._digest({k: x for k, x in v.items() if k != "authoring_sha256"}) == v["authoring_sha256"]


def test_explicit_declared_notes_remain_unverified_and_excluded_raw_data_absent():
    args, report, receipt, packet = fixture()
    v = a.prepare(*args, {"representation": "original", "include_declared_notes": True}, confirmed=True)
    ctx = v["collection_context"]
    assert ctx["declared_notes"]["declared_omission_explanation"] == "PRIVATE DECLARED OMISSION NOTE"
    assert ctx["declared_notes"]["declared_collection_scope_label"] == args[0]["scope_label"]
    assert ctx["declared_notes_included_by_explicit_selection"] is True
    assert ctx["selection_note_redaction_verified"] is False
    assert "PRIVATE FAILURE NOTE" not in json.dumps(v)
    assert "EXCLUDED PRIVATE PAYLOAD" not in json.dumps(v)
    assert v["external_sharing_authorized"] is False
    default = a.prepare(*args, {"representation": "original", "include_declared_notes": False}, confirmed=True)
    assert default["authoring_sha256"] != v["authoring_sha256"]


@pytest.mark.parametrize("patch", [
    {"representation": "unknown"}, {"include_declared_notes": 1},
    {"include_declared_notes": None}, {"execution_authorized": True},
])
def test_bad_options_refused(patch):
    args, _, _, _ = fixture()
    with pytest.raises(ValueError):
        a.prepare(*args, {"representation": "original", "include_declared_notes": False, **patch}, confirmed=True)


def test_wrong_original_selection_or_report_pin_and_confirmation_refused():
    args, _, _, _ = fixture()
    options = {"representation": "original", "include_declared_notes": False}
    for i in (1, 3, 5):
        x = list(args)
        x[i] = "0"*64
        with pytest.raises(ValueError):
            a.prepare(*x, options, confirmed=True)
    with pytest.raises(ValueError):
        a.prepare(*args, options, confirmed=False)


def test_compact_when_available_matches_exact_existing_representation():
    w = window(ids=["execution:"+f"{i:016x}" for i in range(12)])
    p = plan(w)
    reads = [retrieved(w, title="Repeated long observed payload "*1000)]
    r = inspect(p, reads)
    s = selection(p)
    receipt, preview = c.prepare(p, p["plan_sha256"], reads, r["report_sha256"], s, True)
    assert preview["compact_download"] is not None
    v = a.prepare(p, p["plan_sha256"], reads, r["report_sha256"], s, receipt["selection_sha256"],
                  {"representation": "compact", "include_declared_notes": False}, confirmed=True)
    assert v["packet_json"] == preview["compact_download"]["packet_json"]
    assert v["representation_sha256"] == preview["compaction"]["compact_sha256"]
    assert v["packet_sha256"] == preview["packet_sha256"]
    assert v["original_evidence_occurrence_count"] == 12
    assert v["token_savings_verified"] is False
    assert v["model_quality_equivalence_verified"] is False


def test_no_compact_when_existing_preview_does_not_offer_it():
    args, _, _, _ = fixture()
    p, pp, reads, rp, s, _ = args
    s = {**s, "max_packet_bytes": 2097152}
    receipt, preview = c.prepare(p, pp, reads, rp, s, True)
    assert preview["compact_download"] is None
    with pytest.raises(ValueError, match="No beneficial"):
        a.prepare(p, pp, reads, rp, s, receipt["selection_sha256"],
                  {"representation": "compact", "include_declared_notes": False}, confirmed=True)


def test_repeated_reference_summary_has_counts_not_reference_inventory():
    w = window()
    x = window("second", "2026-11-20T11:00:00.000Z", "2026-11-20T13:00:00.000Z",
               purpose="exception_examples")
    p = plan(w, x)
    reads = [retrieved(w, duration=1), retrieved(x, duration=1.0)]
    r = inspect(p, reads)
    s = selection(p, confirm_repeated_references_reviewed=True)
    receipt, packet = c.prepare(p, p["plan_sha256"], reads, r["report_sha256"], s, True)
    v = a.prepare(p, p["plan_sha256"], reads, r["report_sha256"], s, receipt["selection_sha256"],
                  {"representation": "original", "include_declared_notes": False}, confirmed=True)
    summary = v["collection_context"]["selected_repeated_reference_summary"]
    assert summary["distinct_reported_execution_ids"] == 1
    assert summary["repeated_reported_execution_reference_group_count"] == 1
    assert summary["different_selected_payload_reference_group_count"] == 1
    assert summary["same_selected_payload_reference_group_count"] == 0
    assert summary["repeated_reported_event_occurrence_count"] == 2
    assert "execution:" not in json.dumps(summary)
    assert "event:" not in json.dumps(summary)
