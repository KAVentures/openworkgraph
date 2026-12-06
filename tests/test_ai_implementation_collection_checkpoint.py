"""Private exact collection checkpoints retain failures and replay every stage."""
import copy
import json

import pytest

from shared import ai_implementation_collection_checkpoint as checkpoint
from shared import ai_implementation_evidence_collection as collection
from shared import ai_implementation_review as contract
from test_ai_implementation_evidence_collection import window, plan, retrieved, failed, selection, inspect


def inputs(stage="selected_packet"):
    a = window()
    b = window("missing", "2026-11-21T10:00:00.000Z", "2026-11-21T12:00:00.000Z",
               ids=["execution:"+"c"*16], purpose="exception_examples")
    p = plan(a, b)
    reads = [retrieved(a, duration=1.0, title="Private selected observed example"), failed(b, "request_refused")]
    reads[1]["failure_note"] = "Private failure note"
    x = {"plan_json": json.dumps(p, ensure_ascii=False, indent=2)+"\n", "plan_sha256": p["plan_sha256"],
         "reads": reads, "report_sha256": None, "selection": None}
    if stage != "collection":
        r = inspect(p, reads)
        x["report_sha256"] = r["report_sha256"]
    if stage == "selected_packet":
        s = selection(p, ["routine"], omission_note="Reviewed missing exception", confirm_omissions_reviewed=True)
        receipt, packet = collection.prepare(p, p["plan_sha256"], reads, r["report_sha256"], s, True)
        x["selection"] = {"spec": s, "selection_sha256": receipt["selection_sha256"], "packet_sha256": packet["packet_sha256"]}
    return x


@pytest.mark.parametrize("stage", ["collection", "inspected", "selected_packet"])
def test_checkpoint_exact_private_replay(stage):
    x = inputs(stage)
    v, replay = checkpoint.create(x, confirmed=True)
    raw = contract._json(v).decode("utf-8")
    restored, result = checkpoint.restore(raw, v["checkpoint_sha256"], confirmed=True)
    assert restored == v and result == replay
    assert v["retained_stage"] == stage
    assert v["inputs"] == x
    assert "1.0" in v["inputs"]["reads"][0]["source_json"]
    assert v["inputs"]["reads"][1]["failure_note"] == "Private failure note"
    assert v["contains_private_original_evidence"] is True
    assert v["contains_private_declared_notes"] is True
    assert v["local_private_retention_required"] is True
    assert v["credentials_scanned_or_redacted"] is False
    assert v["approval_restored"] is False
    assert v["final_editor_selection_restored"] is False
    assert v["fresh_live_read_performed"] is False
    assert v["external_sharing_authorized"] is False
    assert (result["report"] is not None) == (stage != "collection")
    assert (result["receipt"] is not None) == (stage == "selected_packet")
    assert (result["packet_preview"] is not None) == (stage == "selected_packet")
    assert result["plan"]["plan_sha256"] == x["plan_sha256"]
    if stage == "selected_packet":
        assert result["receipt"]["selection_sha256"] == x["selection"]["selection_sha256"]
        assert result["packet_preview"]["packet_sha256"] == x["selection"]["packet_sha256"]


@pytest.mark.parametrize("mutation", ["plan_pin", "plan_text", "missing_read", "wrong_source", "wrong_report", "wrong_selection",
    "wrong_packet", "selection_changed", "missing_report", "extra_field", "failure_note_changed", "source_numeric_changed"])
def test_checkpoint_refuses_changed_retained_stages(mutation):
    x = inputs()
    if mutation == "plan_pin":
        x["plan_sha256"] = "0"*64
    elif mutation == "plan_text":
        x["plan_json"] = x["plan_json"].replace("Department sample", "Changed scope")
    elif mutation == "missing_read":
        x["reads"].pop()
    elif mutation == "wrong_source":
        x["reads"][0]["source_json"] = "{}"
    elif mutation == "wrong_report":
        x["report_sha256"] = "0"*64
    elif mutation == "wrong_selection":
        x["selection"]["selection_sha256"] = "0"*64
    elif mutation == "wrong_packet":
        x["selection"]["packet_sha256"] = "0"*64
    elif mutation == "selection_changed":
        x["selection"]["spec"]["omission_note"] = "Different explanation"
    elif mutation == "missing_report":
        x["report_sha256"] = None
    elif mutation == "extra_field":
        x["approval"] = True
    elif mutation == "failure_note_changed":
        x["reads"][1]["failure_note"] = "Changed failure declaration"
    else:
        x["reads"][0]["source_json"] = x["reads"][0]["source_json"].replace("1.0", "1")
    with pytest.raises(ValueError):
        checkpoint.create(x, confirmed=True)


@pytest.mark.parametrize("key", ["approval_restored", "execution_authorized", "fresh_live_read_performed", "external_sharing_authorized",
                                  "final_editor_selection_restored", "representative_sample_verified"])
def test_resealed_unsupported_authority_is_refused(key):
    v, _ = checkpoint.create(inputs(), confirmed=True)
    changed = copy.deepcopy(v)
    changed[key] = True
    del changed["checkpoint_sha256"]
    changed["checkpoint_sha256"] = contract._digest(changed)
    with pytest.raises(ValueError):
        checkpoint.restore(contract._json(changed).decode("utf-8"), changed["checkpoint_sha256"], confirmed=True)


def test_wrong_pin_explicit_confirmation_and_restore_budget(monkeypatch):
    x = inputs()
    v, _ = checkpoint.create(x, confirmed=True)
    raw = contract._json(v).decode("utf-8")
    with pytest.raises(ValueError):
        checkpoint.create(x, confirmed=False)
    with pytest.raises(ValueError):
        checkpoint.restore(raw, v["checkpoint_sha256"], confirmed=False)
    with pytest.raises(ValueError):
        checkpoint.restore(raw, "0"*64, confirmed=True)
    monkeypatch.setattr(checkpoint, "MAX_REQUEST", len(raw.encode()))
    with pytest.raises(ValueError):
        checkpoint.create(x, confirmed=True)
    monkeypatch.setattr(checkpoint, "MAX_BYTES", 100)
    with pytest.raises(ValueError):
        checkpoint.create(x, confirmed=True)
