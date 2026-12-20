"""History consistency across multiple independently authorized evidence reads."""
from __future__ import annotations

import pytest

from mcp_server.overview_history_guard import (
    read_overview_history_fence,
    require_unchanged_overview_history,
)
from mcp.server.mcpserver.exceptions import ToolError
from server.continuity_history_response import history_state_fingerprint


RUN = "2026-10-14T09:00:00Z"
GRANT = {"mode": "all_saved", "since": None, "until": None,
         "granted_at": "2026-10-14T08:00:00Z", "expires_at": "2026-10-14T11:00:00Z"}


def policy(grant=None, generation=1, run=RUN):
    grant = dict(GRANT if grant is None else grant)
    return {"access": grant, "history_state_fingerprint": history_state_fingerprint(grant, generation, run)}


def test_fingerprint_is_canonical_but_binds_every_scope_component():
    original = history_state_fingerprint(GRANT, 1, RUN)
    assert len(original) == 64
    assert history_state_fingerprint(dict(reversed(list(GRANT.items()))), 1, RUN) == original
    assert len({
        original,
        history_state_fingerprint({**GRANT, "mode": "off"}, 1, RUN),
        history_state_fingerprint({**GRANT, "since": RUN}, 1, RUN),
        history_state_fingerprint({**GRANT, "until": RUN}, 1, RUN),
        history_state_fingerprint({**GRANT, "granted_at": RUN}, 1, RUN),
        history_state_fingerprint({**GRANT, "expires_at": RUN}, 1, RUN),
        history_state_fingerprint(GRANT, 2, RUN),
        history_state_fingerprint(GRANT, 1, None),
        history_state_fingerprint(GRANT, 1, "2026-10-14T10:00:00Z"),
    }) == 9


@pytest.mark.parametrize("payload", [
    None, [], {}, {"access": GRANT}, {"access": GRANT, "history_state_fingerprint": None},
    {"access": GRANT, "history_state_fingerprint": 42},
    {"access": GRANT, "history_state_fingerprint": "A" * 64},
    {"access": GRANT, "history_state_fingerprint": "a" * 63},
    {"access": GRANT, "history_state_fingerprint": "a" * 65},
    {"access": GRANT, "history_state_fingerprint": "a" * 64 + "\n"},
    {"access": {}, "history_state_fingerprint": "a" * 64},
    {"access": {"mode": "unknown"}, "history_state_fingerprint": "a" * 64},
    {"access": "all_saved", "history_state_fingerprint": "a" * 64},
])
def test_unconfirmed_policy_fails_closed_without_reflecting_payload(payload):
    with pytest.raises(ToolError, match="No assembled overview was released"):
        read_overview_history_fence(lambda path: payload)


def test_failed_transport_does_not_expose_exception_content():
    def unavailable(path):
        raise RuntimeError("private-source-url-and-token")

    with pytest.raises(ToolError, match="No assembled overview was released") as exc:
        read_overview_history_fence(unavailable)
    assert "private-source-url-and-token" not in str(exc.value)


@pytest.mark.parametrize("change", ["mode", "range", "renewal", "generation", "restart", "body_mismatch"])
def test_any_scope_or_generation_change_rejects_complete_overview(change):
    original = read_overview_history_fence(lambda path: policy())
    if change == "mode":
        current = policy({"mode": "off"})
    elif change == "range":
        current = policy({**GRANT, "mode": "selected_range", "since": RUN, "until": GRANT["expires_at"]})
    elif change == "renewal":
        current = policy({**GRANT, "granted_at": RUN})
    elif change == "generation":
        current = policy(generation=2)
    elif change == "restart":
        current = policy(run=None)
    else:
        current = policy()
        current["access"]["mode"] = "off"
    with pytest.raises(ToolError, match="history access or recording state changed"):
        require_unchanged_overview_history(original, lambda path: current)


def test_unchanged_policy_remains_available_under_each_grant_mode():
    for grant in (GRANT, {"mode": "off"}, {**GRANT, "mode": "selected_range", "since": RUN,
                                           "until": GRANT["expires_at"]}):
        read = lambda path: policy(grant)
        original = read_overview_history_fence(read)
        require_unchanged_overview_history(original, read)


@pytest.mark.parametrize("stage", ["stable", "before_first", "during_reference", "during_task_lookup",
                                  "during_finish", "final_unavailable"])
def test_current_work_overview_does_not_release_mixed_history(monkeypatch, stage):
    from mcp_server import compact

    state = {"generation": 1, "checks": 0, "finished": 0}
    calls = []

    def get(path, params=None):
        calls.append(path)
        if path == "/v1/history/ai-access":
            state["checks"] += 1
            if stage == "before_first" or (stage == "final_unavailable" and state["checks"] == 3):
                return {"access": GRANT}
            return policy(generation=state["generation"])
        if path == "/v1/workflow-trace":
            return {"rows": [{"event_id": "private-observation", "observed_at": RUN, "app": "Gmail"}]}
        if path == "/v1/context-pulse":
            return {"recent_evidence": [], "snapshot_at": RUN}
        if path == "/v1/continuity-references":
            if stage == "during_reference":
                state["generation"] += 1
            return {"recent_evidence": []}
        if path == "/v1/agent-execution-traces":
            return {"executions": []}
        if path == "/v1/work-resumption":
            return {"candidates": [], "coverage": {"observation_snapshot_at": params["snapshot_at"]}}
        if path == "/v1/tasks":
            if stage == "during_task_lookup":
                state["generation"] += 1
            return {"tasks": [], "patterns": []}
        if path == "/v1/semantic-activity":
            return {"events": []}
        if path == "/v1/capture-coverage":
            return {}
        raise AssertionError(path)

    def finish(name, data):
        state["finished"] += 1
        if stage == "during_finish":
            state["generation"] += 1
        return data

    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", finish)
    monkeypatch.setattr(compact.secure_runtime, "detail_level", lambda: "redacted")
    if stage == "stable":
        result = compact.get_current_work_context()
        assert result["history_consistency"] == {
            "authorization_state_rechecked": True, "transactional_snapshot": False,
        }
        assert result["trace"]["rows"]
        assert state["checks"] == 3
        assert state["finished"] == 1
        assert "history_state_fingerprint" not in result
    else:
        with pytest.raises(ToolError, match="No assembled overview was released") as exc:
            compact.get_current_work_context()
        assert "private-observation" not in str(exc.value)
        if stage == "before_first":
            assert calls == ["/v1/history/ai-access"]
        assert state["finished"] == (1 if stage in ("during_finish", "final_unavailable") else 0)


def test_a_recheck_the_service_rejects_asks_the_caller_to_retry():
    # After a confirmed start, a rejected or unanswered recheck means the state
    # changed mid-overview (e.g. post-upgrade re-protection finished), not that
    # the service needs updating.
    original = read_overview_history_fence(lambda path: policy())

    def rejected(path):
        raise ToolError("OpenWorkGraph could not confirm a consistent overview policy.")

    with pytest.raises(ToolError, match="changed while preparing this overview") as exc:
        require_unchanged_overview_history(original, rejected)
    assert "No assembled overview was released" in str(exc.value)
    assert "update the local service" not in str(exc.value)
