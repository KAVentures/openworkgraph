"""Exact selected candidate registration through ordinary handoff lineage."""
import copy
import json

import pytest

from shared import ai_implementation_cross_packet_portfolio as cross
from shared import ai_implementation_cross_packet_registration as reg
from shared import ai_implementation_review as contract
from test_ai_implementation_cross_packet_portfolio import sample, saved


def basis(ideas=None):
    items = sample()
    inv = cross.inventory(items, True)
    ideas = ideas or []
    reconciliation = cross.reconcile(items, inv["inventory_sha256"], ideas, True)
    selected = [{"candidate_id": row["candidate_id"], "ordinary_preview_sha256": row["ordinary_preview_sha256"]}
                for row in inv["candidate_rows"][:2]]
    return items, inv, reconciliation, selected, ideas


def prepare(items, inv, reconciliation, selected, ideas, capacity=1000, confirmed=True):
    return reg.prepare(items, inv["inventory_sha256"], reconciliation["reconciliation_sha256"],
                       selected, ideas, capacity, confirmed)


def test_preview_preserves_exact_original_ordinary_lineage_without_raw_evidence():
    items, inv, reconciliation, selected, ideas = basis()
    v, records = prepare(items, inv, reconciliation, selected, ideas)
    assert v["selected_candidate_count"] == 2
    assert v["current_saved_idea_count"] == 0
    assert v["remaining_capacity_after_create"] == 998
    assert v["atomic_registration_required"] is True
    assert v["unassessed_ideas_only"] is True
    assert all(v[k] is False for k in cross.FLAGS)
    assert v["planning_assumptions_transferred"] is False
    assert v["assessment_transferred"] is False
    assert v["approval_transferred"] is False
    assert v["original_private_checkpoint_payloads_not_persisted"] is True
    for i, (row, (idea, lineage)) in enumerate(zip(v["candidate_rows"], records)):
        assert row["candidate_id"] == selected[i]["candidate_id"]
        cp = json.loads(items[i]["checkpoint_json"])
        assert row["human_entered_title"] == idea["title"] == cp["draft"]["title"]
        assert row["human_entered_description"] == idea["description"] == cp["draft"]["description"]
        assert row["ordinary_preview_sha256"] == lineage["preview_sha256"] == cp["draft"]["preview_sha256"]
        assert row["packet_sha256"] == lineage["packet_sha256"] == cp["packet_sha256"]
        assert row["proposal_sha256"] == lineage["proposal_sha256"]
        assert row["structural_review_sha256"] == lineage["structural_review_sha256"]
        assert row["state_on_create"] == "idea"
        assert row["assessment_on_create"] is None and row["planning_on_create"] is None
        assert row["execution_authorized"] is False
    assert "Original private observed example" not in json.dumps(v)
    assert "checkpoint_json" not in json.dumps(v)
    assert contract._digest({k: x for k, x in v.items() if k != "registration_preview_sha256"}) == v["registration_preview_sha256"]


@pytest.mark.parametrize("mutation", ["duplicate", "exact_duplicate", "unknown", "wrong_preview", "extra_field",
    "empty", "wrong_inventory", "wrong_reconciliation", "stale_checkpoint", "capacity", "no_confirmation"])
def test_selected_registration_refuses_stale_or_unauthorized_inputs(mutation):
    items, inv, reconciliation, selected, ideas = basis()
    capacity, confirmed = 1000, True
    if mutation == "duplicate":
        selected[1] = copy.deepcopy(selected[0])
    elif mutation == "exact_duplicate":
        row = inv["candidate_rows"][3]
        selected[1] = {"candidate_id": row["candidate_id"], "ordinary_preview_sha256": row["ordinary_preview_sha256"]}
    elif mutation == "unknown":
        selected[1]["candidate_id"] = "missing"
    elif mutation == "wrong_preview":
        selected[0]["ordinary_preview_sha256"] = "0"*64
    elif mutation == "extra_field":
        selected[0]["approval"] = True
    elif mutation == "empty":
        selected.clear()
    elif mutation == "wrong_inventory":
        inv["inventory_sha256"] = "0"*64
    elif mutation == "wrong_reconciliation":
        reconciliation["reconciliation_sha256"] = "0"*64
    elif mutation == "stale_checkpoint":
        items[0]["checkpoint_json"] += " "
    elif mutation == "capacity":
        capacity = 1
    else:
        confirmed = False
    with pytest.raises(ValueError):
        prepare(items, inv, reconciliation, selected, ideas, capacity, confirmed)


@pytest.mark.parametrize("mode", ["matched", "ambiguous", "conflict"])
def test_existing_saved_lineage_is_not_registerable(mode):
    items = sample()
    ideas = [saved(items[0], "1")]
    if mode == "ambiguous":
        ideas.append(saved(items[0], "2"))
    elif mode == "conflict":
        ideas[0]["ai_proposal_handoff"]["execution_authorized"] = True
    items, inv, reconciliation, selected, ideas = basis(ideas)
    with pytest.raises(ValueError, match="already exists"):
        prepare(items, inv, reconciliation, selected, ideas)


def test_manual_source_text_is_not_retained_ai_lineage():
    items = sample()
    manual = {"idea_id": "idea_"+"f"*16, "revision": 1, "state": "idea", "source": saved(items[0])["source"]}
    items, inv, reconciliation, selected, ideas = basis([manual])
    v, _ = prepare(items, inv, reconciliation, selected, ideas)
    assert v["selected_candidate_count"] == 2
    assert v["current_saved_idea_count"] == 1


def test_preview_pins_explicit_selection_order_and_total_capacity():
    items, inv, reconciliation, selected, ideas = basis()
    v, _ = prepare(items, inv, reconciliation, selected, ideas)
    reordered, _ = prepare(items, inv, reconciliation, list(reversed(selected)), ideas)
    assert reordered["registration_preview_sha256"] != v["registration_preview_sha256"]
    assert reordered["candidate_rows"][0]["candidate_id"] == "exception"
    other_capacity, _ = prepare(items, inv, reconciliation, selected, ideas, 20)
    assert other_capacity["registration_preview_sha256"] != v["registration_preview_sha256"]


def test_result_requires_exact_population_and_ordinary_saved_idea_state():
    items, inv, reconciliation, selected, ideas = basis()
    v, records = prepare(items, inv, reconciliation, selected, ideas)
    created = [{"idea_id": "idea_"+str(i+1)*16, "revision": 1, "state": "idea", **idea,
                "ai_proposal_handoff": lineage, "assessment": None, "execution_authorized": False}
               for i, (idea, lineage) in enumerate(records)]
    result = reg.result(v, created)
    assert result["created_count"] == 2
    assert result["atomic_registration"] is True
    assert result["portfolio_written"] is True
    assert result["approval_changed"] is False
    assert result["planning_changed"] is False
    assert result["assessment_changed"] is False
    assert result["original_private_checkpoint_payloads_persisted"] is False
    assert result["created_rows"][1]["idea_id"] == created[1]["idea_id"]
    for field, value in [("state", "approved"), ("revision", 2), ("assessment", {}), ("planning", {}),
                         ("execution_authorized", True), ("idea_id", created[1]["idea_id"])]:
        changed = copy.deepcopy(created)
        changed[0][field] = value
        with pytest.raises(ValueError):
            reg.result(v, changed)
    with pytest.raises(ValueError):
        reg.result(v, created[:1])
