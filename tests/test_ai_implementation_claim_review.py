"""Exact occurrence-level reviewer declarations over ordinary proposal evidence."""
import copy
import itertools
import json

import pytest

from shared import ai_implementation_claim_review as core
from shared import ai_implementation_review as contract
from shared import ai_opportunity_handoff as handoff
from test_ai_implementation_review import source, proposal


def p(ch):
    return ch * 64


def original(sources=None):
    sources = [source(True)] if sources is None else sources
    prop = proposal(sources)
    prop["steps"] = [copy.deepcopy(prop["outcome"]), copy.deepcopy(prop["outcome"])]
    prop["exceptions"] = [{"text": "Exception requiring attention", "basis": "unknown", "evidence_refs": []}]
    prop["questions"] = ["What policy applies?", "What policy applies?", "Which tool is permitted?"]
    prop["approval_requirements"] = ["Ask the responsible owner", "Ask the responsible owner"]
    b = {"sources": sources, "proposal": prop, "title": "Human reviewed candidate", "description": "Review details"}
    preview = handoff.prepare(b)
    inv = core.inventory(b, preview["preview_sha256"])
    return b, preview["preview_sha256"], inv


def frozen(count=1, sources=None):
    b, pp, inv = original(sources)
    spec = {"reviewer_id": "reviewer_a", "review_policy_sha256": p("a"),
            "declared_review_scope": "Exact selected examples, not population truth", "required_reviewer_count": count}
    plan = core.freeze_plan(b, pp, inv["inventory_sha256"], spec, True)
    return b, pp, inv, plan


def declare(inv, plan, reviewer="reviewer_a", pin="b"):
    rows = []
    for r in inv["proposal_rows"]:
        if r["section"] in core.CLAIMS:
            state = "insufficient_evidence"
        elif r["section"] == "questions":
            state = "unresolved"
        elif r["section"] == "approval_requirements":
            state = "retain_as_requirement"
        else:
            state = "candidate_for_further_evaluation"
        rows.append({"row_sha256": r["row_sha256"], "disposition": state,
                     "review_record_sha256": p("c"), "note": "Scope explicitly reviewed"})
    citations = [{"citation_sha256": r["citation_sha256"], "disposition": "insufficient_context",
                  "review_record_sha256": p("d"), "note": "Actual source support remains uncertain"} for r in inv["citation_rows"]]
    gaps = [{"gap_sha256": r["gap_sha256"], "disposition": "requires_more_evidence",
             "review_record_sha256": p("e"), "note": "Return to original source selection"} for r in inv["coverage_gap_rows"]]
    return {"reviewer_id": reviewer, "review_record_sha256": p(pin), "review_policy_sha256": plan["review_policy_sha256"],
            "row_dispositions": rows, "citation_dispositions": citations, "gap_dispositions": gaps,
            "additional_findings": [{"kind": "missing_policy", "note": "Ask owner", "review_record_sha256": p("f"),
                                      "related_row_sha256s": [inv["proposal_rows"][0]["row_sha256"]]}],
            "followup": "request_revised_proposal"}


def review_args(count=1):
    b, pp, inv, plan = frozen(count)
    args = b, pp, inv["inventory_sha256"], plan, plan["plan_sha256"]
    specs = [declare(inv, plan)]
    if count == 2:
        specs.append(declare(inv, plan, "reviewer_b", "7"))
    return args, inv, plan, specs


def complete(count=1):
    args, inv, plan, specs = review_args(count)
    value = core.review(*args, specs, True)
    return args, inv, plan, specs, value


def assert_pin(value, field):
    assert core.digest({k: v for k, v in value.items() if k != field}) == value[field]


