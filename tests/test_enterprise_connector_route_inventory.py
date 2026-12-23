"""Guard the local connector router against duplicate or shadowed registrations."""
import ast
from collections import Counter
from pathlib import Path


def test_enterprise_connector_route_declarations_are_unique():
    root = Path(__file__).resolve().parents[1]
    source = (root / "server/enterprise_connector_routes.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    routes = []
    handlers = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                    and isinstance(decorator.func.value, ast.Name) and decorator.func.value.id == "router"):
                routes.append((decorator.func.attr, ast.literal_eval(decorator.args[0])))
                handlers.append(node.name)
    assert len(routes) == len(set(routes))
    assert len(handlers) == len(set(handlers))
    assert len(routes) == 67
    assert "from .event_log_routes import" not in source


def test_enterprise_connector_runtime_routes_are_unique():
    from server.enterprise_connector_routes import router
    counts = Counter((method, route.path) for route in router.routes
                     for method in (getattr(route, "methods", ()) or ()))
    assert len(counts) == 67
    assert max(counts.values()) == 1
