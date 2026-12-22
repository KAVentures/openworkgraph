"""A recorder that cannot read Linux window titles or the screen says so."""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from collector import main as cm
from server.collector_status import sensor_state
from test_capture_correctness_v098 import drive, spans

ROOT = Path(__file__).resolve().parents[1]
GNOME_BLIND = {
    "session_type": "wayland", "desktop": "gnome", "method": "none", "available": False,
    "reason": "wayland_backend_not_selected",
    "message": "GNOME on Wayland does not let apps read the active window.",
    "screenshots": "unavailable",
}


def test_unreadable_wayland_windows_are_reported_in_heartbeat_health_and_startup(tmp_path, monkeypatch, capsys):
    events, heartbeats = drive(tmp_path, monkeypatch, lambda t: ("Unknown", "", 0.0, False), end=20,
                               foreground=GNOME_BLIND)
    out = capsys.readouterr().out
    assert "Window titles: UNAVAILABLE (GNOME on Wayland does not let apps read the active window.)" in out
    assert heartbeats and all(h["activity"]["foreground_capture"] == GNOME_BLIND for h in heartbeats)
    health = spans(events, "capture_health")
    assert health and health[0]["metadata"]["foreground_capture"] == GNOME_BLIND


def test_unreadable_session_is_stated_even_before_any_failed_read(tmp_path, monkeypatch):
    # Away from the start: no window read fails, but the limitation is still recorded once.
    events, _ = drive(tmp_path, monkeypatch, lambda t: ("Unknown", "", 0.0, True), end=20, foreground=GNOME_BLIND)
    health = spans(events, "capture_health")
    assert len(health) == 1 and health[0]["metadata"]["foreground_capture"]["available"] is False
    assert health[0]["metadata"]["capture_health"]["active_window_unavailable"] == 0


def test_mac_and_windows_heartbeats_are_unchanged(tmp_path, monkeypatch, capsys):
    _, heartbeats = drive(tmp_path, monkeypatch, lambda t: ("Code", "main.py", 0.0, False), end=20)
    assert "Window titles:" not in capsys.readouterr().out
    assert heartbeats and all("foreground_capture" not in h["activity"] for h in heartbeats)


def test_wayland_screenshots_are_skipped_not_saved_blank_or_unmasked(monkeypatch):
    monkeypatch.setattr(cm, "foreground_capture_status", lambda: dict(GNOME_BLIND))

    def forbidden(*args, **kwargs):
        raise AssertionError("must not grab an XWayland frame on a Wayland desktop")

    monkeypatch.setattr(cm.screen_capture, "capture_all_monitors", forbidden)
    monkeypatch.setattr(cm, "_never_record_masks", forbidden)
    import mss
    monkeypatch.setattr(mss, "mss", forbidden)
    assert cm.screenshot("e1", {"screen_capture_mode": "full"}) is None
    assert cm.screenshot("e2") is None


def test_capture_status_exposes_bounded_foreground_state():
    state = sensor_state({"activity": {"foreground_capture": {**GNOME_BLIND, "message": "m" * 900, "extra": "x"}}})
    assert state["foreground_capture"]["available"] is False
    assert state["foreground_capture"]["reason"] == "wayland_backend_not_selected"
    assert len(state["foreground_capture"]["message"]) <= 300 and "extra" not in state["foreground_capture"]
    assert sensor_state({"activity": {}}) == {"missing_permissions": [], "away": False}
    assert sensor_state({"activity": {"foreground_capture": "bad"}}) == {"missing_permissions": [], "away": False}


def test_only_a_recent_heartbeat_counts_as_a_live_recorder():
    from server.collector_status import collector_heartbeat

    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

    def at(**delta):
        return {"received_at": (now + timedelta(**delta)).isoformat()}

    dead = {"collector_alive": False, "collector_heartbeat_age_seconds": None}
    assert collector_heartbeat(at(seconds=-5), now) == {"collector_alive": True, "collector_heartbeat_age_seconds": 5}
    assert collector_heartbeat(at(seconds=-90), now)["collector_alive"] is True
    assert collector_heartbeat(at(seconds=-90, milliseconds=-500), now)["collector_alive"] is False
    assert collector_heartbeat(at(hours=-2), now) == {"collector_alive": False, "collector_heartbeat_age_seconds": 7200}
    assert collector_heartbeat({"received_at": "2026-12-20T11:59:50Z"}, now)["collector_alive"] is True
    for status in (None, {}, {"app": "Code"}, {"received_at": "garbage"}, {"received_at": 5},
                   {"received_at": "2026-12-20T11:59:50"},  # no timezone
                   at(minutes=10)):  # the clock moved back
        assert collector_heartbeat(status, now) == dead


def test_capture_status_endpoint_uses_the_heartbeat_age(tmp_path):
    # In its own process: importing server.enterprise_app adds middleware to the
    # shared app, which fails once another test has started it and otherwise
    # changes it for the tests that follow.
    code = r'''
import json
from datetime import datetime, timedelta, timezone
from server import enterprise_app, main
out = [enterprise_app.get_capture_status()]
for age in (timedelta(hours=2), timedelta(0)):
    main.COLLECTOR_STATUS.update({"activity": {}, "received_at": (datetime.now(timezone.utc) - age).isoformat()})
    out.append(enterprise_app.get_capture_status())
print(json.dumps([[s["collector_alive"], s["collector_heartbeat_age_seconds"]] for s in out]))
'''
    env = {**os.environ, "PYTHONPATH": str(ROOT), "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"), "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json")}
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, text=True, capture_output=True,
                            timeout=240, check=False)
    assert result.returncode == 0, result.stderr
    missing, stale, fresh = json.loads(result.stdout.splitlines()[-1])
    assert missing == [False, None]
    assert stale[0] is False and 7200 <= stale[1] < 7260
    assert fresh[0] is True and fresh[1] < 60