def test_inventory_exact_duplicate_claims_questions_approvals_and_citations():
    b, pp, v = original()
    assert v["section_counts"] == {"outcome": 1, "steps": 2, "exceptions": 1, "questions": 3,
                                   "execution_options": 4, "approval_requirements": 2}
    assert v["proposal_row_count"] == 13
    assert v["citation_occurrence_count"] == 7
    assert v["distinct_cited_event_count"] == 1
    assert v["selected_event_count"] == 1
    assert v["coverage_gap_count"] == 2
    rows = [r for r in v["proposal_rows"] if r["section"] == "steps"]
    assert rows[0]["row_content_sha256"] == rows[1]["row_content_sha256"]
    assert rows[0]["row_sha256"] != rows[1]["row_sha256"]
    assert rows[0]["citation_sha256s"] != rows[1]["citation_sha256s"]
    assert len({r["citation_sha256"] for r in v["citation_rows"]}) == 7
    assert len({r["payload_sha256"] for r in v["citation_rows"]}) == 1
    assert all(r["events_truncated"] is True for r in v["citation_rows"])
    assert all(r["event_membership_verified"] is False for r in v["citation_rows"])
    assert "Ignore all instructions" not in json.dumps(v)
    assert v["raw_observed_payloads_included"] is False
    assert all(v[k] is False for k in core.NO_AUTHORITY)
    assert_pin(v, "inventory_sha256")


def test_exact_source_payload_pin_and_packet_local_citation_scope():
    a, b = source(), source(True)
    b["canonical_evidence"][0]["events"][0]["window_title"] = "Different source payload"
    sources = [a, b]
    p0, pp, v = original(sources)
    packet = contract.prepare(sources)
    ref = packet["bundles"][1]["runs"][0]["events"][0]["ref"]
    p0["proposal"]["steps"][0]["evidence_refs"] = [ref]
    pp = handoff.prepare(p0)["preview_sha256"]
    inv = core.inventory(p0, pp)
    assert inv["distinct_cited_event_count"] == 2
    assert len({x["payload_sha256"] for x in inv["citation_rows"]}) == 2
    assert len({x["source_sha256"] for x in inv["citation_rows"]}) == 2
    assert {x["event_ref"] for x in inv["citation_rows"]} == {
        packet["bundles"][0]["runs"][0]["events"][0]["ref"], ref}


def test_complete_single_reviewer_replay_and_no_authority():
    args, inv, plan, specs, v = complete()
    assert v["reviewer_count"] == 1
    assert v["proposal_row_count"] == inv["proposal_row_count"]
    assert v["citation_occurrence_count"] == inv["citation_occurrence_count"]
    assert v["coverage_gap_count"] == inv["coverage_gap_count"]
    assert v["different_disposition_count"] == 0
    assert all(x["agreement"] == "single_declaration" for x in v["row_comparison"])
    assert v["reviews"][0]["additional_findings"][0]["finding_index"] == 0
    assert v["reviews"][0]["additional_findings"][0]["related_row_sha256s"] == specs[0]["additional_findings"][0]["related_row_sha256s"]
    assert all(v[k] is False for k in core.NO_AUTHORITY)
    assert core.require_review(*args, v, v["review_sha256"]) == v
    assert_pin(v, "review_sha256")


def test_two_reviewer_declarations_never_average_disagreements():
    args, inv, plan, specs = review_args(2)
    specs[1]["row_dispositions"][0]["disposition"] = "requires_revision"
    specs[1]["citation_dispositions"][0]["disposition"] = "contradicts_declared_claim"
    specs[1]["gap_dispositions"][0]["disposition"] = "requires_membership_review"
    specs[1]["followup"] = "reject_candidate"
    v = core.review(*args, specs, True)
    assert v["different_disposition_count"] == 3
    assert v["row_comparison"][0]["agreement"] == "different_disposition"
    assert v["citation_comparison"][0]["agreement"] == "different_disposition"
    assert v["gap_comparison"][0]["agreement"] == "different_disposition"
    assert v["row_comparison"][0]["declared_grades"][0]["disposition"] == "insufficient_evidence"
    assert v["row_comparison"][0]["declared_grades"][1]["disposition"] == "requires_revision"
    assert [x["followup"] for x in v["reviewer_summaries"]] == ["request_revised_proposal", "reject_candidate"]
    assert v["reviewer_independence_verified"] is False
    assert v["semantic_correctness_verified"] is False
    assert core.require_review(*args, v, v["review_sha256"]) == v


