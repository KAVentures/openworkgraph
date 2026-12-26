from __future__ import annotations

"""Capture correctness: one collector, away time, document boundaries, honest health.

The collector loop runs for real against a scripted clock, foreground window and
OS input-idle clock, so these tests check the evidence it actually emits.
"""

import json
import subprocess
import sys
import textwrap
import time as real_time
from datetime import datetime as real_datetime, timedelta, timezone
from pathlib import Path

import pytest

import collector.main as cm
from collector.boundaries import document_key, is_material_change
from collector.instance_lock import EXIT_ALREADY_RUNNING, CollectorLock
from collector.platform import ActiveWindow
from connector.policy import prepare_event_for_gateway

T0 = real_datetime(2026, 9, 28, 8, 0, tzinfo=timezone.utc)


class Clock:
    def __init__(self, end: float) -> None:
        self.t = 0.0
        self.end = end

    def monotonic(self) -> float:
        return 1000.0 + self.t

    def sleep(self, seconds: float) -> None:
        self.t = min(self.t + seconds, self.end)
        if self.t >= self.end:
            cm.STOP = True


def drive(tmp_path, monkeypatch, world, *, end: float, permissions=None, config=None, keyboard=False,
          business_context=None, foreground=None):
    """Run the real collector loop; ``world(t)`` returns (app, title, idle_seconds, locked)."""
    clock = Clock(end)

    class FakeDatetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return T0 + timedelta(seconds=clock.t)

    fake_time = type("T", (), {"monotonic": staticmethod(clock.monotonic), "sleep": staticmethod(clock.sleep), "time": staticmethod(real_time.time)})
    events: list[dict] = []
    heartbeats: list[dict] = []
    monkeypatch.setattr(cm, "LOCAL_DIR", tmp_path)
    monkeypatch.setattr(cm, "time", fake_time)
    monkeypatch.setattr(cm, "wait", clock.sleep)
    monkeypatch.setattr(cm, "datetime", FakeDatetime)
    def persist_test_event(event, _outbox, *, health=None):
        events.append(event)
        return True  # Simulate a successful durable enqueue, matching persist_event’s bool contract.

    monkeypatch.setattr(cm, "persist_event", persist_test_event)
    monkeypatch.setattr(cm, "post_heartbeat", lambda status, _url: heartbeats.append(status))
    monkeypatch.setattr(cm, "active_window", lambda: ActiveWindow(*world(clock.t)[:2]))
    monkeypatch.setattr(cm, "system_idle_seconds", lambda: world(clock.t)[2])
    monkeypatch.setattr(cm, "screen_locked", lambda: world(clock.t)[3])
    monkeypatch.setattr(cm, "sensor_permissions", lambda: dict(permissions or {}))
    monkeypatch.setattr(cm, "foreground_capture_status", lambda: dict(foreground or {}))
    if business_context is not None:
        monkeypatch.setattr(cm, "capture_business_context", lambda app, title: business_context(clock.t, app, title))
    if keyboard:
        monkeypatch.setattr(cm.KeyboardActivitySensor, "start", lambda self: True)
        monkeypatch.setattr(cm.KeyboardActivitySensor, "stop", lambda self: None)
    cfg = {
        "backend_url": "http://127.0.0.1:9",
        "poll_seconds": 2,
        "screen_interactions_enabled": False,
        "keyboard_activity_enabled": keyboard,
        "excluded_title_patterns": [],
        **(config or {}),
    }
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    assert cm.run(path) == 0
    return events, heartbeats


def spans(events, kind=None):
    return [e for e in events if kind is None or e["event_type"] == kind]


def seconds(event) -> float:
    return (real_datetime.fromisoformat(event["observed_at"]) - T0).total_seconds()


def assert_no_overlap_and_no_hole(events, end):
    timed = sorted((seconds(e), seconds(e) + e["duration_seconds"]) for e in events if e["event_type"] in {"focus_span", "away_span"})
    for (a1, b1), (a2, b2) in zip(timed, timed[1:]):
        assert a2 == pytest.approx(b1), (a1, b1, a2, b2)
    assert timed[0][0] == 0 and timed[-1][1] == pytest.approx(end)


# --- between looks at the front window ------------------------------------------------------------

