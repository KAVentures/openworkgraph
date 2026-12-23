"""Local AI setup against stand-in Ollama and llama.cpp servers.

Each fake server reproduces one real runtime state with plain HTTP on IPv4
loopback. No model is downloaded and no real runtime is required.
"""
from __future__ import annotations

import json
import os
import socket
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from shared import local_model_readiness as readiness

# The dashboard routes register middleware on import, which must happen before any
# test in this worker starts the app, so import them while the module is collected.
import server.agent_dashboard_control_plane  # noqa: E402,F401

MODEL = "qwen3:0.6b"
READY = {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {
    "role": "assistant", "content": '{"owg_probe":"ready"}'}}]}
# llama-server answers every API route with this until the model is loaded
# (tools/server/server-http.cpp, middleware_server_state).
LOADING = (503, {"error": {"message": "Loading model", "type": "unavailable_error", "code": 503}})


@pytest.fixture
def fake_server():
    servers = []

    def start(routes, delay=0.0):
        """routes maps "GET /v1/models" or "POST /v1/chat/completions" to (status, body)."""
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def _answer(self, method):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                requests.append((method, self.path, body))
                if delay:
                    time.sleep(delay)
                status, payload = routes.get(f"{method} {self.path}", (404, {"error": "not found"}))
                raw = json.dumps(payload).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_GET(self):
                self._answer("GET")

            def do_POST(self):
                self._answer("POST")

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        servers.append((server, thread))
        return server.server_port, requests

    yield start
    for server, thread in servers:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


# Windows retries a refused local connection for about two seconds before it reports it.
REFUSED_WAIT = 15


def _closed_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def no_runtime_on_disk(monkeypatch, tmp_path):
    """An empty PATH and no well-known install locations."""
    monkeypatch.setenv("PATH", str(tmp_path / "empty-bin"))
    monkeypatch.setattr(readiness, "_KNOWN_LOCATIONS", {"ollama": (), "llama.cpp": ()})
    return tmp_path


# Runtime not installed / installed but not running ---------------------------

def test_no_runtime_installed_says_so_instead_of_asking_to_start_it(no_runtime_on_disk):
    result = readiness.check(runtime="ollama", port=_closed_port(), timeout=REFUSED_WAIT)
    assert result["status"] == "catalog_unreachable"
    assert result["runtime_found"] is False


@pytest.mark.parametrize("runtime,command", [("ollama", "ollama"), ("llama.cpp", "llama-server")])
def test_installed_runtime_that_is_not_running_is_reported_as_stopped(no_runtime_on_disk, monkeypatch,
                                                                      runtime, command):
    bin_dir = no_runtime_on_disk / "bin"
    bin_dir.mkdir()
    executable = bin_dir / (command + (".exe" if os.name == "nt" else ""))
    executable.write_text("#!/bin/sh\nexit 0\n")
    executable.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir))
    result = readiness.check(runtime=runtime, port=_closed_port(), timeout=REFUSED_WAIT)
    assert result["status"] == "catalog_unreachable"
    assert result["runtime_found"] is True


def test_runtime_lookup_is_only_reported_when_the_server_does_not_answer(fake_server, no_runtime_on_disk):
    port, _ = fake_server({"GET /v1/models": (200, {"object": "list", "data": [{"id": MODEL}]})})
    result = readiness.check(runtime="ollama", port=port, timeout=2)
    assert result["status"] == "catalog_available" and "runtime_found" not in result


# Model missing --------------------------------------------------------------

def test_fresh_ollama_with_no_models_is_not_called_incompatible(fake_server):
    # Ollama up to v0.40.24 encodes an empty model list as null (openai/openai.go,
    # fixed in v0.40.25), so a fresh install with nothing pulled looked broken.
    port, requests = fake_server({"GET /v1/models": (200, {"object": "list", "data": None})})
    result = readiness.check(runtime="ollama", port=port, timeout=2)
    assert result["status"] == "no_models" and result["models"] == []
    assert [r[1] for r in requests] == ["/v1/models"]


def test_selected_model_missing_from_catalog_is_not_sent(fake_server):
    port, requests = fake_server({"GET /v1/models": (200, {"object": "list", "data": []})})
    result = readiness.check(runtime="ollama", port=port, timeout=2, model=MODEL, confirm_synthetic_probe=True)
    assert result["status"] == "model_unavailable"
    assert [r[1] for r in requests] == ["/v1/models"]


# Model still downloading or loading ------------------------------------------

def test_llama_server_still_loading_is_not_called_incompatible(fake_server):
    port, _ = fake_server({"GET /v1/models": LOADING})
    assert readiness.check(runtime="llama.cpp", port=port, timeout=2)["status"] == "catalog_loading"