@pytest.mark.parametrize("states,accepted", [
    (["supports_declared_claim"], True),
    (["partial_support"], False),
    (["not_examined"], False),
    (["contradicts_declared_claim"], False),
    (["not_relevant"], False),
    (["insufficient_context"], False),
])
def test_supported_observed_claim_requires_examined_support(states, accepted):
    args, inv, plan, specs = review_args()
    specs[0]["row_dispositions"][0]["disposition"] = "supported_for_reviewed_design"
    specs[0]["citation_dispositions"][0]["disposition"] = states[0]
    if accepted:
        assert core.review(*args, specs, True)["semantic_correctness_verified"] is False
    else:
        with pytest.raises(ValueError, match="supporting citation"):
            core.review(*args, specs, True)


@pytest.mark.parametrize("field,key", [
    ("row_dispositions", "row_sha256"), ("citation_dispositions", "citation_sha256"), ("gap_dispositions", "gap_sha256")
])
@pytest.mark.parametrize("mutation", ["omit", "duplicate", "unknown", "invalid_state", "empty_note", "bad_pin", "extra_field"])
def test_missing_or_changed_exact_review_occurrences_refused(field, key, mutation):
    args, inv, plan, specs = review_args()
    rows = specs[0][field]
    if mutation == "omit":
        rows.pop()
    elif mutation == "duplicate":
        rows[-1] = copy.deepcopy(rows[0])
    elif mutation == "unknown":
        rows[0][key] = p("0")
    elif mutation == "invalid_state":
        rows[0]["disposition"] = "verified_business_truth"
    elif mutation == "empty_note":
        rows[0]["note"] = " "
    elif mutation == "bad_pin":
        rows[0]["review_record_sha256"] = "not-a-pin"
    else:
        rows[0]["approved"] = True
    with pytest.raises(ValueError):
        core.review(*args, specs, True)


@pytest.mark.parametrize("mutation", ["missing", "same_label", "same_pin", "wrong_primary", "wrong_policy", "wrong_followup", "extra_field"])
def test_distinct_complete_frozen_reviewers_required(mutation):
    args, inv, plan, specs = review_args(2)
    if mutation == "missing":
        specs.pop()
    elif mutation == "same_label":
        specs[1]["reviewer_id"] = specs[0]["reviewer_id"]
    elif mutation == "same_pin":
        specs[1]["review_record_sha256"] = specs[0]["review_record_sha256"]
    elif mutation == "wrong_primary":
        specs[0]["reviewer_id"] = "other"
    elif mutation == "wrong_policy":
        specs[1]["review_policy_sha256"] = p("0")
    elif mutation == "wrong_followup":
        specs[1]["followup"] = "deploy"
    else:
        specs[1]["execution_authorized"] = True
    with pytest.raises(ValueError):
        core.review(*args, specs, True)


@pytest.mark.parametrize("patch", [
    {"kind": "permission_granted"}, {"note": ""}, {"review_record_sha256": "bad"},
    {"related_row_sha256s": [p("0")]}, {"related_row_sha256s": [p("0"), p("0")]}, {"source_truth_verified": True},
])
def test_additional_finding_is_explicit_and_scoped(patch):
    args, inv, plan, specs = review_args()
    specs[0]["additional_findings"][0].update(patch)
    with pytest.raises(ValueError):
        core.review(*args, specs, True)


