"""Mandatory core modules preserve the original standalone router surfaces."""
from dataclasses import replace
from collections import Counter

import pytest
from fastapi import APIRouter, FastAPI

from server.core_module_registry import (
    AGENT_MODULES, SOURCE_MODULES, DECLARATION_MODULES, CORE_MODULES,
    EVIDENCE_MODULES, DISCOVERY_MODULES, AI_CONTEXT_MODULES,
    evidence_router_modules, discovery_router_modules, assert_core_routes_present,
    CoreRouterManifest, agent_router_modules, source_router_modules, declaration_router_modules,
    include_core_routers,
    route_counts, validate_core_manifests,
)
from server.module_registry import _effective_routes


def _router(*routes):
    router = APIRouter()
    for method, path in routes:
        router.add_api_route(path, lambda: {"ok": True}, methods=[method])
    return router


def _ordered(routes):
    return [(route.path, frozenset(route.methods))
            for route in _effective_routes(routes)
            if getattr(route, "methods", None)]


def test_core_agent_slices_preserve_combined_route_order_and_inventory():
    from server.agent_routes import router as legacy

    app = FastAPI()
    framework = route_counts(app.routes)
    items = tuple(agent_router_modules())
    include_core_routers(app, AGENT_MODULES, items)
    expected = Counter(route for module in AGENT_MODULES for route in module.routes)
    assert len(AGENT_MODULES) == 10
    assert len(expected) == 32
    assert route_counts(legacy.routes) == expected
    assert route_counts(app.routes) == framework + expected
    reconstructed = [row for _, router in items for row in _ordered(router.routes)]
    assert reconstructed == _ordered(legacy.routes)


def test_core_composition_refuses_duplicates_and_drift_before_mounting():
    first = CoreRouterManifest("first", "server.first", (("GET", "/first"),))
    second = CoreRouterManifest("second", "server.second", (("POST", "/second"),))
    with pytest.raises(ValueError, match="duplicate mandatory"):
        validate_core_manifests((first, replace(second, routes=first.routes)))
    app = FastAPI()
    before = route_counts(app.routes)
    with pytest.raises(ValueError, match="manifest order"):
        include_core_routers(app, (first, second),
                             (("second", _router(*second.routes)), ("first", _router(*first.routes))))
    with pytest.raises(ValueError, match="differs from manifest"):
        include_core_routers(app, (first, second),
                             (("first", _router(*first.routes)), ("second", _router(("GET", "/wrong")))))
    assert route_counts(app.routes) == before
    app.include_router(_router(*first.routes))
    with pytest.raises(ValueError, match="already registered"):
        include_core_routers(app, (first,), (("first", _router(*first.routes)),))


def test_core_modules_do_not_expand_optional_measurement_or_disable_allowlists():
    from server.module_registry import MODULE_KEYS, parse_disabled_modules

    for manifest in CORE_MODULES:
        assert manifest.key not in MODULE_KEYS
        with pytest.raises(ValueError, match="unsupported"):
            parse_disabled_modules(manifest.key)


def test_source_and_declaration_slices_preserve_combined_route_order_and_inventory():
    from server.local_source_routes import router as legacy

    app = FastAPI()
    framework = route_counts(app.routes)
    items = tuple(source_router_modules())
    include_core_routers(app, SOURCE_MODULES, items)
    expected = Counter(route for module in SOURCE_MODULES for route in module.routes)
    assert len(SOURCE_MODULES) == 6
    assert len(expected) == 123
    assert route_counts(legacy.routes) == expected
    assert route_counts(app.routes) == framework + expected
    assert [row for _, router in items for row in _ordered(router.routes)] == _ordered(legacy.routes)
    include_core_routers(app, DECLARATION_MODULES, declaration_router_modules())
    expected.update(route for module in DECLARATION_MODULES for route in module.routes)
    assert route_counts(app.routes) == framework + expected
    validate_core_manifests(CORE_MODULES)
    assert len(CORE_MODULES) == 23


