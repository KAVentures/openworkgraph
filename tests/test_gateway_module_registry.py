from dataclasses import replace
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI

from gateway.module_registry import (
    ENTERPRISE_MODULES, GATEWAY_MODULES, HUMAN_MODULES, GatewayModule, GatewayRegistry,
)


def _router(*routes):
    router = APIRouter()
    for method, path in routes:
        router.add_api_route(path, lambda: {"ok": True}, methods=[method])
    return router


def test_gateway_manifest_inventory_and_composition():
    root = Path(__file__).resolve().parents[1]
    app = FastAPI()
    registry = GatewayRegistry()
    assert len(GATEWAY_MODULES) == 20
    for module in GATEWAY_MODULES:
        assert (root / module.source).is_file()
        registry.include(app, module.key, _router(*module.routes))
    registry.assert_present(app, set(ENTERPRISE_MODULES | HUMAN_MODULES))


def test_gateway_registry_rejects_drift_dependencies_and_shadowing():
    first = GatewayModule("first", "gateway/example.py", (("GET", "/first"),))
    second = GatewayModule("second", "gateway/example.py", (("POST", "/second"),), ("first",))
    with pytest.raises(ValueError, match="duplicate Gateway route"):
        GatewayRegistry((first, replace(second, routes=first.routes)))
    with pytest.raises(ValueError, match="dependency"):
        GatewayRegistry((second, first))
    app = FastAPI()
    registry = GatewayRegistry((first, second))
    with pytest.raises(ValueError, match="dependencies"):
        registry.include(app, "second", _router(*second.routes))
    with pytest.raises(ValueError, match="differs"):
        registry.include(app, "first", _router(("GET", "/unowned")))
    with pytest.raises(ValueError, match="differs"):
        registry.include(app, "first", _router(*first.routes, *first.routes))
    app.include_router(_router(*first.routes))
    with pytest.raises(ValueError, match="already exists"):
        registry.include(app, "first", _router(*first.routes))
    with pytest.raises(ValueError, match="incomplete"):
        registry.assert_present(app, {"first"})


def test_real_gateway_factories_publish_expected_additive_modules():
    from gateway.enterprise_app import app as enterprise
    from gateway.human_enterprise_app import app as human

    enterprise.state.gateway_module_registry.assert_present(enterprise, set(ENTERPRISE_MODULES))
    human.state.gateway_module_registry.assert_present(human, set(ENTERPRISE_MODULES | HUMAN_MODULES))


def test_gateway_route_ownership_resolves_intentional_replacements():
    from gateway.route_inventory import DIRECT_GROUPS, expected_route_owners

    core = expected_route_owners("core")
    enterprise = expected_route_owners("enterprise")
    human = expected_route_owners("human")
    assert len(core) == 30
    assert len(enterprise) == 183
    assert len(human) == 315
    assert core[("POST", "/v1/devices/enroll")] == "core"
    assert enterprise[("POST", "/v1/devices/enroll")] == "identity"
    followups = "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups"
    for route in (("GET", followups + "/worklist"), ("POST", followups + "/worklist-export")):
        assert enterprise[route] == human[route] == "connector-events"
        assert route not in core
    assert human[("GET", "/v1/devices/join-preview")] == "identity"
    assert human[("GET", "/health")] == "human-runtime"
    assert human[("GET", "/v1/admin/runtime")] == "human-runtime"
    assert human[("OPTIONS", "/scim/v2/{provider_id}/{unsupported:path}")] == "scim-provisioning"
    with pytest.raises(ValueError, match="unapproved Gateway route replacement"):
        expected_route_owners("enterprise", groups=tuple(
            replace(g, replaces=()) if g.key == "organization-admin" else g for g in DIRECT_GROUPS))
    with pytest.raises(ValueError, match="wrong predecessor"):
        expected_route_owners("enterprise", groups=tuple(
            replace(g, replaces=(("POST", "/v1/devices/enroll", "unknown"),))
            if g.key == "organization-admin" else g for g in DIRECT_GROUPS))


def test_gateway_full_inventory_detects_missing_unexpected_and_duplicate_routes():
    from gateway.route_inventory import assert_route_inventory, capture_framework_routes, expected_route_owners

    app = FastAPI()
    capture_framework_routes(app)
    routes = tuple(expected_route_owners("core"))
    with pytest.raises(ValueError, match="inventory mismatch"):
        assert_route_inventory(app, "core")
    app.include_router(_router(*routes))
    assert_route_inventory(app, "core")
    app.include_router(_router(("GET", "/unknown")))
    with pytest.raises(ValueError, match="inventory mismatch"):
        assert_route_inventory(app, "core")
    other = FastAPI()
    capture_framework_routes(other)
    other.include_router(_router(*routes, routes[0]))
    with pytest.raises(ValueError, match="inventory mismatch"):
        assert_route_inventory(other, "core")


