"""Cross-packet exact planning preview and saved graph consistency."""
import copy

import pytest

from shared import ai_implementation_cross_packet_portfolio as c
from shared import ai_implementation_cross_packet_planning as p
from test_ai_implementation_cross_packet_portfolio import sample, assess, saved, work


def basis():
    items = sample()[:3]
    inv, plan = work(items, {"routine": assess(deps=["exception"], cost=("100", "300")),
        "exception": assess(deps=["unrelated"]), "unrelated": assess()})
    ideas = [saved(item, str(i+1)) for i, item in enumerate(items)]
    external = {"idea_id": "idea_"+"4"*16, "revision": 1, "state": "idea", "planning": {"depends_on": []}}
    ideas.append(external)
    ideas[0]["planning"] = {"owner": "Existing owner", "team": "Existing team", "target_quarter": "2027-Q1",
                           "budget": None, "depends_on": [external["idea_id"]]}
    return items, inv, plan, ideas


def args(items, inv, plan, ideas, estimate="150.25", key="routine"):
    comparison = c.compare(items, inv["inventory_sha256"], plan, True)
    reconciliation = c.reconcile(items, inv["inventory_sha256"], ideas, True)
    return items, inv["inventory_sha256"], plan, comparison["comparison_sha256"], reconciliation["reconciliation_sha256"], key, estimate, ideas


def test_preview_preserves_existing_metadata_and_only_adds_direct_dependency():
    items, inv, plan, ideas = basis()
    v = p.preview(*args(items, inv, plan, ideas), True)
    assert v["idea_id"] == ideas[0]["idea_id"]
    assert v["prior_idea_revision"] == 1
    assert v["idea_state"] == "idea"
    assert v["previous_planning"] == ideas[0]["planning"]
    assert v["proposed_planning"] == {"owner": "Existing owner", "team": "Existing team", "target_quarter": "2027-Q1",
        "budget": {"amount": 150.25, "currency": "SEK", "basis": "estimate"},
        "depends_on": sorted([ideas[1]["idea_id"], ideas[3]["idea_id"]]), "expected_revision": 1}
    assert v["declared_prerequisite_saved_rows"] == [
        {"candidate_id": "exception", "idea_id": ideas[1]["idea_id"], "revision": 1, "state": "idea", "direct_dependency": True},
        {"candidate_id": "unrelated", "idea_id": ideas[2]["idea_id"], "revision": 1, "state": "idea", "direct_dependency": False},
    ]
    assert v["added_dependency_idea_ids"] == [ideas[1]["idea_id"]]
    assert v["budget_estimate_added"] is True
    assert all(v[k] is False for k in c.FLAGS)
    assert v["assessment_changed"] is False and v["approval_changed"] is False


@pytest.mark.parametrize("value", ["99", "301", "-1", "1e2", 150.25, "150.0000001"])
def test_estimate_must_fit_exact_reviewed_range(value):
    items, inv, plan, ideas = basis()
    with pytest.raises(ValueError):
        p.preview(*args(items, inv, plan, ideas, value), True)


def test_existing_budget_is_never_replaced_and_no_op_refused():
    items, inv, plan, ideas = basis()
    budget = {"amount": 200, "currency": "SEK", "basis": "approved_budget"}
    ideas[0]["planning"]["budget"] = budget
    with pytest.raises(ValueError, match="Existing budget"):
        p.preview(*args(items, inv, plan, ideas), True)
    v = p.preview(*args(items, inv, plan, ideas, None), True)
    assert v["proposed_planning"]["budget"] == budget
    ideas[0]["planning"]["depends_on"].append(ideas[1]["idea_id"])
    with pytest.raises(ValueError, match="No new"):
        p.preview(*args(items, inv, plan, ideas, None), True)


@pytest.mark.parametrize("mutation", ["unmatched", "ambiguous", "conflict", "rejected", "wrong_preview", "blocked", "unassessed",
                                     "target_wrong_preview", "target_approved", "target_unassessed", "cycle", "missing_external"])
def test_prerequisite_and_current_saved_governance_refusals(mutation):
    items, inv, plan, ideas = basis()
    if mutation == "unmatched":
        ideas.pop(2)
    elif mutation == "ambiguous":
        ideas.append(saved(items[2], "5"))
    elif mutation == "conflict":
        ideas[2]["ai_proposal_handoff"]["execution_authorized"] = True
    elif mutation == "rejected":
        ideas[2]["state"] = "rejected"
    elif mutation == "wrong_preview":
        ideas[2]["ai_proposal_handoff"]["preview_sha256"] = "f"*64
    elif mutation == "blocked":
        plan["candidates"][2]["assessment"]["feasibility"] = "blocked"
    elif mutation == "unassessed":
        plan["candidates"][2]["assessment"] = None
    elif mutation == "target_wrong_preview":
        ideas[0]["ai_proposal_handoff"]["preview_sha256"] = "f"*64
    elif mutation == "target_approved":
        ideas[0]["state"] = "approved"
    elif mutation == "target_unassessed":
        plan["candidates"][0]["assessment"] = None
    elif mutation == "cycle":
        ideas[1]["planning"]["depends_on"] = [ideas[0]["idea_id"]]
    else:
        ideas.pop()
    with pytest.raises(ValueError):
        p.preview(*args(items, inv, plan, ideas), True)


def test_exact_comparison_reconciliation_and_revision_pins():
    items, inv, plan, ideas = basis()
    a = list(args(items, inv, plan, ideas))
    v = p.preview(*a, True)
    for i in (1, 3, 4):
        b = a[:]
        b[i] = "0"*64
        with pytest.raises(ValueError):
            p.preview(*b, True)
    stale = copy.deepcopy(ideas)
    stale[1]["revision"] += 1
    b = a[:]
    b[-1] = stale
    with pytest.raises(ValueError, match="snapshot changed"):
        p.preview(*b, True)
    new = p.preview(*args(items, inv, plan, stale), True)
    assert new["preview_sha256"] != v["preview_sha256"]
    assert new["declared_prerequisite_saved_rows"][0]["revision"] == 2
    with pytest.raises(ValueError):
        p.preview(*a, False)