def test_model_still_loading_during_the_synthetic_test_is_not_called_incompatible(fake_server):
    port, requests = fake_server({"GET /v1/models": (200, {"data": [{"id": MODEL}]}),
                                  "POST /v1/chat/completions": LOADING})
    result = readiness.check(runtime="llama.cpp", port=port, timeout=2, model=MODEL,
                             confirm_synthetic_probe=True)
    assert result["status"] == "probe_loading"
    assert [r[1] for r in requests] == ["/v1/models", "/v1/chat/completions"]


def test_slow_first_load_is_reported_as_a_timeout(fake_server, monkeypatch):
    port, _ = fake_server({"GET /v1/models": (200, {"data": [{"id": MODEL}]}),
                           "POST /v1/chat/completions": (200, READY)}, delay=1.5)
    result = readiness.check(runtime="ollama", port=port, timeout=1, model=MODEL, confirm_synthetic_probe=True)
    # The catalog also waits 1.5 s, so a 1 s timeout stops at the catalog.
    assert result["status"] == "catalog_timeout"
    monkeypatch.setattr(readiness, "discover", lambda **_: [MODEL])
    result = readiness.check(runtime="ollama", port=port, timeout=1, model=MODEL, confirm_synthetic_probe=True)
    assert result["status"] == "probe_timeout"


# Wrong or unsupported model -------------------------------------------------

def test_embedding_only_model_fails_the_check_without_retry(fake_server):
    # Ollama: 400 {"error": "\"nomic-embed-text\" does not support chat"}
    port, requests = fake_server({"GET /v1/models": (200, {"data": [{"id": "nomic-embed-text:latest"}]}),
                                  "POST /v1/chat/completions": (400, {"error": "does not support chat"})})
    result = readiness.check(runtime="ollama", port=port, timeout=2, model="nomic-embed-text:latest",
                             confirm_synthetic_probe=True)
    assert result["status"] == "probe_incompatible"
    assert len(requests) == 2


# Server on a non-default port ----------------------------------------------

def _dashboard_client():
    from fastapi.testclient import TestClient
    from server.local_auth import create_dashboard_session, ensure_api_token
    from server.secure_app import app
    return (TestClient(app), {"Authorization": "OWG-Session " + create_dashboard_session()},
            {"Authorization": "Bearer " + ensure_api_token()})


def test_dashboard_checks_a_server_on_a_custom_port(fake_server):
    port, requests = fake_server({"GET /v1/models": (200, {"data": [{"id": MODEL}]}),
                                  "POST /v1/chat/completions": (200, READY)})
    client, person, agent = _dashboard_client()
    path = "/v1/connections/local-model"
    assert client.post(path, headers=agent, json={"runtime": "llama.cpp", "port": port}).status_code == 403
    catalog = client.post(path, headers=person, json={"runtime": "llama.cpp", "port": port})
    assert catalog.status_code == 200
    assert catalog.json()["status"] == "catalog_available" and catalog.json()["port"] == port
    probe = client.post(path, headers=person, json={"runtime": "llama.cpp", "port": port, "model": MODEL,
                                                     "confirm_synthetic_probe": True})
    assert probe.json()["status"] == "synthetic_completion_passed"
    assert [r[1] for r in requests] == ["/v1/models", "/v1/models", "/v1/chat/completions"]
    for bad in ("8080", True, 0, 65536, 1.5, None):
        assert client.post(path, headers=person, json={"runtime": "llama.cpp", "port": bad}).status_code == 400
    assert len(requests) == 3


# AI access switched off -----------------------------------------------------

@pytest.fixture
def access(monkeypatch, tmp_path):
    """A fresh, empty auth directory: what a new install starts with."""
    from server import ai_access
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    monkeypatch.setattr(ai_access, "_LOADED", False)
    monkeypatch.setattr(ai_access, "_ENABLED", False)
    monkeypatch.setattr(ai_access, "_RESET_ON_RESTART", False)
    try:
        yield ai_access
    finally:
        ai_access.reset_for_tests()


def _linker_on(monkeypatch, tmp_path, port):
    from server import semantic_linker as linker
    monkeypatch.setattr(linker, "DATA_DIR", tmp_path / "data")
    linker.configure({"enabled": True, "acknowledge": linker.ACK_VERSION,
                      "base_url": f"http://127.0.0.1:{port}/v1", "model": MODEL})
    return linker


def _events():
    def event(n, title):
        return {"event_id": f"e{n}", "observed_at": f"2026-10-20T10:0{n}:00+00:00", "app": "Google Chrome",
                "event_type": "browser_click", "source": "browser_extension", "session_id": "s1",
                "window_title": title, "target_label": title.split(" · ")[-1], "metadata": {}}
    return [event(1, "Gmail · Renewal email"), event(2, "Sheets · Renewal price list"),
            event(3, "Jira · Fix login bug")]


