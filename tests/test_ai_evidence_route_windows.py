"""Direct AI evidence routes honor the same history lease as MCP."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from server import ai_access, ai_history_window, workflow_evidence_routes as routes


@pytest.mark.parametrize("route,target,args", [
    ("get_record_graph", "record_graph", ("owg:r:" + "a" * 32,)),
    ("get_observed_business_case_context", "observed_business_case_context", ("owg:r:" + "a" * 32,)),
    ("get_record_operation_receipt", "source_operation_receipt", ("owg:r:" + "a" * 32, "invoice_paid")),
    ("get_workflow_evidence_families", "list_workflow_evidence_candidates", ()),
    ("get_workflow_evidence", "_build", ()),
    ("export_workflow_evidence", "_build", ()),
])
def test_ai_route_clamps_and_rechecks_selected_history(monkeypatch, route, target, args):
    lease = {"mode": "selected_range", "since": "2026-10-08T09:00:00Z", "until": "2026-10-08T10:00:00Z"}
    monkeypatch.setattr(ai_history_window, "active_ai_history_access", lambda: dict(lease))
    monkeypatch.setattr(ai_history_window, "history_generation", lambda: 1)
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    captured = []
    monkeypatch.setattr(routes, target, lambda *_args, **kwargs: captured.append(kwargs) or {})
    request = SimpleNamespace(headers={"X-OpenWorkGraph-Context": "ai"})
    kwargs = {"since": "2026-10-08T10:30:00+02:00", "until": "2026-10-08T12:30:00+02:00"}
    getattr(routes, route)(request, *args, **kwargs) if route != "export_workflow_evidence" else getattr(routes, route)(request=request, **kwargs)
    assert captured[-1]["since"] == "2026-10-08T09:00:00.000000Z"
    assert captured[-1]["until"] == "2026-10-08T10:00:00.000000Z"

    def revoke(*_args, **kwargs):
        captured.append(kwargs)
        lease["mode"] = "off"
        return {}

    monkeypatch.setattr(routes, target, revoke)
    with pytest.raises(HTTPException) as error:
        (getattr(routes, route)(request, *args, **kwargs) if route != "export_workflow_evidence"
         else getattr(routes, route)(request=request, **kwargs))
    assert error.value.status_code == 403


def test_invalid_permission_and_missing_current_boundary_fail_before_read(monkeypatch):
    request = SimpleNamespace(headers={"X-OpenWorkGraph-Context": "ai"})
    monkeypatch.setattr(ai_history_window, "history_generation", lambda: 1)
    monkeypatch.setattr(ai_history_window, "active_ai_history_access", lambda: {"mode": "selected_range", "since": "invalid"})
    monkeypatch.setattr(routes, "record_graph", lambda *_args, **_kwargs: pytest.fail("evidence read should not run"))
    with pytest.raises(HTTPException) as error:
        routes.get_record_graph(request, "owg:r:" + "a" * 32)
    assert error.value.status_code == 403
    monkeypatch.setattr(ai_history_window, "active_ai_history_access", lambda: {"mode": "off"})
    monkeypatch.setattr(ai_history_window, "_current_recording_boundary", lambda: (_ for _ in ()).throw(ValueError()))
    with pytest.raises(HTTPException) as error:
        routes.get_record_graph(request, "owg:r:" + "a" * 32)
    assert error.value.status_code == 403


def test_current_run_change_and_ai_opt_out_block_response(monkeypatch):
    request = SimpleNamespace(headers={"X-OpenWorkGraph-Context": "ai"})
    monkeypatch.setattr(ai_history_window, "active_ai_history_access", lambda: {"mode": "off"})
    monkeypatch.setattr(ai_history_window, "history_generation", lambda: 1)
    marker = {"generation": 1}
    monkeypatch.setattr(ai_history_window, "_current_recording_boundary",
                        lambda: ("2026-10-08T09:00:00Z", dict(marker)))
    enabled = {"value": True}
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: enabled["value"])
    fence = ai_history_window.AIHistoryWindow(request, None, None)
    marker["generation"] = 2
    with pytest.raises(HTTPException, match="Recording boundary changed"):
        fence.check()
    fence = ai_history_window.AIHistoryWindow(request, None, None)
    enabled["value"] = False
    with pytest.raises(HTTPException, match="AI access changed"):
        fence.check()
