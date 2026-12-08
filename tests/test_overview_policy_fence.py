"""Per-read overview policy and exact representation fences."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.testclient import TestClient

from server import overview_policy as policy

MARKER = "b" * 64
HISTORY = "a" * 64


@pytest.fixture
def state(monkeypatch, tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text("{}", encoding="utf-8")
    state = {
        "enabled": True, "global_revision": 0, "client_enabled": True, "client_revision": None,
        "grant": {"mode": "all_saved"}, "generation": 1,
        "detail": {"detail_level": "redacted", "never_redact": [], "always_redact": ["private-rule"],
                   "locked_by_organization": False, "migration_in_progress": False},
    }
    monkeypatch.setattr(policy.ai_access, "ai_access_snapshot", lambda: (state["enabled"], state["global_revision"]))
    monkeypatch.setattr(policy.connections, "mcp_access_snapshot",
                        lambda client: (state["client_enabled"], state["client_revision"]))
    monkeypatch.setattr(policy.history_policy, "ai_history_snapshot",
                        lambda: (dict(state["grant"]), state["generation"]))
    monkeypatch.setattr(policy.ai_context, "effective_detail", lambda: json.loads(json.dumps(state["detail"])))
    monkeypatch.setattr(policy.ai_context, "config_path", lambda: cfg)
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-14T09:00:00Z")
    return state


@pytest.mark.parametrize("change", ["grant", "generation", "restart", "global_revision", "client_revision",
                                     "detail", "phrases", "org_lock", "migration", "config"])
def test_marker_binds_policy_dimensions(state, monkeypatch, change):
    before = policy.read_overview_policy("cursor")
    assert policy.matches(before, before.marker)
    assert policy.read_overview_policy("cursor") == before
    assert policy.read_overview_policy("codex").marker != before.marker
    if change == "grant":
        state["grant"] = {"mode": "off"}
    elif change == "generation":
        state["generation"] += 1
    elif change == "restart":
        monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-14T10:00:00Z")
    elif change == "global_revision":
        state["global_revision"] += 2
    elif change == "client_revision":
        state["client_revision"] = "1" * 32
    elif change == "detail":
        state["detail"]["detail_level"] = "full"
    elif change == "phrases":
        state["detail"]["always_redact"].append("another-rule")
    elif change == "org_lock":
        state["detail"]["locked_by_organization"] = True
    elif change == "migration":
        state["detail"]["migration_in_progress"] = True
    else:
        policy.ai_context.config_path().write_text('{"other_config": true}', encoding="utf-8")
    assert not policy.matches(policy.read_overview_policy("cursor"), before.marker)


@pytest.mark.parametrize("switch", ["enabled", "client_enabled"])
def test_disabled_switch_cannot_issue_marker(state, switch):
    state[switch] = False
    with pytest.raises(PermissionError):
        policy.read_overview_policy("cursor")


def test_config_mutation_during_policy_read_fails_closed(state, monkeypatch):
    def detail():
        policy.ai_context.config_path().write_text("different config", encoding="utf-8")
        return state["detail"]
    monkeypatch.setattr(policy.ai_context, "effective_detail", detail)
    with pytest.raises(ValueError, match="changed during policy read"):
        policy.read_overview_policy("cursor")


def test_global_switch_round_trip_changes_revision(monkeypatch):
    from server import ai_access
    monkeypatch.setattr(ai_access, "_ENABLED", True)
    monkeypatch.setattr(ai_access, "_LOADED", True)
    monkeypatch.setattr(ai_access, "_REVISION", 5)
    monkeypatch.setattr(ai_access, "_save_unlocked", lambda: None)
    assert ai_access.ai_access_snapshot() == (True, 5)
    ai_access.set_ai_access(True)
    assert ai_access.ai_access_snapshot() == (True, 5)
    ai_access.set_ai_access(False)
    ai_access.set_ai_access(True)
    assert ai_access.ai_access_snapshot() == (True, 7)


def test_client_switch_revision_persists_and_fresh_reads_bypass_cache(monkeypatch, tmp_path):
    from server import connections
    path = tmp_path / "connections.json"
    monkeypatch.setattr(connections, "_switch_path", lambda: path)
    monkeypatch.setattr(connections, "_CACHE", {"mtime": None, "data": {}})
    assert connections.mcp_access_snapshot("cursor") == (True, None)
    connections._write_switch("cursor", "mcp", False)
    disabled, first = connections.mcp_access_snapshot("cursor")
    assert disabled is False and first
    connections._write_switch("cursor", "mcp", True)
    enabled, second = connections.mcp_access_snapshot("cursor")
    assert enabled is True and second != first
    connections._write_switch("cursor", "mcp", True)
    assert connections.mcp_access_snapshot("cursor") == (True, second)
    # A different process can have changed the file even if the cached
    # mtime is unchanged. The fenced read must not rely on that cache.
    path.write_text('{"mcp":{"cursor":false}}', encoding="utf-8")
    assert connections.mcp_access_snapshot("cursor") == (False, None)
    path.write_text('{"mcp":{"cursor":"false"}}', encoding="utf-8")
    with pytest.raises(ValueError):
        connections.mcp_access_snapshot("cursor")


@pytest.fixture
def service(state, monkeypatch):
    from server import ai_context_routes as routes
    app = FastAPI()
    seen = []
    stage = {"value": "stable"}
    monkeypatch.setattr(routes, "_api_authenticated", lambda request: request.headers.get("authorization") == "test")

    def redact(payload, *, detail=None):
        effective = detail if detail is not None else state["detail"]
        if stage["value"] == "during_redaction":
            state["detail"]["always_redact"].append("new-rule")
        if stage["value"] == "wrong_representation":
            return payload, "full"
        if effective["detail_level"] == "redacted":
            return {"result": "redacted"}, "redacted"
        return payload, "full"

    monkeypatch.setattr(routes.ai_context, "redact_for_ai", redact)
    app.middleware("http")(routes._ai_context_middleware)

    @app.get("/v1/history/ai-access")
    def history():
        return {"access": state["grant"]}

    @app.get("/v1/example")
    def evidence():
        seen.append("read")
        if stage["value"] == "during_query":
            state["generation"] += 1
        if stage["value"] == "global_round_trip":
            state["global_revision"] += 2
        if stage["value"] == "client_round_trip":
            state["client_revision"] = "f" * 32
        if stage["value"] == "global_off":
            state["enabled"] = False
        if stage["value"] == "client_off":
            state["client_enabled"] = False
        if stage["value"] == "nonjson":
            return PlainTextResponse("private-evidence")
        return {"result": "private-evidence"}

    with TestClient(app) as client:
        yield client, seen, stage, routes


def headers(expected="begin"):
    return {"Authorization": "test", "X-OpenWorkGraph-Context": "ai",
            policy.HEADER: expected, policy.CLIENT_HEADER: "cursor"}


@pytest.mark.parametrize("stage_value", ["during_query", "global_round_trip", "client_round_trip",
                                         "global_off", "client_off", "during_redaction",
                                         "wrong_representation", "nonjson"])
def test_real_middleware_rejects_changed_or_unconfirmed_release(service, stage_value):
    client, seen, stage, _ = service
    initial = client.get("/v1/history/ai-access", headers=headers())
    assert initial.status_code == 200
    marker = initial.headers[policy.HEADER]
    stage["value"] = stage_value
    response = client.get("/v1/example", headers=headers(marker))
    assert seen == ["read"]
    assert response.status_code == 403
    assert response.headers["Cache-Control"] == "no-store"
    assert policy.HEADER not in response.headers
    assert "private-evidence" not in response.text


def test_stale_marker_and_unauthenticated_bootstrap_rejected_before_read(service):
    client, seen, _, _ = service
    assert client.get("/v1/example", headers=headers()).status_code == 403
    assert client.get("/v1/example", headers=headers("a" * 64)).status_code == 403
    assert client.get("/v1/history/ai-access", headers={**headers(), "Authorization": "wrong"}).status_code == 403
    assert seen == []


def test_stable_policy_produces_exact_redacted_and_full_responses(service, state):
    client, seen, _, _ = service
    initial = client.get("/v1/history/ai-access", headers=headers())
    marker = initial.headers[policy.HEADER]
    response = client.get("/v1/example", headers=headers(marker))
    assert response.status_code == 200
    assert response.json() == {"result": "redacted"}
    assert response.headers[policy.HEADER] == marker
    assert response.headers["X-OpenWorkGraph-Detail-Level"] == "redacted"
    assert response.headers["Cache-Control"] == "no-store"
    state["detail"]["detail_level"] = "full"
    assert client.get("/v1/example", headers=headers(marker)).status_code == 403
    new = client.get("/v1/history/ai-access", headers=headers()).headers[policy.HEADER]
    assert new != marker
    response = client.get("/v1/example", headers=headers(new))
    assert response.json() == {"result": "private-evidence"}
    assert response.headers["X-OpenWorkGraph-Detail-Level"] == "full"
    assert seen == ["read", "read"]


@pytest.mark.parametrize("change", ["missing", "different", "detail", "denied", "stable"])
def test_transport_rejection_is_sticky_and_scope_does_not_escape(monkeypatch, change):
    from mcp_server import secure_runtime as runtime
    from mcp.server.mcpserver.exceptions import ToolError

    requests = []
    monkeypatch.setenv("OWG_MCP_CLIENT", "cursor")
    monkeypatch.setattr(runtime, "_headers", lambda: {})
    monkeypatch.setattr(runtime, "_DETAIL_LEVELS", __import__("contextvars").ContextVar("test_detail", default=()))

    class Client:
        def __init__(self, *, headers, **kwargs):
            self.headers = headers

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def get(self, url, params=None):
            path = httpx.URL(url).path
            requests.append((path, dict(self.headers)))
            response_headers = {"X-OpenWorkGraph-Detail-Level": "redacted", policy.HEADER: MARKER}
            body = {"rows": ["private-evidence"]}
            code = 200
            if path == "/v1/ai-access":
                response_headers = {"X-OpenWorkGraph-Detail-Level": "full"}
                body = {"enabled": True}
            elif path == "/v1/history/ai-access":
                response_headers["X-OpenWorkGraph-History-State"] = HISTORY
                body = {"access": {"mode": "off"}}
            elif change == "missing":
                response_headers.pop(policy.HEADER)
                body["overview_state"] = MARKER
            elif change == "different":
                response_headers[policy.HEADER] = "c" * 64
            elif change == "detail":
                response_headers["X-OpenWorkGraph-Detail-Level"] = "full"
            elif change == "denied":
                code = 403
                response_headers = {}
            return httpx.Response(code, headers=response_headers, json=body,
                                  request=httpx.Request("GET", url))

    monkeypatch.setattr(runtime.httpx, "Client", Client)

    @runtime.overview_transport_fence
    def overview():
        runtime.secure_get("/v1/ai-access")
        assert runtime.detail_level() is None
        runtime.secure_get("/v1/history/ai-access")
        assert runtime.detail_level() == "redacted"
        try:
            result = runtime.secure_get("/v1/example")
        except ToolError:
            result = {"rows": []}  # optional lookup caught policy mismatch
        return result

    if change == "stable":
        assert overview() == {"rows": ["private-evidence"]}
    else:
        with pytest.raises(ToolError, match="No assembled overview was released"):
            overview()
    assert requests[0][1] == {}
    assert requests[1][1][policy.HEADER] == "begin"
    assert requests[2][1][policy.HEADER] == MARKER
    assert requests[1][1][policy.CLIENT_HEADER] == requests[2][1][policy.CLIENT_HEADER] == "cursor"
    assert runtime._OVERVIEW_STATE.get() is None
    runtime.secure_get("/v1/ai-access")
    assert requests[-1][1] == {}



@pytest.mark.parametrize("level", ["redacted", "full"])
def test_captured_policy_uses_existing_privacy_pipeline_without_rereading_detail(monkeypatch, level):
    from server import ai_context, privacy_pipeline
    from shared.core import personal_chat_privacy, private_browsing

    calls = []

    def step(name):
        def transform(payload):
            calls.append(name)
            return payload
        return transform

    monkeypatch.setattr(personal_chat_privacy, "suppress_personal_chat_evidence", step("personal_chat"))
    monkeypatch.setattr(private_browsing, "suppress_private_browsing", step("private_browsing"))
    monkeypatch.setattr(privacy_pipeline, "summarize_pointer_trajectories", step("pointer_summary"))

    def unexpected():
        pytest.fail("captured policy must not reread detail")
    monkeypatch.setattr(ai_context, "effective_detail", unexpected)

    def redact(payload, settings):
        assert settings == {"never_redact": ["keep"], "always_redact": ["hide"]}
        calls.append("redact")
        return {"result": "redacted"}
    monkeypatch.setattr(ai_context, "redact_contextually", redact)
    payload, actual = ai_context.redact_for_ai(
        {"result": "stored"}, detail={"detail_level": level, "never_redact": ["keep"], "always_redact": ["hide"]},
    )
    assert actual == level
    assert calls == ["personal_chat", "private_browsing", "pointer_summary"] + (["redact"] if level == "redacted" else [])
    assert payload["result"] == ("redacted" if level == "redacted" else "stored")