def test_gateway_real_factories_have_complete_static_route_ownership():
    from gateway.app import app as core
    from gateway.enterprise_app import app as enterprise
    from gateway.human_enterprise_app import app as human
    from gateway.route_inventory import assert_route_inventory, expected_route_owners

    for layer, app in (("core", core), ("enterprise", enterprise), ("human", human)):
        assert_route_inventory(app, layer)
        assert app.state.gateway_route_owners == expected_route_owners(layer)

    for method, path, source in (
        ("POST", "/v1/devices/enroll", "gateway.identity_routes"),
        ("GET", "/v1/devices/join-preview", "gateway.identity_routes"),
        ("GET", "/health", "gateway.human_enterprise_app"),
        ("GET", "/v1/admin/runtime", "gateway.human_enterprise_app"),
    ):
        matching = [route for route in human.routes
                    if getattr(route, "path", None) == path
                    and method in (getattr(route, "methods", ()) or ())]
        assert len(matching) == 1
        assert matching[0].endpoint.__module__ == source


def test_gateway_optional_comparison_disable_preserves_all_other_route_owners():
    from gateway.module_registry import parse_disabled_human_modules
    from gateway.route_inventory import expected_route_owners

    disabled = parse_disabled_human_modules(" analysis-revision-comparison ")
    assert disabled == frozenset({"analysis-revision-comparison"})
    full = expected_route_owners("human")
    reduced = expected_route_owners("human", disabled=disabled)
    assert len(full) - len(reduced) == 4
    assert reduced == {route: owner for route, owner in full.items()
                       if owner != "analysis-revision-comparison"}
    for forbidden in ("core", "identity", "analysis-publications", "analysis-case-data", "unknown"):
        with pytest.raises(ValueError, match="unsupported"):
            parse_disabled_human_modules(forbidden)
    with pytest.raises(ValueError, match="only to human"):
        expected_route_owners("enterprise", disabled=disabled)


def test_real_human_gateway_can_disable_comparison_without_disabling_publications(tmp_path):
    from fastapi.testclient import TestClient
    from gateway.human_enterprise_app import create_human_enterprise_app
    from gateway.settings import GatewaySettings
    from gateway.route_inventory import expected_route_owners

    disabled = frozenset({"analysis-revision-comparison"})
    settings = GatewaySettings(database_url="sqlite:///" + str(tmp_path / "gateway.db"),
                               admin_token="test-admin", enrollment_token="test-enroll")
    app = create_human_enterprise_app(settings=settings, disabled_modules=disabled)
    assert app.state.gateway_disabled_human_modules == disabled
    assert app.state.gateway_route_owners == expected_route_owners("human", disabled=disabled)
    assert "analysis-revision-comparison" not in app.state.gateway_module_registry.mounted
    with TestClient(app) as client:
        caps = client.get("/v1/capabilities").json()
        assert caps["human_access"]["shared_analyses"]["revision_comparison_enabled"] is False
        page = client.get("/analyses")
        assert page.status_code == 200
        assert '"revision_comparison_enabled": false' in page.text
        assert client.get("/v1/human/analyses/00000000-0000-0000-0000-000000000001/compare").status_code == 404
        assert client.post("/v1/human/analysis-portfolio/compare", json={}).status_code == 404
        assert client.get("/v1/human/analyses").status_code in {401, 503}


def test_gateway_query_authoring_can_be_disabled_without_losing_saved_query_recovery():
    from gateway.module_registry import parse_disabled_human_modules
    from gateway.route_inventory import expected_route_owners

    disabled = parse_disabled_human_modules("analysis-case-query-authoring,analysis-revision-comparison")
    full = expected_route_owners("human")
    reduced = expected_route_owners("human", disabled=disabled)
    assert len(full) - len(reduced) == 7
    assert reduced == {route: owner for route, owner in full.items() if owner not in disabled}
    base = "/v1/human/analyses/{view_id}/case-data"
    for method, suffix in (("GET", "/queries"), ("GET", "/queries/{query_id}"),
                           ("GET", "/queries/{query_id}/export"), ("POST", "/queries/{query_id}/delete")):
        assert reduced[(method, base + suffix)] == "analysis-case-queries"
    with pytest.raises(ValueError, match="unsupported"):
        parse_disabled_human_modules("analysis-case-queries")


def test_real_gateway_query_authoring_disabled_routes_and_portal(tmp_path):
    from fastapi.testclient import TestClient
    from gateway.human_enterprise_app import create_human_enterprise_app
    from gateway.settings import GatewaySettings

    settings = GatewaySettings(database_url="sqlite:///" + str(tmp_path / "gateway.db"),
                               admin_token="test-admin", enrollment_token="test-enroll")
    app = create_human_enterprise_app(settings=settings,
        disabled_modules=frozenset({"analysis-case-query-authoring"}))
    assert "analysis-case-query-authoring" not in app.state.gateway_module_registry.mounted
    assert "analysis-case-queries" in app.state.gateway_module_registry.mounted
    with TestClient(app) as client:
        assert client.get("/v1/capabilities").json()["human_access"]["shared_analyses"]["case_query_authoring_enabled"] is False
        assert '"case_query_authoring_enabled": false' in client.get("/analyses").text
        base = "/v1/human/analyses/ana_00000000000000000000000000000001/case-data"
        assert client.post(base + "/query", json={}).status_code in {404, 405}
        assert client.post(base + "/queries", json={}).status_code == 405
        assert client.get(base + "/queries", params={"parent_revision": 1}).status_code in {401, 503}


