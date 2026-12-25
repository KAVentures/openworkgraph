"""Noticing a call, asking about it, and hearing the other people on macOS and Windows. The sound systems are stand-ins,
except in the tests that say they are real. docs/MEETING_TRANSCRIPTION.md says what was tested with real sound."""
from __future__ import annotations

import json
import sys
import time
from array import array
from types import SimpleNamespace

import pytest

from collector.clipboard.supervise import CallsSupervisor
from collector.meeting import calls, computer_sound
from collector.meeting.audio import RATE, DeviceLost
from collector.meeting.calls import CallEnded, Calls, known


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def world():
    clock, using = Clock(), set()
    return SimpleNamespace(clock=clock, using=using, calls=Calls(lambda: set(using), clock))


def _after(world, seconds):
    world.clock.now += seconds
    return world.calls.started()


def test_a_call_is_asked_about_once_however_long_it_lasts(world):
    assert world.calls.started() is None
    world.using.add("Zoom")
    assert _after(world, 0) is None  # a sound check is not a call
    assert _after(world, 5) == "Zoom"
    assert [_after(world, 2) for _ in range(200)] == [None] * 200


def test_the_next_call_is_asked_about_again_but_a_short_pause_is_the_same_call(world):
    world.using.add("Zoom")
    _after(world, 0), _after(world, 5)
    world.using.clear()
    assert _after(world, 10) is None
    world.using.add("Zoom")
    assert _after(world, 0) is None and _after(world, 10) is None
    world.using.clear()
    assert _after(world, 31) is None
    world.using.add("Zoom")
    assert _after(world, 0) is None and _after(world, 5) == "Zoom"


def test_a_voice_message_is_not_a_call(world):
    world.using.add("WhatsApp")
    _after(world, 0)
    world.using.clear()
    assert _after(world, 4) is None and _after(world, 60) is None


def test_two_apps_at_once_are_one_question(world):
    world.using.update({"Chrome", "Zoom"})
    _after(world, 0)
    assert _after(world, 5) == "Chrome" and _after(world, 2) is None


@pytest.mark.parametrize("name, label", [
    ("Zoom.exe", "Zoom"), ("us.zoom.xos", "Zoom"), ("MSTeams_8wekyb3d8bbwe", "Microsoft Teams"), ("com.microsoft.teams2", "Microsoft Teams"),
    ("msedge.exe", "Microsoft Edge"), ("com.google.Chrome.helper", "Chrome"), ("com.apple.WebKit.GPU", "Safari"), ("firefox.exe", "Firefox"),
    ("python.exe", None), ("com.apple.VoiceMemos", None), ("obs64.exe", None)])
def test_only_meeting_apps_and_browsers_count(name, label):
    assert known(name) == label


def test_a_call_is_over_after_a_while_without_the_microphone_and_says_so_first():
    clock, using = Clock(), {"Zoom"}
    ended = CallEnded("Zoom", lambda: using, clock)
    clock.now += 1000
    assert not ended() and ended.stops_in() is None
    using.clear()
    clock.now += 9
    assert not ended() and ended.stops_in() is None
    clock.now += 6
    assert not ended() and ended.stops_in() == 30
    using.add("Zoom")  # no longer muted
    assert not ended() and ended.stops_in() is None
    using.clear()
    clock.now += 46
    assert ended() and ended.stops_in() == 0


def test_a_person_who_is_only_muted_can_keep_the_transcript_going():
    clock = Clock()
    ended = CallEnded("Firefox", set, clock)
    clock.now += 20
    ended.keep = True
    clock.now += 3600
    assert not ended() and ended.stops_in() is None


class Server:
    def __init__(self, **chosen):
        self.reply = {"transcript": {"enabled": True, "ask_on_calls": True, **chosen}, "recording": True}
        self.asked = []

    def policy(self):
        return self.reply

    def ask_about_call(self, app):
        self.asked.append(app)
        return "asked"


def _run(server, app="Zoom", looks=6):
    clock = Clock()

    def sleep(seconds):
        nonlocal looks
        clock.now, looks = clock.now + seconds, looks - 1
        if not looks:
            server.reply["transcript"]["enabled"] = False

    return calls.run(server, Calls(lambda: {app}, clock), sleep=sleep)


