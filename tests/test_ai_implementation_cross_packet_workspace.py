"""Private cross-packet replay preserves original text and refuses stale authority."""
import copy
import json

import pytest

from shared import ai_implementation_cross_packet_checkpoint as checkpoint
from shared import ai_implementation_cross_packet_portfolio as cross
from shared import ai_implementation_review as contract
from test_ai_implementation_cross_packet_portfolio import sample, assess, work


def inputs(compared=True):
    items = sample()
    inv, plan = work(items, {"routine": assess(), "exception": assess(cases=("10", "20"), risk="medium")})
    x = {"items": items, "inventory_sha256": inv["inventory_sha256"], "worklist_json": None, "comparison_sha256": None}
    if compared:
        comparison = cross.compare(items, inv["inventory_sha256"], plan, True)
        x["worklist_json"] = json.dumps(plan, ensure_ascii=False, indent=2)+"\n"
        x["comparison_sha256"] = comparison["comparison_sha256"]
    return x


@pytest.mark.parametrize("compared", [False, True])
def test_private_workspace_replays_all_retained_exact_stages(compared):
    x = inputs(compared)
    v, result = checkpoint.create(x, True)
    raw = contract._json(v).decode("utf-8")
    restored, replay = checkpoint.restore(raw, v["workspace_sha256"], True)
    assert restored == v
    assert replay == result
    assert v["inputs"] == x
    assert v["retained_stage"] == ("reviewed_comparison" if compared else "reviewed_inventory")
    assert v["retained_comparison_replayed"] is compared
    assert v["contains_private_original_checkpoints"] is True
    assert v["original_checkpoint_texts_preserved"] is True
    assert v["retained_inventory_replayed"] is True
    assert v["local_private_retention_required"] is True
    for flag in checkpoint.FLAGS:
        assert v[flag] is checkpoint.FLAGS[flag]
    assert replay["inventory"]["inventory_sha256"] == x["inventory_sha256"]
    assert (replay["comparison"] is not None) is compared
    if compared:
        assert replay["comparison"]["comparison_sha256"] == x["comparison_sha256"]
        assert replay["worklist"] == json.loads(x["worklist_json"])
        assert replay["comparison"]["candidate_count"] == 4
    else:
        assert replay["worklist"] is None
    assert "Original private observed example" in raw


@pytest.mark.parametrize("mutation", ["inventory_pin", "comparison_pin", "checkpoint_text", "missing_item", "order",
    "changed_assumption", "unconfirmed_assumption", "missing_worklist", "missing_comparison", "extra_snapshot"])
def test_private_workspace_refuses_changed_retained_stages(mutation):
    x = inputs()
    if mutation == "inventory_pin":
        x["inventory_sha256"] = "0"*64
    elif mutation == "comparison_pin":
        x["comparison_sha256"] = "0"*64
    elif mutation == "checkpoint_text":
        x["items"][0]["checkpoint_json"] += " "
    elif mutation == "missing_item":
        x["items"].pop()
    elif mutation == "order":
        x["items"].reverse()
    elif mutation == "changed_assumption":
        plan = json.loads(x["worklist_json"])
        plan["candidates"][0]["assessment"]["basis_note"] = "Changed reviewed declaration"
        x["worklist_json"] = json.dumps(plan)
    elif mutation == "unconfirmed_assumption":
        plan = json.loads(x["worklist_json"])
        plan["confirm_human_reviewed_assumptions"] = False
        x["worklist_json"] = json.dumps(plan)
    elif mutation == "missing_worklist":
        x["worklist_json"] = None
    elif mutation == "missing_comparison":
        x["comparison_sha256"] = None
    else:
        x["current_portfolio_snapshot"] = {}
    with pytest.raises(ValueError):
        checkpoint.create(x, True)


@pytest.mark.parametrize("flag", ["current_portfolio_snapshot_retained", "current_portfolio_snapshot_restored",
    "editor_selection_restored", "planning_write_preview_restored", "final_confirmation_restored",
    "execution_authorized", "company_approval_granted", "external_sharing_authorized"])
def test_resealed_unexpected_authority_refused(flag):
    v, _ = checkpoint.create(inputs(), True)
    changed = copy.deepcopy(v)
    changed[flag] = True
    del changed["workspace_sha256"]
    changed["workspace_sha256"] = contract._digest(changed)
    with pytest.raises(ValueError):
        checkpoint.restore(contract._json(changed).decode("utf-8"), changed["workspace_sha256"], True)


def test_wrong_pin_explicit_confirmation_duplicate_keys_and_encoded_budget(monkeypatch):
    x = inputs()
    v, _ = checkpoint.create(x, True)
    raw = contract._json(v).decode("utf-8")
    with pytest.raises(ValueError):
        checkpoint.create(x, False)
    with pytest.raises(ValueError):
        checkpoint.restore(raw, v["workspace_sha256"], False)
    with pytest.raises(ValueError):
        checkpoint.restore(raw, "0"*64, True)
    with pytest.raises(ValueError):
        checkpoint.restore('{"format":"a","format":"b"}', v["workspace_sha256"], True)
    monkeypatch.setattr(checkpoint, "MAX_REQUEST", len(raw.encode("utf-8")))
    with pytest.raises(ValueError):
        checkpoint.create(x, True)
    monkeypatch.setattr(checkpoint, "MAX_BYTES", 100)
    with pytest.raises(ValueError):
        checkpoint.create(x, True)
