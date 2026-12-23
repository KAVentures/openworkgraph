"""Copied text and meetings are part of the app: installed everywhere, off by default, driven by the Privacy switches."""
import json
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from collector.clipboard.supervise import UNSUPPORTED, ClipboardSupervisor, write_status

ROOT = Path(__file__).resolve().parents[1]


class Process:
    def __init__(self):
        self.code, self.terminated = None, False

    def poll(self):
        return self.code

    def terminate(self):
        self.code, self.terminated = -15, True

    def wait(self, timeout=None):
        return self.code


@pytest.fixture
def world(tmp_path):
    class World:
        now, started, data = 0.0, [], tmp_path

        def policy(self, enabled, acknowledged=True):
            (tmp_path / "captured_content_policy.json").write_text(
                json.dumps({"clipboard": {"enabled": enabled, "acknowledged": acknowledged}}))

        def tick(self, seconds=2.0):
            self.now += seconds
            self.supervisor.tick()

        def status(self):
            return json.loads(self.supervisor.status_path.read_text())["state"]

    found = World()
    found.started = []

    def popen(command, **_kwargs):
        assert command[1:3] == ["-m", "collector.clipboard"]
        found.started.append(Process())
        return found.started[-1]

    found.supervisor = ClipboardSupervisor(tmp_path, root=ROOT, env={}, clock=lambda: found.now, popen=popen)
    return found


def test_the_clipboard_process_follows_the_switch(world):
    world.tick()
    world.policy(True, acknowledged=False)
    world.tick()
    assert world.started == []
    world.policy(True)
    world.tick()
    world.tick()
    assert len(world.started) == 1
    world.policy(False)
    world.tick()
    assert world.started[0].terminated and not world.supervisor.status_path.exists()


def test_a_crash_is_shown_and_retried_ever_more_slowly(world):
    world.policy(True)
    world.tick()
    world.started[0].code = 1
    world.tick()
    assert world.status() == "failed" and len(world.started) == 1
    world.tick(5)
    assert len(world.started) == 2
    world.started[1].code = 1
    world.tick()
    world.tick(5)
    assert len(world.started) == 2
    world.tick(10)
    assert len(world.started) == 3


def test_an_unsupported_computer_is_not_tried_again_until_the_switch_is_used(world):
    world.policy(True)
    world.tick()
    write_status(world.supervisor.status_path, "unsupported", "Wayland")
    world.started[0].code = UNSUPPORTED
    for _ in range(5):
        world.tick(60)
    assert len(world.started) == 1 and world.status() == "unsupported"
    world.policy(False)
    world.tick()
    world.policy(True)
    world.tick()
    assert len(world.started) == 2


def test_a_process_that_cannot_start_never_stops_recording(tmp_path):
    def popen(*_args, **_kwargs):
        raise OSError

    (tmp_path / "captured_content_policy.json").write_text('{"clipboard": {"enabled": true, "acknowledged": true}}')
    supervisor = ClipboardSupervisor(tmp_path, root=ROOT, env={}, popen=popen)
    supervisor.tick()
    assert json.loads(supervisor.status_path.read_text())["state"] == "failed"


@pytest.fixture
def meeting(tmp_path, monkeypatch):
    from collector.meeting import parts
    from server import captured_content, meeting_transcription
    monkeypatch.setattr(captured_content, "_DB", tmp_path / "c.db")
    monkeypatch.setattr(captured_content, "_POLICY", tmp_path / "p.json")
    monkeypatch.setenv("OWG_MEETING_MODELS", str(tmp_path / "models"))
    monkeypatch.delenv("WORKFLOW_OBSERVER_MODE", raising=False)
    monkeypatch.setattr(meeting_transcription, "_window", None)
    monkeypatch.setattr(meeting_transcription, "_download", {})
    monkeypatch.setattr(meeting_transcription, "missing_part", lambda: "")
    monkeypatch.setattr(parts, "built_in", lambda: True)
    allow = {"enabled": True, "ai_read_enabled": False, "retention_hours": 1, "acknowledged": True}
    meeting_transcription.turn_on = lambda: (tmp_path / "p.json").write_text(json.dumps({"transcript": allow}))
    yield meeting_transcription
    del meeting_transcription.turn_on


def test_a_meeting_needs_the_switch_live_mode_and_a_model(meeting, monkeypatch):
    def reason(call, *args):
        with pytest.raises(PermissionError) as refused:
            call(*args)
        return refused.value.reason

    assert reason(meeting.open_window, "small", 1) == "disabled"
    assert reason(meeting.start_download, "small") == "disabled"
    meeting.turn_on()
    assert reason(meeting.open_window, "small", 1) == "no_model"
    monkeypatch.setenv("WORKFLOW_OBSERVER_MODE", "demo")
    assert reason(meeting.open_window, "small", 1) == "demo"
    with pytest.raises(ValueError):
        meeting.open_window("../small", 1)


