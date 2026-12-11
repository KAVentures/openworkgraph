from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from server.module_registry import MANIFESTS, ModuleRegistry, render_index
from server.module_usage import ENV, record_success, snapshot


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
    assert set(snapshot(db)) == {"schema", "metric", "counts"}


def test_invalid_destination_is_nonfatal(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, "relative.sqlite")
    assert not record_success("event-log")
    assert not record_success("event-log", db=tmp_path / "missing" / "counter.sqlite")
    with pytest.raises(ValueError):
        snapshot(tmp_path / "does-not-exist")
