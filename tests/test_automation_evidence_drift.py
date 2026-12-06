"""Evidence drift: later runs of reviewed families and step sequences the review never saw."""
import pytest

from server import automation_evidence_drift as drift_module
from server import automation_pipeline as pipeline
from server import workflow_evidence
from shared.external_ai_proposal import digest
from test_external_ai_proposal import evidence, proposal


def _run(run_id, start, end, steps, family="family:invoice"):
    return {"execution_id": run_id, "family_key": family, "started_at": start, "ended_at": end, "steps": steps}


PINNED = [_run("run-a", "2026-11-02T09:00:00Z", "2026-11-02T09:10:00Z", ["mail", "crm"]),
          _run("run-b", "2026-11-03T09:00:00Z", "2026-11-03T09:12:00Z", ["mail", "crm"])]


def test_fingerprint_is_content_free_and_needs_runs():
    pinned = drift_module.fingerprint({"executions": PINNED})
    assert pinned["family_keys"] == ["family:invoice"] and pinned["run_count"] == 2
    assert pinned["latest_run_ended_at"] == "2026-11-03T09:12:00Z"
    assert len(pinned["step_variant_sha256"]) == 1 and "mail" not in str(pinned)
    assert pinned["step_variant_tokens"] == [sorted(drift_module._step_tokens(["mail", "crm"]))]
    assert drift_module.fingerprint({"executions": []}) is None


def test_drift_counts_later_runs_and_new_step_sequences(monkeypatch):
    later = [_run("run-old", "2026-11-01T09:00:00Z", "2026-11-01T09:05:00Z", ["mail", "approval", "crm"]),
             _run("run-c", "2026-11-05T09:00:00Z", "2026-11-05T09:10:00Z", ["mail", "crm"]),
             _run("run-d", "2026-11-06T09:00:00Z", "2026-11-06T09:30:00Z", ["mail", "approval", "crm"]),
             _run("run-e", "2026-11-06T10:00:00Z", "2026-11-06T10:30:00Z", ["sheet"], family="family:other")]
    monkeypatch.setattr(workflow_evidence, "derive_executions", lambda raw: later)
    result = drift_module.drift(drift_module.fingerprint({"executions": PINNED}), _raw_events=[{}])
    assert result["related_runs"] == 2  # earlier runs and unrelated steps are left out
    assert (result["runs_with_new_step_sequence"], result["new_step_sequence_count"]) == (1, 1)
    assert result["new_step_sequence_execution_ids"] == ["run-d"]
    assert result["no_drift_proves_unchanged_process"] is False and result["policy_changed"] is False


def test_pipeline_idea_keeps_the_fingerprint_and_reports_drift(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)
    b = evidence()
    b["executions"] = PINNED
    idea = pipeline.create_from_proposal({"title": "Drift", "evidence": b, "evidence_sha256": digest(b),
                                          "proposal": proposal(b)})
    assert idea["proposal_review"]["evidence_fingerprint"]["run_count"] == 2
    seen = {}
    def fake_drift(pinned, **kw):
        seen["pinned"] = pinned
        return {"related_runs": 0}
    monkeypatch.setattr(drift_module, "drift", fake_drift)
    assert pipeline.evidence_drift(idea["idea_id"]) == {"related_runs": 0}
    assert seen["pinned"] == idea["proposal_review"]["evidence_fingerprint"]
    manual = pipeline.create({"title": "Manual idea"})
    with pytest.raises(pipeline.PipelineError, match="no reviewed evidence fingerprint"):
        pipeline.evidence_drift(manual["idea_id"])


def test_a_changed_sequence_under_a_new_family_key_is_still_related(monkeypatch):
    # Family keys follow exact structure: the changed run has its own key but shares most steps.
    pinned = drift_module.fingerprint({"executions": [_run("run-a", "2026-11-02T09:00:00Z", "2026-11-02T09:10:00Z",
                                                           ["mail", "crm", "sheet", "slack"], family="s:1")]})
    changed = _run("run-x", "2026-11-04T09:00:00Z", "2026-11-04T09:20:00Z",
                   ["mail", "crm", "approval", "sheet", "slack"], family="s:2")
    unrelated = _run("run-y", "2026-11-04T10:00:00Z", "2026-11-04T10:20:00Z", ["jira", "zendesk"], family="s:3")
    monkeypatch.setattr(workflow_evidence, "derive_executions", lambda raw: [changed, unrelated])
    result = drift_module.drift(pinned, _raw_events=[{}])
    assert result["related_runs"] == 1 and result["new_step_sequence_execution_ids"] == ["run-x"]