def test_the_recorder_waits_in_the_way_a_mac_needs():
    """With a plain sleep macOS keeps naming the app that was in front when the recorder started."""
    import inspect
    from collector import platform
    assert cm.wait is platform.wait and "time.sleep(" not in inspect.getsource(cm._run_locked)


@pytest.mark.skipif(sys.platform != "darwin", reason="needs a Mac")
def test_waiting_on_a_mac_runs_the_run_loop():
    from Foundation import NSTimer
    from collector.platform import wait
    ran = []
    NSTimer.scheduledTimerWithTimeInterval_repeats_block_(0.05, False, lambda _timer: ran.append(True))
    wait(0.3)
    assert ran


@pytest.mark.parametrize("arrives", [10.1, 11.0, 11.9])
def test_a_three_second_look_at_another_document_is_kept(tmp_path, monkeypatch, arrives):
    def world(t):
        return "Notepad", "Quote.txt - Notepad" if arrives <= t < arrives + 3 else "Order.txt - Notepad", 0.0, False

    events, _ = drive(tmp_path, monkeypatch, world, end=30)
    assert any("Quote" in e["window_title"] for e in spans(events, "focus_span"))
    assert_no_overlap_and_no_hole(events, 30)


# --- away ----------------------------------------------------------------------------------------

def test_idle_becomes_an_away_span_and_duration_keeps_wall_clock_meaning(tmp_path, monkeypatch):
    last_input = {"t": 0.0}

    def world(t):
        if t <= 150 or t >= 900:
            last_input["t"] = t  # typing
        return ("Microsoft Word", "Report.docx", t - last_input["t"], False)

    events, heartbeats = drive(tmp_path, monkeypatch, world, end=1000)
    away = spans(events, "away_span")
    # Away starts once 300 s passed without input (the first 300 s stay with Word
    # as reading/thinking time) and ends when input returns.
    assert [(seconds(e), e["duration_seconds"]) for e in away][0] == (450, 120)  # checkpointed
    assert sum(e["duration_seconds"] for e in away) == pytest.approx(450)
    assert {e["metadata"]["reason"] for e in away} == {"no_input"}
    assert away[0]["metadata"]["idle_source"] == "os_input_clock" and away[0]["app"] == "Away"
    focus = spans(events, "focus_span")
    assert any(e["metadata"]["focus_boundary"] == "away" and seconds(e) + e["duration_seconds"] == 450 for e in focus)
    assert seconds([e for e in focus if seconds(e) >= 900][0]) == 900  # Word resumes with input
    assert_no_overlap_and_no_hole(events, 1000)
    assert any(h["app"] == "Away" and h["activity"]["away"] for h in heartbeats)


def test_work_time_comes_from_the_os_input_clock_when_keys_are_not_counted(tmp_path, monkeypatch):
    def world(t):
        return "Calc", "Budget", 0.0 if t <= 100 else t - 100, False

    events, _ = drive(tmp_path, monkeypatch, world, end=200)
    totals = [e["metadata"]["activity"] for e in spans(events, "focus_span")]
    # Input until 100 s, then reading time until the span is saved at 120 s, as with counted keys.
    assert sum(a["engaged_seconds"] for a in totals) == pytest.approx(120, abs=3)
    assert all(a["keypress_count"] == a["click_count"] == a["input_events"] == 0 for a in totals)

    counted, _ = drive(tmp_path / "keys", monkeypatch, world, end=200, keyboard=True)
    assert sum(e["metadata"]["activity"]["engaged_seconds"] for e in spans(counted, "focus_span")) == 0  # real sensor decides


def test_screen_lock_is_away_immediately(tmp_path, monkeypatch):
    events, _ = drive(tmp_path, monkeypatch, lambda t: ("Mail", "Inbox", 0.0, 100 <= t < 200), end=300)
    away = spans(events, "away_span")
    assert [(seconds(e), e["duration_seconds"], e["metadata"]["reason"]) for e in away] == [(100, 100, "screen_locked")]
    assert_no_overlap_and_no_hole(events, 300)


def test_without_any_idle_signal_it_never_guesses_away(tmp_path, monkeypatch):
    # No OS idle clock (Linux today) and no working input sensors: long spans stay
    # focus spans, as before, rather than inventing absences.
    events, _ = drive(tmp_path, monkeypatch, lambda t: ("Terminal", "zsh", None, None), end=900)
    assert not spans(events, "away_span")
    assert sum(e["duration_seconds"] for e in spans(events, "focus_span")) == pytest.approx(900)


