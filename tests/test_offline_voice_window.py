"""Push-to-talk window behaviour with a fake Tk, fake microphone and fake model.

No display, sound device or speech model is used.
"""
import json
import os
import sys
import tempfile
from types import ModuleType, SimpleNamespace

import pytest

from shared import offline_voice as voice

PHRASE = "meeting zero nine zero zero until one zero zero zero"
DAY = "2026-09-10"


class Clock:
    """One virtual clock for monotonic time, wall time and Tk timers."""

    def __init__(self):
        self.now = 0.0
        self.wall = 1_800_000_000.0

    def sleep(self, seconds):
        """System suspend: wall time moves, monotonic time does not."""
        self.wall += seconds


class Var:
    def __init__(self, value=None):
        self.value, self.traces = value, []

    def get(self):
        return self.value

    def set(self, value):
        self.value = value
        for callback in list(self.traces):
            callback("", "", "write")

    def trace_add(self, mode, callback):
        self.traces.append(callback)


class Widget:
    def __init__(self, master=None, **kw):
        self.kw, self.bindings, self.states = kw, {}, set()
        self.root = master.root if master is not None else self
        self.root.widgets.append(self)

    def pack(self, **kw):
        pass

    def bind(self, sequence, callback):
        self.bindings[sequence] = callback

    def state(self, spec):
        for item in spec:
            (self.states.discard(item[1:]) if item.startswith("!") else self.states.add(item))

    def instate(self, spec):
        return all((item[1:] not in self.states) if item.startswith("!") else item in self.states
                   for item in spec)

    def invoke(self):
        if "variable" in self.kw:
            self.kw["variable"].set(not self.kw["variable"].get())
        if self.kw.get("command"):
            self.kw["command"]()


class Tk(Widget):
    clock = None
    journey = None

    def __init__(self):
        self.widgets = []
        super().__init__(None)
        self.timers, self.serial = {}, 0
        self.focus = self

    def title(self, text):
        pass

    def after(self, ms, callback):
        self.serial += 1
        self.timers[self.serial] = (self.clock.now + ms / 1000, self.serial, callback)
        return self.serial

    def after_idle(self, callback):
        return self.after(0, callback)

    def after_cancel(self, timer):
        self.timers.pop(timer, None)

    def focus_get(self):
        return self.focus

    def advance(self, seconds):
        target = self.clock.now + seconds
        while True:
            due = [t for t in self.timers.values() if t[0] <= target]
            if not due:
                break
            when, serial, callback = min(due)
            del self.timers[serial]
            self.clock.wall += max(0.0, when - self.clock.now)
            self.clock.now = max(self.clock.now, when)
            callback()
        self.clock.wall += target - self.clock.now
        self.clock.now = target

    def fire(self, widget, sequence):
        event = SimpleNamespace(widget=widget)
        for target in ([widget] if widget is self else [widget, self]):
            if sequence in target.bindings:
                target.bindings[sequence](event)

    def control(self, prefix):
        return next(w for w in self.widgets if str(w.kw.get("text", "")).startswith(prefix))

    @property
    def status(self):
        return next(w.kw["textvariable"] for w in self.widgets if "textvariable" in w.kw).get()

    def mainloop(self):
        type(self).journey(self)


