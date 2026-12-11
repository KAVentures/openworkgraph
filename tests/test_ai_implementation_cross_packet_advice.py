"""Explicit disclosure, untrusted hypotheses and ordinary review gating."""
import copy
import json

import pytest

from shared import ai_implementation_cross_packet_advice as advice
from shared import ai_implementation_cross_packet_portfolio as cross
from shared import ai_implementation_review as contract
from test_ai_implementation_cross_packet_portfolio import sample, assess


def fixture():
    items = sample()
    inv = cross.inventory(items, True)
    scope = {"currency": "SEK", "review_focus": "Identify plausible workflow dependencies and unknown costs",
             "candidate_dispositions": [
                 {"candidate_id": "routine", "proposal_disposition": "include_original_proposal"},
                 {"candidate_id": "exception", "proposal_disposition": "summary_only"},
                 {"candidate_id": "unrelated", "proposal_disposition": "summary_only"}]}
    handoff = advice.prepare(items, inv["inventory_sha256"], scope, True)
    return items, inv, scope, handoff


def returned(handoff):
    rows = [r for r in handoff["candidate_rows"] if r["status"] == "distinct_structurally_reviewed"]
    return {"format": advice.ADVICE, "handoff_sha256": handoff["handoff_sha256"],
            "inventory_sha256": handoff["inventory_sha256"], "currency": handoff["scope"]["currency"], "author_model": "unknown",
            "candidate_rows": [
                {"candidate_id": row["candidate_id"], "proposal_sha256": row["proposal_sha256"],
                 "assessment": assess(cases=None, cost=None, deps=["exception"]) if i == 0 else None,
                 "hypotheses": ["A human reviewer may need to verify the result"] if i == 0 else [],
                 "missing_information": ["What is the actual eligible case population?", "What is the actual implementation cost?"] if i == 0 else []}
                for i, row in enumerate(rows)]}


def test_handoff_exact_scope_no_original_capture_or_checkpoint():
    items, inv, scope, v = fixture()
    assert v["candidate_count"] == 4
    assert v["distinct_candidate_count"] == 3
    assert v["original_proposal_count"] == 1
    assert v["scope"] == scope
    assert v["candidate_rows"][0]["original_proposal_json"] == json.loads(items[0]["checkpoint_json"])["draft"]["proposal"]
    assert v["candidate_rows"][1]["original_proposal_json"] is None
    assert v["candidate_rows"][2]["original_proposal_json"] is None
    assert v["candidate_rows"][3]["proposal_disposition"] == "exact_duplicate_not_included"
    assert v["candidate_rows"][3]["original_proposal_json"] is None
    assert v["pairwise_reference_overlap"] == inv["pairwise_reference_overlap"]
    raw = json.dumps(v)
    assert "Original private observed example" not in raw
    assert "Different observed detail" not in raw
    assert "checkpoint_json" not in raw
    assert "Third private example" not in raw
    assert v["original_capture_payloads_included"] is False
    assert v["original_private_checkpoint_texts_included"] is False
    assert v["saved_portfolio_details_included"] is False
    assert v["credentials_scanned_or_redacted"] is False
    assert v["human_titles_labels_and_proposals_may_be_sensitive"] is True
    assert all(v[k] is False for k in cross.FLAGS)
    assert contract._digest({k: x for k, x in v.items() if k != "handoff_sha256"}) == v["handoff_sha256"]


def test_summary_only_default_contains_no_original_proposal():
    items, inv, scope, _ = fixture()
    for r in scope["candidate_dispositions"]:
        r["proposal_disposition"] = "summary_only"
    v = advice.prepare(items, inv["inventory_sha256"], scope, True)
    assert v["original_proposal_count"] == 0
    assert all(r["original_proposal_json"] is None for r in v["candidate_rows"])


@pytest.mark.parametrize("mutation", ["unknown_mode", "omit_candidate", "duplicate_candidate", "reordered",
    "extra_authority", "empty_focus", "wrong_currency", "wrong_inventory"])
def test_exact_disclosure_population_and_currency(mutation):
    items, inv, scope, _ = fixture()
    pin = inv["inventory_sha256"]
    if mutation == "unknown_mode":
        scope["candidate_dispositions"][0]["proposal_disposition"] = "raw_capture"
    elif mutation == "omit_candidate":
        scope["candidate_dispositions"].pop()
    elif mutation == "duplicate_candidate":
        scope["candidate_dispositions"][1]["candidate_id"] = "routine"
    elif mutation == "reordered":
        scope["candidate_dispositions"].reverse()
    elif mutation == "extra_authority":
        scope["execution_authorized"] = True
    elif mutation == "empty_focus":
        scope["review_focus"] = ""
    elif mutation == "wrong_currency":
        scope["currency"] = "sek"
    else:
        pin = "0"*64
    with pytest.raises(ValueError):
        advice.prepare(items, pin, scope, True)