def test_away_spans_never_leave_the_computer():
    away = {"event_type": "away_span", "app": "Away", "metadata": {}, "event_id": "x"}
    assert prepare_event_for_gateway(away, {"allowed_event_types": []}) is None
    assert prepare_event_for_gateway(away, {"allowed_event_types": ["away_span"]}) is None
    focus = {"event_type": "focus_span", "app": "Word", "metadata": {}, "event_id": "y"}
    assert prepare_event_for_gateway(focus, {"allowed_event_types": []}) is not None


# --- same-app documents ------------------------------------------------------------------------

def test_document_switch_in_same_app_is_a_debounced_boundary(tmp_path, monkeypatch):
    def world(t):
        if t < 60:
            title = "Report.docx"
        elif t < 80:
            title = "(2) Report.docx — Edited"  # noise: unread badge + edited marker
        elif t in (80.0, 82.0):
            title = "Budget.docx"  # a 1-poll flicker must not split... (confirmed on 2nd poll)
        elif t < 100:
            title = "Budget.docx"
        elif t == 100:
            title = "Save As"  # a one-poll dialog: no boundary
        else:
            title = "Budget.docx"
        return ("Microsoft Word", title, 0.0, False)

    events, _ = drive(tmp_path, monkeypatch, world, end=140)
    focus = spans(events, "focus_span")
    assert [(seconds(e), e["window_title"], e["metadata"]["focus_boundary"]) for e in focus] == [
        (0, "Report.docx", "document_change"),
        (80, "Budget.docx", "shutdown"),  # boundary backdated to when Budget.docx first appeared
    ]
    assert_no_overlap_and_no_hole(events, 140)


def test_old_default_value_gets_document_boundaries_and_app_only_is_opt_in(tmp_path, monkeypatch):
    world = lambda t: ("Word", "A.docx" if t < 50 else "B.docx", 0.0, False)
    # "application" was copied into every config.json as the old default.
    events, _ = drive(tmp_path, monkeypatch, world, end=100, config={"change_detection": "application"})
    assert [e["window_title"] for e in spans(events, "focus_span")] == ["A.docx", "B.docx"]
    events, _ = drive(tmp_path / "only", monkeypatch, world, end=100, config={"change_detection": "application_only"})
    assert [e["window_title"] for e in spans(events, "focus_span")] == ["A.docx"]


def test_example_config_ships_the_new_defaults():
    example = json.loads((Path(__file__).resolve().parents[1] / "apps" / "desktop" / "config.example.json").read_text())
    assert example["change_detection"] == "application_and_document"
    assert example["away_detection_enabled"] is True and example["away_after_seconds"] == 300


def test_document_key_ignores_noise_but_not_real_changes():
    assert document_key("(3) Inbox - Outlook") == document_key("Inbox - Outlook")
    assert document_key("● main.py — owg") == document_key("main.py — owg")
    assert document_key("Budget.xlsx - Edited") == document_key("Budget.xlsx")
    assert document_key("Mötesanteckningar — Redigerad") == document_key("Mötesanteckningar")
    assert document_key("Q3 plan.docx (Not Responding)") == document_key("Q3 plan.docx")
    assert document_key("Report.docx") != document_key("Budget.docx")
    assert not is_material_change("report.docx", "")  # a title going empty is not a new document


def test_title_privacy_modes_are_respected(tmp_path, monkeypatch):
    world = lambda t: ("Word", "A.docx" if t < 50 else ("(3) B.docx" if t < 70 else "B.docx"), 0.0, False)
    # "none": no title information is recorded, so none is used for boundaries.
    events, _ = drive(tmp_path, monkeypatch, world, end=100, config={"window_title_mode": "none"})
    focus = spans(events, "focus_span")
    assert len(focus) == 1 and focus[0]["window_title"] == ""
    # "hash": only hashes are stored; the badge change is not a new document.
    events, _ = drive(tmp_path / "h", monkeypatch, world, end=100, config={"window_title_mode": "hash"})
    focus = spans(events, "focus_span")
    assert len(focus) == 2 and all(len(e["window_title"]) == 16 for e in focus)
    assert "document_key" not in json.dumps(events)


