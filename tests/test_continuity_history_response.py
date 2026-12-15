"""Atomic policy snapshot and final pre-release serialization regression."""
from __future__ import annotations

import json

import pytest
from fastapi import HTTPException
from fastapi.responses import JSONResponse

from server import continuity_history_response as module

RUN = "2026-10-14T09:00:00Z"


@pytest.mark.parametrize("mode", ["all_saved", "selected_range", "off"])
@pytest.mark.parametrize("change", ["none", "revoke", "generation", "restart"])
def test_serialization_occurs_before_atomic_policy_recheck(monkeypatch, mode, change):
    grant = {"mode": mode}
    state = {"grant": dict(grant), "generation": 7, "rendered": False, "checks": 0}
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", RUN)

    def snapshot():
        assert state["rendered"], "checked before JSON serialization"
        state["checks"] += 1
        return dict(state["grant"]), state["generation"]

    class DuringRender(JSONResponse):
        def render(self, content):
            raw = super().render(content)
            state["rendered"] = True
            if change == "revoke":
                state["grant"] = {"mode": "all_saved" if mode == "off" else "off"}
            elif change == "generation":
                state["generation"] += 1
            elif change == "restart":
                monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-14T10:00:00Z")
            return raw

    monkeypatch.setattr(module.history_policy, "ai_history_snapshot", snapshot)
    monkeypatch.setattr(module, "JSONResponse", DuringRender)
    kwargs = dict(grant=grant, generation=7, run_started_at=RUN, denial_detail="History access changed")
    if change == "none":
        response = module.checked_continuity_response({"recent_evidence": [{"event_id": "example"}]}, **kwargs)
        assert response.headers["Cache-Control"] == "no-store"
        assert json.loads(response.body) == {"recent_evidence": [{"event_id": "example"}]}
    else:
        with pytest.raises(HTTPException) as exc:
            module.checked_continuity_response({"recent_evidence": [{"event_id": "example"}]}, **kwargs)
        assert exc.value.status_code == 403
        assert exc.value.detail == "History access changed"
        assert "example" not in exc.value.detail
    assert state["checks"] == 1


def test_released_json_is_not_affected_by_later_payload_mutation(monkeypatch):
    grant = {"mode": "all_saved"}
    monkeypatch.delenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", raising=False)
    monkeypatch.setattr(module.history_policy, "ai_history_snapshot", lambda: (grant, 1))
    payload = {"executions": [{"execution_id": "observed"}]}
    response = module.checked_continuity_response(
        payload, grant=grant, generation=1, run_started_at=None, denial_detail="History access changed",
    )
    payload["executions"][0]["execution_id"] = "mutated"
    assert json.loads(response.body)["executions"][0]["execution_id"] == "observed"