def test_the_window_is_asked_for_once_and_not_while_openworkgraph_is_paused():
    server = Server()
    assert "turned off" in _run(server) and server.asked == ["Zoom"]
    paused = Server()
    paused.reply["recording"] = False
    _run(paused)
    assert paused.asked == []


def test_it_stops_when_the_question_is_turned_off():
    server = Server(ask_on_calls=False)
    assert "turned off" in _run(server) and server.asked == []


@pytest.mark.parametrize("chosen, wanted", [
    ({"enabled": True, "acknowledged": True}, True), ({"enabled": True, "acknowledged": True, "ask_on_calls": False}, False),
    ({"enabled": False, "acknowledged": False, "ask_on_calls": True}, False), ({}, False)])
def test_nothing_looks_for_calls_until_transcripts_are_on(tmp_path, chosen, wanted):
    (tmp_path / "captured_content_policy.json").write_text(json.dumps({"transcript": chosen}))
    assert CallsSupervisor(tmp_path, root=tmp_path, env={}).wanted() is wanted


# --- asking through the server --------------------------------------------------------------------------------

@pytest.fixture
def meeting(tmp_path, monkeypatch):
    from collector.meeting import models, parts
    from server import captured_content as store
    from server import meeting_transcription

    monkeypatch.setattr(store, "_POLICY", tmp_path / "policy.json")
    started = []
    monkeypatch.setattr(meeting_transcription, "missing_part", lambda: "")
    monkeypatch.setattr(meeting_transcription, "status", lambda: {})
    monkeypatch.setattr(meeting_transcription, "_window", None)
    monkeypatch.setattr(meeting_transcription, "_errors", None)
    monkeypatch.setattr(models, "installed", lambda name: tmp_path if name == "swedish" else None)
    monkeypatch.setattr(parts, "ready", lambda: True)
    monkeypatch.setattr(meeting_transcription.subprocess, "Popen",
                        lambda command, **_options: started.append(command) or SimpleNamespace(poll=lambda: None))
    monkeypatch.delenv("WORKFLOW_OBSERVER_MODE", raising=False)
    return SimpleNamespace(ask=meeting_transcription.ask_about_call, store=store, started=started, models=models, monkeypatch=monkeypatch)


def _turn_on(meeting, **more):
    meeting.store._POLICY.write_text(json.dumps({"transcript": {"enabled": True, "acknowledged": True, **more}}), encoding="utf-8")


def test_a_call_opens_the_window_with_the_installed_model_and_only_once(meeting):
    _turn_on(meeting)
    meeting.ask("Zoom", 8787)
    meeting.ask("Slack", 8787)
    [command] = meeting.started
    assert command[command.index("--call") + 1] == "Zoom" and command[command.index("--model") + 1] == "swedish"


def test_nothing_opens_when_it_is_off_has_no_model_or_names_an_unknown_app(meeting):
    with pytest.raises(meeting.store.Declined):
        meeting.ask("Zoom", 8787)  # transcripts are off
    _turn_on(meeting, ask_on_calls=False)
    with pytest.raises(meeting.store.Declined):
        meeting.ask("Zoom", 8787)
    _turn_on(meeting)
    for app in ("Notes", "", None, "--microphone"):
        with pytest.raises(ValueError):
            meeting.ask(app, 8787)
    meeting.monkeypatch.setattr(meeting.models, "installed", lambda name: None)
    with pytest.raises(meeting.store.Declined) as refused:
        meeting.ask("Zoom", 8787)
    assert refused.value.reason == "no_model" and not meeting.started


def test_asking_is_on_with_transcripts_and_can_be_turned_off(meeting):
    assert meeting.store.get_policy()["transcript"]["enabled"] is False
    _turn_on(meeting)
    assert meeting.store.get_policy()["transcript"]["ask_on_calls"] is True
    assert "ask_on_calls" not in meeting.store.get_policy()["clipboard"]
    _turn_on(meeting, ask_on_calls=False)
    assert meeting.store.get_policy()["transcript"]["ask_on_calls"] is False