def test_core_declarations_preserve_recovery_and_connector_callback_routes():
    claims = {route: module.key for module in CORE_MODULES for route in module.routes}
    assert claims[("GET", "/v1/connector-oauth/callback")] == "connector-oauth"
    assert claims[("POST", "/v1/open-work/dispatch/grants/revoke")] == "open-work-handoff"
    assert claims[("DELETE", "/v1/open-work/declarations")] == "open-work-declarations"
    assert claims[("GET", "/open_work_dependencies.js")] == "open-work-declarations"
    assert claims[("DELETE", "/v1/local-source/stripe")] == "local-source"


def test_evidence_and_discovery_routers_preserve_order_and_mandatory_lifecycle():
    from server.workflow_evidence_routes import router as legacy
    from server.discovery_routes import install_discovery_lifecycle

    app = FastAPI()
    framework = route_counts(app.routes)
    items = tuple(evidence_router_modules())
    include_core_routers(app, EVIDENCE_MODULES, items)
    expected = Counter(route for module in EVIDENCE_MODULES for route in module.routes)
    assert len(expected) == 102
    assert expected[("GET", "/process-catalog-workforce.js")] == 1
    assert route_counts(legacy.routes) == expected
    assert [row for _, router in items for row in _ordered(router.routes)] == _ordered(legacy.routes)
    install_discovery_lifecycle(app)
    installed = app.router.lifespan_context
    install_discovery_lifecycle(app)
    assert app.router.lifespan_context is installed
    include_core_routers(app, DISCOVERY_MODULES, discovery_router_modules())
    expected.update(route for module in DISCOVERY_MODULES for route in module.routes)
    assert route_counts(app.routes) == framework + expected
    assert len({route for module in CORE_MODULES for route in module.routes}) == 336


def test_ai_context_install_is_idempotent_and_preserves_explicit_auth_fence():
    from fastapi.testclient import TestClient
    from server.ai_context_routes import install_ai_context
    from server import overview_policy

    app = FastAPI()
    seen = []

    def authenticate(request):
        seen.append(request.method)
        return False

    install_ai_context(app, authenticate)
    middleware = tuple(app.user_middleware)
    install_ai_context(app, authenticate)
    assert tuple(app.user_middleware) == middleware
    assert_core_routes_present(app, AI_CONTEXT_MODULES)
    with TestClient(app) as client:
        response = client.get("/v1/ai-context", headers={
            "X-OpenWorkGraph-Context": "ai", overview_policy.HEADER: "begin",
        })
        assert response.status_code == 403
        assert seen == ["GET"]
        response = client.post("/v1/ai-context", json={"detail": "full"},
                               headers={"X-OpenWorkGraph-Context": "ai"})
        assert response.status_code == 403


def test_final_core_check_catches_later_shadowing_or_missing_routes():
    module = CoreRouterManifest("fixture", "server.fixture", (("GET", "/fixture"),))
    app = FastAPI()
    with pytest.raises(ValueError, match="missing or duplicate"):
        assert_core_routes_present(app, (module,))
    include_core_routers(app, (module,), ((module.key, _router(*module.routes)),))
    assert_core_routes_present(app, (module,))
    app.include_router(_router(*module.routes))
    with pytest.raises(ValueError, match="missing or duplicate"):
        assert_core_routes_present(app, (module,))


def test_core_documentation_index_matches_manifest_and_source_paths():
    from pathlib import Path
    from server.core_module_registry import render_core_index, main

    root = Path(__file__).resolve().parents[1]
    assert (root / "docs" / "CORE_MODULE_INDEX.md").read_text(encoding="utf-8") == render_core_index()
    assert main(["--check"]) == 0
    for module in CORE_MODULES:
        assert (root / (module.source.replace(".", "/") + ".py")).is_file()
