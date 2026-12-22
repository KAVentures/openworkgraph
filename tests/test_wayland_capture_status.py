"""A recorder that cannot read Linux window titles or the screen says so."""
from collector import main as cm
from server.collector_status import sensor_state
from test_capture_correctness_v098 import drive, spans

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