# --- the computer's sound -------------------------------------------------------------------------------------

def _seconds(source):
    return len(source.buffer.take()) / 2 / RATE


def test_silence_fills_the_time_in_which_the_system_sends_nothing(monkeypatch):
    now = [50.0]
    monkeypatch.setattr(computer_sound, "time", SimpleNamespace(monotonic=lambda: now[0]))
    source = computer_sound._Steady()
    source._begin()
    now[0] += 10
    source._fill()
    assert _seconds(source) == pytest.approx(9.5)
    source._add(b"\1\0" * RATE * 5)  # late sound counts for the time that was filled
    now[0] += 5
    source._fill()
    assert _seconds(source) == pytest.approx(5)


def _switching(monkeypatch, listens, limit):
    """Run the Windows source with a stand-in clock. ``listens``: how long each try hears something before it fails."""
    clock, source, ready, stop = Clock(), computer_sound.WindowsSound(), computer_sound.threading.Event(), computer_sound.threading.Event()
    tries = iter(listens)

    def listen(_stop, ready):
        heard = next(tries, None)
        if heard is None:
            stop.set()
            return
        if heard:
            ready.set()
            clock.now += heard
            source._heard_at = clock()
        raise OSError("the output is gone")

    monkeypatch.setattr(computer_sound, "time", SimpleNamespace(monotonic=clock))
    monkeypatch.setattr(computer_sound.ctypes, "WinDLL", lambda _name: SimpleNamespace(CoInitializeEx=lambda *_: 0, CoUninitialize=lambda: 0), raising=False)
    monkeypatch.setattr(stop, "wait", lambda seconds: setattr(clock, "now", clock.now + seconds))
    monkeypatch.setattr(source, "_listen", listen)
    source._run(stop, ready)
    assert stop.is_set() is limit


def test_windows_survives_several_changes_of_headset_in_one_meeting(monkeypatch):
    _switching(monkeypatch, [600, 0, 0, 900, 0, 0, 900], limit=True)


def test_windows_gives_up_when_no_output_comes_back(monkeypatch):
    _switching(monkeypatch, [600] + [0] * 100, limit=False)


class Kit:
    """ScreenCaptureKit, CoreMedia and Quartz as far as the Mac source uses them."""

    SCStreamOutputTypeAudio = 1

    def __init__(self, allowed=True, start_error=None):
        self.allowed, self.asked, self.settings, self.stopped, self.outputs, kit = allowed, 0, {}, 0, [], self

        class Settings:
            def __getattr__(self, name):
                return lambda value: kit.settings.__setitem__(name, value)

        class Stream:
            def initWithFilter_configuration_delegate_(self, _filter, _settings, _listener):
                return self

            def addStreamOutput_type_sampleHandlerQueue_error_(self, listener, kind, _queue, _error):
                kit.outputs.append((listener, kind))
                return True, None

            def startCaptureWithCompletionHandler_(self, done):
                done(start_error)

            def stopCaptureWithCompletionHandler_(self, done):
                kit.stopped += 1
                done(None)

        def make(thing):
            return SimpleNamespace(alloc=lambda: SimpleNamespace(init=thing, initWithDisplay_excludingWindows_=lambda *_: object(),
                                                                 initWithFilter_configuration_delegate_=lambda *_: thing()))

        self.SCStreamConfiguration, self.SCContentFilter, self.SCStream = make(Settings), make(object), make(Stream)
        content = SimpleNamespace(displays=lambda: ["screen"])
        self.SCShareableContent = SimpleNamespace(
            getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_=lambda _a, _b, done: done(content, None))

    def CGPreflightScreenCaptureAccess(self):
        return self.allowed

    def CGRequestScreenCaptureAccess(self):
        self.asked += 1

    CMTimeMake = staticmethod(lambda value, scale: (value, scale))
    CMSampleBufferGetDataBuffer = staticmethod(lambda sample: sample)
    CMBlockBufferGetDataLength = staticmethod(len)
    CMBlockBufferCopyDataBytes = staticmethod(lambda block, start, length, _none: (0, block[start:start + length]))