# --- health --------------------------------------------------------------------------------------

def test_routine_checkpoints_do_not_produce_health_evidence(tmp_path, monkeypatch):
    events, heartbeats = drive(tmp_path, monkeypatch, lambda t: ("Code", "main.py", 0.0, False), end=3600)
    assert not spans(events, "capture_health")
    assert len([e for e in spans(events, "focus_span") if e["metadata"]["focus_boundary"] == "periodic_checkpoint"]) == 29
    assert heartbeats[-1]["activity"]["diagnostics"]["focus_checkpoint_count"] == 29


def test_real_degradation_is_reported_once_then_rate_limited(tmp_path, monkeypatch):
    # The foreground window is unreadable for a stretch (e.g. automation denied).
    events, _ = drive(tmp_path, monkeypatch, lambda t: ("Unknown" if 100 <= t < 1500 else "Code", "", 0.0, False), end=1600)
    health = spans(events, "capture_health")
    assert 1 <= len(health) <= 4
    first = health[0]["metadata"]
    assert first["capture_health"]["active_window_unavailable"] >= 1
    assert "focus_checkpoint_count" not in first["capture_health"] and "focus_checkpoint_count" in first["diagnostics"]


def test_missing_macos_permission_is_stated_not_hidden(tmp_path, monkeypatch, capsys):
    events, heartbeats = drive(
        tmp_path, monkeypatch, lambda t: ("Code", "main.py", 0.0, False), end=20,
        permissions={"accessibility": True, "input_monitoring": False}, keyboard=True,
    )
    out = capsys.readouterr().out
    assert "Keyboard activity: BLOCKED (macOS input monitoring permission not granted" in out
    assert "Keyboard activity: ON" not in out
    assert "Window titles and UI labels: ON" in out
    assert heartbeats[0]["keyboard_sensor"] is False
    assert heartbeats[0]["activity"]["permissions"] == {"accessibility": True, "input_monitoring": False}
    health = spans(events, "capture_health")
    assert health and health[0]["metadata"]["missing_permissions"] == ["input_monitoring"]


# --- one collector -----------------------------------------------------------------------------

def test_second_collector_for_the_same_data_folder_does_not_start(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cm, "LOCAL_DIR", tmp_path)
    holder = CollectorLock(tmp_path)
    assert holder.acquire()
    try:
        assert cm.run(tmp_path / "config.json") == EXIT_ALREADY_RUNNING
        assert "already recording" in capsys.readouterr().out
        other = CollectorLock(tmp_path / "demo")
        assert other.acquire()  # a different data folder (demo) is independent
        other.release()
    finally:
        holder.release()
    again = CollectorLock(tmp_path)
    assert again.acquire()
    again.release()


def test_lock_is_released_when_the_holder_crashes(tmp_path):
    root = Path(__file__).resolve().parents[1]
    script = textwrap.dedent(f"""
        import sys, time
        sys.path.insert(0, {str(root)!r})
        from collector.instance_lock import CollectorLock
        held = CollectorLock({str(tmp_path)!r})
        assert held.acquire()
        print("locked", flush=True)
        time.sleep(60)
    """)
    proc = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == "locked"
        assert not CollectorLock(tmp_path).acquire()
    finally:
        proc.kill()
        proc.wait(timeout=10)
    lock = CollectorLock(tmp_path)
    assert lock.acquire(), "a crashed holder must not leave a stale lock"
    lock.release()


def test_supervisor_backs_off_instead_of_respawning_every_second(monkeypatch):
    import collector.secure_main as sm

    spawned = []

    class Worker:
        def __init__(self, *args, **kwargs):
            spawned.append(real_time.monotonic())

        def poll(self):
            return EXIT_ALREADY_RUNNING

        def terminate(self):
            pass

    monkeypatch.setattr(sm, "initialize_run", lambda *_a: None)
    monkeypatch.setattr(sm, "read_state", lambda: {"state": "recording", "generation": 1})
    monkeypatch.setattr(sm.subprocess, "Popen", Worker)
    monkeypatch.setattr(sm.signal, "signal", lambda *_a: None)
    stop_at = real_time.monotonic() + 3.0
    original_sleep = real_time.sleep

    def fake_sleep(seconds):
        original_sleep(0.05)
        if real_time.monotonic() >= stop_at:
            sm._STOP = True

    monkeypatch.setattr(sm.time, "sleep", fake_sleep)
    sm.run_supervisor(Path("/nonexistent/config.json"))
    assert len(spawned) == 1  # without the back-off this is 3


