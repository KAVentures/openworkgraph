"""Independent structural agent retrieval when desktop observations are missing."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from mcp_server.continuity import continuity_agent_window


NOW = datetime(2026, 10, 14, 12, tzinfo=timezone.utc)
SNAPSHOT = NOW - timedelta(minutes=5)


def test_quiet_desktop_uses_bounded_snapshot_relative_agent_window():
    window = continuity_agent_window([], SNAPSHOT.isoformat(), now=NOW)
    assert window == {
        "since": (SNAPSHOT - timedelta(hours=24)).isoformat(),
        "until": SNAPSHOT.isoformat(),
        "basis": "recent_24_hour_agent_fallback",
        "upper_bound_basis": "pulse_snapshot",
    }


@pytest.mark.parametrize("snapshot", [None, "", "invalid", "2026-10-14T11:00:00", "2026-10-15T00:00:00Z"])
def test_missing_invalid_or_future_snapshot_uses_bounded_query_clock(snapshot):
    window = continuity_agent_window([], snapshot, now=NOW)
    assert window["since"] == (NOW - timedelta(hours=24)).isoformat()
    assert window["until"] == NOW.isoformat()
    assert window["upper_bound_basis"] == "query_clock"


def test_observation_anchor_uses_earliest_valid_pre_snapshot_time():
    observations = [
        {"observed_at": (SNAPSHOT - timedelta(minutes=5)).isoformat()},
        {"observed_at": (SNAPSHOT + timedelta(hours=1)).isoformat()},
        {"observed_at": "bad"},
        {"observed_at": (SNAPSHOT - timedelta(hours=2)).isoformat()},
    ]
    window = continuity_agent_window(observations, SNAPSHOT.isoformat(), now=NOW)
    assert window["since"] == (SNAPSHOT - timedelta(hours=2, minutes=10)).isoformat()
    assert window["until"] == SNAPSHOT.isoformat()
    assert window["basis"] == "earliest_observation_minus_ten_minutes"


def test_future_only_observations_do_not_anchor_query():
    window = continuity_agent_window(
        [{"observed_at": (SNAPSHOT + timedelta(minutes=1)).isoformat()}],
        SNAPSHOT.isoformat(), now=NOW,
    )
    assert window["basis"] == "recent_24_hour_agent_fallback"


def test_naive_query_clock_fails_closed():
    with pytest.raises(ValueError, match="timezone aware"):
        continuity_agent_window([], None, now=NOW.replace(tzinfo=None))


def test_agent_only_overview_exposes_observed_run_without_inventing_resources(monkeypatch):
    from mcp_server import compact

    snapshot = "2026-10-14T12:00:00+00:00"
    agent = {
        "execution_id": "execution:0123456789abcdef",
        "started_at": "2026-10-14T11:00:00+00:00",
        "ended_at": "2026-10-14T11:01:00+00:00",
        "agent": {"framework": "codex"},
        "outcome_status": "success",
    }
    calls = []

    def get(path, params=None):
        calls.append((path, params))
        if path == "/v1/workflow-trace":
            return {"rows": []}
        if path == "/v1/history/ai-access":
            return {"access": {"mode": "off"}, "history_state_fingerprint": "a" * 64}
        if path == "/v1/context-pulse":
            return {"recent_evidence": [], "snapshot_at": snapshot}
        if path == "/v1/continuity-references":
            return {"recent_evidence": []}
        if path == "/v1/agent-execution-traces":
            return {"executions": [agent], "evidence_rows_considered": 2,
                    "evidence_scan_truncated": False, "history_access_limited": True,
                    "since": params["since"], "until": params["until"]}
        if path == "/v1/work-resumption":
            return {"candidates": []}
        if path == "/v1/tasks":
            return {"tasks": [], "patterns": []}
        if path == "/v1/semantic-activity":
            return {"events": []}
        raise AssertionError(path)

    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda name, data: data)
    result = compact.get_current_work_context()
    context = result["continuity_context"]
    assert context["resources"] == []
    assert [item["execution_id"] for item in context["agent_runs"]] == [agent["execution_id"]]
    assert context["agent_source_status"] == "available"
    assert context["agent_lookup"]["requested_window"]["basis"] == "recent_24_hour_agent_fallback"
    assert context["agent_lookup"]["history_access_limited"] is True
    assert context["resource_agent_relations"] == []
    assert result["orientation"]["nearby_agent_runs_available"] is True
    assert any(hint["tool"] == "get_agent_runs" for hint in result["navigation_hints"])
    params, = [params for path, params in calls if path == "/v1/agent-execution-traces"]
    assert params["since"] == "2026-10-13T12:00:00+00:00"
    assert params["until"] == snapshot
    assert params["limit"] == 12
    reference_params, = [params for path, params in calls if path == "/v1/continuity-references"]
    assert reference_params["snapshot_at"] == params["until"]


@pytest.mark.parametrize("status,detail,expected", [
    (403, "Saved-history AI access does not cover agent evidence", True),
    (403, "History access changed during agent evidence lookup", True),
    (403, "History access changed during reference lookup", True),
    (403, "History access changed during browser AI run lookup", True),
    (403, "History access changed during retrieval", True),
    (403, "authentication required", False),
    (401, "Saved-history AI access does not cover agent evidence", False),
    (403, {"malformed": "detail"}, False),
])
def test_history_denial_classification_uses_specific_http_detail(status, detail, expected):
    import httpx
    from mcp_server.compact import _history_access_problem

    request = httpx.Request("GET", "http://localhost/v1/agent-execution-traces")
    response = httpx.Response(status, json={"detail": detail}, request=request)
    with pytest.raises(httpx.HTTPStatusError) as error:
        response.raise_for_status()
    assert _history_access_problem(error.value) is expected


@pytest.mark.parametrize("snapshot", [None, "invalid", "2999-01-01T00:00:00Z"])
@pytest.mark.parametrize("deny_reference", [False, True])
def test_quiet_overview_uses_shared_fallback_clock_and_reports_reference_denial(monkeypatch, snapshot, deny_reference):
    from mcp_server import compact

    calls = []

    def get(path, params=None):
        calls.append((path, params))
        if path == "/v1/workflow-trace":
            return {"rows": []}
        if path == "/v1/history/ai-access":
            return {"access": {"mode": "off"}, "history_state_fingerprint": "a" * 64}
        if path == "/v1/context-pulse":
            return {"recent_evidence": [], "snapshot_at": snapshot}
        if path == "/v1/continuity-references":
            if deny_reference:
                raise RuntimeError("History access changed during reference lookup")
            return {"recent_evidence": [], "reference_rows_examined": True,
                    "reference_rows_invalid": -1, "history_access_limited": 0}
        if path == "/v1/agent-execution-traces":
            return {"executions": []}
        if path == "/v1/work-resumption":
            return {"candidates": []}
        if path == "/v1/tasks":
            return {"tasks": [], "patterns": []}
        if path == "/v1/semantic-activity":
            return {"events": []}
        raise AssertionError(path)

    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda name, data: data)
    graph = compact.get_current_work_context()["continuity_context"]
    reference_params, = [params for path, params in calls if path == "/v1/continuity-references"]
    agent_params, = [params for path, params in calls if path == "/v1/agent-execution-traces"]
    assert reference_params["snapshot_at"] == agent_params["until"]
    info = graph["reference_tail"]
    assert info["snapshot_basis"] == "query_clock"
    assert graph["agent_lookup"]["requested_window"]["upper_bound_basis"] == "query_clock"
    if deny_reference:
        assert info["status"] == "history_access_limited"
    else:
        assert info["status"] == "available"
        assert not info["server_snapshot_confirmed"]
        assert "reference_rows_examined" not in info
        assert "reference_rows_invalid" not in info
        assert "history_access_limited" not in info