def test_grouping_help_sends_nothing_to_a_model_while_ai_access_is_off(fake_server, access, monkeypatch, tmp_path):
    from server.workflow_evidence import _semantic_suggestions
    port, requests = fake_server({"POST /v1/chat/completions": (200, {"choices": [
        {"message": {"role": "assistant", "content": '{"groups": []}'}}]})})
    _linker_on(monkeypatch, tmp_path, port)

    # Fresh install: AI access was never turned on.
    result = _semantic_suggestions(_events())
    assert result["suggestions"] == [] and "AI access is off" in result["unavailable"]
    assert requests == []

    access.set_ai_access(True)
    assert "unavailable" not in _semantic_suggestions(_events())
    assert len(requests) == 1

    # The person turns AI access off again.
    access.set_ai_access(False)
    assert "AI access is off" in _semantic_suggestions(_events())["unavailable"]
    assert len(requests) == 1

    # ...and it stays off after a restart, as does a reset-on-restart launch.
    monkeypatch.setattr(access, "_LOADED", False)
    assert "AI access is off" in _semantic_suggestions(_events())["unavailable"]
    access.set_ai_access(True)
    access.set_reset_on_restart(True)
    monkeypatch.setattr(access, "_LOADED", False)
    assert "AI access is off" in _semantic_suggestions(_events())["unavailable"]
    assert len(requests) == 1


def test_synthetic_model_check_needs_no_ai_access_and_leaves_it_off(fake_server, access):
    port, requests = fake_server({"GET /v1/models": (200, {"data": [{"id": MODEL}]}),
                                  "POST /v1/chat/completions": (200, READY)})
    result = readiness.check(runtime="ollama", port=port, timeout=2, model=MODEL, confirm_synthetic_probe=True)
    assert result["status"] == "synthetic_completion_passed"
    assert result["captured_evidence_sent"] is False and result["access_changed"] is False
    assert access.ai_access_enabled() is False
    assert json.loads(requests[-1][2])["messages"][1]["content"] == readiness.USER


def test_configured_grouping_completion_rechecks_access_and_endpoint_before_each_send(
        fake_server, access, monkeypatch, tmp_path):
    port, requests = fake_server({"POST /v1/chat/completions": (200, {"choices": [
        {"message": {"role": "assistant", "content": '{"groups": []}'}}]})})
    linker = _linker_on(monkeypatch, tmp_path, port)
    access.set_ai_access(True)

    # A configured completion may be reused by the consensus grouping pass.
    complete = linker.configured_completion()
    assert complete("synthetic system", "synthetic labels") == '{"groups": []}'
    assert len(requests) == 1
    access.set_ai_access(False)
    with pytest.raises(linker.SemanticLinkerError, match="AI access is off"):
        complete("synthetic system", "must not send")
    assert len(requests) == 1

    # Re-enabling access must not revive the old, revoked grouping request.
    access.set_ai_access(True)
    with pytest.raises(linker.SemanticLinkerError, match="AI access changed"):
        complete("synthetic system", "must not send")
    assert len(requests) == 1
    complete = linker.configured_completion()

    linker.configure({"enabled": True, "acknowledge": linker.ACK_VERSION,
                      "base_url": f"http://127.0.0.1:{port}/v1", "model": "changed-model"})
    with pytest.raises(linker.SemanticLinkerError, match="settings changed"):
        complete("synthetic system", "must not send")
    assert len(requests) == 1
    complete = linker.configured_completion()

    # Revocation of the linker's acknowledgement stops the cached callback too.
    linker.configure({"enabled": False})
    with pytest.raises(linker.SemanticLinkerError, match="semantic linker is switched off"):
        complete("synthetic system", "must not send")
    assert len(requests) == 1


def test_configured_loopback_grouping_does_not_use_environment_proxy(fake_server, access, monkeypatch, tmp_path):
    port, requests = fake_server({"POST /v1/chat/completions": (200, {"choices": [
        {"message": {"role": "assistant", "content": '{"groups": []}'}}]})})
    linker = _linker_on(monkeypatch, tmp_path, port)
    access.set_ai_access(True)
    # A loopback model endpoint must stay local even without a NO_PROXY rule.
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("ALL_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.setenv("all_proxy", "http://127.0.0.1:1")
    monkeypatch.setenv("no_proxy", "")
    assert linker.configured_completion()("synthetic system", "synthetic labels") == '{"groups": []}'
    assert len(requests) == 1