def test_untrusted_process_blocks_mouse_and_keyboard_too(tmp_path, monkeypatch, capsys):
    """pynput needs Accessibility for both listeners on macOS (seen on a real Mac)."""
    monkeypatch.setattr(cm.InteractionSensor, "start", lambda self: True)
    monkeypatch.setattr(cm.InteractionSensor, "stop", lambda self: None)
    _events, heartbeats = drive(
        tmp_path, monkeypatch, lambda t: ("Code", "main.py", 0.0, False), end=10,
        permissions={"accessibility": False, "input_monitoring": True}, keyboard=True,
        config={"screen_interactions_enabled": True},
    )
    out = capsys.readouterr().out
    assert "Screen interaction capture: BLOCKED (macOS accessibility permission" in out
    assert "Keyboard activity: BLOCKED (macOS accessibility permission" in out
    assert heartbeats[0]["keyboard_sensor"] is False


def test_document_change_seen_at_a_checkpoint_never_emits_an_empty_span(tmp_path, monkeypatch):
    # The new title first appears in the same poll as the 120 s checkpoint.
    events, _ = drive(tmp_path, monkeypatch, lambda t: ("Word", "A.docx" if t < 120 else "B.docx", 0.0, False), end=200)
    focus = spans(events, "focus_span")
    assert all(e["duration_seconds"] > 0 for e in focus), [(seconds(e), e["duration_seconds"]) for e in focus]
    assert [(seconds(e), e["window_title"]) for e in focus] == [(0, "A.docx"), (120, "B.docx")]
    assert_no_overlap_and_no_hole(events, 200)


def test_collector_loop_distinguishes_same_title_file_identities_and_reference_gaps(tmp_path, monkeypatch):
    first, second = "owg:f:"+"1"*24, "owg:f:"+"2"*24
    def business(t, app, title):
        if 80 <= t < 100:
            return {}
        ref = first if t < 40 else second
        return {"file_reference": {"file_ref": ref, "sha256": "a"*64, "contents_stored": False}}
    events, _ = drive(tmp_path, monkeypatch, lambda t: ("Word", "Report.docx", 0.0, False),
                      end=140, business_context=business)
    focus = spans(events, "focus_span")
    assert [(e["metadata"].get("file_reference", {}).get("file_ref"), e["metadata"]["focus_boundary"]) for e in focus] == [
        (first, "document_change"),
        (second, "document_reference_unavailable"),
        (None, "document_reference_observed"),
        (second, "shutdown"),
    ]
    assert [seconds(e) for e in focus] == pytest.approx([0, 40, 80, 100], abs=1)  # a change is seen at the next look
    assert_no_overlap_and_no_hole(events, 140)


def test_periodic_checkpoint_refreshes_file_version_without_inventing_a_document_change(tmp_path, monkeypatch):
    ref = "owg:f:"+"1"*24
    def business(t, app, title):
        return {"file_reference": {"file_ref": ref, "sha256": ("a" if t < 20 else "b")*64,
                                   "contents_stored": False}}
    events, _ = drive(tmp_path, monkeypatch, lambda t: ("Word", "Report.docx", 0.0, False),
                      end=60, config={"focus_checkpoint_seconds": 30}, business_context=business)
    focus = spans(events, "focus_span")
    assert [(seconds(e), e["duration_seconds"], e["metadata"]["file_reference"]["sha256"],
             e["metadata"]["focus_boundary"]) for e in focus] == [
        (0, 30, "a"*64, "periodic_checkpoint"),
        (30, 30, "b"*64, "shutdown"),
    ]
    assert_no_overlap_and_no_hole(events, 60)


def _interaction_cfg(**overrides):
    return {"excluded_apps": [], "excluded_title_patterns": [], "window_title_mode": "full",
            "capture_ui_labels": True, "interaction_screenshots_enabled": True, **overrides}


def _forbidden_native_lookup(*args, **kwargs):
    raise AssertionError("Unexpected native lookup or capture")