def test_process_router_extensions_preserve_legacy_order_and_exact_ownership():
    from gateway.process_collaboration_routes import build_process_router, build_process_extension_routers
    from gateway.module_registry import _route_counts
    from gateway.process_collaboration import OrganizationProcessStore
    from gateway.db import GatewayDB

    store = OrganizationProcessStore(GatewayDB("sqlite:///:memory:"))
    def human():
        raise AssertionError("router construction must not authorize requests")

    legacy = build_process_router(store, human)
    core = build_process_router(store, human, include_extensions=False)
    extensions = list(build_process_extension_routers(store, human))
    expected = [module.key for module in GATEWAY_MODULES
                if "process-collaboration" in module.requires
                and module.key != "process-portfolio-reporting"]
    assert [key for key, _ in extensions] == expected
    reconstructed = list(core.routes)
    for key, router in extensions:
        manifest = next(module for module in GATEWAY_MODULES if module.key == key)
        from collections import Counter
        assert _route_counts(router.routes) == Counter(manifest.routes)
        reconstructed.extend(router.routes)
    assert [(r.path, r.methods) for r in reconstructed] == [(r.path, r.methods) for r in legacy.routes]
    assert _route_counts(reconstructed) == _route_counts(legacy.routes)


def test_process_portfolio_reporting_is_independent_of_saved_processes():
    from gateway.module_registry import parse_disabled_human_modules
    from gateway.route_inventory import expected_route_owners

    disabled = parse_disabled_human_modules("process-portfolio-reporting")
    full = expected_route_owners("human")
    reduced = expected_route_owners("human", disabled=disabled)
    assert len(full) - len(reduced) == 2
    assert reduced == {route: owner for route, owner in full.items() if owner not in disabled}
    for suffix in ("", "/{workflow_id}", "/{workflow_id}/export"):
        assert ("GET", "/v1/human/processes" + suffix) in reduced
    assert ("POST", "/v1/human/processes/{workflow_id}/forget") in reduced


def test_real_gateway_process_portfolio_reporting_disabled(tmp_path):
    from fastapi.testclient import TestClient
    from gateway.human_enterprise_app import create_human_enterprise_app
    from gateway.settings import GatewaySettings

    settings = GatewaySettings(database_url="sqlite:///" + str(tmp_path / "gateway.db"),
                               admin_token="test-admin", enrollment_token="test-enroll")
    app = create_human_enterprise_app(settings=settings,
        disabled_modules=frozenset({"process-portfolio-reporting"}))
    assert "process-portfolio-reporting" not in app.state.gateway_module_registry.mounted
    assert "process-collaboration" in app.state.gateway_module_registry.mounted
    with TestClient(app) as client:
        assert client.get("/v1/capabilities").json()["human_access"]["process_collaboration"]["portfolio_reporting_enabled"] is False
        assert '"portfolio_reporting_enabled": false' in client.get("/processes").text
        assert client.get("/v1/human/process-readiness").status_code == 404
        assert client.get("/v1/human/process-opportunities").status_code == 404
        assert client.get("/v1/human/processes").status_code in {401, 503}


def test_retained_query_router_advertises_read_recovery_not_authoring():
    from fastapi.testclient import TestClient
    from gateway.analysis_case_query_routes import build_retained_router
    from gateway.analysis_case_query_authoring_routes import build_router
    from gateway.module_registry import _route_counts
    from collections import Counter

    class Store:
        def inventory(self, principal, view_id, revision):
            assert principal == "authorized-fixture"
            assert view_id == "ana_" + "0" * 31 + "1" and revision == 1
            return {"queries": [], "can_write": True, "can_delete": True}

    def human():
        return "authorized-fixture"

    retained = build_retained_router(Store(), human, authoring_enabled=False)
    writer = build_router(Store(), human)
    for key, router in (("analysis-case-queries", retained), ("analysis-case-query-authoring", writer)):
        module = next(item for item in GATEWAY_MODULES if item.key == key)
        assert _route_counts(router.routes) == Counter(module.routes)
    app = FastAPI()
    app.include_router(retained)
    with TestClient(app) as client:
        invalid = client.get("/v1/human/analyses/00000000-0000-0000-0000-000000000001/case-data/queries",
                             params={"parent_revision": 1})
        assert invalid.status_code == 422
        value = client.get("/v1/human/analyses/ana_00000000000000000000000000000001/case-data/queries",
                           params={"parent_revision": 1})
        assert value.status_code == 200
        assert value.json() == {"queries": [], "can_write": False, "can_delete": True}