def test_the_download_reports_progress_and_failure(meeting, monkeypatch):
    from collector.meeting import models
    meeting.turn_on()
    go = threading.Event()

    def download(name, *, progress):
        progress(5, 10)
        assert go.wait(10)
        raise models.ModelError("model.bin did not match")

    monkeypatch.setattr(models, "download", download)
    meeting.start_download("base")
    again = meeting.start_download("small")  # one at a time
    assert again["download"]["name"] == "base" and again["download"]["running"]
    go.set()
    next(thread for thread in threading.enumerate() if thread.name == "owg-speech-model").join(10)
    assert meeting.status()["download"]["error"] == "model.bin did not match"


def test_the_first_download_brings_speech_recognition_too(meeting, monkeypatch):
    from collector.meeting import models, parts
    meeting.turn_on()
    there, order = set(), []
    monkeypatch.setattr(parts, "built_in", lambda: False)
    monkeypatch.setattr(parts, "installed", lambda: ROOT if "parts" in there else None)
    monkeypatch.setattr(parts, "files", lambda: [{"bytes": 60_000_000}])
    monkeypatch.setattr(models, "installed", lambda name: ROOT if name in there else None)

    def fetch(name, size):
        def run(*_args, progress):
            progress(size, size)
            order.append((name, meeting._download["done"], meeting._download["total"]))
            there.add(name)
        return run

    size = models.MODELS["base"].size
    monkeypatch.setattr(parts, "download", fetch("parts", 60_000_000))
    monkeypatch.setattr(models, "download", fetch("base", size))
    base = next(item for item in meeting.status()["models"] if item["name"] == "base")
    assert base["megabytes"] == round((size + 60_000_000) / 1e6) and "pypi.org" in base["source"]
    meeting.start_download("base")
    for thread in threading.enumerate():
        if thread.name == "owg-speech-model":
            thread.join(10)
    assert order == [("parts", 60_000_000, size + 60_000_000), ("base", size + 60_000_000, size + 60_000_000)]
    base = next(item for item in meeting.status()["models"] if item["name"] == "base")
    assert base["installed"] and "pypi.org" not in base["source"]
    there.remove("parts")  # an update that needs newer parts keeps the model
    base = next(item for item in meeting.status()["models"] if item["name"] == "base")
    assert not base["installed"] and base["megabytes"] == 60
    with pytest.raises(PermissionError):
        meeting.open_window("base", 1)


def test_one_window_at_a_time_and_its_own_reason_when_it_fails(meeting, monkeypatch):
    from collector.meeting import models
    meeting.turn_on()
    monkeypatch.setattr(models, "installed", lambda _name: ROOT)
    monkeypatch.setenv("WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP", "secret")
    real, commands = subprocess.Popen, []

    def popen(command, **kwargs):
        assert "WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP" not in kwargs["env"]
        commands.append(command)
        return real([sys.executable, "-c", "import sys; sys.stdin.read(); sys.exit('x: error: No window could be opened.')"],
                    stderr=kwargs["stderr"], stdin=subprocess.PIPE)

    monkeypatch.setattr(meeting.subprocess, "Popen", popen)
    assert meeting.open_window("small", 8787)["window_open"]
    meeting.open_window("small", 8787)
    assert len(commands) == 1 and commands[0][-1] == "http://127.0.0.1:8787"
    meeting._window.stdin.close()
    meeting._window.wait(20)
    assert meeting.status()["problem"] == "No window could be opened."


def test_no_installer_or_hosted_service_includes_speech_recognition():
    def text(path):
        return (ROOT / path).read_text(encoding="utf-8")

    config = text("pyproject.toml")
    assert "faster-whisper" in config.split("desktop = [", 1)[1].split("]", 1)[0]
    assert "faster-whisper" not in config.split("\ndependencies = [", 1)[1].split("\n]", 1)[0]
    for path in ("scripts/build_macos_app_bundle.sh", "scripts/embed_windows_runtime.ps1",
                 *(f"platform/distribution/launchers/START_ON_{name}" for name in ("MAC.command", "WINDOWS.ps1", "LINUX.sh"))):
        assert "desktop]" not in text(path), path
    for path in ("Dockerfile.vercel", "platform/deploy/Dockerfile.gateway", "platform/deploy/Dockerfile.chatgpt-plugin"):
        assert "desktop" not in re.findall(r"\.\[(.*?)\]", text(path)), path
    assert "NSMicrophoneUsageDescription" in text("scripts/build_macos_app_bundle.sh")
    assert "com.apple.security.device.audio-input" in text("scripts/build_macos_signed_pkg.sh")
    assert "com.apple.security.cs.disable-library-validation" in text("scripts/build_macos_signed_pkg.sh")
