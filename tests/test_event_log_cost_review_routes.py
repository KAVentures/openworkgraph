"""HTTP ownership and session fencing for retained cost-model review."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import event_log_cost_review_routes as routes, event_log_costs
from server import event_log_cost_analysis_routes as analysis_routes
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
    management = {(BASE + "{log_id}/" + path, method) for method, path, _ in CASES[:4]}
    analysis = {(BASE + "{log_id}/" + path, method) for method, path, _ in CASES[4:]}
    assert {(route.path, method) for route in routes.router.routes for method in route.methods} == (
        management | {("/event-log-cost-review.js", "GET")}
    )
    assert {(route.path, method) for route in analysis_routes.router.routes for method in route.methods} == analysis
    registry = ModuleRegistry()
    registry.claim("event-log-cost-review", "server.event_log_cost_review_routes", routes.router)
    registry.claim("event-log-cost-analysis", "server.event_log_cost_analysis_routes", analysis_routes.router)
    for path, method in management:
        assert registry.owner(method, path) == "event-log-cost-review"
    for path, method in analysis:
        assert registry.owner(method, path) == "event-log-cost-analysis"
    assert registry.owner("POST", BASE + "{log_id}/delete") is None


@pytest.mark.parametrize("method,path,function", CASES)
def test_current_owner_required_before_returning_cost_results(method, path, function, monkeypatch):
    state = {"valid": True, "revoke": False, "calls": 0}
    selected = analysis_routes if path.startswith("costs") else routes
    monkeypatch.setattr(selected, "dashboard_session_valid", lambda token: token == "local" and state["valid"])

    def evaluate(*args, **kwargs):
        assert args[0] == "synthetic-log"
        state["calls"] += 1
        if state["revoke"]:
            state["valid"] = False
        return {"result": "synthetic-cost"}

    monkeypatch.setattr(event_log_costs, function, evaluate)
    app = FastAPI()
    app.include_router(selected.router)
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


def test_cost_analysis_disabled_preserves_management_and_static_asset(tmp_path):
    import os
    from pathlib import Path
    import subprocess
    import sys

    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
               WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path / "config.json"),
               OWG_DISABLED_LOCAL_MODULES="event-log-cost-analysis")
    code = r'''
from fastapi.testclient import TestClient
from server.secure_app import app, _module_registry, _disabled_local_modules
from server import local_auth
from server import event_log_costs
_module_registry.assert_disabled_routes_absent(app.routes, _disabled_local_modules)
# Stub only the data store: confirm the actual retained management HTTP routes
# still execute the expected service and never receive bearer authorization.
event_log_costs.saved_model = lambda log_id: None
event_log_costs.delete_model = lambda log_id: {"deleted": True}
with TestClient(app) as client:
    owner = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
    bearer = {"Authorization": "Bearer " + local_auth.ensure_api_token()}
    base = "/v1/event-logs/synthetic-log/"
    assert client.get(base + "cost-model", headers=owner).json()["saved"] is None
    assert client.post(base + "cost-model/delete", headers=owner).json()["deleted"] is True
    assert client.post(base + "cost-model/delete", headers=bearer).status_code == 403
    for path in ("costs", "costs/cases"):
        assert client.post(base + path, headers=owner, json={}).status_code in (404, 405)
    asset = client.get("/event-log-cost-review.js")
    assert asset.status_code == 200 and "javascript" in asset.headers["content-type"]
    assert asset.headers["cache-control"] == "no-store"
    html = client.get("/").text
    assert '"event-log-cost-analysis": false' in html
    assert '<script src="/event-log-cost-review.js"></script>' in html
'''
    result = subprocess.run([sys.executable, "-c", code],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr + result.stdout
