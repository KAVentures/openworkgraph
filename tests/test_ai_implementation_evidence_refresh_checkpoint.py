"""Exact private original/fresh checkpoint preparation and restoration."""
import copy
import json

import pytest

from shared import ai_implementation_review as contract
from shared import ai_implementation_evidence_refresh as refresh
from shared import ai_implementation_evidence_refresh_checkpoint as checkpoint
from shared import ai_opportunity_handoff as handoff
from test_ai_implementation_evidence_refresh import evidence, setup
from test_ai_implementation_review import proposal


def inputs(stage="reviewed_revision", include_old=False):
    a, p, b, opts = setup([evidence(duration=1.0)], [evidence(duration=1, title="Fresh exception")])
    old_preview = handoff.prepare({"sources": a, "proposal": p, "title": "Original reviewed title", "description": "Original details"})
    comp = refresh.compare(a, p, b, **opts)
    result = {
        "original_sources": [json.dumps(s, ensure_ascii=False, indent=2)+"\n" for s in a],
        "original_max_bytes": 524288, "original_packet_sha256": opts["original_packet_sha256"],
        "original_proposal_json": json.dumps(p, ensure_ascii=False, indent=2)+"\n",
        "original_title": "Original reviewed title", "original_description": "Original details",
        "original_preview_sha256": old_preview["preview_sha256"], "original_proposal_sha256": opts["original_proposal_sha256"],
        "fresh_sources": [json.dumps(s, ensure_ascii=False, indent=2)+"\n" for s in b],
        "fresh_max_bytes": opts["fresh_max_bytes"], "fresh_packet_sha256": opts["fresh_packet_sha256"],
        "comparison_sha256": comp["comparison_sha256"], "authoring": None, "revision": None,
    }
    if stage != "comparison":
        author = refresh.authoring(a, p, b, expected_comparison_sha256=comp["comparison_sha256"],
                                    include_original_evidence=include_old, **opts)
        result["authoring"] = {"include_original_evidence": include_old, "authoring_sha256": author["authoring_sha256"]}
    if stage == "reviewed_revision":
        candidate = proposal(b)
        candidate["steps"][0]["text"] = "Review exception independently"
        revision, preview = refresh.review_revision(a, p, b, candidate,
            expected_comparison_sha256=comp["comparison_sha256"], expected_authoring_sha256=author["authoring_sha256"],
            include_original_evidence=include_old, **opts)
        result["revision"] = {
            "revised_proposal_json": json.dumps(candidate, ensure_ascii=False, indent=2)+"\n",
            "revision_sha256": revision["revision_sha256"], "fresh_proposal_sha256": revision["fresh_proposal_sha256"],
            "fresh_structural_preview_sha256": preview["preview_sha256"],
        }
    return result


@pytest.mark.parametrize("stage", ["comparison", "authoring", "reviewed_revision"])
@pytest.mark.parametrize("include_old", [False, True])
def test_checkpoint_replays_exact_retained_stages_and_original_raw_text(stage, include_old):
    x = inputs(stage, include_old)
    value, replay = checkpoint.create(x, confirmed=True)
    raw = contract._json(value).decode("utf-8")
    restored, restored_replay = checkpoint.restore(raw, value["checkpoint_sha256"], confirmed=True)
    assert restored == value
    assert replay == restored_replay
    assert value["retained_stage"] == stage
    assert value["inputs"] == x
    assert "1.0" in value["inputs"]["original_sources"][0]
    assert value["contains_returned_proposal"] == (stage == "reviewed_revision")
    assert replay["original_packet_preview"]["packet_sha256"] == x["original_packet_sha256"]
    assert replay["original_structural_preview"]["preview_sha256"] == x["original_preview_sha256"]
    assert replay["fresh_packet_preview"]["packet_sha256"] == x["fresh_packet_sha256"]
    assert replay["comparison"]["comparison_sha256"] == x["comparison_sha256"]
    assert (replay["authoring"] is not None) == (stage != "comparison")
    assert (replay["revision"] is not None) == (stage == "reviewed_revision")
    assert (replay["fresh_structural_preview"] is not None) == (stage == "reviewed_revision")
    assert value["approval_restored"] is False
    assert value["execution_authorized"] is False
    assert value["credentials_scanned_or_redacted"] is False
    assert "contains_credentials" not in value
    assert value["original_ordinary_review_required_on_restore"] is True
    assert value["fresh_ordinary_review_required_before_candidate_use"] is True
    assert value["external_sharing_authorized"] is False


