"""The history equality marker is authenticated transport metadata, not content."""
from __future__ import annotations

import httpx
import pytest


@pytest.mark.parametrize("header", ["b" * 64, None])
def test_policy_transport_uses_header_not_json_body(monkeypatch, header):
    from mcp_server import secure_runtime

    response_headers = {"X-OpenWorkGraph-History-State": header} if header else {}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def get(self, url, params=None):
            return httpx.Response(
                200, request=httpx.Request("GET", url), headers=response_headers,
                json={"access": {"mode": "off"}, "history_state_fingerprint": "a" * 64},
            )

    monkeypatch.setattr(secure_runtime.httpx, "Client", Client)
    monkeypatch.setattr(secure_runtime, "_headers", lambda: {})
    response = secure_runtime.secure_get("/v1/history/ai-access")
    assert response["history_state_fingerprint"] == header


def test_unrelated_response_header_cannot_supply_history_state(monkeypatch):
    from mcp_server import secure_runtime

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def get(self, url, params=None):
            return httpx.Response(
                200, request=httpx.Request("GET", url),
                headers={"X-OpenWorkGraph-History-State": "b" * 64},
                json={"rows": []},
            )

    monkeypatch.setattr(secure_runtime.httpx, "Client", Client)
    monkeypatch.setattr(secure_runtime, "_headers", lambda: {})
    assert secure_runtime.secure_get("/v1/capture/status") == {"rows": []}


def test_policy_route_is_noncacheable_and_binds_one_atomic_snapshot(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from server import history_routes
    from server.continuity_history_response import history_state_fingerprint

    run = "2026-10-14T09:00:00Z"
    grant = {"mode": "all_saved", "granted_at": "2026-10-14T08:00:00Z"}
    state = {"generation": 1, "reads": 0}
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", run)

    def snapshot():
        state["reads"] += 1
        return dict(grant), state["generation"]

    monkeypatch.setattr(history_routes, "ai_history_snapshot", snapshot)
    app = FastAPI()
    app.add_api_route("/v1/history/ai-access", history_routes.get_ai_history_access, methods=["GET"])
    with TestClient(app) as client:
        for generation in (1, 2):
            state["generation"] = generation
            response = client.get("/v1/history/ai-access")
            assert response.status_code == 200
            assert response.headers["Cache-Control"] == "no-store"
            assert response.headers["X-OpenWorkGraph-History-State"] == history_state_fingerprint(grant, generation, run)
            assert response.json()["access"] == grant
            assert "history_state_fingerprint" not in response.json()
    assert state["reads"] == 2
