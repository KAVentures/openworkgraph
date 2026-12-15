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
