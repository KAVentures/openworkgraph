"""HTTP ownership and session fencing for retained cost-model review."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import event_log_cost_review_routes as routes, event_log_costs
from server.module_registry import ModuleRegistry


BASE = "/v1/event-logs/"
OWNER = {"Authorization": "OWG-Session local"}
CASES = (
    ("GET", "cost-model", "saved_model"),
    ("POST", "cost-model", "save_model"),
    ("POST", "cost-model/preview", "preview_model"),
    ("POST", "cost-model/delete", "delete_model"),
    ("POST", "costs", "costs"),
    ("POST", "costs/cases", "case_costs"),
)


def test_exact_cost_route_ownership():
    expected = {(BASE + "{log_id}/" + path, method) for method, path, _ in CASES}
    assert {(route.path, method) for route in routes.router.routes for method in route.methods} == expected
    registry = ModuleRegistry()
    registry.claim("event-log-cost-review", "server.event_log_cost_review_routes", routes.router)
    for path, method in expected:
        assert registry.owner(method, path) == "event-log-cost-review"
    assert registry.owner("POST", BASE + "{log_id}/delete") is None


@pytest.mark.parametrize("method,path,function", CASES)
def test_current_owner_required_before_returning_cost_results(method, path, function, monkeypatch):
    state = {"valid": True, "revoke": False, "calls": 0}
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local" and state["valid"])

    def evaluate(*args, **kwargs):
        assert args[0] == "synthetic-log"
        state["calls"] += 1
        if state["revoke"]:
            state["valid"] = False
        return {"result": "synthetic-cost"}

    monkeypatch.setattr(event_log_costs, function, evaluate)
    app = FastAPI()
    app.include_router(routes.router)
    url = BASE + "synthetic-log/" + path
    payload = {"json": {}} if method == "POST" else {}
    with TestClient(app) as client:
        for headers in ({}, {"Authorization": "Bearer local"}, {"Authorization": "OWG-Session expired"}):
            assert client.request(method, url, headers=headers, **payload).status_code == 403
        assert state["calls"] == 0
        result = client.request(method, url, headers=OWNER, **payload)
        assert result.status_code == 200, result.text
        assert "synthetic-cost" in result.text
        assert result.headers["cache-control"] == "no-store"
        state["revoke"] = True
        result = client.request(method, url, headers=OWNER, **payload)
        assert result.status_code == 403
        assert "synthetic-cost" not in result.text
        assert state["calls"] == 2


def test_save_rechecks_session_after_body_read_before_mutation(monkeypatch):
    state = {"valid": True}
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local" and state["valid"])

    async def read_then_revoke(*args, **kwargs):
        state["valid"] = False
        return {}

    def unexpected(*args, **kwargs):
        raise AssertionError("revoked session reached save")

    monkeypatch.setattr(routes, "_json_body", read_then_revoke)
    monkeypatch.setattr(event_log_costs, "save_model", unexpected)
    app = FastAPI()
    app.include_router(routes.router)
    result = TestClient(app).post(BASE + "synthetic-log/cost-model", headers=OWNER, json={})
    assert result.status_code == 403
