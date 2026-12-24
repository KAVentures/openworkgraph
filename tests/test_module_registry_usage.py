from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from server.module_registry import MANIFESTS, ModuleRegistry, render_index
from server.module_usage import ENV, record_success, record_mcp_success, record_dashboard_interaction, snapshot


def _router(*paths):
    return SimpleNamespace(routes=[SimpleNamespace(path=path, methods={"GET"}) for path in paths])


def test_registry_inventory_paths_exist():
    root = Path(__file__).resolve().parents[1]
    for item in MANIFESTS:
        for path in (*item.dashboard_assets, *(asset for _, asset in item.companion_scripts), *item.docs, *item.tests):
            assert (root / path).is_file(), path
        for module in item.router_modules:
            assert (root / (module.replace(".", "/") + ".py")).is_file(), module
    assert "Agent procurement" in render_index()


def test_explicit_mount_and_exact_route_template_ownership():
    registry = ModuleRegistry()
    router = _router("/v1/event-logs/{log_id}", "/event-log-workspace.js")
    assert registry.claim("event-log", "server.event_log_routes", router) is router
    assert registry.owner("GET", "/v1/event-logs/{log_id}") == "event-log"
    assert registry.owner("GET", "/v1/event-logs/customer-secret") is None
    assert registry.owner("POST", "/v1/event-logs/{log_id}") is None
    assert registry.owner("GET", "/event-log-workspace.js") is None
    with pytest.raises(ValueError, match="already mounted"):
        registry.claim("event-log", "server.event_log_routes", router)
    with pytest.raises(ValueError, match="not declared"):
        registry.claim("event-log", "server.agent_procurement_routes", router)
    with pytest.raises(ValueError, match="collision"):
        registry.claim("agent-procurement", "server.agent_procurement_routes", router)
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
    assert set(snapshot(db)) == {"schema", "metric", "counts", "reported_successful_mcp_calls", "reported_dashboard_interactions"}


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
            if len(item.router_modules) == 1:
                if item.dashboard_script_url:
                    router.add_api_route(item.dashboard_script_url, lambda: "script", methods=["GET"])
                for asset in item.auxiliary_static_routes:
                    router.add_api_route(asset, lambda: "asset", methods=["GET"])
                if item.local_disable_supported:
                    for asset, _ in item.companion_scripts:
                        router.add_api_route(asset, lambda: "asset", methods=["GET"])
            app.include_router(registry.claim(item.key, name, router))
            assert registry.owner("GET", path) == item.key
    registry.assert_complete()
    client = TestClient(app)
    assert client.get("/v1/focus-report/0/example").json() == {"ok": True}


def test_dashboard_usage_allowlist_and_v2_migration(tmp_path):
    import sqlite3
    from contextlib import closing

    db = tmp_path / "counter.sqlite"
    assert record_success("event-log", db=db)
    assert record_mcp_success("search_work", db=db)
    # Emulate the marked v2 pilot schema, with existing totals.
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("DROP TABLE dashboard_usage")
    before = db.read_bytes()
    assert snapshot(db)["reported_dashboard_interactions"] == {}
    assert db.read_bytes() == before
    for value in ("agent-procurement", "private case", None, {}):
        assert not record_dashboard_interaction(value, db=db)
    assert db.read_bytes() == before
    assert record_dashboard_interaction("focus-report", db=db)
    assert record_dashboard_interaction("focus-report", db=db)
    result = snapshot(db)
    assert result["counts"] == {"event-log": 1}
    assert result["reported_successful_mcp_calls"] == {"search_work": 1}
    assert result["reported_dashboard_interactions"] == {"focus-report": 2}


def test_dashboard_manifest_mount_points_unique():
    from server.module_registry import dashboard_inventory
    inventory = dashboard_inventory()
    assert set(inventory) == {"event-log", "focus-report", "communications", "automation-monitoring", "offline-work-log", "human-agent-scorecard", "time-allocation", "automation-pipeline", "process-pdd", "sap-o2c-management", "review-choice", "process-catalog", "workflow-groupings", "agent-preflight", "saved-knowledge", "open-work-dependencies", "process-mining"}
    assert len({item["card"] for item in inventory.values()}) == len(inventory)
    for item in MANIFESTS:
        if item.key in inventory:
            source = (Path(__file__).resolve().parents[1] / item.dashboard_assets[0]).read_text(encoding="utf-8")
            assert item.dashboard_card_id in source
            assert item.dashboard_panel_id in source
            assert f"register('{item.key}',build)" in source


