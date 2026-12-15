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
    assert len(GATEWAY_MODULES) == 9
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
    assert len(enterprise) == 181
    assert len(human) == 250
    assert core[("POST", "/v1/devices/enroll")] == "core"
    assert enterprise[("POST", "/v1/devices/enroll")] == "identity"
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