@pytest.fixture
def ui(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(voice.time, "monotonic", lambda: clock.now)
    monkeypatch.setattr(voice.time, "time", lambda: clock.wall)
    tk = ModuleType("tkinter")
    ttk = ModuleType("tkinter.ttk")
    tk.Tk, tk.BooleanVar, tk.StringVar, tk.ttk = Tk, Var, Var, ttk
    for name in ("Frame", "Label", "Button", "Checkbutton"):
        setattr(ttk, name, type(name, (Widget,), {}))
    monkeypatch.setitem(sys.modules, "tkinter", tk)
    monkeypatch.setitem(sys.modules, "tkinter.ttk", ttk)
    monkeypatch.setattr(Tk, "clock", clock)
    return clock


class Mic:
    """Fake PortAudio module with one input stream at a time."""

    class CallbackAbort(Exception):
        pass

    def __init__(self, missing=False):
        self.missing, self.open, self.active, self.callback = missing, False, False, None

    def RawInputStream(self, **kwargs):
        if self.missing:
            raise OSError("No input device")
        self.callback = kwargs["callback"]
        return self

    def start(self):
        self.open = self.active = True

    def close(self):
        self.open = self.active = False

    def speak(self, data=b"\x01\x00" * 4):
        self.callback(data, len(data) // 2, None, False)


def run(tmp_path, journey, *, mic=None, model=None):
    args = SimpleNamespace(day=DAY, zone="UTC", offset="+00:00", out=tmp_path / "day.json")
    Tk.journey = staticmethod(journey)
    voice.window(args, model, mic or Mic())
    return args


def hold(root):
    return root.control("Hold to speak")


def consent(root):
    return root.control("Allow one")


def test_no_audio_until_consent_and_consent_off_discards_recording(ui, tmp_path, monkeypatch):
    mic = Mic()
    monkeypatch.setattr(voice, "decode", lambda *_: pytest.fail("discarded audio was decoded"))

    def journey(root):
        root.fire(hold(root), "<ButtonPress-1>")
        assert mic.callback is None and not mic.open
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        mic.speak()
        assert mic.open
        assert consent(root).kw["variable"].get() is True, "consent box must stay on while recording"
        consent(root).invoke()
        assert not mic.open
        assert "consent" in root.status.lower() and "discarded" in root.status.lower()
        root.fire(hold(root), "<ButtonRelease-1>")
        assert root.control("I confirm").instate(["disabled"])
        root.fire(hold(root), "<ButtonPress-1>")
        assert not mic.open

    run(tmp_path, journey, mic=mic)


def test_unplugged_microphone_updates_indicator_and_status(ui, tmp_path, monkeypatch):
    mic = Mic()
    monkeypatch.setattr(voice, "decode", lambda *_: pytest.fail("failed take was decoded"))

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        mic.speak()
        assert root.status.startswith("Recording")
        with pytest.raises(Mic.CallbackAbort):
            mic.callback(b"\x00\x00", 1, None, "input overflow")
        root.advance(1)
        assert not root.status.startswith("Recording")
        assert "microphone" in root.status.lower() and not mic.open
        root.fire(hold(root), "<ButtonRelease-1>")
        assert "microphone" in root.status.lower()
        assert "check times" not in root.status.lower()

    run(tmp_path, journey, mic=mic)


def test_stream_that_goes_silent_is_closed(ui, tmp_path):
    mic = Mic()

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        mic.speak()
        mic.active = False  # Device removed: PortAudio stops calling back.
        root.advance(1)
        assert not mic.open
        assert "microphone" in root.status.lower()

    run(tmp_path, journey, mic=mic)


def test_model_failure_is_reported_as_model_failure(ui, tmp_path, monkeypatch):
    mic = Mic()

    def broken(model, audio):
        raise RuntimeError("model not loaded")

    monkeypatch.setattr(voice, "decode", broken)

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        mic.speak()
        root.fire(hold(root), "<ButtonRelease-1>")
        assert "model" in root.status.lower()
        assert "check times" not in root.status.lower()
        assert not mic.open
        root.advance(1)

    run(tmp_path, journey, mic=mic)


def test_release_with_no_audio_says_no_audio(ui, tmp_path, monkeypatch):
    mic = Mic()
    monkeypatch.setattr(voice, "decode", lambda *_: pytest.fail("empty take was decoded"))

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        root.fire(hold(root), "<ButtonRelease-1>")
        assert "no audio" in root.status.lower()

    run(tmp_path, journey, mic=mic)


def test_focus_loss_reported_on_a_child_widget_stops_recording(ui, tmp_path):
    mic = Mic()

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        mic.speak()
        root.focus = None  # Another application took focus; ButtonRelease never arrives.
        root.fire(hold(root), "<FocusOut>")
        root.advance(0.1)
        assert not mic.open
        assert not root.status.startswith("Recording")

    run(tmp_path, journey, mic=mic)


def test_focus_moving_inside_the_window_keeps_recording(ui, tmp_path):
    mic = Mic()

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        root.focus = consent(root)
        root.fire(hold(root), "<FocusOut>")
        root.advance(0.1)
        assert mic.open

    run(tmp_path, journey, mic=mic)


def test_held_past_limit_closes_microphone(ui, tmp_path):
    mic = Mic()

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        root.advance(voice.SECONDS - 0.5)
        assert mic.open
        root.advance(1)
        assert not mic.open and not root.status.startswith("Recording")

    run(tmp_path, journey, mic=mic)


def test_sleep_while_held_closes_microphone(ui, tmp_path, monkeypatch):
    mic = Mic()
    monkeypatch.setattr(voice, "decode", lambda *_: pytest.fail("take spanning sleep was decoded"))

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        mic.speak()
        ui.sleep(3600)
        root.advance(0.3)
        assert not mic.open
        assert not root.status.startswith("Recording")

    run(tmp_path, journey, mic=mic)


def test_missing_microphone_gives_status_and_keeps_window_usable(ui, tmp_path):
    mic = Mic(missing=True)

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        assert "microphone unavailable" in root.status.lower()
        root.fire(hold(root), "<ButtonRelease-1>")
        mic.missing = False
        consent(root).kw["variable"].set(True)
        root.fire(hold(root), "<ButtonPress-1>")
        assert mic.open
        root.fire(root, "<Escape>")
        assert not mic.open

    run(tmp_path, journey, mic=mic)


def test_saved_file_holds_only_structured_fields(ui, tmp_path, monkeypatch):
    mic = Mic()
    monkeypatch.setattr(voice, "decode", lambda *_: PHRASE)
    before = set(os.listdir(tempfile.gettempdir()))

    def journey(root):
        consent(root).invoke()
        root.fire(hold(root), "<ButtonPress-1>")
        mic.speak()
        root.fire(hold(root), "<ButtonRelease-1>")
        assert consent(root).kw["variable"].get() is False, "consent covers one take"
        root.control("I confirm").invoke()

    args = run(tmp_path, journey, mic=mic)
    text = args.out.read_text()
    packet = json.loads(text)
    assert packet["intervals"][0]["category"] == "meeting"
    for word in ("until", "zero", "nine"):
        assert word not in text
    assert sorted(p.name for p in tmp_path.iterdir()) == ["day.json"]
    assert set(os.listdir(tempfile.gettempdir())) <= before
