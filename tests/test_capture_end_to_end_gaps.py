"""Gaps found by recording known work with the real recorder and comparing what was stored."""
import ctypes
import sqlite3
import sys
import types

import pytest

import collector.main as cm
from collector import interactions, platform
from collector.boundaries import document_key
from collector.interactions import KeyboardActivitySensor, shortcut_letter
from collector.outbox import EventOutbox
from test_capture_correctness_v098 import assert_no_overlap_and_no_hole, drive, seconds, spans
from test_linux_platform_capture import setup_x11


# --- titles that never hold still -----------------------------------------------------------------

@pytest.mark.parametrize("mark", ["⠋", "⠙", "✳", "✻", "◐", "⏳"])
def test_a_turning_busy_sign_is_not_a_new_document(mark):
    assert document_key(f"{mark} Payroll run") == document_key("Payroll run")


def test_time_after_leaving_a_document_is_not_credited_to_it_while_the_title_keeps_changing(tmp_path, monkeypatch):
    def world(t):
        return "Terminal", "Order.txt" if t < 20 else f"Import {int(t)} of 90000 rows", 0.0, False

    events, _ = drive(tmp_path, monkeypatch, world, end=300)
    focus = spans(events, "focus_span")
    assert sum(e["duration_seconds"] for e in focus if e["window_title"] == "Order.txt") == pytest.approx(20, abs=2)
    assert len(focus) <= 5  # one span per checkpoint, not one per look
    assert_no_overlap_and_no_hole(events, 300)


def test_a_document_that_settles_after_a_restless_title_gets_its_own_span(tmp_path, monkeypatch):
    def world(t):
        title = "Order.txt" if t < 20 else f"Loading {int(t)} files" if t < 60 else "Invoice.txt"
        return "Editor", title, 0.0, False

    events, _ = drive(tmp_path, monkeypatch, world, end=100)
    invoice = [e for e in spans(events, "focus_span") if e["window_title"] == "Invoice.txt"]
    assert seconds(invoice[0]) == pytest.approx(60, abs=2)
    assert_no_overlap_and_no_hole(events, 100)


def test_one_odd_title_between_looks_at_the_same_document_changes_nothing(tmp_path, monkeypatch):
    def world(t):
        return "Editor", "Order.txt" if int(t) % 10 != 4 else f"Saving part {int(t)}", 0.0, False

    events, _ = drive(tmp_path, monkeypatch, world, end=100)
    assert {e["window_title"] for e in spans(events, "focus_span")} == {"Order.txt"}


# --- copy and paste shortcuts ----------------------------------------------------------------------

@pytest.mark.parametrize("system, char, vk, letter", [
    ("Windows", "\x03", 0x43, "c"), ("Windows", "\x18", 0x58, "x"), ("Windows", "\x16", 0x56, "v"),
    ("Windows", None, 0x43, "c"), ("Windows", "с", 0x43, "c"), ("Windows", "\x01", 0x41, None),
    ("Darwin", "c", 8, "c"), ("Darwin", "V", 9, "v"), ("Darwin", "с", 8, "c"),
    ("Darwin", "j", 8, None),  # a Latin layout that puts another letter on that key
    ("Darwin", "a", 0, None), ("Windows", None, None, None),
])
def test_copy_cut_and_paste_are_recognized_as_each_system_reports_them(system, char, vk, letter):
    assert shortcut_letter(char, vk, platform_name=system) == letter


class _Key:
    def __init__(self, char=None, vk=None):
        self.char, self.vk = char, vk


@pytest.fixture
def windows_keyboard(monkeypatch):
    """The real sensor on a scripted Windows keyboard; returns press, release, the clock and what was reported."""
    hooks, clock, seen = {}, {"now": 100.0}, []
    names = types.SimpleNamespace(ctrl="ctrl", ctrl_l="ctrl_l", ctrl_r="ctrl_r", cmd="cmd", alt="alt", alt_gr="alt_gr")

    class Listener:
        def __init__(self, on_press, on_release):
            hooks.update(press=on_press, release=on_release)

        def start(self):
            pass

    keyboard = types.SimpleNamespace(Key=names, Listener=Listener)
    monkeypatch.setitem(sys.modules, "pynput", types.SimpleNamespace(keyboard=keyboard))
    monkeypatch.setattr(interactions.platform, "system", lambda: "Windows")
    monkeypatch.setattr(interactions, "time", types.SimpleNamespace(monotonic=lambda: clock["now"]))
    monkeypatch.setattr(interactions, "clipboard_change_token", lambda: 1)
    KeyboardActivitySensor(lambda _t: None, clipboard_callback=lambda raw: seen.append(raw.kind),
                           capture_clipboard_shortcuts=True).start()
    return hooks["press"], hooks["release"], clock, seen


def test_control_c_and_v_on_windows_are_reported(windows_keyboard):
    press, release, clock, seen = windows_keyboard
    press("ctrl_l")
    press(_Key("\x03", 0x43))
    clock["now"] += 1
    press(_Key("\x16", 0x56))
    release("ctrl_l")
    press(_Key("c", 0x43))
    assert seen == ["copy", "paste"]


def test_letters_typed_after_the_lock_screen_swallowed_a_release_are_not_copies(windows_keyboard, monkeypatch):
    press, _release, clock, seen = windows_keyboard
    monkeypatch.setattr(interactions, "modifier_is_down", lambda _name: False)
    press("ctrl_l")  # Ctrl+Alt+Del: the release never arrives
    clock["now"] += 60
    press(_Key("c", 0x43))
    press(_Key("v", 0x56))
    assert seen == []


