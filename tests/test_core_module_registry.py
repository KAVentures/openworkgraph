"""Mandatory core modules preserve the original standalone router surfaces."""
from dataclasses import replace
from collections import Counter

import pytest
from fastapi import APIRouter, FastAPI

from server.core_module_registry import (
    AGENT_MODULES, CoreRouterManifest, agent_router_modules, include_core_routers,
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
    assert len(expected) == 26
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

    for manifest in AGENT_MODULES:
        assert manifest.key not in MODULE_KEYS
        with pytest.raises(ValueError, match="unsupported"):
            parse_disabled_modules(manifest.key)
