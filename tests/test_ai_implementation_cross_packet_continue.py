"""Exact current saved idea navigation and shadow input continuation."""
import copy
import json

import pytest

from shared import ai_implementation_cross_packet_portfolio as c
from shared import ai_implementation_cross_packet_continue as resume
from shared import ai_implementation_review as contract
from test_ai_implementation_cross_packet_portfolio import sample, saved


def fixture():
    items = sample()
    inv = c.inventory(items, True)
    ideas = [saved(items[i], str(i+1)) for i in range(3)]
    recon = c.reconcile(items, inv["inventory_sha256"], ideas, True)
    return items, inv, ideas, recon


def call(items, inv, ideas, recon, key="routine", purpose="open_saved_idea", confirmed=True):
    return resume.prepare(items, inv["inventory_sha256"], recon["reconciliation_sha256"],
                          key, purpose, ideas, confirmed)


def test_open_existing_saved_idea_only_never_returns_private_inputs():
    items, inv, ideas, recon = fixture()
    v, checkpoint, packet = call(items, inv, ideas, recon)
    assert v["purpose"] == "open_saved_idea"
    assert v["saved_idea_id"] == ideas[0]["idea_id"]
    assert v["saved_idea_revision"] == ideas[0]["revision"]
    assert v["saved_idea_state"] == ideas[0]["state"]
    assert v["portfolio_lineage_snapshot_sha256"] == recon["portfolio_lineage_snapshot_sha256"]
    assert v["shadow_selection"] is None and checkpoint is None and packet is None
    assert v["original_shadow_inputs_returned"] is False
    assert "Original private observed example" not in json.dumps(v)
    assert all(v[k] is False for k in c.FLAGS)
    assert v["continuation_sha256"] == contract._digest({k: x for k, x in v.items() if k != "continuation_sha256"})


def test_exact_original_shadow_transfer_requires_separate_review():
    items, inv, ideas, recon = fixture()
    v, checkpoint, packet = call(items, inv, ideas, recon, "exception", "prepare_shadow_draft")
    assert checkpoint == json.loads(items[1]["checkpoint_json"])
    expected, old_checkpoint, old_packet = c.select(items, inv["inventory_sha256"], "exception", True)
    assert (v["shadow_selection"], checkpoint, packet) == (expected, old_checkpoint, old_packet)
    assert v["ordinary_preview_sha256"] == checkpoint["draft"]["preview_sha256"]
    assert v["saved_idea_id"] == ideas[1]["idea_id"]
    assert v["shadow_draft_human_review_required"] is True
    assert v["saved_idea_reference_is_navigation_context_only"] is True
    assert v["shadow_package_bound_to_saved_idea"] is False
    assert v["shadow_draft_written"] is False
    assert v["saved_assessment_transferred"] is False
    assert v["saved_approval_transferred"] is False
    assert v["saved_planning_transferred"] is False
    assert all(v[k] is False for k in c.FLAGS)


@pytest.mark.parametrize("change", ["different_preview", "rejected"])
def test_open_but_not_shadow_when_saved_state_or_preview_disallows_transfer(change):
    items, inv, ideas, _ = fixture()
    if change == "different_preview":
        ideas[0]["ai_proposal_handoff"]["preview_sha256"] = "f"*64
    else:
        ideas[0]["state"] = "rejected"
    recon = c.reconcile(items, inv["inventory_sha256"], ideas, True)
    v, checkpoint, packet = call(items, inv, ideas, recon)
    assert v["saved_idea_id"] == ideas[0]["idea_id"]
    assert checkpoint is None and packet is None
    with pytest.raises(ValueError):
        call(items, inv, ideas, recon, purpose="prepare_shadow_draft")


@pytest.mark.parametrize("change", ["missing", "ambiguous", "conflict", "duplicate", "unknown", "bad_purpose", "no_confirmation"])
def test_refuse_non_exact_current_lineage_or_unsupported_action(change):
    items, inv, ideas, _ = fixture()
    key, purpose, confirmed = "routine", "open_saved_idea", True
    if change == "missing":
        ideas.pop(0)
    elif change == "ambiguous":
        ideas.append(saved(items[0], "5"))
    elif change == "conflict":
        ideas[0]["ai_proposal_handoff"]["execution_authorized"] = True
    elif change == "duplicate":
        key = "duplicate"
    elif change == "unknown":
        key = "absent"
    elif change == "bad_purpose":
        purpose = "execute"
    else:
        confirmed = False
    recon = c.reconcile(items, inv["inventory_sha256"], ideas, True)
    with pytest.raises(ValueError):
        call(items, inv, ideas, recon, key, purpose, confirmed)


def test_stale_saved_revision_never_continues():
    items, inv, ideas, recon = fixture()
    ideas[1]["revision"] += 1
    with pytest.raises(ValueError, match="snapshot changed"):
        call(items, inv, ideas, recon, "exception", "prepare_shadow_draft")
    current = c.reconcile(items, inv["inventory_sha256"], ideas, True)
    v, _, _ = call(items, inv, ideas, current, "exception", "prepare_shadow_draft")
    assert v["saved_idea_revision"] == 2
