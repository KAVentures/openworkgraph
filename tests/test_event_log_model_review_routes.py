"""Route-boundary tests for the extracted stateless model-review adapter."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import event_log_model_review_routes as routes
from server.module_registry import ModuleRegistry


PATHS = (
    "petri-soundness", "petri-release/{action}", "petri-mutation-review",
    "petri-test-generation", "petri-acceptance", "petri-policy-review",
    "petri-language-comparison", "bpmn-processes", "bpmn-to-pnml",
    "ptml-to-pnml", "process-tree-to-pnml",
)


def test_model_review_router_owns_only_expected_stateless_endpoints():
    prefix = "/v1/event-logs/"
    assert {(route.path, method) for route in routes.router.routes for method in route.methods} == {
        (prefix + path, "POST") for path in PATHS
    }
    registry = ModuleRegistry()
    registry.claim("event-log-model-review", "server.event_log_model_review_routes", routes.router)
    for path in PATHS:
        assert registry.owner("POST", prefix + path) == "event-log-model-review"
    assert registry.owner("POST", prefix + "{log_id}/delete") is None


def test_all_model_review_endpoints_require_dashboard_session(monkeypatch):
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local")
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as client:
        for path in PATHS:
            url = "/v1/event-logs/" + path.replace("{action}", "review")
            for headers in ({}, {"Authorization": "Bearer local"}, {"Authorization": "OWG-Session expired"}):
                result = client.post(url, content=b"malformed", headers=headers)
                assert result.status_code == 403, (path, result.text)
        result = client.post("/v1/event-logs/petri-release/unknown",
                             headers={"Authorization": "OWG-Session local"})
        assert result.status_code == 404
        result = client.post("/v1/event-logs/petri-language-comparison",
                             headers={"Authorization": "OWG-Session local"})
        assert result.status_code == 415
