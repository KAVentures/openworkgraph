"""End to end: the app's capture worker records while the local API is down,
keeps the evidence in its durable queue across a restart, and delivers it once
the API is back.

Runs the real ``collector.secure_worker`` wrappers, ``collector.main.run`` loop,
outbox and ``server.enterprise_runner`` in subprocesses. Only the operating
system's foreground-window, lock and idle probes are replaced, so the test
needs no display.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r"""
import json, subprocess, sys, threading, time
from pathlib import Path
import httpx

work, port, phase = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
from collector import secure_worker  # noqa: F401  installs the app's capture-control wrappers
from collector import main as base
from collector.outbox import EventOutbox
from collector.platform import ActiveWindow
from shared.capture_control import set_state
from server.local_auth import ensure_api_token, ensure_dashboard_reopen_token


def person(base_url):
    opened = httpx.post(base_url + "/v1/dashboard-session/reopen", timeout=10,
                        headers={"Authorization": f"Bearer {ensure_dashboard_reopen_token()}"})
    return {"Authorization": f"OWG-Session {opened.json()['session']}"}


first = ActiveWindow(app="Browser", title="Supplier comparison") if phase == "recover_new" else ActiveWindow(
    app="Notes", title="Quarterly plan review")
window = {"value": first}
base.active_window = lambda: window["value"]
base.screen_locked = lambda: False
base.system_idle_seconds = lambda: 0.0
config = work / "config.json"
config.write_text(json.dumps({
    "backend_url": f"http://127.0.0.1:{port}", "poll_seconds": 0.5, "heartbeat_seconds": 2,
    "focus_checkpoint_seconds": 3, "screen_interactions_enabled": False, "keyboard_activity_enabled": False,
    "clipboard_behavior_enabled": False, "away_detection_enabled": False,
}))
result = {}


def queued():
    return EventOutbox(base.LOCAL_DIR / "collector_outbox.db").count()


def offline():
    try:
        time.sleep(3)
        window["value"] = ActiveWindow(app="Terminal", title="deploy checklist")
        time.sleep(3)
    finally:
        base.STOP = True


def recover():
    api = None
    try:
        api = subprocess.Popen([sys.executable, "-m", "server.enterprise_runner", "--host", "127.0.0.1",
                                "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(240):
            try:
                if httpx.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
        result["onboarding"] = httpx.put(
            f"http://127.0.0.1:{port}/v1/history-policy",
            json={"human_mode": "forever", "agent_mode": "forever", "onboarding_complete": True},
            headers=person(f"http://127.0.0.1:{port}"), timeout=10,
        ).status_code
        deadline = time.time() + 60
        while time.time() < deadline and queued():
            time.sleep(0.5)
    finally:
        base.STOP = True
        result["api"] = api


def start_api():
    api = subprocess.Popen([sys.executable, "-m", "server.enterprise_runner", "--host", "127.0.0.1",
                            "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(240):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.5)
    return api


set_state("start")
if phase == "offline":
    from datetime import datetime, timezone
    began = datetime.now(timezone.utc).isoformat()
    threading.Thread(target=offline, daemon=True).start()
    base.run(config)  # signal handlers need the main thread
    print(json.dumps({"queued_after_stop": queued(), "since": began,
                      "until": datetime.now(timezone.utc).isoformat()}))
elif phase == "delete":
    api = start_api()
    try:
        auth = {"Authorization": f"Bearer {ensure_api_token()}"}
        httpx.put(f"http://127.0.0.1:{port}/v1/history-policy",
                  json={"human_mode": "forever", "agent_mode": "forever", "onboarding_complete": True},
                  headers=person(f"http://127.0.0.1:{port}"), timeout=10).raise_for_status()
        deleted = httpx.post(f"http://127.0.0.1:{port}/v1/evidence/delete", headers=auth, timeout=60,
                             json={"since": sys.argv[4], "until": sys.argv[5]})
        print(json.dumps({"status": deleted.status_code, "queued_after_delete": queued()}))
    finally:
        api.terminate()
        api.wait(timeout=20)
else:
    result["queued_at_start"] = queued()
    threading.Thread(target=recover, daemon=True).start()
    base.run(config)
    api = result.pop("api", None)
    from server import db
    rows = db.rows("SELECT event_type, app, window_title FROM events")
    result["queued_after_recovery"] = queued()
    result["stored"] = sorted({(r["event_type"], r["app"], r["window_title"]) for r in rows})
    if api is not None:
        api.terminate()
        api.wait(timeout=20)
    print(json.dumps(result))
"""


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _phase(tmp_path: Path, port: int, phase: str, *extra: str) -> dict:
    env = dict(
        os.environ,
        WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
        WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
        PYTHONPATH=str(ROOT),
    )
    done = subprocess.run(
        [sys.executable, "-c", HARNESS, str(tmp_path), str(port), phase, *extra],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=240,
    )
    assert done.returncode == 0, done.stderr[-4000:]
    assert "Traceback" not in done.stdout + done.stderr, (done.stdout + done.stderr)[-4000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


# Only the foreground, lock and idle probes are replaced. On macOS and Windows the
# collector also asks the OS for sensor permissions at start, which this test
# does not control, so it runs where the remaining calls are known to be inert.
@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="exercises the Linux collector path")
def test_capture_while_api_is_down_survives_a_restart_and_is_delivered(tmp_path):
    port = _free_port()
    offline = _phase(tmp_path, port, "offline")
    # Both focus spans were closed into the durable queue; nothing was lost
    # because no API was listening.
    assert offline["queued_after_stop"] >= 2

    recovered = _phase(tmp_path, port, "recover")
    assert recovered["queued_at_start"] == offline["queued_after_stop"]
    assert recovered["onboarding"] == 200
    assert recovered["queued_after_recovery"] == 0
    stored = {(app, title) for kind, app, title in recovered["stored"] if kind == "focus_span"}
    assert {("Notes", "Quarterly plan review"), ("Terminal", "deploy checklist")} <= stored


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="exercises the Linux collector path")
def test_deleting_a_range_while_its_capture_is_queued_keeps_it_deleted(tmp_path):
    port = _free_port()
    offline = _phase(tmp_path, port, "offline")
    assert offline["queued_after_stop"] >= 2

    deleted = _phase(tmp_path, port, "delete", offline["since"], offline["until"])
    assert deleted["status"] == 200
    assert deleted["queued_after_delete"] == 0

    recovered = _phase(tmp_path, port, "recover_new")
    assert recovered["queued_after_recovery"] == 0
    stored = {(app, title) for kind, app, title in recovered["stored"] if kind == "focus_span"}
    assert ("Browser", "Supplier comparison") in stored
    assert not stored & {("Notes", "Quarterly plan review"), ("Terminal", "deploy checklist")}
