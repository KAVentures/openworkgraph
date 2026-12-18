"""Route-boundary tests for the extracted stateless model-review adapter."""
import importlib

import pytest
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


def _frame(*parts):
    return b"".join(len(part).to_bytes(4, "big") + part for part in parts)


# Valid framing with synthetic input: services are stubbed, not the HTTP
# parser or authentication. Never submit retained customer model bytes.
_SPEC = b"{}"
_NET = b"synthetic"
_FRAMED = _frame(_SPEC, _NET) + _NET
CASES = (
    ("petri-soundness", "event_log_petri_soundness", "analyze", _NET, "application/octet-stream"),
    ("petri-release/review", "event_log_petri_release", "review", _FRAMED, "application/octet-stream"),
    ("petri-mutation-review", "event_log_petri_mutation", "review", _frame(_SPEC) + _NET, "application/octet-stream"),
    ("petri-test-generation", "event_log_petri_test_generation", "generate", _NET, "application/octet-stream"),
    ("petri-acceptance", "event_log_petri_acceptance", "review", _FRAMED, "application/octet-stream"),
    ("petri-policy-review", "event_log_petri_policy", "review", _FRAMED, "application/octet-stream"),
    ("petri-language-comparison", "event_log_petri_language", "compare", _frame(_NET) + _NET, "application/octet-stream"),
    ("bpmn-processes", "event_log_bpmn_replay_import", "inspect_processes", _NET, "application/octet-stream"),
    ("bpmn-to-pnml", "event_log_bpmn_replay_import", "to_pnml", _NET, "application/octet-stream"),
    ("ptml-to-pnml", "event_log_ptml_import", "to_pnml", _NET, "application/octet-stream"),
    ("process-tree-to-pnml", "event_log_ptml_import", "notation_to_pnml", b'{"notation":"synthetic"}', "application/json"),
)


@pytest.mark.parametrize("path,module,method,body,content_type", CASES)
def test_model_review_does_not_release_result_after_session_revocation(
    path, module, method, body, content_type, monkeypatch
):
    state = {"valid": True, "revoke": False, "calls": 0}
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "local" and state["valid"])
    service = importlib.import_module("server." + module)

    def evaluate(*args, **kwargs):
        state["calls"] += 1
        if state["revoke"]:
            state["valid"] = False
        return {"result": "synthetic-model-review"}

    monkeypatch.setattr(service, method, evaluate)
    app = FastAPI()
    app.include_router(routes.router)
    headers = {"Authorization": "OWG-Session local", "Content-Type": content_type}
    url = "/v1/event-logs/" + path
    with TestClient(app) as client:
        response = client.post(url, headers=headers, content=body)
        assert response.status_code == 200, response.text
        assert response.json() == {"result": "synthetic-model-review"}
        assert response.headers["cache-control"] == "no-store"
        state["revoke"] = True
        response = client.post(url, headers=headers, content=body)
        assert response.status_code == 403
        assert "synthetic-model-review" not in response.text
        assert state["calls"] == 2