def test_control_held_for_long_still_copies(windows_keyboard, monkeypatch):
    press, _release, clock, seen = windows_keyboard
    monkeypatch.setattr(interactions, "modifier_is_down", lambda _name: True)
    press("ctrl_l")
    clock["now"] += 60
    press(_Key("\x03", 0x43))
    assert seen == ["copy"]


def test_altgr_types_a_letter_and_is_not_a_copy(windows_keyboard, monkeypatch):
    press, release, clock, seen = windows_keyboard
    monkeypatch.setattr(interactions, "alt_is_down", lambda: True)
    press("ctrl_l")
    press("alt_gr")
    press(_Key("ć", 0x43))
    release("alt_gr")
    clock["now"] += 1
    press(_Key("\x03", 0x43))
    assert seen == ["copy"]


# --- a full disk or a locked file ------------------------------------------------------------------

def _event(number):
    return {"event_id": f"e{number}", "observed_at": f"2026-09-28T08:00:{number:02}+00:00", "device_id": "d",
            "session_id": "s", "app": "Word", "window_title": f"Order {number}", "event_type": "focus_span",
            "duration_seconds": 1.0, "metadata": {}}


def test_what_could_not_be_saved_is_saved_once_it_can_be(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "LOCAL_DIR", tmp_path)
    cm._UNSAVED.clear()
    outbox, health = EventOutbox(tmp_path / "outbox.db"), {}
    enqueue = outbox.enqueue

    def full(_event):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(outbox, "enqueue", full)
    assert [cm.persist_event(_event(n), outbox, health=health) for n in (1, 2, 3)] == [False] * 3
    assert health["persistence_errors"] == 3
    monkeypatch.setattr(outbox, "enqueue", enqueue)
    assert cm.persist_event(_event(4), outbox, health=health)
    assert sorted(e["event_id"] for e in outbox.pending(10)) == ["e1", "e2", "e3", "e4"]
    assert health["persistence_errors"] == 3 and not cm._UNSAVED


def test_when_saving_fails_again_nothing_waiting_is_lost_or_counted_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "LOCAL_DIR", tmp_path)
    cm._UNSAVED.clear()
    outbox, health, room = EventOutbox(tmp_path / "outbox.db"), {}, {"left": 0}
    enqueue = outbox.enqueue

    def sometimes(event):
        if room["left"] <= 0:
            raise OSError(28, "No space left on device")
        room["left"] -= 1
        enqueue(event)

    monkeypatch.setattr(outbox, "enqueue", sometimes)
    for number in (1, 2, 3):
        cm.persist_event(_event(number), outbox, health=health)
    room["left"] = 2
    cm.persist_event(_event(4), outbox, health=health)
    assert outbox.count() == 2 and len(cm._UNSAVED) == 2 and health["persistence_errors"] == 3
    room["left"] = 9
    cm.persist_event(_event(5), outbox, health=health)
    assert outbox.count() == 5 and not cm._UNSAVED


def test_waiting_work_the_person_deleted_meanwhile_is_not_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "LOCAL_DIR", tmp_path)
    cm._UNSAVED.clear()
    outbox, health = EventOutbox(tmp_path / "outbox.db"), {}
    cm._UNSAVED.append(_event(1))
    monkeypatch.setattr(cm, "event_intersects_deleted_range", lambda event, state: event["event_id"] == "e1")
    assert cm.persist_event(_event(2), outbox, health=health)
    assert [e["event_id"] for e in outbox.pending(10)] == ["e2"] and not cm._UNSAVED


def test_nothing_is_kept_for_later_while_the_deleted_periods_cannot_be_read(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "LOCAL_DIR", tmp_path)
    cm._UNSAVED.clear()

    def unreadable(**_kwargs):
        raise cm.DeletionStateUnavailable("damaged")

    monkeypatch.setattr(cm, "read_deletion_state", unreadable)
    assert cm.persist_event(_event(1), EventOutbox(tmp_path / "outbox.db"), health={}) is False
    assert not cm._UNSAVED


# --- Linux windows without a process id or with an old title encoding ------------------------------

def test_an_x11_window_without_a_process_is_named_by_its_class(monkeypatch):
    setup_x11(monkeypatch)

    def command(*args):
        if args[1] == "getwindowpid":
            raise subprocess_error()
        return {"getactivewindow": "10", "getwindowclassname": "Legacy-ERP",
                "getwindowname": "Order \x1b%G–\x1b%@ Åkesson"}[args[1]]

    monkeypatch.setattr(platform, "_linux_command", command)
    assert platform.active_window() == platform.ActiveWindow("Legacy-ERP", "Order – Åkesson")


def subprocess_error():
    import subprocess
    return subprocess.CalledProcessError(1, "xdotool")


# --- real Windows only -----------------------------------------------------------------------------

@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
def test_windows_says_whether_it_is_locked():
    assert platform.screen_locked() in (True, False)


def test_the_lock_flag_is_read_where_windows_puts_it():
    # WTSINFOEXW: a 4-byte level, then 8-byte aligned data that starts with session id, state and flags.
    assert (platform._SessionInfo.session.offset, platform._SessionInfo.flags.offset) == (8, 16)
    assert ctypes.sizeof(platform._SessionInfo) == 20
