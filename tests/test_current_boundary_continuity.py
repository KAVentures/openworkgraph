"""Continuity views respect the durable recording boundary on every read."""
import json
import sqlite3
from types import SimpleNamespace

from server import agent_execution_trace_routes, context_pulse_routes


def _request():
    return SimpleNamespace(headers={"X-OpenWorkGraph-Context": "ai"})


def test_pulse_uses_durable_boundary_and_normalizes_timestamp_encodings(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-08T08:00:00Z")
    state = tmp_path / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-10-08T10:00:00+02:00", "generation": 1}))
    monkeypatch.setattr(context_pulse_routes, "active_ai_history_access", lambda: {"mode": "off"})
    result = {"recent_evidence": [{"event_id": "old", "observed_at": "2026-10-08T07:59:59Z"},
                                  {"event_id": "current", "observed_at": "2026-10-08T08:01:00"}],
              "findings": [{"id": "aggregate"}]}
    context_pulse_routes._ai_history_filter(result, _request())
    assert [row["event_id"] for row in result["recent_evidence"]] == ["current"]
    assert result["findings"] == []
    state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))
    result = {"recent_evidence": [{"event_id": "previous", "observed_at": "2026-10-08T08:30:00Z"}],
              "findings": []}
    context_pulse_routes._ai_history_filter(result, _request())
    assert result["recent_evidence"] == []
    state.write_text("invalid")
    result = {"recent_evidence": [{"event_id": "unknown", "observed_at": "2026-10-08T10:00:00Z"}]}
    context_pulse_routes._ai_history_filter(result, _request())
    assert result["recent_evidence"] == []


def test_continuity_and_browser_routes_use_validated_current_start(tmp_path, monkeypatch):
    from server import ai_access, db, local_browser_ai_runs, recent_resource_references, work_resumption

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-08T08:00:00Z")
    state = tmp_path / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))
    monkeypatch.setattr(db, "connect", lambda: sqlite3.connect(":memory:"))
    monkeypatch.setattr(context_pulse_routes, "active_ai_history_access", lambda: {"mode": "off"})
    monkeypatch.setattr(agent_execution_trace_routes, "_require_agent_report_read", lambda _request: None)
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    monkeypatch.setattr(recent_resource_references, "reference_tail", lambda _conn, **kw: kw)
    monkeypatch.setattr(work_resumption, "resumption_candidates", lambda _conn, **kw: kw)
    monkeypatch.setattr(local_browser_ai_runs, "local_web_ai_runs", lambda _conn, **kw: kw)
    from shared import history_policy
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: {"mode": "off"})
    for read in (context_pulse_routes.get_continuity_references,
                 context_pulse_routes.get_work_resumption,
                 agent_execution_trace_routes.get_local_browser_ai_runs):
        assert read(_request())["run_started_at"] == "2026-10-08T09:00:00Z"
        state.write_text("invalid")
        assert read(_request())["run_started_at"] is None
        state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))


def test_source_receipt_requires_valid_durable_current_boundary(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException
    from server import ai_access, process_source_rule_checks, workflow_evidence_routes
    from shared import history_policy

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-08T08:00:00Z")
    state = tmp_path / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: {"mode": "off"})
    calls = []
    monkeypatch.setattr(process_source_rule_checks, "current_source_state_receipt",
                        lambda _selection, **kw: calls.append(kw) or {"ok": True})
    ref = "owg:r:" + "a" * 32
    workflow_evidence_routes.get_record_state_receipt(ref, "stripe_invoice", True)
    assert calls == [{"evidence_window": {"since": "2026-10-08T09:00:00+00:00"}}]
    state.write_text("invalid")
    with pytest.raises(HTTPException) as error:
        workflow_evidence_routes.get_record_state_receipt(ref, "stripe_invoice", True)
    assert error.value.status_code == 403 and len(calls) == 1


def test_source_receipt_does_not_return_after_consent_or_run_changes(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException
    from server import ai_access, process_source_rule_checks, workflow_evidence_routes
    from shared import history_policy

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-08T08:00:00Z")
    state = tmp_path / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    lease = {"mode": "selected_range", "since": "2026-10-08T08:00:00Z", "until": "2026-10-08T09:00:00Z"}
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: lease)

    def revoke(*_args, **_kw):
        lease["mode"] = "off"
        return {"sensitive": "must not return"}

    monkeypatch.setattr(process_source_rule_checks, "current_source_state_receipt", revoke)
    ref = "owg:r:" + "a" * 32
    with pytest.raises(HTTPException) as error:
        workflow_evidence_routes.get_record_state_receipt(ref, "stripe_invoice", True)
    assert error.value.status_code == 403 and "history access changed" in error.value.detail

    def new_run(*_args, **_kw):
        state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 3}))
        return {"sensitive": "must not return"}

    monkeypatch.setattr(process_source_rule_checks, "current_source_state_receipt", new_run)
    with pytest.raises(HTTPException) as error:
        workflow_evidence_routes.get_record_state_receipt(ref, "stripe_invoice", True)
    assert error.value.status_code == 403 and "boundary changed" in error.value.detail


def test_continuity_routes_recheck_grant_and_recording_generation(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException
    from server import ai_access, db, recent_resource_references, work_resumption

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    state = tmp_path / "capture_control.json"
    started = "2026-10-08T09:00:00Z"
    lease = {"mode": "all_saved"}
    monkeypatch.setattr(context_pulse_routes, "active_ai_history_access", lambda: lease)
    monkeypatch.setattr(context_pulse_routes, "history_generation", lambda: 1)
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    monkeypatch.setattr(db, "connect", lambda: sqlite3.connect(":memory:"))

    for module, name, route in (
        (recent_resource_references, "reference_tail", context_pulse_routes.get_continuity_references),
        (work_resumption, "resumption_candidates", context_pulse_routes.get_work_resumption),
    ):
        for change in ("lease", "recording"):
            lease["mode"] = "all_saved"
            state.write_text(json.dumps({"run_started_at": started, "generation": 2}))

            def during_read(*_args, **_kwargs):
                if change == "lease":
                    lease["mode"] = "off"
                else:
                    state.write_text(json.dumps({"run_started_at": started, "generation": 3}))
                return {"sensitive": "must not return"}

            monkeypatch.setattr(module, name, during_read)
            with pytest.raises(HTTPException) as error:
                route(_request())
            assert error.value.status_code == 403


def test_pulse_rechecks_recording_generation_even_when_timestamp_is_unchanged(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException
    from server import ai_access

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    state = tmp_path / "capture_control.json"
    started = "2026-10-08T09:00:00Z"
    state.write_text(json.dumps({"run_started_at": started, "generation": 2}))
    monkeypatch.setattr(context_pulse_routes, "active_ai_history_access", lambda: {"mode": "off"})
    monkeypatch.setattr(context_pulse_routes, "history_generation", lambda: 1)
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)

    def during_read(**_kwargs):
        state.write_text(json.dumps({"run_started_at": started, "generation": 3}))
        return {"next_cursor": "cursor", "recent_evidence": [], "findings": []}

    monkeypatch.setattr(context_pulse_routes, "context_pulse", during_read)
    with pytest.raises(HTTPException) as error:
        context_pulse_routes.get_context_pulse(_request())
    assert error.value.status_code == 403