def test_returned_draft_is_unconfirmed_and_keeps_unknowns_and_missing_information():
    items, inv, scope, v = fixture()
    raw = json.dumps(returned(v))
    q = advice.review(items, inv["inventory_sha256"], scope, v["handoff_sha256"], raw, True)
    assert q["candidate_count"] == 3
    assert q["assessment_suggested_count"] == 1
    assert q["hypothetical_range_count"] == 4
    assert q["missing_information_count"] == 2
    assert q["candidate_rows"][0]["unknown_range_count"] == 2
    assert q["candidate_rows"][1]["unknown_range_count"] == 6
    assert q["candidate_rows"][0]["hypotheses"] == ["A human reviewer may need to verify the result"]
    assert q["draft_worklist"]["confirm_human_reviewed_assumptions"] is False
    assert q["draft_worklist"]["candidates"][0]["assessment"]["ranges"]["cases_per_month"] is None
    assert q["draft_worklist"]["candidates"][0]["assessment"]["depends_on_candidate_ids"] == ["exception"]
    assert q["draft_worklist"]["candidates"][1]["assessment"] is None
    assert q["structural_review_only"] is True
    assert q["advice_is_untrusted_hypothesis"] is True
    assert q["human_reviewed_assumptions"] is False
    assert q["ordinary_comparison_performed"] is False
    assert q["original_advice_not_installed_automatically"] is True
    assert all(q[k] is False for k in cross.FLAGS)
    assert contract._digest(q["draft_worklist"]) == q["draft_worklist_sha256"]
    assert contract._digest({k: x for k, x in q.items() if k != "advice_review_sha256"}) == q["advice_review_sha256"]
    with pytest.raises(ValueError):
        cross.compare(items, inv["inventory_sha256"], q["draft_worklist"], True)
    reviewed = {**q["draft_worklist"], "confirm_human_reviewed_assumptions": True}
    comparison = cross.compare(items, inv["inventory_sha256"], reviewed, True)
    assert comparison["candidate_count"] == 4
    assert comparison["candidate_rows"][0]["comparison_eligibility"] == "dependency_not_assessed_plausible"
    assert comparison["combined_portfolio_capacity_or_savings"] is None


@pytest.mark.parametrize("mutation", ["wrong_handoff", "wrong_inventory", "wrong_currency", "wrong_proposal", "wrong_id",
    "missing_candidate", "reordered", "duplicate_candidate", "extra_top", "extra_row", "extra_assessment", "missing_information",
    "duplicate_hypothesis", "empty_note", "invalid_range", "reversed_range", "unknown_dependency", "cycle", "bad_model", "bad_format"])
def test_returned_advice_refuses_changed_scope_and_untrusted_authority(mutation):
    items, inv, scope, h = fixture()
    v = returned(h)
    row = v["candidate_rows"][0]
    if mutation == "wrong_handoff":
        v["handoff_sha256"] = "0"*64
    elif mutation == "wrong_inventory":
        v["inventory_sha256"] = "0"*64
    elif mutation == "wrong_currency":
        v["currency"] = "USD"
    elif mutation == "wrong_proposal":
        row["proposal_sha256"] = "0"*64
    elif mutation == "wrong_id":
        row["candidate_id"] = "not-in-scope"
    elif mutation == "missing_candidate":
        v["candidate_rows"].pop()
    elif mutation == "reordered":
        v["candidate_rows"].reverse()
    elif mutation == "duplicate_candidate":
        v["candidate_rows"][1] = copy.deepcopy(row)
    elif mutation == "extra_top":
        v["confirm_human_reviewed_assumptions"] = True
    elif mutation == "extra_row":
        row["approval"] = True
    elif mutation == "extra_assessment":
        row["assessment"]["execution_authorized"] = True
    elif mutation == "missing_information":
        row["missing_information"] = []
    elif mutation == "duplicate_hypothesis":
        row["hypotheses"] *= 2
    elif mutation == "empty_note":
        row["missing_information"] = [""]
    elif mutation == "invalid_range":
        row["assessment"]["ranges"]["eligible_share"] = ["0", "2"]
    elif mutation == "reversed_range":
        row["assessment"]["ranges"]["eligible_share"] = ["1", "0"]
    elif mutation == "unknown_dependency":
        row["assessment"]["depends_on_candidate_ids"] = ["duplicate"]
    elif mutation == "cycle":
        v["candidate_rows"][1]["assessment"] = assess(deps=["routine"])
        v["candidate_rows"][1]["missing_information"] = ["Need independent review"]
    elif mutation == "bad_model":
        v["author_model"] = ""
    else:
        v["format"] = "wrong"
    with pytest.raises(ValueError):
        advice.review(items, inv["inventory_sha256"], scope, h["handoff_sha256"], json.dumps(v), True)


def test_original_disclosure_pin_and_explicit_review_required():
    items, inv, scope, h = fixture()
    raw = json.dumps(returned(h))
    with pytest.raises(ValueError):
        advice.prepare(items, inv["inventory_sha256"], scope, False)
    with pytest.raises(ValueError):
        advice.review(items, inv["inventory_sha256"], scope, h["handoff_sha256"], raw, False)
    scope["candidate_dispositions"][0]["proposal_disposition"] = "summary_only"
    with pytest.raises(ValueError, match="handoff changed"):
        advice.review(items, inv["inventory_sha256"], scope, h["handoff_sha256"], raw, True)