def test_interaction_snapshot_is_lightweight_and_private_guard_is_not_persisted(monkeypatch):
    from collector.interactions import RawInteraction
    cfg = _interaction_cfg(window_title_mode="none")
    window = ActiveWindow("Editor", "Private report name")
    monkeypatch.setattr(cm, "capture_business_context", _forbidden_native_lookup)
    monkeypatch.setattr(cm, "active_window", lambda: window)
    monkeypatch.setattr(cm, "element_at_position", lambda x, y: {"role": "button", "label": "Save"})
    monkeypatch.setattr(cm, "_capture", lambda *args: "/synthetic/screen.jpg")
    context = cm._interaction_snapshot(window, cfg)
    assert context["business_context"] == {}
    assert context["window_title"] == ""
    event = cm._interaction_event(raw=RawInteraction("click", 1, 2, context=context),
                                  cfg=cfg, session_id="s")
    assert event["app"] == "Editor" and event["window_title"] == ""
    assert event["metadata"]["context_observed_at_interaction"]
    assert event["metadata"]["post_interaction_context_status"] == "matched_foreground_best_effort"
    assert event["metadata"]["target"]["label"] == "Save"
    assert event["metadata"]["target_observation_phase"] == "post_interaction_best_effort"
    assert event["metadata"]["screenshot_captured_locally"]
    assert "_foreground_guard" not in json.dumps(event)
    assert "_snapshot_mono" not in json.dumps(event)
    assert "Private report name" not in json.dumps(event)


@pytest.mark.parametrize("reason", ["missing", "unknown", "changed", "excluded", "stale"])
def test_delayed_interaction_enrichment_abstains_without_current_matching_context(monkeypatch, reason):
    from collector.interactions import RawInteraction
    from unittest.mock import Mock
    cfg = _interaction_cfg()
    monkeypatch.setattr(cm, "capture_business_context", _forbidden_native_lookup)
    target = Mock(side_effect=_forbidden_native_lookup)
    screen = Mock(side_effect=_forbidden_native_lookup)
    monkeypatch.setattr(cm, "element_at_position", target)
    monkeypatch.setattr(cm, "_capture", screen)
    original = ActiveWindow("Editor", "Original report")
    context = cm._interaction_snapshot(original, cfg)
    expected = "foreground_changed_or_excluded"
    if reason == "missing":
        context = None
        expected = "unavailable"
    elif reason == "unknown":
        context = cm._interaction_snapshot(ActiveWindow("Unknown", ""), cfg)
        expected = "unavailable"
    elif reason == "stale":
        context["_snapshot_mono"] -= cm._INTERACTION_ENRICHMENT_MAX_SECONDS + 1
        expected = "snapshot_stale"
    elif reason == "excluded":
        cfg["excluded_apps"] = ["Editor"]
    monkeypatch.setattr(cm, "active_window", lambda: ActiveWindow("Other", "Later report")
                        if reason == "changed" else original)
    event = cm._interaction_event(raw=RawInteraction("click", 1, 2, context=context),
                                  cfg=cfg, session_id="s")
    assert event["metadata"]["post_interaction_context_status"] == expected
    target.assert_not_called()
    screen.assert_not_called()
    assert "target" not in event["metadata"]
    assert not event["metadata"]["screenshot_captured_locally"]
    if reason in {"missing", "unknown"}:
        assert event["app"] == "Unknown" and not event["metadata"]["context_observed_at_interaction"]
    else:
        assert event["app"] == "Editor" and event["window_title"] == "Original report"


def test_target_read_is_discarded_when_foreground_changes_during_enrichment(monkeypatch):
    from collector.interactions import RawInteraction
    cfg = _interaction_cfg()
    original = ActiveWindow("Editor", "Original")
    context = cm._interaction_snapshot(original, cfg)
    windows = iter([original, ActiveWindow("Other", "Different")])
    monkeypatch.setattr(cm, "active_window", lambda: next(windows))
    monkeypatch.setattr(cm, "element_at_position", lambda x, y: {"label": "Unbound target"})
    monkeypatch.setattr(cm, "_capture", _forbidden_native_lookup)
    event = cm._interaction_event(raw=RawInteraction("click", 1, 2, context=context),
                                  cfg=cfg, session_id="s")
    assert event["metadata"]["post_interaction_context_status"] == "foreground_changed_or_excluded"
    assert event["metadata"]["target_observation_status"] == "withheld"
    assert event["metadata"]["screenshot_observation_status"] == "withheld"
    assert "target" not in event["metadata"]
    assert event["app"] == "Editor"


