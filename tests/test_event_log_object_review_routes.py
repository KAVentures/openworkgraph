"""HTTP ownership, authorization and temporary-file lifetime for object review."""
import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import event_log_object_review_routes as routes
from server.module_registry import ModuleRegistry


BASE = "/v1/event-logs/"
OWNER = {"Authorization": "OWG-Session local"}
CASES = (
    ("object-constraints", "event_log_object_constraints", "check"),
    ("object-constraints/compare", "event_log_object_constraints", "compare"),
    ("object-constraints/violations", "event_log_object_constraints", "violations"),
    ("object-process-model/discovery", "event_log_object_process_model", "discover"),
    ("object-process-model/preview", "event_log_object_process_model", "preview"),
    ("object-process-model/conformance", "event_log_object_process_model", "check"),
    ("object-process-model/synchronized-replay", "event_log_synchronized_object_replay", "review"),
    ("object-process-model/conformance/lifecycle-review", "event_log_object_lifecycle_review", "review"),
    ("object-process-model/conformance/arc-evidence", "event_log_object_process_model", "arc_evidence"),
)


def test_route_ownership_and_standalone_assets():
    expected = {(BASE + "{log_id}/" + path, "POST") for path, _, _ in CASES}
    expected.add((BASE + "{log_id}/object-constraints/violations/export", "POST"))
    static = {("/synchronized-object-replay", "GET"), ("/synchronized-object-replay.js", "GET")}
    assert {(route.path, method) for route in routes.router.routes for method in route.methods} == expected | static
    registry = ModuleRegistry()
    registry.claim("event-log-object-review", "server.event_log_object_review_routes", routes.router)
    for path, method in expected:
        assert registry.owner(method, path) == "event-log-object-review"
    assert registry.owner("POST", BASE + "{log_id}/delete") is None
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as client:
        for path, _ in static:
            result = client.get(path)
            assert result.status_code == 200
            assert result.headers["cache-control"] == "no-store"
            assert result.headers["x-content-type-options"] == "nosniff"
        assert "default-src 'none'" in client.get("/synchronized-object-replay").headers["content-security-policy"]


@pytest.mark.parametrize("path,module,function", CASES)
def test_current_owner_required_before_returning_review(path, module, function, monkeypatch):
    state = {"valid": True, "revoke": False, "calls": 0}
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local" and state["valid"])

    def evaluate(*args, **kwargs):
        assert args[0] == "synthetic-log"
        state["calls"] += 1
        if state["revoke"]:
            state["valid"] = False
        return {"result": "synthetic-review"}

    monkeypatch.setattr(importlib.import_module("server." + module), function, evaluate)
    app = FastAPI()
    app.include_router(routes.router)
    url = BASE + "synthetic-log/" + path
    with TestClient(app) as client:
        for headers in ({}, {"Authorization": "Bearer local"}, {"Authorization": "OWG-Session expired"}):
            assert client.post(url, headers=headers, json={}).status_code == 403
        assert state["calls"] == 0
        result = client.post(url, headers=OWNER, json={})
        assert result.status_code == 200, result.text
        assert result.json() == {"result": "synthetic-review"}
        assert result.headers["cache-control"] == "no-store"
        state["revoke"] = True
        result = client.post(url, headers=OWNER, json={})
        assert result.status_code == 403
        assert "synthetic-review" not in result.text
        assert state["calls"] == 2


def test_export_file_is_removed_on_success_and_revocation(tmp_path, monkeypatch):
    state = {"valid": True, "revoke": False, "calls": 0}
    monkeypatch.setattr(routes, "DATA_DIR", tmp_path)
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local" and state["valid"])

    def export(log_id, spec, handle):
        state["calls"] += 1
        handle.write("case\nsynthetic-private\n")
        if state["revoke"]:
            state["valid"] = False
        return {"violations": 1}

    monkeypatch.setattr(routes.object_constraints, "export_violations", export)
    app = FastAPI()
    app.include_router(routes.router)
    url = BASE + "synthetic-log/object-constraints/violations/export"
    with TestClient(app) as client:
        assert client.post(url, headers={"Authorization": "Bearer local"}, json={}).status_code == 403
        assert state["calls"] == 0
        result = client.post(url, headers=OWNER, json={})
        assert result.status_code == 200 and result.headers["x-owg-rows"] == "1"
        assert "synthetic-private" in result.text
        assert list(tmp_path.iterdir()) == []
        state["revoke"] = True
        result = client.post(url, headers=OWNER, json={})
        assert result.status_code == 403 and "synthetic-private" not in result.text
        assert list(tmp_path.iterdir()) == []
