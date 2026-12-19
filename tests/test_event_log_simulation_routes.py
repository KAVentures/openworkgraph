"""HTTP composition and session fences for local simulation analysis."""
import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import event_log_simulation_routes as routes
from server.module_registry import ModuleRegistry


BASE = "/v1/event-logs/"
CASES = (
    ("GET", "simulation/calibration", "event_log_simulation", "calibrate"),
    ("POST", "simulate", "event_log_simulation", "what_if"),
    ("POST", "simulation/portfolio", "event_log_simulation_portfolio", "compare"),
    ("POST", "simulation/capacity-grid", "event_log_simulation_capacity", "run_grid"),
    ("POST", "simulation/temporal-sensitivity", "event_log_simulation_temporal", "review"),
    ("POST", "simulation/validation", "event_log_simulation", "validate"),
)


def test_simulation_route_ownership():
    expected = {(BASE + "{log_id}/" + path, method) for method, path, _, _ in CASES}
    assert {(route.path, method) for route in routes.router.routes for method in route.methods} == (
        expected | {("/event-log-simulation.js", "GET"), ("/simulation-report-compare.js", "GET")}
    )
    registry = ModuleRegistry()
    registry.claim("event-log-simulation", "server.event_log_simulation_routes", routes.router)
    for path, method in expected:
        assert registry.owner(method, path) == "event-log-simulation"
    assert registry.owner("POST", BASE + "{log_id}/delete") is None


@pytest.mark.parametrize("method,path,module,function", CASES)
def test_simulation_requires_current_owner_before_returning_results(method, path, module, function, monkeypatch):
    state = {"valid": True, "revoke": False, "calls": 0}
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local" and state["valid"])
    service = importlib.import_module("server." + module)

    def simulate(*args, **kwargs):
        assert args[0] == "synthetic-log"
        state["calls"] += 1
        if state["revoke"]:
            state["valid"] = False
        return {"result": "synthetic-scenario"}

    monkeypatch.setattr(service, function, simulate)
    app = FastAPI()
    app.include_router(routes.router)
    url = BASE + "synthetic-log/" + path
    payload = {"json": {}} if method == "POST" else {}
    owner = {"Authorization": "OWG-Session local"}
    with TestClient(app) as client:
        for headers in ({}, {"Authorization": "Bearer local"}, {"Authorization": "OWG-Session expired"}):
            assert client.request(method, url, headers=headers, **payload).status_code == 403
        assert state["calls"] == 0
        result = client.request(method, url, headers=owner, **payload)
        assert result.status_code == 200, result.text
        assert result.json() == {"result": "synthetic-scenario"}
        assert result.headers["cache-control"] == "no-store"
        state["revoke"] = True
        result = client.request(method, url, headers=owner, **payload)
        assert result.status_code == 403
        assert "synthetic-scenario" not in result.text
        assert state["calls"] == 2


def test_strict_simulation_requests_reject_duplicate_keys(monkeypatch):
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local")
    app = FastAPI()
    app.include_router(routes.router)
    owner = {"Authorization": "OWG-Session local", "Content-Type": "application/json"}
    with TestClient(app) as client:
        for path in ("simulation/portfolio", "simulation/capacity-grid", "simulation/temporal-sensitivity"):
            response = client.post(BASE + "synthetic-log/" + path, headers=owner, content=b'{"x":1,"x":2}')
            assert response.status_code == 422, (path, response.text)


def test_disabled_simulation_omits_analysis_but_preserves_event_log(tmp_path):
    import os
    from pathlib import Path
    import subprocess
    import sys

    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
               WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path / "config.json"),
               OWG_DISABLED_LOCAL_MODULES="event-log-simulation")
    code = r'''
from fastapi.testclient import TestClient
from server.secure_app import app, _module_registry, _disabled_local_modules
from server import local_auth
from tests.test_event_log_simulation_routes import CASES
_module_registry.assert_disabled_routes_absent(app.routes, _disabled_local_modules)
with TestClient(app) as client:
    owner = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
    for method, suffix, _, _ in CASES:
        response = client.request(method, "/v1/event-logs/synthetic-log/" + suffix, headers=owner)
        assert response.status_code in (404, 405), (suffix, response.status_code)
    assert client.get("/v1/event-logs", headers=owner).status_code == 200
    assert client.get("/event-log-workspace.js").status_code == 200
    assert client.get("/event-log-simulation.js").status_code == 404
    html = client.get("/").text
    assert '<script src="/event-log-simulation.js"></script>' not in html
    assert '"event-log-simulation": false' in html
    assert '"event-log": true' in html
    assert '<script src="/event-log-workspace.js"></script>' in html
'''
    result = subprocess.run([sys.executable, "-c", code],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr + result.stdout


def test_simulation_workbench_mount_is_feature_gated():
    from pathlib import Path
    script = (Path(__file__).resolve().parents[1] / "dashboard/event_log_workspace.js").read_text(encoding="utf-8")
    assert script.count("results.appendChild(simulationSection());") == 1
    assert "featureEnabled?.('event-log-simulation')!==false" in script


def test_enabled_simulation_extension_serves_javascript():
    app = FastAPI()
    app.include_router(routes.router)
    response = TestClient(app).get("/event-log-simulation.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "owgEventLogSimulation" in response.text


def test_simulation_assets_are_served_only_with_simulation_router():
    for enabled in (False, True):
        app = FastAPI()
        if enabled:
            app.include_router(routes.router)
        with TestClient(app) as client:
            for path in ("/event-log-simulation.js", "/simulation-report-compare.js"):
                response = client.get(path)
                assert response.status_code == (200 if enabled else 404)
                if enabled:
                    assert response.headers["cache-control"] == "no-store"
                    assert response.headers["x-content-type-options"] == "nosniff"
                    assert "javascript" in response.headers["content-type"]
