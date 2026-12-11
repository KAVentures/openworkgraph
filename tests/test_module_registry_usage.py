from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from server.module_registry import MANIFESTS, ModuleRegistry, render_index
from server.module_usage import ENV, record_success, record_mcp_success, snapshot


def _router(*paths):
    return SimpleNamespace(routes=[SimpleNamespace(path=path, methods={"GET"}) for path in paths])


def test_registry_inventory_paths_exist():
    root = Path(__file__).resolve().parents[1]
    for item in MANIFESTS:
        for path in (*item.dashboard_assets, *item.docs, *item.tests):
            assert (root / path).is_file(), path
        for module in item.router_modules:
            assert (root / (module.replace(".", "/") + ".py")).is_file(), module
    assert "Agent procurement" in render_index()


def test_explicit_mount_and_exact_route_template_ownership():
    registry = ModuleRegistry()
    mounted = []
    app = SimpleNamespace(include_router=mounted.append)
    router = _router("/v1/event-logs/{log_id}", "/event-log-workspace.js")
    registry.mount(app, "event-log", "server.event_log_routes", router)
    assert mounted == [router]
    assert registry.owner("GET", "/v1/event-logs/{log_id}") == "event-log"
    assert registry.owner("GET", "/v1/event-logs/customer-secret") is None
    assert registry.owner("POST", "/v1/event-logs/{log_id}") is None
    assert registry.owner("GET", "/event-log-workspace.js") is None
    with pytest.raises(ValueError, match="already mounted"):
        registry.mount(app, "event-log", "server.event_log_routes", router)
    with pytest.raises(ValueError, match="not declared"):
        registry.mount(app, "event-log", "server.agent_procurement_routes", router)
    with pytest.raises(ValueError, match="collision"):
        registry.mount(app, "agent-procurement", "server.agent_procurement_routes", router)
    with pytest.raises(ValueError, match="not mounted"):
        registry.assert_complete()


def test_usage_is_off_by_default_and_rejects_unknown_labels(tmp_path, monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    assert record_success("event-log") is False
    db = tmp_path / "counters.sqlite"
    monkeypatch.setenv(ENV, str(db))
    assert record_success("private user/customer name") is False
    assert not db.exists()
    assert record_success("event-log")
    assert snapshot(db)["counts"] == {"event-log": 1}
    monkeypatch.delenv(ENV)
    assert not record_success("event-log")
    assert snapshot(db)["counts"] == {"event-log": 1}


def test_persistent_concurrent_aggregate_and_export(tmp_path):
    db = tmp_path / "counters.sqlite"
    assert record_success("event-log", db=db)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: record_success("agent-procurement", db=db), range(12)))
    assert snapshot(db)["counts"] == {
        "event-log": 1, **({"agent-procurement": sum(results)} if any(results) else {})
    }
    assert set(snapshot(db)) == {"schema", "metric", "counts", "reported_successful_mcp_calls"}


def test_invalid_destination_is_nonfatal(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, "relative.sqlite")
    assert not record_success("event-log")
    assert not record_success("event-log", db=tmp_path / "missing" / "counter.sqlite")
    with pytest.raises(ValueError):
        snapshot(tmp_path / "does-not-exist")


def test_mcp_counter_uses_fixed_names_without_persisting_arguments(tmp_path, monkeypatch):
    db = tmp_path / "counter.sqlite"
    monkeypatch.delenv(ENV, raising=False)
    assert not record_mcp_success("search_work")
    monkeypatch.setenv(ENV, str(db))
    for value in (None, {}, [], "search_work private case", "SEARCH_WORK"):
        assert not record_mcp_success(value)
    assert not db.exists()
    assert record_mcp_success("search_work")
    assert record_mcp_success("search_work")
    assert record_success("communications")
    assert snapshot(db)["reported_successful_mcp_calls"] == {"search_work": 2}
    assert snapshot(db)["counts"] == {"communications": 1}


def test_existing_unrelated_database_never_modified(tmp_path):
    import sqlite3
    from contextlib import closing

    db = tmp_path / "evidence.sqlite"
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("CREATE TABLE evidence (secret TEXT)")
        conn.execute("INSERT INTO evidence VALUES ('private')")
    db.chmod(0o600)
    before = db.read_bytes()
    assert not record_success("event-log", db=db)
    assert not record_mcp_success("search_work", db=db)
    assert db.read_bytes() == before
    with pytest.raises(ValueError, match="dedicated"):
        snapshot(db)


def test_existing_nonprivate_database_not_used(tmp_path):
    import os
    if os.name != "posix":
        pytest.skip("POSIX mode check")
    db = tmp_path / "counter.sqlite"
    assert record_success("event-log", db=db)
    db.chmod(0o644)
    assert not record_success("event-log", db=db)
    with pytest.raises(ValueError, match="private"):
        snapshot(db)


def test_registered_router_composition_with_real_fastapi_routes():
    from fastapi import APIRouter, FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    registry = ModuleRegistry()
    for item in MANIFESTS:
        for index, name in enumerate(item.router_modules):
            router = APIRouter()
            path = f"/v1/{item.key}/{index}/{{case_id}}"
            router.add_api_route(path, lambda: {"ok": True}, methods=["GET"])
            registry.mount(app, item.key, name, router)
            assert registry.owner("GET", path) == item.key
    registry.assert_complete()
    client = TestClient(app)
    assert client.get("/v1/focus-report/0/example").json() == {"ok": True}
