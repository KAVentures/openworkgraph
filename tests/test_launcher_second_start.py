"""Starting OpenWorkGraph while it runs reopens the dashboard and leaves the running copy alone."""
from __future__ import annotations

import http.server
import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time
import types
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from apps.desktop import start

ROOT = Path(__file__).resolve().parents[1]


def _point_at(monkeypatch, tmp_path, port):
    monkeypatch.setattr(start, "API_PORT", port)
    monkeypatch.setattr(start, "DASHBOARD", f"http://127.0.0.1:{port}")
    monkeypatch.setattr(start, "ROOT", tmp_path)
    monkeypatch.setattr(start, "ensure_config", lambda: None)
    monkeypatch.setattr(start, "mode_environment", lambda _mode: pytest.fail("a second start prepared a new run"))


@pytest.fixture
def running(tmp_path, monkeypatch):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    auth, data = tmp_path / "data" / "auth", tmp_path / "data" / "demo"
    auth.mkdir(parents=True)
    data.mkdir()
    env = {**os.environ, "WORKFLOW_OBSERVER_AUTH_DIR": str(auth), "WORKFLOW_OBSERVER_DATA": str(data),
           "WORKFLOW_OBSERVER_MODE": "demo"}
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server.secure_app:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _point_at(monkeypatch, tmp_path, port)
    try:
        deadline = time.monotonic() + 60
        while start.running_mode() != "demo":
            assert process.poll() is None and time.monotonic() < deadline, "server did not start"
            time.sleep(0.2)
        yield data
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_a_second_start_opens_a_signed_in_dashboard_and_keeps_the_data(running, monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(start.webbrowser, "open", lambda url: opened.append(url) or True)
    monkeypatch.setattr(sys, "argv", ["start.py", "--mode", "demo"])
    before = {p.name for p in running.iterdir()}
    assert "workflow_observer.db" in before
    start.main()
    assert "already running" in capsys.readouterr().out
    assert before <= {p.name for p in running.iterdir()}
    session = opened[0].split("#session=")[1]
    request = urllib.request.Request(f"{start.DASHBOARD}/v1/ai-access", headers={"Authorization": f"OWG-Session {session}"})
    with pytest.raises(urllib.error.HTTPError):  # not signed in without it
        urllib.request.urlopen(f"{start.DASHBOARD}/v1/ai-access", timeout=5)
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.status == 200


def test_the_other_mode_is_refused_with_an_explanation(running, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["start.py", "--mode", "observe"])
    with pytest.raises(SystemExit, match="already running in demo mode"):
        start.main()


def test_an_unknown_service_on_the_port_never_gets_the_credential(tmp_path, monkeypatch):
    seen = []

    class Other(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append((self.path, self.headers.get("Authorization")))
            body = json.dumps({"proof": "guess", "session": "fake"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        (tmp_path / "data" / "auth").mkdir(parents=True)
        _point_at(monkeypatch, tmp_path, server.server_port)
        monkeypatch.setattr(sys, "argv", ["start.py"])
        with pytest.raises(SystemExit, match="already in use"):
            start.main()
        assert seen == [("/v1/browser-challenge", None)]
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("reported", [True, False])
def test_the_link_is_always_printed(monkeypatch, capsys, reported):
    monkeypatch.setattr(start.webbrowser, "open", lambda _url: reported)
    start.open_dashboard("http://127.0.0.1:8787/#bootstrap=x")
    assert "http://127.0.0.1:8787/#bootstrap=x" in capsys.readouterr().out


@pytest.mark.parametrize("listening, code, handed_over", [(True, 0, True), (True, 1, False), (False, 0, False)])
def test_the_windows_tray_adds_no_second_icon(monkeypatch, listening, code, handed_over):
    monkeypatch.setitem(sys.modules, "pystray", types.SimpleNamespace(Icon=object))
    spec = importlib.util.spec_from_file_location("owg_tray_under_test", ROOT / "apps/desktop/windows_tray.py")
    tray = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tray)
    commands = []

    def connect(*_args, **_kwargs):
        if not listening:
            raise ConnectionRefusedError
        return socket.socket()

    monkeypatch.setattr(tray.socket, "create_connection", connect)
    monkeypatch.setattr(tray.subprocess, "run",
                        lambda command, **_k: commands.append(command) or types.SimpleNamespace(returncode=code))
    assert tray._handed_over(open_dashboard=True) is handed_over
    assert ("--no-open-dashboard" in str(commands)) is False and bool(commands) is listening


@pytest.mark.skipif(os.name == "nt", reason="Windows ends a process without a signal it can handle")
def test_ending_the_launcher_also_ends_what_it_started(tmp_path):
    script = (
        "import subprocess, sys, time\n"
        "from apps.desktop import start\n"
        "start.stop_like_ctrl_c()\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "try:\n    print(child.pid, flush=True)\n"
        "    time.sleep(60)\n"
        "except KeyboardInterrupt:\n    pass\n"
        "finally:\n    start.stop_process(child)\n")
    launcher = subprocess.Popen([sys.executable, "-c", script], cwd=ROOT, stdout=subprocess.PIPE, text=True)
    child = int(launcher.stdout.readline())
    launcher.terminate()
    assert launcher.wait(timeout=15) == 0
    with pytest.raises(ProcessLookupError):
        os.kill(child, 0)