def test_disable_policy_rejects_not_yet_isolated_modules():
    from server.module_registry import dashboard_inventory, parse_disabled_modules

    assert parse_disabled_modules("") == frozenset()
    disabled = parse_disabled_modules(" focus-report ")
    assert disabled == {"focus-report"}
    assert "focus-report" not in dashboard_inventory(disabled)
    assert "communications" in dashboard_inventory(disabled)
    for value in ("event-log", "agent-procurement", "unknown", "focus-report,automation-report-channels"):
        with pytest.raises(ValueError, match="unsupported"):
            parse_disabled_modules(value)


def test_disable_manifest_maps_only_explicit_static_script_urls():
    from server.module_registry import disabled_dashboard_scripts, parse_disabled_modules
    disabled = parse_disabled_modules("focus-report,time-allocation,offline-work-log")
    assert set(disabled_dashboard_scripts(disabled)) == {
        "/focus-report.js", "/time-allocation.js", "/offline-work-log.js"}
    assert set(disabled_dashboard_scripts(frozenset({"event-log-simulation"}))) == {
        "/event-log-simulation.js", "/simulation-report-compare.js"}
    with pytest.raises(ValueError):
        disabled_dashboard_scripts(frozenset({"automation-report-channels"}))


def test_incomplete_or_duplicate_dashboard_manifest_rejected():
    from dataclasses import replace
    focus = next(item for item in MANIFESTS if item.key == "focus-report")
    with pytest.raises(ValueError, match="incomplete"):
        ModuleRegistry((replace(focus, dashboard_script_url=None),))
    other = replace(focus, key="other", router_modules=("server.other",))
    with pytest.raises(ValueError, match="duplicate dashboard"):
        ModuleRegistry((focus, other))
    with pytest.raises(ValueError, match="script route is missing"):
        ModuleRegistry((focus,)).claim(focus.key, focus.router_modules[0], _router("/v1/focus-report"))


def test_checked_in_module_index_matches_manifests():
    from server.module_registry import main
    root = Path(__file__).resolve().parents[1]
    index = root / "docs" / "MODULE_INDEX.md"
    assert index.read_text(encoding="utf-8") == render_index()
    assert main(["--check"]) == 0
    assert "[docs/TIME_ALLOCATION.md](../docs/TIME_ALLOCATION.md)" in render_index()


def test_auxiliary_static_routes_must_be_owned_by_the_declared_router():
    from dataclasses import replace
    communications = next(item for item in MANIFESTS if item.key == "communications")
    registry = ModuleRegistry((communications,))
    with pytest.raises(ValueError, match="script route is missing"):
        registry.claim(communications.key, communications.router_modules[0],
                       _router(communications.dashboard_script_url))
    registry.claim(communications.key, communications.router_modules[0],
                   _router(communications.dashboard_script_url, *communications.auxiliary_static_routes))
    registry.assert_complete()
    with pytest.raises(ValueError, match="auxiliary static"):
        ModuleRegistry((replace(communications, auxiliary_static_routes=("/v1/private",)),))
    with pytest.raises(ValueError, match="auxiliary static"):
        ModuleRegistry((replace(communications, auxiliary_static_routes=(communications.dashboard_script_url,)),))


def test_disabled_route_guard_refuses_duplicate_direct_mount():
    from fastapi import APIRouter, FastAPI
    focus = next(item for item in MANIFESTS if item.key == "focus-report")
    registry = ModuleRegistry((focus,))
    router = APIRouter()
    router.add_api_route("/v1/focus-report", lambda: {}, methods=["GET"])
    router.add_api_route("/focus-report.js", lambda: "script", methods=["GET"])
    registry.claim(focus.key, focus.router_modules[0], router)
    app = FastAPI()
    disabled = frozenset({focus.key})
    registry.assert_disabled_routes_absent(app.routes, disabled)
    app.add_api_route("/v1/unrelated", lambda: {}, methods=["GET"])
    registry.assert_disabled_routes_absent(app.routes, disabled)
    app.add_api_route("/focus-report.js", lambda: "accidental alias", methods=["GET"])
    with pytest.raises(ValueError, match="remains registered"):
        registry.assert_disabled_routes_absent(app.routes, disabled)
    # The same explicitly enabled module is not a disable violation.
    registry.assert_disabled_routes_absent(app.routes, frozenset())
    other = FastAPI()
    other.include_router(router)
    with pytest.raises(ValueError, match="remains registered"):
        registry.assert_disabled_routes_absent(other.routes, disabled)