def test_worker_rechecks_live_exclusions_before_enrichment(tmp_path, monkeypatch):
    import queue
    from collector.interactions import RawInteraction
    cfg = _interaction_cfg()
    window = ActiveWindow("Editor", "Original report")
    context = cm._interaction_snapshot(window, cfg)
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"excluded_apps": ["Editor"], "excluded_title_patterns": []}))
    monkeypatch.setattr(cm, "active_window", lambda: window)
    monkeypatch.setattr(cm, "element_at_position", _forbidden_native_lookup)
    monkeypatch.setattr(cm, "_capture", _forbidden_native_lookup)
    events = []
    monkeypatch.setattr(cm, "persist_event", lambda event, outbox, *, health=None: events.append(event) or True)
    q = queue.Queue()
    q.put(RawInteraction("click", 1, 2, context=context))
    q.put(None)
    health = {}
    cm._interaction_worker(q, cfg, "s", None, health, path)
    assert len(events) == 1 and not health
    assert events[0]["metadata"]["post_interaction_context_status"] == "foreground_changed_or_excluded"
    assert events[0]["metadata"]["target_observation_status"] == "withheld"
    assert events[0]["metadata"]["screenshot_observation_status"] == "withheld"
    assert "target" not in events[0]["metadata"]
    assert cfg["excluded_apps"] == []


def test_away_interval_skips_native_business_lookup_and_locked_window_degradation(tmp_path, monkeypatch):
    calls = []
    def world(t):
        return ("Unknown" if 10 <= t < 30 else "Word", "Report.docx", 0.0, 10 <= t < 30)
    def business(t, app, title):
        calls.append(t)
        return {}
    events, heartbeats = drive(tmp_path, monkeypatch, world, end=40, business_context=business)
    assert calls == list(range(0, 10, 2)) + list(range(30, 40, 2))
    assert [(seconds(e), e["duration_seconds"]) for e in spans(events, "away_span")] == [(10, 20)]
    assert not spans(events, "capture_health")
    assert all(h["activity"]["capture_health"]["active_window_unavailable"] == 0 for h in heartbeats)
    assert_no_overlap_and_no_hole(events, 40)


def test_live_privacy_config_detects_same_size_same_mtime_atomic_replacement(tmp_path):
    import os
    path = tmp_path / "config.json"
    replacement = tmp_path / "replacement.json"
    original = json.dumps({"excluded_apps": ["First"], "excluded_title_patterns": []})
    updated = json.dumps({"excluded_apps": ["Other"], "excluded_title_patterns": []})
    assert len(original) == len(updated)
    path.write_text(original)
    cfg, cache = {}, {}
    assert cm.refresh_live_exclusions(path, cfg, cache)
    assert cfg["excluded_apps"] == ["First"]
    info = path.stat()
    replacement.write_text(updated)
    os.utime(replacement, ns=(info.st_atime_ns, info.st_mtime_ns))
    os.replace(replacement, path)
    assert path.stat().st_mtime_ns == info.st_mtime_ns
    assert path.stat().st_size == info.st_size
    assert cm.refresh_live_exclusions(path, cfg, cache)
    assert cfg["excluded_apps"] == ["Other"]
    assert not cm.refresh_live_exclusions(path, cfg, cache)


def test_live_privacy_config_does_not_apply_a_version_replaced_during_read(tmp_path, monkeypatch):
    import os
    path = tmp_path / "config.json"
    replacement = tmp_path / "replacement.json"
    path.write_text(json.dumps({"excluded_apps": ["First"]}))
    replacement.write_text(json.dumps({"excluded_apps": ["Other"]}))
    changed = False

    def read_then_replace(original):
        def read(self, *args, **kwargs):
            nonlocal changed
            value = original(self, *args, **kwargs)
            if self == path and not changed:
                os.replace(replacement, path)
                changed = True
            return value
        return read
    monkeypatch.setattr(Path, "read_text", read_then_replace(Path.read_text))
    monkeypatch.setattr(Path, "read_bytes", read_then_replace(Path.read_bytes))
    cfg, cache = {"excluded_apps": ["Previous"]}, {}
    assert not cm.refresh_live_exclusions(path, cfg, cache)
    assert cfg["excluded_apps"] == ["Previous"] and "stamp" not in cache
    assert cm.refresh_live_exclusions(path, cfg, cache)
    assert cfg["excluded_apps"] == ["Other"]