@pytest.fixture
def mac(monkeypatch):
    def put(**how):
        kit = Kit(**how)
        for name in ("ScreenCaptureKit", "CoreMedia", "Quartz"):
            monkeypatch.setitem(sys.modules, name, kit)
        monkeypatch.setattr(computer_sound, "_listener", lambda: SimpleNamespace(owner=None))
        return kit, computer_sound.MacSound()

    return put


def test_the_mac_source_takes_sound_only_and_drops_what_comes_after_closing(mac):
    kit, source = mac()
    source.open()
    [(listener, kind)] = kit.outputs
    assert kind == 1 and kit.settings["setSampleRate_"] == RATE and kit.settings["setChannelCount_"] == 1
    listener.owner.receive(array("f", [0, 0.5, -1, 2]).tobytes())
    assert array("h", bytes(source.buffer.take()[:8])).tolist() == [0, 16383, -32767, 32767]
    assert source.working()
    source.close()
    assert kit.stopped == 1 and listener.owner is None and not source.working()


def test_unreadable_sound_ends_the_source_instead_of_the_program(mac):
    kit, source = mac()
    source.open()
    kit.outputs[0][0].owner.receive(b"abc")  # not whole numbers
    assert not source.working()


def test_the_mac_source_says_which_permission_is_missing(mac):
    kit, source = mac(allowed=False)
    with pytest.raises(DeviceLost, match="Screen & System Audio Recording"):
        source.open()
    assert kit.asked == 1 and not kit.outputs


def test_the_mac_source_does_not_go_on_when_capture_fails_or_is_ended(mac):
    kit, source = mac(start_error="refused")
    with pytest.raises(DeviceLost):
        source.open()
    assert not source.working()
    kit, source = mac()
    source.open()
    source.ended = True  # the person pressed "Stop sharing" in the menu bar
    assert not source.working()


@pytest.mark.skipif(sys.platform != "darwin", reason="real macOS")
def test_real_macos_lists_the_programs_that_use_the_microphone():
    try:
        assert calls.on_microphone() <= set(calls.APPS.values())
    except calls.Unsupported:
        pytest.skip("older than macOS 14.2")


@pytest.mark.skipif(sys.platform != "darwin", reason="real macOS")
def test_real_macos_makes_the_listener_and_asks_for_permission_or_opens(monkeypatch):
    listener = computer_sound._listener()
    assert listener.respondsToSelector_("stream:didOutputSampleBuffer:ofType:")
    import Quartz
    monkeypatch.setattr(Quartz, "CGRequestScreenCaptureAccess", lambda: False, raising=False)  # no dialog on a build machine
    [source] = computer_sound.find()
    try:
        source.open()
    except DeviceLost as exc:
        pytest.skip(f"this computer gives no sound: {exc}")
    received, add = [], source._add
    source._add = lambda sound: received.append(len(sound)) or add(sound)
    time.sleep(3)
    assert source.working() and _seconds(source) > 2
    source.close()
    print("received from macOS:", sum(received), "bytes")


@pytest.mark.skipif(sys.platform != "win32", reason="real Windows")
def test_real_windows_reads_its_microphone_list():
    import winreg
    place = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone\NonPackaged\C:#OWG test#python.exe"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, place) as key:
        winreg.SetValueEx(key, "LastUsedTimeStart", 0, winreg.REG_QWORD, 1)
        winreg.SetValueEx(key, "LastUsedTimeStop", 0, winreg.REG_QWORD, 0)
        try:
            assert "python.exe" in calls._windows()
            winreg.SetValueEx(key, "LastUsedTimeStop", 0, winreg.REG_QWORD, 2)
            assert "python.exe" not in calls._windows()
        finally:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, place)


@pytest.mark.skipif(sys.platform != "win32", reason="real Windows")
def test_real_windows_opens_what_the_computer_plays():
    found = computer_sound.find()
    if not found:
        pytest.skip("this computer has no sound output")
    source = found[0]
    source.open()
    time.sleep(2)
    assert source.working() and _seconds(source) > 1
    source.close()
    assert not source.working()