def test_combined_disable_policy_has_no_inventoried_routes(tmp_path):
    import os
    import subprocess
    import sys

    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
               WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path / "config.json"),
               OWG_DISABLED_LOCAL_MODULES="focus-report,time-allocation,offline-work-log,communications,automation-monitoring,process-pdd,event-log-simulation")
    code = r'''
from server.secure_app import app, _module_registry, _disabled_local_modules, _dashboard_html
from server.module_registry import MANIFESTS
_module_registry.assert_disabled_routes_absent(app.routes, _disabled_local_modules)
html = _dashboard_html()
import json
policy, _ = json.JSONDecoder().raw_decode(html.split("window.__owgDashboardModuleConfig=", 1)[1])
assert policy["companions"]["event-log-case-mix"] == "event-log"
assert "simulation-report-compare" not in policy["companions"]
assert policy["features"]["event-log-simulation"] is False
for item in MANIFESTS:
    if item.key in _disabled_local_modules:
        assert '<script src="' + item.dashboard_script_url + '"></script>' not in html
        assert '"' + item.key + '": {"card"' not in html
    elif item.dashboard_script_url:
        assert '<script src="' + item.dashboard_script_url + '"></script>' in html
        if item.dashboard_card_id:
            assert '"' + item.key + '": {"card"' in html
        else:
            assert '"' + item.key + '": {"card"' not in html
'''
    result = subprocess.run([sys.executable, "-c", code],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr + result.stdout


def test_nested_router_assets_and_prefixed_api_templates_are_owned():
    from fastapi import APIRouter, FastAPI
    monitoring = next(item for item in MANIFESTS if item.key == "automation-monitoring")
    registry = ModuleRegistry((monitoring,))
    parent, child = APIRouter(), APIRouter()
    parent.add_api_route(monitoring.dashboard_script_url, lambda: "script", methods=["GET"])
    for asset in monitoring.auxiliary_static_routes:
        child.add_api_route(asset, lambda: "asset", methods=["GET"])
    api = APIRouter()
    api.add_api_route("/incidents/{incident_id}", lambda incident_id: {}, methods=["GET"])
    child.include_router(api, prefix="/v1/automation-monitoring")
    parent.include_router(child)
    registry.claim(monitoring.key, monitoring.router_modules[0], parent)
    registry.assert_complete()
    assert registry.owner("GET", "/v1/automation-monitoring/incidents/{incident_id}") == monitoring.key
    assert registry.owner("GET", "/incidents/{incident_id}") is None

    focus = next(item for item in MANIFESTS if item.key == "focus-report")
    focus_registry = ModuleRegistry((focus,))
    focus_router = APIRouter()
    focus_router.add_api_route(focus.dashboard_script_url, lambda: "script", methods=["GET"])
    nested = APIRouter()
    nested.add_api_route("/focus-report", lambda: {}, methods=["GET"])
    focus_router.include_router(nested, prefix="/v1")
    focus_registry.claim(focus.key, focus.router_modules[0], focus_router)
    app = FastAPI()
    stray = APIRouter()
    stray.include_router(nested, prefix="/v1")
    app.include_router(stray)
    with pytest.raises(ValueError, match="remains registered"):
        focus_registry.assert_disabled_routes_absent(app.routes, frozenset({focus.key}))


def test_declared_dependencies_refuse_unknown_cycles_and_disabled_prerequisites():
    from dataclasses import replace
    from server.module_registry import validate_dependencies, parse_disabled_modules

    monitoring = next(m for m in MANIFESTS if m.key == "automation-monitoring")
    channels = next(m for m in MANIFESTS if m.key == "automation-report-channels")
    validate_dependencies((monitoring, channels))
    validate_dependencies((monitoring, channels), frozenset({monitoring.key}))
    with pytest.raises(ValueError, match="requires disabled"):
        validate_dependencies((monitoring, channels), frozenset({channels.key}))
    with pytest.raises(ValueError, match="unknown module dependency"):
        validate_dependencies((monitoring,))
    with pytest.raises(ValueError, match="dependency cycle"):
        validate_dependencies((monitoring, replace(channels, requires_enabled=(monitoring.key,))))
    assert parse_disabled_modules("automation-monitoring") == {monitoring.key}
    with pytest.raises(ValueError, match="unsupported"):
        parse_disabled_modules("automation-report-channels")


def test_standalone_assets_do_not_require_a_dashboard_card():
    from dataclasses import replace
    review = next(item for item in MANIFESTS if item.key == "event-log-object-review")
    assert review.dashboard_card_id is None and review.dashboard_script_url is None
    registry = ModuleRegistry((review,))
    with pytest.raises(ValueError, match="script route is missing"):
        registry.claim(review.key, review.router_modules[0], _router(review.auxiliary_static_routes[0]))
    registry.claim(review.key, review.router_modules[0], _router(*review.auxiliary_static_routes))
    registry.assert_complete()
    with pytest.raises(ValueError, match="auxiliary static"):
        ModuleRegistry((replace(review, dashboard_assets=()),))


def test_dashboard_slots_preserve_default_script_order_and_omit_disabled():
    import re
    from server.module_registry import dashboard_scripts_html, parse_disabled_modules
    source = (Path(__file__).resolve().parents[1] / "dashboard/index.html").read_text(encoding="utf-8")
    scripts = lambda page: re.findall(r'<script src="([^"]+)"></script>', page)
    assert scripts(dashboard_scripts_html(source)) == scripts(source)
    disabled = parse_disabled_modules("focus-report,process-pdd")
    expected = [url for url in scripts(source) if url not in {"/focus-report.js", "/process-pdd.js"}]
    assert scripts(dashboard_scripts_html(source, disabled)) == expected
    assert "<!-- owg-module:" not in dashboard_scripts_html(source, disabled)


def test_dashboard_slots_refuse_missing_duplicate_or_mismatched_declarations():
    from server.module_registry import dashboard_scripts_html
    source = (Path(__file__).resolve().parents[1] / "dashboard/index.html").read_text(encoding="utf-8")
    slot = '<!-- owg-module:focus-report -->\n<script src="/focus-report.js"></script>\n<!-- /owg-module -->'
    assert slot in source
    for damaged in (source.replace(slot, ""), source + slot,
                    source.replace("/focus-report.js", "/unknown.js"),
                    source + '<script src="/focus-report.js"></script>',
                    source.replace("owg-module:focus-report", "owg-module:unknown")):
        with pytest.raises(ValueError):
            dashboard_scripts_html(damaged)


def test_disabled_document_export_does_not_remove_saved_catalog(tmp_path):
    import os
    import subprocess
    import sys

    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
               WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path / "config.json"),
               OWG_DISABLED_LOCAL_MODULES="process-pdd")
    code = r'''
from fastapi.testclient import TestClient
from server.secure_app import app
from server import local_auth
with TestClient(app) as client:
    owner = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
    assert client.get("/process-pdd.js").status_code == 404
    assert client.post("/v1/process-design/pdd-package", json={}, headers=owner).status_code == 404
    assert client.get("/v1/process-catalog", headers=owner).status_code == 200
    html = client.get("/").text
    assert '<script src="/process-pdd.js"></script>' not in html
    assert '"process-pdd": {"card"' not in html
    assert '<script src="/process-catalog.js"></script>' in html
'''
    result = subprocess.run([sys.executable, "-c", code],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr + result.stdout


def test_manifest_composition_uses_policy_and_preserves_input_order():
    from fastapi import APIRouter, FastAPI
    focus = next(item for item in MANIFESTS if item.key == "focus-report")
    pdd = next(item for item in MANIFESTS if item.key == "process-pdd")
    registry = ModuleRegistry((focus, pdd))

    def module(name, *paths):
        router = APIRouter()
        for path in paths:
            router.add_api_route(path, lambda: {}, methods=["GET"])
        return SimpleNamespace(__name__=name, router=router)

    first = module(focus.router_modules[0], "/v1/focus", focus.dashboard_script_url)
    core = module("server.legacy_core", "/v1/core")
    second = module(pdd.router_modules[0], "/v1/pdd", pdd.dashboard_script_url)
    disabled = frozenset({focus.key})
    plan = tuple(registry.compose(iter((first, core, second)), disabled, legacy=frozenset({core.__name__})))
    assert plan == (core.router, second.router)
    app = FastAPI()
    for router in plan:
        app.include_router(router)
    registry.assert_disabled_routes_absent(app.routes, disabled)
    registry.assert_enabled_routes_present(app.routes, disabled)
    with pytest.raises(ValueError, match="missing from application"):
        registry.assert_enabled_routes_present(FastAPI().routes, disabled)


def test_manifest_composition_refuses_incomplete_unknown_or_duplicate_router():
    focus = next(item for item in MANIFESTS if item.key == "focus-report")
    first = SimpleNamespace(__name__=focus.router_modules[0], router=_router(focus.dashboard_script_url))
    unknown = SimpleNamespace(__name__="server.unknown", router=_router("/v1/unknown"))
    for modules, legacy, error in (
        ((unknown,), frozenset(), "absent from"),
        ((), frozenset(), "were not mounted"),
        ((first, first), frozenset(), "already mounted"),
        ((first,), frozenset({"server.legacy"}), "legacy router missing"),
        ((first,), frozenset({first.__name__}), "also declared"),
    ):
        with pytest.raises(ValueError, match=error):
            tuple(ModuleRegistry((focus,)).compose(iter(modules), frozenset(), legacy=legacy))


def test_review_choice_is_required_and_registered():
    from server.module_registry import dashboard_inventory, parse_disabled_modules
    item = next(item for item in MANIFESTS if item.key == "review-choice")
    assert item.requires_enabled == ("automation-pipeline",)
    assert not item.local_disable_supported
    with pytest.raises(ValueError, match="unsupported"):
        parse_disabled_modules("review-choice")
    disabled = parse_disabled_modules("focus-report,process-pdd")
    assert dashboard_inventory(disabled)["review-choice"] == {
        "card": "owgReviewChoiceWorkbench", "panel": "panel-evidence"}
    registry = ModuleRegistry()
    registry.claim(item.key, item.router_modules[0],
                   _router(item.dashboard_script_url, "/v1/review-choice-workbench/{idea_id}"))
    assert registry.owner("GET", "/v1/review-choice-workbench/{idea_id}") == item.key


def test_dashboard_extension_requires_parent_card_and_explicit_dependency():
    from dataclasses import replace
    from server.module_registry import dashboard_inventory, disabled_dashboard_scripts
    extension = next(item for item in MANIFESTS if item.key == "event-log-simulation")
    parent = next(item for item in MANIFESTS if item.key == "event-log")
    ModuleRegistry((parent, extension))
    assert extension.key not in dashboard_inventory()
    assert extension.dashboard_script_url in disabled_dashboard_scripts(frozenset({extension.key}))
    for broken in (replace(extension, requires_enabled=()),
                   replace(extension, dashboard_extension_of="missing"),
                   replace(extension, dashboard_script_url=None),
                   replace(extension, dashboard_card_id="invented-card")):
        with pytest.raises(ValueError, match="invalid dashboard extension"):
            ModuleRegistry((parent, broken))


def test_dashboard_slots_reject_alternate_script_spellings_even_when_disabled():
    from server.module_registry import dashboard_scripts_html

    source = (Path(__file__).resolve().parents[1] / "dashboard/index.html").read_text(encoding="utf-8")
    alternatives = (
        "<script src='/focus-report.js'></script>",
        '<SCRIPT defer SRC = "/focus-report.js?v=3"></SCRIPT>',
        '<script src="focus-report.js#cached"></script>',
        '<script src="/other/../focus-report.js"></script>',
        '<script src="/%66ocus-report.js"></script>',
        '<script src="/focus-report&#46;js"></script>',
        '<script src="/unrelated.js" src="/focus-report.js"></script>',
    )
    for extra in alternatives:
        damaged = source.replace("</body>", extra + "</body>")
        assert damaged != source
        for disabled in (frozenset(), frozenset({"focus-report"})):
            with pytest.raises(ValueError, match="script"):
                dashboard_scripts_html(damaged, disabled)


def test_dashboard_slot_inventory_ignores_script_text_in_comments():
    from server.module_registry import dashboard_scripts_html
    source = (Path(__file__).resolve().parents[1] / "dashboard/index.html").read_text(encoding="utf-8")
    extra = '<!-- <script src="/focus-report.js"></script> -->'
    assert extra in dashboard_scripts_html(source.replace("</body>", extra + "</body>"))


def test_local_composition_has_no_uninventoried_router_exceptions():
    from server.module_composition import LEGACY_LOCAL_ROUTERS, local_router_modules
    from server.module_registry import parse_disabled_modules

    assert not LEGACY_LOCAL_ROUTERS
    registry = ModuleRegistry()
    disabled = parse_disabled_modules("focus-report,event-log-simulation")
    routers = tuple(registry.compose(local_router_modules(), disabled))
    assert routers
    registry.assert_complete()
    assert registry.owner("POST", "/v1/process-intelligence/stop-sharing") == "process-intelligence"
    assert registry.owner("POST", "/v1/event-logs/{log_id}/agent-share") == "process-intelligence"
    assert registry.owner("GET", "/v1/m365/operator-audit") == "m365-operator-audit"
    assert registry.owner("POST", "/v1/m365/operator-recovery-triage") == "m365-operator-audit"
    for key in ("process-intelligence", "m365-operator-audit", "review-choice"):
        with pytest.raises(ValueError, match="unsupported"):
            parse_disabled_modules(key)


def test_required_dashboard_only_inventory_cannot_claim_or_disable_api_routes():
    from dataclasses import replace
    from server.module_registry import dashboard_inventory, parse_disabled_modules

    expected = {"process-catalog", "workflow-groupings", "agent-preflight", "saved-knowledge", "open-work-dependencies", "process-mining"}
    cards = tuple(item for item in MANIFESTS if item.dashboard_only)
    assert {item.key for item in cards} == expected
    registry = ModuleRegistry(cards)
    registry.assert_complete()
    paths = [url for item in cards
             for url in (item.dashboard_script_url, *(url for url, _ in item.companion_scripts))]
    registry.assert_enabled_routes_present(_router(*paths).routes, frozenset())
    assert "/process-designer.js" in paths
    with pytest.raises(ValueError, match="missing from application"):
        registry.assert_enabled_routes_present(
            _router(*(url for url in paths if url != "/process-designer.js")).routes, frozenset())
    for item in cards:
        assert item.key in dashboard_inventory()
        assert registry.owner("GET", item.dashboard_script_url) is None
        with pytest.raises(ValueError, match="unsupported"):
            parse_disabled_modules(item.key)
        for invalid in (
            replace(item, local_disable_supported=True),
            replace(item, router_modules=("server.invented",)),
            replace(item, dashboard_only=False),
            replace(item, dashboard_card_id=None),
        ):
            with pytest.raises(ValueError, match="dashboard-only"):
                ModuleRegistry((invalid,))
    with pytest.raises(ValueError, match="missing from application"):
        registry.assert_enabled_routes_present([], frozenset())


def test_all_root_external_feature_scripts_have_ownership_and_simulation_companion_is_optional():
    import re
    from server.module_registry import dashboard_scripts_html

    source = (Path(__file__).resolve().parents[1] / "dashboard/index.html").read_text(encoding="utf-8")
    scripts = lambda page: re.findall(r'<script src="([^"]+)"></script>', page)
    owned = {url for item in MANIFESTS for url in
             (item.dashboard_script_url, *(url for url, _ in item.companion_scripts))
             if url}
    assert set(scripts(source)) == owned | {"/dashboard-module-registry.js"}
    assert scripts(dashboard_scripts_html(source)) == scripts(source)
    disabled = frozenset({"event-log-simulation"})
    assert scripts(dashboard_scripts_html(source, disabled)) == [
        url for url in scripts(source)
        if url not in {"/event-log-simulation.js", "/simulation-report-compare.js"}]
    for extra in ('<script src="/new-unowned.js"></script>',
                  '<script src="/dashboard-module-registry.js"></script>',
                  '<script src="/simulation-report-compare.js?v=1"></script>'):
        with pytest.raises(ValueError, match="script"):
            dashboard_scripts_html(source.replace("</body>", extra + "</body>"), disabled)
    wrong = source.replace("owg-module:event-log-simulation:simulation-report-compare",
                           "owg-module:event-log:simulation-report-compare")
    with pytest.raises(ValueError, match="slot"):
        dashboard_scripts_html(wrong, disabled)


def test_registered_dashboard_extensions_match_served_companion_ownership():
    import re
    from server.module_registry import dashboard_companions

    owners = dashboard_companions()
    root = Path(__file__).resolve().parents[1]
    registrations = {}
    for path in (root / "dashboard").glob("*.js"):
        text = path.read_text(encoding="utf-8")
        for owner, key in re.findall(r"\.registerExtension\('([^']+)','([^']+)'", text):
            assert key not in registrations
            assert key == path.stem.replace("_", "-")
            assert owners[key] == owner
            registrations[key] = owner
    assert registrations["simulation-report-compare"] == "event-log-simulation"
    assert registrations["event-log-case-mix"] == "event-log"


def test_companion_inventory_validates_source_and_exclusive_slot():
    from dataclasses import replace
    event = next(item for item in MANIFESTS if item.key == "event-log")
    simulation = next(item for item in MANIFESTS if item.key == "event-log-simulation")
    ModuleRegistry((event, simulation))
    for companions in ((("/prediction-calibration.js", "dashboard/wrong.js"),),
                       (("/event-log-workspace.js", "dashboard/event_log_workspace.js"),),
                       (("/prediction-calibration.js", "dashboard/prediction_calibration.js"),)):
        with pytest.raises(ValueError, match="dashboard companion"):
            ModuleRegistry((event, replace(simulation, companion_scripts=companions)))


def test_dashboard_contract_providers_match_manifest_asset_ownership():
    """Static first-party guard, not a general JavaScript dependency parser."""
    import re
    from collections import Counter

    root = Path(__file__).resolve().parents[1]
    registry = (root / "dashboard/module_registry.js").read_text(encoding="utf-8")
    specs = re.findall(r"\['([a-z0-9-]+-v\d+)',\s*\['([a-z0-9-]+)',\s*\[", registry)
    assert specs
    assert len({name for name, _ in specs}) == len(specs)
    expected = dict(specs)
    consumer_source = registry.split("const consumerSpecs = new Map([", 1)[1].split("]);", 1)[0]
    consumers = {}
    for asset, owner, names in re.findall(
            r"\['([a-z0-9-]+)',\s*\['([a-z0-9-]+)',\s*\[([^\]]+)\]\]\]", consumer_source):
        assert asset not in consumers
        consumers[asset] = (owner, set(re.findall(r"'([a-z0-9-]+-v\d+)'", names)))
    assert consumers
    publications = []
    resolutions = []
    actual_consumers = set()
    for item in MANIFESTS:
        assets = {*item.dashboard_assets, *(asset for _, asset in item.companion_scripts)}
        for asset in sorted(assets):
            if not asset.endswith(".js"):
                continue
            source = (root / asset).read_text(encoding="utf-8")
            for owner, name in re.findall(
                r"publishContract\?\.\('([a-z0-9-]+)','([a-z0-9-]+-v\d+)',", source
            ):
                assert owner == item.key, (asset, owner, item.key)
                assert expected.get(name) == owner, (asset, name, owner)
                publications.append(name)
            assert not re.search(r"\.resolveContract\(", source), asset
            for consumer, name in re.findall(
                    r"consumeContract\('([a-z0-9-]+)','([a-z0-9-]+-v\d+)'\)", source):
                assert consumer == Path(asset).stem.replace("_", "-")
                assert name in expected, (asset, name)
                assert consumer in consumers
                owner, names = consumers[consumer]
                assert owner == item.key and name in names, (asset, owner, name)
                resolutions.append(name)
                actual_consumers.add((consumer, name))
    assert Counter(publications) == Counter(expected.keys())
    assert set(resolutions) == set(expected)
    assert actual_consumers == {(asset, name) for asset, (_, names) in consumers.items()
                                for name in names}


def test_migrated_dashboard_consumers_only_use_legacy_globals_in_compatibility_fallbacks():
    """Prevent reintroducing direct global calls in the migrated consumers."""
    import re

    root = Path(__file__).resolve().parents[1]
    migrated = {
        "dashboard/process_designer.js": ("owgDecisionLedger", "owgProcessCatalog", "owgAgentStarter"),
        "dashboard/process_decisions.js": ("__owgProcessDesignModel",),
        "dashboard/process_case_join.js": ("owgProcessMining", "owgProcessCSVMapping"),
        "dashboard/process_mining.js": ("owgProcessDesigner", "owgProcessCatalog",
                                        "owgProcessCSVMapping", "owgProcessCaseJoin",
                                        "owgProcessGraph", "owgOpportunityReview"),
        "dashboard/process_catalog.js": ("owgProcessDesigner", "owgProcessMining",
                                         "owgProcessGraph", "owgProcessRuleEditor",
                                         "owgProcessDecisionEditor"),
        "dashboard/event_log_workspace.js": ("owgProcessGraph", "owgProcessCatalog"),
    }
    for asset, globals_ in migrated.items():
        source = (root / asset).read_text(encoding="utf-8")
        for name in globals_:
            fallback = rf"\?window\.owgDashboardModules\.consumeContract\('[a-z0-9-]+','[a-z0-9-]+-v\d+'\):window\.{name};"
            source, count = re.subn(fallback, "", source)
            assert count == 1, (asset, name)
            assert not re.search(rf"\bwindow\.{name}\b", source), (asset, name)


def test_process_intelligence_manifest_owns_exact_optional_mcp_catalog():
    from shared.compact_mcp_catalog import MCP_TOOLS, PROCESS_INTELLIGENCE_TOOLS

    manifest = next(item for item in MANIFESTS if item.key == "process-intelligence")
    assert set(manifest.mcp_tools) == PROCESS_INTELLIGENCE_TOOLS
    assert not set(manifest.mcp_tools) & MCP_TOOLS
    claims = [tool for item in MANIFESTS for tool in item.mcp_tools]
    assert len(claims) == len(set(claims))


def test_manifest_mcp_ownership_rejects_conflicts_core_claims_and_ungated_disable():
    from dataclasses import replace

    process = next(item for item in MANIFESTS if item.key == "process-intelligence")
    focus = next(item for item in MANIFESTS if item.key == "focus-report")
    tool = process.mcp_tools[0]
    for broken in (
        replace(process, mcp_tools=(tool, tool)),
        replace(process, mcp_tools=("get_current_work_context",)),
        replace(process, mcp_tools=("invented_tool",)),
    ):
        with pytest.raises(ValueError, match="MCP tool ownership"):
            ModuleRegistry((broken,))
    with pytest.raises(ValueError, match="MCP tool ownership"):
        ModuleRegistry((process, replace(focus, local_disable_supported=False, mcp_tools=(tool,))))
    with pytest.raises(ValueError, match="integrated disable policy"):
        ModuleRegistry((replace(process, local_disable_supported=True),))


def test_optional_companion_asset_must_be_owned_and_absent_when_disabled():
    from fastapi import APIRouter, FastAPI

    simulation = next(item for item in MANIFESTS if item.key == "event-log-simulation")
    # Use the actual simulation manifest with a minimal required parent fixture.
    parent = next(item for item in MANIFESTS if item.key == "event-log")
    registry = ModuleRegistry((parent, simulation))
    for name in parent.router_modules:
        registry.claim(parent.key, name, _router())
    companion = simulation.companion_scripts[0][0]
    with pytest.raises(ValueError, match="script route is missing"):
        registry.claim(simulation.key, simulation.router_modules[0],
                       _router(simulation.dashboard_script_url))
    registry.claim(simulation.key, simulation.router_modules[0],
                   _router(simulation.dashboard_script_url, companion))
    registry.assert_complete()
    app = FastAPI()
    disabled = frozenset({simulation.key})
    registry.assert_disabled_routes_absent(app.routes, disabled)
    stray = APIRouter()
    stray.add_api_route(companion, lambda: "stray", methods=["GET"])
    app.include_router(stray)
    with pytest.raises(ValueError, match="disabled module route remains registered"):
        registry.assert_disabled_routes_absent(app.routes, disabled)


def test_duplicate_templates_within_one_module_or_router_are_rejected():
    event = next(item for item in MANIFESTS if item.key == "event-log")
    registry = ModuleRegistry((event,))
    path = "/v1/event-logs/{log_id}/duplicate-fixture"
    with pytest.raises(ValueError, match="duplicate module route template"):
        registry.claim(event.key, event.router_modules[0], _router(path, path))
    registry.claim(event.key, event.router_modules[0], _router(path))
    with pytest.raises(ValueError, match="route ownership collision"):
        registry.claim(event.key, event.router_modules[1], _router(path))


def test_enabled_route_guard_rejects_later_duplicate_mount():
    from fastapi import APIRouter, FastAPI

    focus = next(item for item in MANIFESTS if item.key == "focus-report")
    registry = ModuleRegistry((focus,))
    router = APIRouter()
    router.add_api_route(focus.dashboard_script_url, lambda: "script", methods=["GET"])
    router.add_api_route("/v1/focus", lambda: {}, methods=["GET"])
    registry.claim(focus.key, focus.router_modules[0], router)
    app = FastAPI()
    app.include_router(router)
    registry.assert_enabled_routes_present(app.routes, frozenset())
    app.include_router(router)
    with pytest.raises(ValueError, match="registered more than once"):
        registry.assert_enabled_routes_present(app.routes, frozenset())


def test_explicit_utility_preserves_prior_counts_and_filters_unknown_values(tmp_path, monkeypatch):
    from server.module_usage import record_dashboard_utility

    db = tmp_path / "feedback.sqlite"
    monkeypatch.delenv(ENV, raising=False)
    assert not record_dashboard_utility("focus-report", "helpful")
    monkeypatch.setenv(ENV, str(db))
    for module, rating in (("private", "helpful"), ("focus-report", "private"), ("focus-report", [])):
        assert not record_dashboard_utility(module, rating)
    assert not db.exists()
    assert record_success("event-log")
    assert snapshot(db)["schema"] == "owg.module-usage.v3"
    assert record_dashboard_utility("focus-report", "unhelpful")
    assert record_dashboard_interaction("focus-report")
    report = snapshot(db)
    assert report["schema"] == "owg.module-usage.v4"
    assert report["counts"] == {"event-log": 1}
    assert report["reported_dashboard_utility"] == {"focus-report": {"helpful": 0, "unhelpful": 1}}
    assert report["reported_dashboard_interactions"] == {"focus-report": 1}
