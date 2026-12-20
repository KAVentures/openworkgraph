"""File preparation is a distinct authenticated HTTP surface, not storage."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import event_log_file_preparation_routes as routes
from server import event_log_xlsx, event_log_sqlite, event_log_jsonl
from server import event_log_parquet, event_log_timestamp_formats
from server.module_registry import ModuleRegistry


CASES = (
    ("xlsx-to-csv", event_log_xlsx, "to_csv"),
    ("sqlite-to-csv", event_log_sqlite, "to_csv"),
    ("ocel-sqlite-to-json", event_log_sqlite, "to_ocel_json"),
    ("jsonl-to-csv", event_log_jsonl, "to_csv"),
    ("parquet-to-csv", event_log_parquet, "to_csv"),
    ("timestamp-formats?column=stamp", event_log_timestamp_formats, "detect"),
)
OWNER = {"Authorization": "OWG-Session local"}
BASE = "/v1/event-logs/"


def test_exact_route_ownership():
    paths = {BASE + path.split("?")[0] for path, _, _ in CASES}
    assert {(route.path, method) for route in routes.router.routes for method in route.methods} == {
        (path, "POST") for path in paths
    }
    registry = ModuleRegistry()
    registry.claim("event-log-file-preparation", "server.event_log_file_preparation_routes", routes.router)
    for path in paths:
        assert registry.owner("POST", path) == "event-log-file-preparation"
    assert registry.owner("POST", BASE + "import") is None


@pytest.mark.parametrize("path,service,function", CASES)
def test_requires_owner_and_rechecks_after_conversion(path, service, function, tmp_path, monkeypatch):
    state = {"valid": True, "calls": 0, "revoke": False}
    monkeypatch.setattr(routes, "DATA_DIR", tmp_path)
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local" and state["valid"])
    if service is event_log_timestamp_formats:
        monkeypatch.setattr(service, "sample_column", lambda *args, **kwargs: ["synthetic"])
    def convert(*args, **kwargs):
        state["calls"] += 1
        if state["revoke"]:
            state["valid"] = False
        return {"result": "synthetic-conversion"}
    monkeypatch.setattr(service, function, convert)
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as client:
        for auth in ({}, {"Authorization": "Bearer local"}, {"Authorization": "OWG-Session expired"}):
            assert client.post(BASE + path, headers=auth, content=b"fixture").status_code == 403
        assert state["calls"] == 0
        response = client.post(BASE + path, headers=OWNER, content=b"fixture")
        assert response.status_code == 200, response.text
        assert response.json() == {"result": "synthetic-conversion"}
        assert response.headers["cache-control"] == "no-store"
        state["revoke"] = True
        response = client.post(BASE + path, headers=OWNER, content=b"fixture")
        assert response.status_code == 403
        assert "synthetic-conversion" not in response.text
        assert state["calls"] == 2
    assert list(tmp_path.iterdir()) == []


def test_timestamp_preview_rejects_oversized_stream(monkeypatch):
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local")
    def unexpected(*args, **kwargs):
        raise AssertionError("oversized input reached parser")
    monkeypatch.setattr(event_log_timestamp_formats, "sample_column", unexpected)
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as client:
        response = client.post(BASE + "timestamp-formats?column=stamp", headers=OWNER,
                               content=b"x" * (256 * 1024 + 1))
        assert response.status_code == 413
