"""The clipboard add-on: marks before content, only while allowed, and never part of the base product.

X11 is tested with a real X server and a real clipboard owner. The macOS and Windows classes are tested
with stand-ins for the system clipboard.
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from addons.clipboard import systems, watch
from addons.clipboard.client import Client, ServerGone

ROOT = Path(__file__).resolve().parents[1]
NOTES = SimpleNamespace(app="Notes", title="Launch plan")
ON = {"clipboard": {"enabled": True}, "recording": True, "limits": {"clipboard": 20_000}}


class FakeClipboard:
    def __init__(self, *copies):
        self.copies, self.count, self.reads = list(copies), 0, 0

    def next(self):
        if self.count < len(self.copies):
            self.count += 1

    def token(self):
        return self.count

    def refusal(self):
        mark = self.copies[self.count - 1][0]
        if mark == "broken":
            raise RuntimeError
        return mark

    def text(self):
        self.reads += 1
        return self.copies[self.count - 1][1]


class FakeClient:
    def __init__(self, *policies):
        self.policies, self.saved = list(policies) or [ON], []

    def policy(self):
        if self.policies[0] is None:
            raise ServerGone("gone")
        return self.policies.pop(0) if len(self.policies) > 1 else self.policies[0]

    def save(self, item):
        self.saved.append(item)
        return "saved"


def watch_copies(clipboard, client, windows=None, ticks=8):
    """Run the loop with one new copy per tick, then end it as if the server had stopped."""
    lines, seconds, windows = [], [0.0], list(windows or [NOTES])

    def sleep(_):
        seconds[0] += 1.0
        clipboard.next()
        if seconds[0] > ticks:
            client.policies = [None]

    with pytest.raises(ServerGone):
        watch.run(clipboard, client, lambda: windows.pop(0) if len(windows) > 1 else windows[0],
                  report=lines.append, sleep=sleep, clock=lambda: seconds[0])
    return lines


def test_a_plain_copy_is_sent_with_its_source():
    client = FakeClient()
    lines = watch_copies(FakeClipboard((None, "green room")), client)
    [item] = client.saved
    assert (item["kind"], item["text"], item["source_app"], item["source_title"]) == (
        "clipboard", "green room", "Notes", "Launch plan")
    assert item["started_at"].endswith("+00:00")
    assert "Copy 1 saved" in lines and "green room" not in " ".join(lines)


@pytest.mark.parametrize("mark", ["marked_private", "not_text", "other_device", "broken"])
def test_a_refused_copy_is_never_read(mark):
    clipboard, client = FakeClipboard((mark, "secret")), FakeClient()
    watch_copies(clipboard, client)
    assert clipboard.reads == 0 and client.saved == []


@pytest.mark.parametrize("windows", [
    [SimpleNamespace(app="Unknown", title="")], [SimpleNamespace(app="Notes", title="")],
    [NOTES, NOTES, SimpleNamespace(app="Vault", title="Logins"), NOTES]])
def test_an_unsure_source_is_never_read(windows):
    clipboard, client = FakeClipboard((None, "text")), FakeClient()
    watch_copies(clipboard, client, windows)
    assert clipboard.reads == 0 and client.saved == []


def test_a_newer_copy_during_the_read_is_dropped():
    clipboard = FakeClipboard((None, "first"), ("marked_private", "secret"))
    clipboard.count = 1
    original = clipboard.text
    clipboard.text = lambda: (original(), clipboard.next())[0]
    assert watch.read_copy(clipboard, 1, lambda: True) == ("changed", "")


def test_long_text_is_refused_not_cut():
    client = FakeClient()
    watch_copies(FakeClipboard((None, "x" * 20_001)), client)
    assert client.saved == []


def test_it_stops_when_turned_off_and_reads_nothing_while_paused():
    clipboard = FakeClipboard((None, "text"))
    assert "off" in watch.run(clipboard, FakeClient({"clipboard": {"enabled": False}, "recording": True}),
                              lambda: NOTES, report=lambda _: None)
    paused = FakeClient({**ON, "recording": False})
    lines = watch_copies(clipboard, paused)
    assert clipboard.reads == 0 and paused.saved == [] and "paused" in lines[0]


def test_a_copy_made_during_a_pause_is_not_read_after_it():
    clipboard = FakeClipboard((None, "made while paused"))
    client = FakeClient({**ON, "recording": False}, {**ON, "recording": False}, {**ON, "recording": False}, ON)
    watch_copies(clipboard, client, ticks=12)
    assert clipboard.reads == 0 and client.saved == []


def test_turned_off_between_the_copy_and_the_read():
    clipboard = FakeClipboard((None, "text"))
    clipboard.count = 1
    assert watch.read_copy(clipboard, 1, lambda: False) == ("off", "") and clipboard.reads == 0


@pytest.mark.parametrize("url", ["http://example.com:8787", "https://127.0.0.1:8787", "http://127.0.0.1.evil.test",
                                 "http://127.0.0.1@evil.test"])
def test_it_only_talks_to_this_computer(url, tmp_path):
    with pytest.raises(ValueError):
        Client(url, tmp_path)


def board(*types, text="hello"):
    reads = []
    return reads, SimpleNamespace(changeCount=lambda: 3, types=lambda: list(types),
                                  stringForType_=lambda name: (reads.append(name), text)[1])


@pytest.mark.parametrize("types, expected", [
    (["public.utf8-plain-text"], None),
    (["public.utf8-plain-text", "org.nspasteboard.ConcealedType"], "marked_private"),
    (["public.utf8-plain-text", "org.nspasteboard.TransientType"], "marked_private"),
    (["public.utf8-plain-text", "org.nspasteboard.AutoGeneratedType"], "marked_private"),
    (["public.utf8-plain-text", "com.apple.is-remote-clipboard"], "other_device"),
    (["public.utf8-plain-text", "public.file-url"], "not_text"), (["public.png"], "not_text")])
def test_mac_marks_with_a_stand_in(types, expected):
    reads, fake = board(*types)
    result = watch.read_copy(systems.MacClipboard(fake), 3, lambda: True)
    assert result == (("ready", "hello") if expected is None else (expected, ""))
    assert len(reads) == (expected is None)


def test_mac_marks_that_cannot_be_read():
    reads, fake = board("public.utf8-plain-text")
    fake.types = lambda: None
    assert watch.read_copy(systems.MacClipboard(fake), 3, lambda: True)[0] == "unreadable_flags" and not reads


class FakeWindows:
    def __init__(self, busy=False, **formats):
        self.names, self.busy, self.open, self.read = {}, busy, False, []
        self.formats = {13: "hello", **{self.RegisterClipboardFormat(k): v for k, v in formats.items()}}

    def RegisterClipboardFormat(self, name):
        return self.names.setdefault(name, 0xC000 + len(self.names))

    def GetClipboardSequenceNumber(self):
        return 3

    def OpenClipboard(self):
        if self.busy:
            raise OSError
        self.open = True

    def CloseClipboard(self):
        self.open = False

    def IsClipboardFormatAvailable(self, number):
        return number in self.formats

    def GetClipboardData(self, number):
        assert self.open
        self.read.append(number)
        return self.formats[number]


@pytest.mark.parametrize("formats, expected", [
    ({}, "ready"), ({"CanIncludeInClipboardHistory": b"\1\0\0\0"}, "ready"),
    ({"ExcludeClipboardContentFromMonitorProcessing": b""}, "marked_private"),
    ({"CanIncludeInClipboardHistory": b"\0\0\0\0"}, "marked_private"),
    ({"CanUploadToCloudClipboard": b"\0\0\0\0"}, "marked_private"),
    ({"CanUploadToCloudClipboard": None}, "unreadable_flags"), ({"busy": True}, "unreadable_flags")])
def test_windows_marks_with_a_stand_in(formats, expected):
    fake = FakeWindows(**formats)
    assert watch.read_copy(systems.WindowsClipboard(fake), 3, lambda: True)[0] == expected
    assert (13 in fake.read) == (expected == "ready") and not fake.open


def test_wayland_is_refused_plainly(monkeypatch):
    if sys.platform != "linux":
        pytest.skip("Linux only")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    with pytest.raises(systems.Unsupported, match="Wayland"):
        systems.open_clipboard()


def test_the_base_product_never_imports_or_starts_an_addon():
    for folder in ("server", "collector", "connector", "mcp_server", "shared", "gateway", "apps", "platform",
                   "integrations"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in {".py", ".sh", ".ps1", ".bat", ".command", ".swift", ".js", ".toml"}:
                source = path.read_text(encoding="utf-8", errors="replace")
                assert not re.search(r"(from|import)\s+addons\b|addons[./\\]clipboard|-m\s+addons", source), path


# --- real X11 ------------------------------------------------------------------------------------------------

real_x11 = pytest.mark.skipif(sys.platform != "linux" or not shutil.which("Xvfb"), reason="needs Xvfb")


class Lines:
    """Reads a program's output without blocking the test forever."""

    def __init__(self, process):
        self.all, self._queue = [], queue.Queue()
        threading.Thread(target=lambda: [self._queue.put(line.strip()) for line in process.stdout],
                         daemon=True).start()

    def until(self, wanted, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                self.all.append(self._queue.get(timeout=0.1))
            except queue.Empty:
                continue
            if wanted in self.all[-1]:
                return self.all[-1]
        raise AssertionError(f"{wanted!r} not in {self.all}")


@pytest.fixture()
def desktop(monkeypatch):
    read, write = os.pipe()
    server = subprocess.Popen(["Xvfb", "-displayfd", str(write), "-screen", "0", "320x240x24", "-nolisten", "tcp"],
                              pass_fds=[write], stderr=subprocess.DEVNULL)
    os.close(write)
    with os.fdopen(read) as pipe:
        display = ":" + pipe.readline().strip()
    for name in ("WAYLAND_DISPLAY", "XDG_SESSION_TYPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DISPLAY", display)
    owner = subprocess.Popen([sys.executable, str(ROOT / "tests" / "x11_clipboard_owner.py")], text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    lines = Lines(owner)
    lines.until("ready")

    def copy(text, *extra, **more):
        """Make a copy. Returns the formats that were asked for since the copy before it."""
        owner.stdin.write(json.dumps({"text": text, "targets": ["TARGETS", "UTF8_STRING", *extra], **more}) + "\n")
        owner.stdin.flush()
        lines.until("copied")
        asked = [line.split()[1] for line in lines.all if line.startswith("asked")]
        lines.all.clear()
        return asked

    yield SimpleNamespace(copy=copy)
    for process in (owner, server):
        process.kill()
        process.wait()


@real_x11
def test_real_clipboard_marks_are_read_before_any_text(desktop):
    clipboard = systems.X11Clipboard()
    first = clipboard.token()
    desktop.copy("green room åäö")
    token = clipboard.token()
    assert token != first and clipboard.token() == token
    assert watch.read_copy(clipboard, token, lambda: True) == ("ready", "green room åäö")
    assert desktop.copy("hunter2", "x-kde-passwordManagerHint") == ["TARGETS", "UTF8_STRING"]
    assert clipboard.token() != token
    assert watch.read_copy(clipboard, clipboard.token(), lambda: True) == ("marked_private", "")
    assert desktop.copy("a file", "text/uri-list") == ["TARGETS"]  # the marked text was never asked for
    assert watch.read_copy(clipboard, clipboard.token(), lambda: True) == ("not_text", "")
    assert desktop.copy("x" * 210_000) == ["TARGETS"]
    assert watch.read_copy(clipboard, clipboard.token(), lambda: True) == ("too_long", "")
    desktop.copy("no answer", silent=True)
    assert watch.read_copy(clipboard, clipboard.token(), lambda: True) == ("unreadable_flags", "")
    assert desktop.copy("end") == ["TARGETS"]


@real_x11
@pytest.mark.skipif(not shutil.which("xdotool"), reason="needs xdotool to read the active window")
def test_the_real_addon_with_the_real_server(desktop, tmp_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"), "PYTHONUNBUFFERED": "1",
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"), "WORKFLOW_OBSERVER_API": f"http://127.0.0.1:{port}"}
    code = ("import uvicorn; from server.secure_app import app; from server import local_auth;"
            "local_auth.ensure_api_token(); print('session', local_auth.create_dashboard_session(), flush=True);"
            f"uvicorn.run(app, port={port}, log_level='info')")
    server = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
    addon = None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path, body=None):
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={
            "Authorization": f"OWG-Session {session}", "Content-Type": "application/json"},
            data=None if body is None else json.dumps(body).encode())
        return json.loads(opener.open(request, timeout=20).read())

    try:
        output = Lines(server)
        session = output.until("session", 60).split()[1]
        output.until("Uvicorn running", 60)
        call("/v1/captured-content/policy", {"clipboard": {"enabled": True, "acknowledged": True}})
        desktop.copy("copied before the start")
        addon = subprocess.Popen([sys.executable, "-m", "addons.clipboard"], cwd=ROOT, env=env, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        said = Lines(addon)
        said.until("Watching")
        assert desktop.copy("the zebracorn meeting is in the green room") == []  # nothing from before the start
        said.until("Copy 1 saved")
        desktop.copy("zebracorn-password", "x-kde-passwordManagerHint")
        said.until("Copy 2 skipped: marked as private")
        assert desktop.copy("password", "x-kde-passwordManagerHint") == ["TARGETS"]
        said.until("Copy 3 skipped: marked as private")
        [item] = call("/v1/captured-content")["items"]
        assert item["text"] == "the zebracorn meeting is in the green room"
        assert item["source_title"] == "Launch plan" and item["source_app"]
        call("/v1/captured-content/policy", {"clipboard": {"enabled": False}})
        said.until("add-on stopped: Saving copied text is off")
        assert addon.wait(10) == 0
        assert "zebracorn" not in " ".join(said.all + output.all)
        assert not any(b"zebracorn" in path.read_bytes() for path in tmp_path.rglob("*") if path.is_file())
        call("/v1/captured-content/policy", {"clipboard": {"enabled": True, "acknowledged": True}})
        addon = subprocess.Popen([sys.executable, "-m", "addons.clipboard"], cwd=ROOT, env=env, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        said = Lines(addon)
        said.until("Watching")
        server.kill()
        said.until("add-on stopped: OpenWorkGraph is not running")
    finally:
        for process in (server, addon):
            if process is not None:
                process.kill()
                process.wait()