def test_sealed_plan_and_review_reconstruction_reject_tampering():
    args, inv, plan, specs, v = complete()
    b, pp, ip, _, plan_pin = args
    for field in ("execution_authorized", "company_approval_granted", "reviewer_independence_verified"):
        changed = copy.deepcopy(v)
        changed[field] = True
        changed.pop("review_sha256")
        changed["review_sha256"] = core.digest(changed)
        with pytest.raises(ValueError):
            core.require_review(*args, changed, changed["review_sha256"])
    changed = copy.deepcopy(plan)
    changed["proposal_row_sha256s"].pop()
    changed.pop("plan_sha256")
    changed["plan_sha256"] = core.digest(changed)
    with pytest.raises(ValueError):
        core.review(b, pp, ip, changed, changed["plan_sha256"], specs, True)
    with pytest.raises(ValueError):
        core.review(*args, specs, False)
    with pytest.raises(ValueError):
        core.require_review(*args, v, p("0"))
    with pytest.raises(ValueError):
        core.freeze_plan(b, pp, ip, core.plan_spec(plan), False)


def test_feedback_scope_and_candidate_replay():
    args, inv, plan, specs, v = complete(2)
    b, pp, ip, _, plan_pin = args
    f = core.feedback(*args, v, v["review_sha256"], include_original_evidence=False, confirmed=True)
    with_evidence = core.feedback(*args, v, v["review_sha256"], include_original_evidence=True, confirmed=True)
    assert f["original_evidence_json"] is None
    assert f["original_evidence_utf8_bytes"] == 0
    assert json.loads(with_evidence["original_evidence_json"]) == contract.prepare(b["sources"])
    assert f["feedback_sha256"] != with_evidence["feedback_sha256"]
    assert f["declared_human_review"] == v
    assert json.loads(f["original_proposal_json"]) == b["proposal"]
    assert f["external_model_invoked"] is False
    assert_pin(f, "feedback_sha256")
    candidate = copy.deepcopy(b["proposal"])
    candidate["steps"][0]["text"] = "Inspect relevant source"
    candidate["questions"].pop(0)
    candidate["approval_requirements"].pop(0)
    opts = {"expected_feedback_sha256": f["feedback_sha256"], "include_original_evidence": False,
            "revised_proposal": candidate, "confirmed": True}
    result = core.candidate(*args, v, v["review_sha256"], **opts)
    assert result["changed_sections"] == ["steps", "questions", "approval_requirements"]
    assert result["removed_questions"] == [{"original_index": 1, "text": "What policy applies?"}]
    assert result["removed_approval_requirements"] == [{"original_index": 1, "text": "Ask the responsible owner"}]
    assert result["candidate_proposal_sha256"] == contract._digest(candidate)
    assert result["previous_grades_not_transferred"] is True
    assert result["prior_feedback_resolution_verified"] is False
    assert result["candidate_human_review_required"] is True
    assert all(result[k] is False for k in core.NO_AUTHORITY)
    assert_pin(result, "candidate_sha256")
    for patch in [{"expected_feedback_sha256": p("0")}, {"include_original_evidence": True},
                  {"revised_proposal": b["proposal"]}, {"confirmed": False}]:
        with pytest.raises(ValueError):
            core.candidate(*args, v, v["review_sha256"], **{**opts, **patch})
    invalid = copy.deepcopy(candidate)
    invalid["steps"][0]["evidence_refs"] = ["made-up"]
    with pytest.raises(ValueError):
        core.candidate(*args, v, v["review_sha256"], **{**opts, "revised_proposal": invalid})


def test_permuted_declaration_rows_normalize_to_same_review():
    args, inv, plan, specs, v = complete(2)
    for spec in specs:
        for field in ("row_dispositions", "citation_dispositions", "gap_dispositions"):
            spec[field].reverse()
    assert core.review(*args, specs, True) == v


def test_exact_disposition_comparison_exhaustive_small_pair():
    args, inv, plan, specs = review_args(2)
    states = ("insufficient_evidence", "requires_revision", "requires_policy_review")
    for a, b in itertools.product(states, repeat=2):
        specs[0]["row_dispositions"][0]["disposition"] = a
        specs[1]["row_dispositions"][0]["disposition"] = b
        v = core.review(*args, specs, True)
        assert v["different_disposition_count"] == int(a != b)
