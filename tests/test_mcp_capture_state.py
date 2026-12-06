"""get_current_work_context says whether the recorders were on, so silence is not read as idleness."""
from mcp_server import compact


def _coverage(desktop="connected", control="recording", browser="connected", paused=False):
    return {"desktop_sensor": {"connection": desktop, "capture_control": control, "last_seen_age_seconds": 4},
            "browser_sensor": {"connection": browser, "last_seen_age_seconds": 9},
            "browser_capture_paused": paused, "modalities": {"work_text": "on"}}


def _state(monkeypatch, response):
    def fake_get(path, params=None):
        assert path == "/v1/capture-coverage" and params == {"hours": 24}
        if isinstance(response, Exception):
            raise response
        return response
    monkeypatch.setattr(compact.secure_runtime, "secure_get", fake_get)
    return compact._capture_status()


def test_both_sensors_recording(monkeypatch):
    state = _state(monkeypatch, _coverage())
    assert state["status"] == "recording" and "notice" not in state
    assert state["desktop_last_seen_age_seconds"] == 4 and state["missing_is_not_absence"] is True
    assert state["local_recorder_state"] == "recording" and state["desktop_collector_heartbeat_verified"] is True


def test_paused_desktop_and_paused_browser_are_not_recording(monkeypatch):
    state = _state(monkeypatch, _coverage(desktop="paused", control="paused", browser="connected", paused=True))
    assert state["status"] == "not_recording"
    assert state["desktop"] == "paused" and state["browser"] == "paused"
    assert state["local_recorder_state"] == "paused" and state["desktop_collector_heartbeat_verified"] is False
    assert "desktop, browser" in state["notice"] and "not evidence of no work" in state["notice"]


def test_stale_browser_is_partial(monkeypatch):
    state = _state(monkeypatch, _coverage(browser="stale"))
    assert state["status"] == "partial" and state["notice"].startswith("Not currently recording from: browser.")


def test_unreachable_coverage_fails_soft(monkeypatch):
    state = _state(monkeypatch, RuntimeError("down"))
    assert state["status"] == "unavailable" and state["missing_is_not_absence"] is True


def test_only_sensor_state_is_exposed(monkeypatch):
    state = _state(monkeypatch, _coverage())
    assert set(state) <= {"desktop", "desktop_capture_control", "desktop_last_seen_age_seconds", "browser",
                          "browser_last_seen_age_seconds", "status", "notice", "missing_is_not_absence",
                          "local_recorder_state", "desktop_collector_heartbeat_verified"}


def test_context_pulse_carries_capture_status():
    import subprocess, sys
    from pathlib import Path
    script = r'''
from mcp_server import compact
from mcp_server.compact_hardening import apply_compact_hardening
apply_compact_hardening(compact)
compact.core._begin = lambda *_: None
compact.core._finish = lambda name, x: x
def secure_get(path, params=None):
    if path == "/v1/context-pulse":
        return {"recent": []}
    assert path == "/v1/capture-coverage"
    return {"desktop_sensor": {"connection": "stopped", "capture_control": "stopped"},
            "browser_sensor": {"connection": "connected"}}
compact.secure_runtime.secure_get = secure_get
pulse = compact.get_context_pulse()
assert pulse["recent"] == []
assert pulse["capture_status"]["status"] == "partial"
assert pulse["capture_status"]["local_recorder_state"] == "stopped"
print("ok")
'''
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-c", script], cwd=root, text=True, capture_output=True, timeout=60)
    assert done.returncode == 0 and done.stdout.strip() == "ok", done.stderr