def test_live_privacy_config_retains_previous_exclusions_for_malformed_list(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"excluded_apps": ["Other", 123], "excluded_title_patterns": ["private"]}))
    cfg, cache = {"excluded_apps": ["Previous"], "excluded_title_patterns": []}, {}
    assert cm.refresh_live_exclusions(path, cfg, cache)
    assert cfg["excluded_apps"] == ["Previous"]
    assert cfg["excluded_title_patterns"] == ["private"]


def test_optional_native_enrichment_failures_do_not_erase_structural_action(monkeypatch):
    from collector.interactions import RawInteraction
    cfg = _interaction_cfg()
    window = ActiveWindow("Editor", "Original")
    context = cm._interaction_snapshot(window, cfg)
    monkeypatch.setattr(cm, "active_window", lambda: window)
    def failed(*args):
        raise RuntimeError("PRIVATE NATIVE ERROR")
    monkeypatch.setattr(cm, "element_at_position", failed)
    monkeypatch.setattr(cm, "_capture", failed)
    event = cm._interaction_event(raw=RawInteraction("click", 1, 2, context=context),
                                  cfg=cfg, session_id="s")
    assert event["event_type"] == "screen_click" and event["app"] == "Editor"
    assert event["metadata"]["target_observation_status"] == "failed"
    assert event["metadata"]["screenshot_observation_status"] == "failed"
    assert not event["metadata"]["screenshot_captured_locally"]
    assert "target" not in event["metadata"]
    assert "PRIVATE NATIVE ERROR" not in json.dumps(event)


def test_drag_foreground_mismatch_is_sticky_even_if_original_window_returns(monkeypatch):
    from collector.interactions import RawInteraction
    cfg = _interaction_cfg()
    original = ActiveWindow("Editor", "Original")
    context = cm._interaction_snapshot(original, cfg)
    windows = iter([original, ActiveWindow("Other", "Changed"), original])
    monkeypatch.setattr(cm, "active_window", lambda: next(windows))
    calls = []
    def target(x, y):
        calls.append((x, y))
        return {"role": "button", "label": "Unbound target"}
    monkeypatch.setattr(cm, "element_at_position", target)
    event = cm._interaction_event(raw=RawInteraction("drag", 1, 2, dx=10, dy=10, context=context),
                                  cfg=cfg, session_id="s")
    assert calls == [(1, 2)]
    assert next(windows) == original  # do not re-admit enrichment after a known mismatch
    assert event["metadata"]["post_interaction_context_status"] == "foreground_changed_or_excluded"
    assert event["metadata"]["target_observation_status"] == "withheld"
    assert event["metadata"]["destination_target_observation_status"] == "withheld"
    assert "target" not in event["metadata"] and "destination_target" not in event["metadata"]


def test_screenshot_manifest_failure_preserves_retained_structural_action(monkeypatch):
    from collector.interactions import RawInteraction
    cfg = _interaction_cfg(capture_ui_labels=False)
    window = ActiveWindow("Editor", "Original")
    context = cm._interaction_snapshot(window, cfg)
    monkeypatch.setattr(cm, "active_window", lambda: window)
    monkeypatch.setattr(cm, "_capture", lambda *args: "/synthetic/screen.jpg")
    monkeypatch.setattr(cm, "take_screen_manifest", lambda event_id: {"invalid": True})
    event = cm._interaction_event(raw=RawInteraction("click", 1, 2, context=context),
                                  cfg=cfg, session_id="s")
    assert event["event_type"] == "screen_click"
    assert event["metadata"]["screenshot_observation_status"] == "manifest_unavailable"
    assert event["metadata"]["screenshot_captured_locally"]
    assert "screen_capture" not in event["metadata"]
    assert event["screenshot_path"] == "/synthetic/screen.jpg"
