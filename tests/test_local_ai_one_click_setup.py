"""One-click local AI setup against a stand-in Ollama on IPv4 loopback.

The fake server speaks Ollama's HTTP API (``/api/version``, ``/api/tags``,
streamed NDJSON ``/api/pull`` with chunked encoding, and the OpenAI-compatible
routes the readiness check uses). No real runtime is installed or started and
no model is downloaded.
"""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

# Registers the routes. It must load before any test starts the shared app, so not inside a fixture.
import server.agent_dashboard_control_plane  # noqa: F401

MODEL = "qwen3:0.6b"
LAYER = "sha256:" + "a" * 64
TOTAL = 1000


class FakeOllama:
    """Ollama-like loopback server. Pull progress persists across requests, as
    Ollama keeps partially downloaded blobs and resumes them on the next pull."""

    def __init__(self):
        self.models: list[str] = []
        self.completed = 0
        self.requests: list[tuple[str, str, bytes]] = []
        self.pull_mode = "ok"          # ok | drop_once | error_line | http_error | hold
        self.release = threading.Event()
        self.client_gone = threading.Event()
        self.chat_ok = True
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def _json(self, status, payload):
                raw = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _chunk(self, payload):
                raw = (json.dumps(payload) + "\n").encode()
                self.wfile.write(b"%x\r\n%s\r\n" % (len(raw), raw))
                self.wfile.flush()

            def do_GET(self):
                fake.requests.append(("GET", self.path, b""))
                if self.path == "/api/version":
                    self._json(200, {"version": "0.40.30"})
                elif self.path == "/api/tags":
                    self._json(200, {"models": [{"name": m} for m in fake.models]})
                elif self.path == "/v1/models":
                    self._json(200, {"object": "list", "data": [{"id": m} for m in fake.models]})
                else:
                    self._json(404, {"error": "not found"})

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.requests.append(("POST", self.path, body))
                if self.path == "/v1/chat/completions":
                    request = json.loads(body)
                    model = request["model"]
                    probe = "owg_probe" in request["messages"][0]["content"]
                    content = ('{"owg_probe":"ready"}' if probe else '{"groups": []}') if fake.chat_ok else "no"
                    self._json(200, {"model": model, "choices": [{"finish_reason": "stop", "message": {
                        "role": "assistant", "content": content}}]})
                    return
                if self.path != "/api/pull":
                    self._json(404, {"error": "not found"})
                    return
                name = json.loads(body)["model"]
                if fake.pull_mode == "http_error":
                    self._json(500, {"error": "pull model manifest: file does not exist"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                self._chunk({"status": "pulling manifest"})
                if fake.pull_mode == "error_line":
                    self._chunk({"error": "pull model manifest: file does not exist"})
                    self.wfile.write(b"0\r\n\r\n")
                    return
                try:
                    while fake.completed < TOTAL:
                        if fake.pull_mode == "silent" and fake.completed >= 300:
                            # A stalled download: the stream stays open and sends nothing.
                            fake.release.wait(30)
                            return
                        if fake.pull_mode == "hold" and fake.completed >= 300:
                            # Wait for the client to go away (cancel), like a slow download.
                            while not fake.release.is_set():
                                try:
                                    self._chunk({"status": "pulling " + LAYER[7:19], "digest": LAYER,
                                                 "total": TOTAL, "completed": fake.completed})
                                except OSError:
                                    fake.client_gone.set()
                                    return
                                time.sleep(0.05)
                            return
                        fake.completed += 100
                        self._chunk({"status": "pulling " + LAYER[7:19], "digest": LAYER,
                                     "total": TOTAL, "completed": fake.completed})
                        if fake.pull_mode == "drop_once" and fake.completed == 400:
                            fake.pull_mode = "ok"
                            # Connection lost mid-download: no terminating chunk.
                            self.connection.shutdown(socket.SHUT_RDWR)
                            return
                    for status in ("verifying sha256 digest", "writing manifest"):
                        self._chunk({"status": status})
                    # Ollama lists the model before it reports success.
                    fake.models.append(name if ":" in name else name + ":latest")
                    self._chunk({"status": "success"})
                    self.wfile.write(b"0\r\n\r\n")
                except OSError:
                    fake.client_gone.set()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()

    def pulls(self):
        return [r for r in self.requests if r[1] == "/api/pull"]


def _closed_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def setup_env(monkeypatch, tmp_path):
    from server import ai_access, local_ai_setup
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    monkeypatch.setattr(ai_access, "_LOADED", False)
    monkeypatch.setattr(ai_access, "_ENABLED", False)
    monkeypatch.setattr(ai_access, "_RESET_ON_RESTART", False)
    monkeypatch.setattr(local_ai_setup, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(local_ai_setup, "POLL_SECONDS", 0.05)
    monkeypatch.setattr(local_ai_setup, "CHECK_TIMEOUT_SECONDS", 5)
    # Nothing may be installed or launched for real.
    monkeypatch.setattr(local_ai_setup, "spawn_server", _forbidden("spawn_server"))
    monkeypatch.setattr(local_ai_setup, "_privileged_install_possible", lambda: False)
    servers = []

    def fake():
        server = FakeOllama().start()
        servers.append(server)
        return server

    try:
        yield local_ai_setup, ai_access, fake
    finally:
        local_ai_setup.reset_for_tests()
        for server in servers:
            server.stop()
        ai_access.reset_for_tests()


def _forbidden(name):
    def call(*_args, **_kwargs):
        raise AssertionError(name + " must not run in this test")
    return call


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from server.local_auth import create_dashboard_session, ensure_api_token
    from server.secure_app import app
    return (TestClient(app), {"Authorization": "OWG-Session " + create_dashboard_session()},
            {"Authorization": "Bearer " + ensure_api_token()})


def _wait(local_ai_setup, *, until=None, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = local_ai_setup.current()
        if job and (until(job) if until else job["status"] != "running"):
            return job
        time.sleep(0.02)
    raise AssertionError("setup did not reach the expected state: %r" % local_ai_setup.current())


def _start(client, person, port, **extra):
    body = {"runtime": "ollama", "port": port, "model": MODEL, "confirm": True, **extra}
    return client.post("/v1/local-ai/setup", headers=person, json=body)


# Streaming progress, success, AI access unchanged -------------------------------

def test_setup_pulls_with_streamed_progress_checks_saves_and_leaves_ai_access_off(setup_env, client):
    local_ai_setup, ai_access, fake = setup_env
    http, person, _ = client
    server = fake()
    seen = []
    original = local_ai_setup.SetupJob._progress

    def spy(self, message):
        original(self, message)
        seen.append(self.snapshot()["progress"])
    local_ai_setup.SetupJob._progress = spy
    try:
        detected = http.get(f"/v1/local-ai/setup?runtime=ollama&port={server.port}", headers=person).json()
        assert detected["detected"]["running"] is True and detected["detected"]["models"] == []
        assert detected["ai_access_enabled"] is False and detected["recommended_model"] == MODEL
        started = _start(http, person, server.port)
        assert started.status_code == 202 and started.json()["job"]["status"] == "running"
        job = _wait(local_ai_setup)
    finally:
        local_ai_setup.SetupJob._progress = original

    assert job["status"] == "done", job
    assert [s["step"] for s in job["steps"]] == ["detect", "pull", "check", "save"]
    totals = [p["completed"] for p in seen if p["total"]]
    assert totals == sorted(totals) and totals[0] == 100 and totals[-1] == TOTAL
    assert {p["total"] for p in seen if p["total"]} == {TOTAL}
    assert json.loads(server.pulls()[0][2]) == {"model": MODEL, "stream": True}
    assert job["check"]["status"] == "synthetic_completion_passed"
    saved = json.loads((local_ai_setup.DATA_DIR / "local_ai.json").read_text())
    assert saved["base_url"] == f"http://127.0.0.1:{server.port}/v1" and saved["model"] == MODEL
    assert "enabled" not in saved

    # AI access stays a separate switch: still off, and never written.
    assert ai_access.ai_access_enabled() is False
    assert not (ai_access._state_path()).exists()
    after = http.get("/v1/local-ai/setup?detect=0", headers=person).json()
    assert after["ai_access_enabled"] is False and after["ai_access_changed"] is False
    assert after["saved"]["model"] == MODEL and after["job"]["status"] == "done"


def test_model_already_downloaded_is_not_pulled_again(setup_env, client):
    local_ai_setup, _, fake = setup_env
    http, person, _ = client
    server = fake()
    server.models.append(MODEL)
    _start(http, person, server.port)
    job = _wait(local_ai_setup)
    assert job["status"] == "done" and {"step": "pull", "outcome": "already_present"} in job["steps"]
    assert server.pulls() == []


# Cancel and resume --------------------------------------------------------------

@pytest.mark.parametrize("mode", ["hold", "silent"])
def test_cancel_stops_the_download_and_saves_nothing(setup_env, client, mode):
    local_ai_setup, _, fake = setup_env
    http, person, _ = client
    server = fake()
    server.pull_mode = mode
    _start(http, person, server.port)
    _wait(local_ai_setup, until=lambda j: (j.get("progress") or {}).get("completed", 0) >= 300)
    cancelled = http.post("/v1/local-ai/setup/cancel", headers=person)
    assert cancelled.status_code == 200
    job = _wait(local_ai_setup)
    assert job["status"] == "cancelled" and job["failure"] == "cancelled"
    if mode == "hold":
        assert server.client_gone.wait(5), "the pull stream must be closed on cancel"
    assert not (local_ai_setup.DATA_DIR / "local_ai.json").exists()
    assert [r for r in server.requests if r[1] == "/v1/chat/completions"] == []

    # Starting again resumes the partial download.
    server.pull_mode = "ok"
    _start(http, person, server.port)
    job = _wait(local_ai_setup)
    assert job["status"] == "done" and len(server.pulls()) == 2


def test_cancel_stops_a_stalled_download_when_shutdown_does_not_wake_the_read(setup_env, client, monkeypatch):
    # As on Windows, where a read keeps waiting after its socket is shut down.
    local_ai_setup, _, fake = setup_env
    http, person, _ = client
    server = fake()
    server.pull_mode = "silent"
    monkeypatch.setattr(local_ai_setup._CancellableSocket, "shutdown", lambda self, how: None)
    _start(http, person, server.port)
    _wait(local_ai_setup, until=lambda j: (j.get("progress") or {}).get("completed", 0) >= 300)
    http.post("/v1/local-ai/setup/cancel", headers=person)
    assert _wait(local_ai_setup)["status"] == "cancelled"


def test_interrupted_download_is_reported_and_resumes_on_retry(setup_env, client):
    local_ai_setup, _, fake = setup_env
    http, person, _ = client
    server = fake()
    server.pull_mode = "drop_once"
    _start(http, person, server.port)
    job = _wait(local_ai_setup)
    assert job["status"] == "failed" and job["failure"] == "pull_interrupted"
    assert "resume" in job["message"] and job["progress"]["completed"] == 400
    assert not (local_ai_setup.DATA_DIR / "local_ai.json").exists()

    seen = []
    original = local_ai_setup.SetupJob._progress

    def spy(self, message):
        original(self, message)
        seen.append(self.snapshot()["progress"]["completed"])
    local_ai_setup.SetupJob._progress = spy
    try:
        assert _start(http, person, server.port).status_code == 202
        job = _wait(local_ai_setup)
    finally:
        local_ai_setup.SetupJob._progress = original
    assert job["status"] == "done"
    assert len(server.pulls()) == 2
    # The retry continues from the bytes Ollama already has.
    assert [n for n in seen if n][0] == 500


# Errors -------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["error_line", "http_error"])
def test_pull_error_is_shown_and_nothing_is_saved(setup_env, client, mode):
    local_ai_setup, _, fake = setup_env
    http, person, _ = client
    server = fake()
    server.pull_mode = mode
    _start(http, person, server.port)
    job = _wait(local_ai_setup)
    assert job["status"] == "failed" and job["failure"] == "pull_failed"
    assert "file does not exist" in job["message"]
    assert not (local_ai_setup.DATA_DIR / "local_ai.json").exists()


def test_failed_synthetic_check_saves_nothing(setup_env, client):
    local_ai_setup, _, fake = setup_env
    http, person, _ = client
    server = fake()
    server.chat_ok = False
    _start(http, person, server.port)
    job = _wait(local_ai_setup)
    assert job["status"] == "failed" and job["failure"] == "check_failed"
    assert job["check"]["status"] == "probe_incompatible"
    assert not (local_ai_setup.DATA_DIR / "local_ai.json").exists()


@pytest.fixture
def nothing_installed(monkeypatch, tmp_path):
    from shared import local_model_readiness as readiness
    monkeypatch.setenv("PATH", str(tmp_path / "empty-bin"))
    monkeypatch.setattr(readiness, "_KNOWN_LOCATIONS", {"ollama": (), "llama.cpp": ()})


def test_server_not_running_and_not_installed_offers_the_install_without_running_it(
        setup_env, client, nothing_installed, monkeypatch):
    local_ai_setup, _, _ = setup_env
    http, person, _ = client
    monkeypatch.setattr(local_ai_setup.subprocess, "Popen", _forbidden("Popen"))
    port = _closed_port()
    detected = http.get(f"/v1/local-ai/setup?runtime=ollama&port={port}", headers=person).json()["detected"]
    assert detected["running"] is False and detected["installed"] is False
    install = detected["install"]
    assert "argv" not in install and install["method"] in {"official_script", "brew", "winget", "download"}
    if sys.platform.startswith("linux"):
        assert install["command"] == "curl -fsSL https://ollama.com/install.sh | sh"
        assert install["runnable"] is False and "terminal" in install["note"]

    # Without a confirmed command, setup stops and only describes the install.
    _start(http, person, port)
    job = _wait(local_ai_setup)
    assert job["status"] == "failed" and job["failure"] == "not_installed"
    assert job["install"]["method"] == install["method"]


def test_confirmed_install_runs_exactly_the_shown_command(setup_env, client, nothing_installed, monkeypatch):
    local_ai_setup, _, _ = setup_env
    http, person, _ = client
    port = _closed_port()
    plan = {"method": "brew", "argv": [sys.executable, "-c", "print('installed ok')"],
            "command": "brew install ollama", "runnable": True, "source": "x", "note": None}
    monkeypatch.setattr(local_ai_setup, "install_plan", lambda platform=None: dict(plan))
    ran, located = [], []
    real_popen = local_ai_setup.subprocess.Popen

    def popen(argv, **kwargs):
        ran.append(argv)
        located.append("/fake/ollama")
        return real_popen(argv, **kwargs)
    monkeypatch.setattr(local_ai_setup.subprocess, "Popen", popen)
    monkeypatch.setattr(local_ai_setup, "locate_ollama", lambda: located[-1] if located else None)

    # A different command than the one shown is refused and nothing runs.
    _start(http, person, port, install_command="brew install something-else")
    assert _wait(local_ai_setup)["failure"] == "not_installed" and ran == []

    # "Starting" the installed runtime makes it answer on the setup port.
    monkeypatch.setattr(local_ai_setup, "ollama_version", lambda p, timeout=2.0: "0.40.30" if located else None)
    monkeypatch.setattr(local_ai_setup, "spawn_server", lambda exe, p: None)
    monkeypatch.setattr(local_ai_setup, "ollama_models", lambda p, timeout=5.0: [])
    monkeypatch.setattr(local_ai_setup.SetupJob, "_pull", lambda self: self._step("pull", "downloaded"))
    monkeypatch.setattr(local_ai_setup.readiness, "check", lambda **kw: {"status": "synthetic_completion_passed",
                                                                         "model": kw["model"], "elapsed_ms": 1})
    _start(http, person, port, install_command="brew install ollama")
    job = _wait(local_ai_setup)
    assert job["status"] == "done", job
    assert ran == [plan["argv"]]
    assert [s["step"] for s in job["steps"]] == ["install", "start", "pull", "check", "save"]
    assert job["install_log"] == ["installed ok"]


def test_installed_but_stopped_ollama_is_started_and_waited_for(setup_env, client, monkeypatch):
    local_ai_setup, _, fake = setup_env
    http, person, _ = client
    server = fake()
    port = _closed_port()
    started = []
    monkeypatch.setattr(local_ai_setup, "locate_ollama", lambda: "/fake/bin/ollama")
    monkeypatch.setattr(local_ai_setup, "spawn_server", lambda exe, p: started.append((exe, p)))
    # Once started, the server answers on that port (the stand-in is on its own port).
    real_version = local_ai_setup.ollama_version
    monkeypatch.setattr(local_ai_setup, "ollama_version",
                        lambda p, timeout=2.0: real_version(server.port, timeout) if started else None)
    monkeypatch.setattr(local_ai_setup, "ollama_models", lambda p, timeout=5.0: [MODEL])
    monkeypatch.setattr(local_ai_setup.readiness, "check", lambda **kw: {"status": "synthetic_completion_passed",
                                                                         "model": kw["model"], "elapsed_ms": 1})
    _start(http, person, port)
    job = _wait(local_ai_setup)
    assert job["status"] == "done" and started == [("/fake/bin/ollama", port)]


def test_server_that_never_starts_is_reported(setup_env, client, monkeypatch):
    local_ai_setup, _, _ = setup_env
    http, person, _ = client
    monkeypatch.setattr(local_ai_setup, "locate_ollama", lambda: "/fake/bin/ollama")
    monkeypatch.setattr(local_ai_setup, "spawn_server", lambda exe, p: None)
    monkeypatch.setattr(local_ai_setup, "START_WAIT_SECONDS", 0.3)
    _start(http, person, _closed_port())
    job = _wait(local_ai_setup)
    assert job["status"] == "failed" and job["failure"] == "start_failed"


# llama.cpp: connect only ----------------------------------------------------------

def test_llama_cpp_connects_a_running_server_and_never_installs(setup_env, client):
    local_ai_setup, ai_access, fake = setup_env
    http, person, _ = client
    server = fake()
    server.models.append("Qwen3-0.6B-Q8_0.gguf")
    detected = http.get(f"/v1/local-ai/setup?runtime=llama.cpp&port={server.port}", headers=person).json()
    assert detected["detected"]["models"] == ["Qwen3-0.6B-Q8_0.gguf"] and detected["detected"]["install"] is None
    body = {"runtime": "llama.cpp", "port": server.port, "model": "Qwen3-0.6B-Q8_0.gguf", "confirm": True}
    assert http.post("/v1/local-ai/setup", headers=person, json={**body, "install_command": "x"}).status_code == 400
    assert http.post("/v1/local-ai/setup", headers=person, json=body).status_code == 202
    job = _wait(local_ai_setup)
    assert job["status"] == "done" and job["saved"]["runtime"] == "llama.cpp"
    assert server.pulls() == [] and ai_access.ai_access_enabled() is False

    body["port"] = _closed_port()
    http.post("/v1/local-ai/setup", headers=person, json=body)
    job = _wait(local_ai_setup)
    assert job["status"] == "failed" and job["failure"] == "not_running" and "llama-server" in job["message"]


# Route boundary -----------------------------------------------------------------

def test_bearer_token_and_anonymous_callers_are_refused(setup_env, client):
    local_ai_setup, _, fake = setup_env
    http, person, agent = client
    server = fake()
    for method, path in (("GET", "/v1/local-ai/setup"), ("POST", "/v1/local-ai/setup"),
                         ("POST", "/v1/local-ai/setup/cancel")):
        body = {"runtime": "ollama", "port": server.port, "model": MODEL, "confirm": True}
        response = http.request(method, path, headers=agent, json=body if method == "POST" else None)
        assert response.status_code == 403, path
        assert http.request(method, path, json=body if method == "POST" else None).status_code in {401, 403}
    assert local_ai_setup.current() is None and server.requests == []


@pytest.mark.parametrize("body", [
    {"runtime": "ollama", "model": MODEL},                                  # no confirmation
    {"runtime": "ollama", "model": MODEL, "confirm": "yes"},
    {"runtime": "ollama", "model": "../../etc/passwd", "confirm": True},
    {"runtime": "ollama", "model": "qwen3 0.6b", "confirm": True},
    {"runtime": "ollama", "model": "-qwen3", "confirm": True},
    {"runtime": "ollama", "model": "hf.co/user/repo:Q4", "confirm": True},  # registry hosts are not offered
    {"runtime": "ollama", "model": "evil.example/x/y", "confirm": True},
    {"runtime": "ollama", "model": "Qwen3", "confirm": True},
    {"runtime": "ollama", "model": "a..b", "confirm": True},
    {"runtime": "ollama", "model": "x" * 200, "confirm": True},
    {"runtime": "ollama", "model": MODEL, "confirm": True, "port": "11434"},
    {"runtime": "ollama", "model": MODEL, "confirm": True, "port": 0},
    {"runtime": "ollama", "model": MODEL, "confirm": True, "host": "10.0.0.5"},
    {"runtime": "ollama", "model": MODEL, "confirm": True, "install_command": 1},
    {"runtime": "vllm", "model": MODEL, "confirm": True},
])
def test_invalid_setup_requests_are_refused(setup_env, client, body):
    local_ai_setup, _, _ = setup_env
    http, person, _ = client
    assert http.post("/v1/local-ai/setup", headers=person, json=body).status_code == 400
    assert local_ai_setup.current() is None


@pytest.mark.parametrize("query", ["runtime=vllm", "port=0", "port=abc", "port=70000", "host=10.0.0.1"])
def test_invalid_detect_queries_are_refused(setup_env, client, query):
    http, person, _ = client
    assert http.get("/v1/local-ai/setup?" + query, headers=person).status_code == 400


def test_valid_model_names():
    from server.local_ai_setup import catalog_id, valid_pull_model
    for name in ("qwen3:0.6b", "llama3.2", "library/qwen3:latest", "gemma3:1b-it-q4_K_M", "phi4-mini"):
        assert valid_pull_model(name), name
    assert catalog_id("llama3.2") == "llama3.2:latest" and catalog_id(MODEL) == MODEL


def test_only_one_setup_runs_at_a_time(setup_env, client):
    local_ai_setup, _, fake = setup_env
    http, person, _ = client
    server = fake()
    server.pull_mode = "hold"
    _start(http, person, server.port)
    _wait(local_ai_setup, until=lambda j: j.get("phase") == "pulling")
    second = _start(http, person, server.port)
    assert second.status_code == 409 and second.json()["job"]["status"] == "running"
    http.post("/v1/local-ai/setup/cancel", headers=person)
    assert _wait(local_ai_setup)["status"] == "cancelled"


def test_dashboard_page_loads_the_setup_script(client):
    http, _, _ = client
    assert '<script src="/local-ai-setup.js"></script>' in http.get("/").text
    assert "Set up local AI" in http.get("/local-ai-setup.js").text


@pytest.mark.parametrize("platform,tools,privileged,method,runnable,shown", [
    ("linux", {"curl"}, True, "official_script", True, "curl -fsSL https://ollama.com/install.sh | sh"),
    # Admin rights are checked only after confirmation, so they do not change the plan.
    ("linux", {"curl"}, False, "official_script", True, "curl -fsSL https://ollama.com/install.sh | sh"),
    ("linux", set(), True, "official_script", False, "curl -fsSL https://ollama.com/install.sh | sh"),
    ("darwin", {"brew"}, False, "brew", True, "brew install ollama"),
    ("darwin", set(), False, "download", False, "https://ollama.com/download/Ollama.dmg"),
    ("win32", {"winget"}, False, "winget", True, "winget install --id Ollama.Ollama --exact --source winget "
                                                 "--accept-package-agreements --accept-source-agreements"),
    ("win32", set(), False, "download", False, "https://ollama.com/download/OllamaSetup.exe"),
])
def test_install_route_per_platform(monkeypatch, platform, tools, privileged, method, runnable, shown):
    from server import local_ai_setup
    monkeypatch.setattr(local_ai_setup.shutil, "which", lambda name: "/x/" + name if name in tools else None)
    monkeypatch.setattr(local_ai_setup, "_privileged_install_possible", lambda: privileged)
    plan = local_ai_setup.install_plan(platform)
    assert plan["method"] == method and plan["runnable"] is runnable
    assert shown in (plan["command"], plan.get("url"))
    if plan["argv"]:
        # What runs is exactly what is shown.
        assert plan["command"] in (" ".join(plan["argv"]), plan["argv"][-1])


# The saved local AI setting is the default endpoint ---------------------------------

def _save_local_ai(directory, port, model=MODEL, runtime="ollama"):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "local_ai.json").write_text(json.dumps({
        "format": "owg.local-ai.v1", "runtime": runtime, "port": port,
        "base_url": f"http://127.0.0.1:{port}/v1", "model": model, "checked_at": "2026-12-20T10:00:00+00:00"}))


@pytest.fixture
def linker_env(setup_env, monkeypatch, tmp_path):
    from server import semantic_linker as linker
    monkeypatch.setattr(linker, "DATA_DIR", tmp_path / "data")
    return linker, setup_env[1], setup_env[2]


def _linker_events():
    def event(n, title):
        return {"event_id": f"e{n}", "observed_at": f"2026-10-20T10:0{n}:00+00:00", "app": "Google Chrome",
                "event_type": "browser_click", "source": "browser_extension", "session_id": "s1",
                "window_title": title, "target_label": title.split(" · ")[-1], "metadata": {}}
    return [event(1, "Gmail · Renewal email"), event(2, "Sheets · Renewal price list"),
            event(3, "Jira · Fix login bug")]


def test_grouping_help_uses_the_saved_local_ai_endpoint_by_default(linker_env, tmp_path):
    from server.workflow_evidence import _semantic_suggestions
    linker, access, fake = linker_env
    server = fake()
    _save_local_ai(tmp_path / "data", server.port)
    # Grouping help is switched on with its own acknowledgement but no endpoint of its own.
    current = linker.configure({"enabled": True, "acknowledge": linker.ACK_VERSION})
    assert current["enabled"] is True and current["endpoint_source"] == "local_ai"
    assert current["base_url"] == f"http://127.0.0.1:{server.port}/v1"
    assert current["model"] == MODEL

    # Still refused while AI access is off: nothing reaches the saved endpoint.
    assert "AI access is off" in _semantic_suggestions(_linker_events())["unavailable"]
    assert server.requests == []

    access.set_ai_access(True)
    result = _semantic_suggestions(_linker_events())
    assert "unavailable" not in result, result
    chats = [r for r in server.requests if r[1] == "/v1/chat/completions"]
    assert len(chats) == 1 and json.loads(chats[0][2])["model"] == MODEL


def test_explicit_grouping_help_endpoint_overrides_the_saved_local_ai(linker_env, tmp_path):
    linker, access, fake = linker_env
    saved, explicit = fake(), fake()
    _save_local_ai(tmp_path / "data", saved.port)
    current = linker.configure({"enabled": True, "acknowledge": linker.ACK_VERSION,
                                "base_url": f"http://127.0.0.1:{explicit.port}/v1", "model": "other:1b"})
    assert current["endpoint_source"] == "explicit" and current["model"] == "other:1b"
    access.set_ai_access(True)
    linker.configured_completion()("system", "user")
    assert saved.requests == [] and json.loads(explicit.requests[-1][2])["model"] == "other:1b"


def test_grouping_help_without_any_endpoint_is_refused(linker_env):
    linker, _, _ = linker_env
    with pytest.raises(linker.SemanticLinkerError):
        linker.configure({"enabled": True, "acknowledge": linker.ACK_VERSION})


@pytest.mark.parametrize("bad", [
    {"base_url": "http://10.0.0.5:11434/v1"},   # not loopback
    {"port": 0},
    {"model": "../x y"},
    {"runtime": "vllm"},
    {"format": "other"},
])
def test_tampered_local_ai_setting_is_ignored(linker_env, tmp_path, bad):
    linker, access, fake = linker_env
    server = fake()
    _save_local_ai(tmp_path / "data", server.port)
    path = tmp_path / "data" / "local_ai.json"
    data = json.loads(path.read_text())
    data.update(bad)
    path.write_text(json.dumps(data))
    with pytest.raises(linker.SemanticLinkerError):
        linker.configure({"enabled": True, "acknowledge": linker.ACK_VERSION})
    assert server.requests == []


def test_cli_local_model_uses_the_saved_setting_by_default(setup_env, monkeypatch, tmp_path, capsys):
    from shared import local_model_readiness as readiness
    _, access, fake = setup_env
    server = fake()
    server.models.append(MODEL)
    data = tmp_path / "cli-data"
    _save_local_ai(data, server.port)
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(data))

    # No --runtime/--port: the saved runtime and port are used.
    assert readiness.setup([]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["port"] == server.port and result["models"] == [MODEL] and result["config_source"] == "saved"

    # --confirm-synthetic-probe alone tests the saved model.
    assert readiness.setup(["--confirm-synthetic-probe"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "synthetic_completion_passed" and result["model"] == MODEL
    assert access.ai_access_enabled() is False

    # Explicit flags override the saved setting.
    other = _closed_port()
    readiness.setup(["--runtime", "ollama", "--port", str(other)])
    assert json.loads(capsys.readouterr().out)["port"] == other
    readiness.setup(["--runtime", "llama.cpp"])
    result = json.loads(capsys.readouterr().out)
    assert result["port"] == 8080 and "config_source" not in result


def test_cli_local_model_without_a_saved_setting_still_needs_a_runtime(monkeypatch, tmp_path):
    from shared import local_model_readiness as readiness
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "empty"))
    with pytest.raises(SystemExit):
        readiness.setup([])
    with pytest.raises(SystemExit):
        readiness.setup(["--runtime", "ollama", "--confirm-synthetic-probe"])


# The sudo check runs only after the person confirms the install ---------------------

def test_detection_never_probes_sudo(setup_env, client, nothing_installed, monkeypatch):
    local_ai_setup, _, _ = setup_env
    http, person, _ = client
    monkeypatch.setattr(local_ai_setup, "_privileged_install_possible", _forbidden("sudo probe"))
    monkeypatch.setattr(local_ai_setup.subprocess, "run", _forbidden("subprocess.run"))
    # Every installer tool is "present", so nothing short-circuits the check.
    monkeypatch.setattr(local_ai_setup.shutil, "which",
                        lambda name: None if name == "ollama" else "/usr/bin/" + name)
    monkeypatch.setattr(local_ai_setup.sys, "platform", "linux")
    response = http.get(f"/v1/local-ai/setup?runtime=ollama&port={_closed_port()}", headers=person)
    assert response.status_code == 200 and response.json()["detected"]["install"] is not None
    for platform in ("linux", "darwin", "win32"):
        local_ai_setup.install_plan(platform)


def test_linux_install_without_admin_rights_asks_for_a_terminal_after_confirmation(
        setup_env, client, nothing_installed, monkeypatch):
    local_ai_setup, _, _ = setup_env
    http, person, _ = client
    probes = []
    monkeypatch.setattr(local_ai_setup.shutil, "which", lambda name: "/usr/bin/curl" if name == "curl" else None)
    monkeypatch.setattr(local_ai_setup.sys, "platform", "linux")
    monkeypatch.setattr(local_ai_setup, "_privileged_install_possible", lambda: probes.append(1) or False)
    monkeypatch.setattr(local_ai_setup.subprocess, "Popen", _forbidden("Popen"))
    port = _closed_port()
    plan = http.get(f"/v1/local-ai/setup?runtime=ollama&port={port}", headers=person).json()["detected"]["install"]
    assert plan["runnable"] is True and probes == []
    _start(http, person, port, install_command=plan["command"])
    job = _wait(local_ai_setup)
    assert probes == [1]
    assert job["failure"] == "install_needs_terminal" and plan["command"] in job["message"]


def test_silent_installer_obeys_deadline(monkeypatch):
    from server import local_ai_setup

    plan = {"method": "test", "argv": [sys.executable, "-c", "import time; time.sleep(6)"],
            "command": "test installer", "runnable": True}
    monkeypatch.setattr(local_ai_setup, "install_plan", lambda: dict(plan))
    monkeypatch.setattr(local_ai_setup, "INSTALL_TIMEOUT_SECONDS", 0.25)
    job = local_ai_setup.SetupJob(runtime="ollama", port=11434, model=MODEL, install_command=plan["command"])
    started = time.monotonic()
    with pytest.raises(local_ai_setup._Stop, match="install_failed") as failure:
        job._install()
    assert "timed out" in failure.value.message
    assert time.monotonic() - started < 4
    assert job._process is None


def test_installer_retains_only_recent_bounded_output(monkeypatch):
    from server import local_ai_setup

    script = "print('x' * 100000); [print(f'line {i}') for i in range(30)]"
    plan = {"method": "test", "argv": [sys.executable, "-c", script],
            "command": "test installer", "runnable": True}
    monkeypatch.setattr(local_ai_setup, "install_plan", lambda: dict(plan))
    job = local_ai_setup.SetupJob(runtime="ollama", port=11434, model=MODEL, install_command=plan["command"])
    job._install()
    assert job.snapshot()["install_log"] == [f"line {i}" for i in range(10, 30)]
    assert job.snapshot()["steps"] == [{"step": "install", "outcome": "test"}]
    assert job._process is None


def test_silent_installer_can_be_cancelled(monkeypatch):
    from server import local_ai_setup

    plan = {"method": "test", "argv": [sys.executable, "-c", "import time; time.sleep(8)"],
            "command": "test installer", "runnable": True}
    monkeypatch.setattr(local_ai_setup, "install_plan", lambda: dict(plan))
    job = local_ai_setup.SetupJob(runtime="ollama", port=11434, model=MODEL, install_command=plan["command"])
    failures = []

    def install():
        try:
            job._install()
        except local_ai_setup._Stop as failure:
            failures.append(failure.status)

    worker = threading.Thread(target=install, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 3
        while job._process is None and worker.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert job._process is not None
    finally:
        job.cancel()
        worker.join(timeout=3)
    assert not worker.is_alive()
    assert failures == ["cancelled"]
    assert job._process is None