@pytest.mark.parametrize("change", ["old_pin", "old_preview", "old_proposal_pin", "old_title", "fresh_pin", "comparison_pin",
    "author_pin", "revision_pin", "candidate_pin", "candidate_preview", "author_scope", "missing_authoring", "extra_field",
    "duplicate_keys", "changed_old_source", "changed_fresh_source", "candidate_changed"])
def test_checkpoint_refuses_changed_basis_and_incomplete_retained_stage(change):
    x = inputs()
    if change == "old_pin":
        x["original_packet_sha256"] = "0"*64
    elif change == "old_preview":
        x["original_preview_sha256"] = "0"*64
    elif change == "old_proposal_pin":
        x["original_proposal_sha256"] = "0"*64
    elif change == "old_title":
        x["original_title"] = "Different human-entered title"
    elif change == "fresh_pin":
        x["fresh_packet_sha256"] = "0"*64
    elif change == "comparison_pin":
        x["comparison_sha256"] = "0"*64
    elif change == "author_pin":
        x["authoring"]["authoring_sha256"] = "0"*64
    elif change == "revision_pin":
        x["revision"]["revision_sha256"] = "0"*64
    elif change == "candidate_pin":
        x["revision"]["fresh_proposal_sha256"] = "0"*64
    elif change == "candidate_preview":
        x["revision"]["fresh_structural_preview_sha256"] = "0"*64
    elif change == "author_scope":
        x["authoring"]["include_original_evidence"] = True
    elif change == "missing_authoring":
        x["authoring"] = None
    elif change == "extra_field":
        x["approval"] = True
    elif change == "duplicate_keys":
        x["original_proposal_json"] = '{"format":"a","format":"b"}'
    elif change == "changed_old_source":
        x["original_sources"][0] = x["original_sources"][0].replace("1.0", "1")
    elif change == "changed_fresh_source":
        x["fresh_sources"][0] = x["fresh_sources"][0].replace("Fresh exception", "Changed source")
    elif change == "candidate_changed":
        x["revision"]["revised_proposal_json"] = x["revision"]["revised_proposal_json"].replace("Review exception independently", "Changed")
    with pytest.raises(ValueError):
        checkpoint.create(x, confirmed=True)


def test_checkpoint_requires_independent_pin_and_rejects_resealed_authority():
    x = inputs()
    value, _ = checkpoint.create(x, confirmed=True)
    raw = contract._json(value).decode("utf-8")
    with pytest.raises(ValueError):
        checkpoint.create(x, confirmed=False)
    with pytest.raises(ValueError):
        checkpoint.restore(raw, value["checkpoint_sha256"], confirmed=False)
    with pytest.raises(ValueError):
        checkpoint.restore(raw, "0"*64, confirmed=True)
    for k in ("approval_restored", "execution_authorized", "external_sharing_authorized", "semantic_correctness_verified"):
        changed = copy.deepcopy(value)
        changed[k] = True
        del changed["checkpoint_sha256"]
        changed["checkpoint_sha256"] = contract._digest(changed)
        with pytest.raises(ValueError):
            checkpoint.restore(contract._json(changed).decode("utf-8"), changed["checkpoint_sha256"], confirmed=True)


def test_checkpoint_budget_and_escaped_restore_envelope(monkeypatch):
    x = inputs()
    value, _ = checkpoint.create(x, confirmed=True)
    raw = contract._json(value).decode("utf-8")
    monkeypatch.setattr(checkpoint, "MAX_REQUEST", len(raw.encode()))
    with pytest.raises(ValueError):
        checkpoint.create(x, confirmed=True)
    monkeypatch.setattr(checkpoint, "MAX_BYTES", 100)
    with pytest.raises(ValueError):
        checkpoint.create(x, confirmed=True)
