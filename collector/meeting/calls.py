"""python -m collector.meeting.calls: notices that a call starts and asks whether to transcribe it.

Started by the app while meeting transcripts and "Ask me when a call starts" are on in Privacy. It asks the system one thing: which
apps use the microphone now. It never opens the microphone, hears nothing and saves nothing. When a known meeting app or
browser begins to use it, OpenWorkGraph opens the meeting window, and nothing is transcribed unless the person agrees there.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from collector.clipboard.client import Client, ServerGone
from collector.clipboard.supervise import UNSUPPORTED, write_status
from collector.clipboard.systems import Unsupported, wait

ROOT = Path(__file__).resolve().parents[2]
LOOK_SECONDS = 2.0
STARTED_SECONDS = 5.0   # shorter use is a sound check or a voice message
ENDED_SECONDS = 30.0    # a pause this long, and the next use is a new call
WARN_SECONDS, LEFT_SECONDS = 10.0, 45.0  # without the microphone: the window says that it will stop, and stops
# What an app's program, package or bundle name holds, in lower case, and the name to show.
APPS = {
    "zoom": "Zoom", "teams": "Microsoft Teams", "webex": "Webex", "ciscocollab": "Webex", "slack": "Slack", "discord": "Discord", "skype": "Skype",
    "facetime": "FaceTime", "whatsapp": "WhatsApp", "ringcentral": "RingCentral", "gotomeeting": "GoTo", "jitsi": "Jitsi",
    "chrome": "Chrome", "chromium": "Chromium", "msedge": "Microsoft Edge", "microsoft.edgemac": "Microsoft Edge", "firefox": "Firefox",
    "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi", "company.thebrowser": "Arc", "apple.webkit": "Safari", "safari": "Safari",
}


def known(name: str) -> str | None:
    name = name.lower()
    return next((label for part, label in APPS.items() if part in name), None)


def on_microphone() -> set[str]:
    """The meeting apps and browsers that use a microphone now."""
    return {label for name in names_on_microphone() if (label := known(name))}


def names_on_microphone() -> list[str]:
    """Every program that uses a microphone now, by the system's own name for it."""
    return _windows() if sys.platform == "win32" else _mac() if sys.platform == "darwin" else _linux()


def _linux() -> list[str]:
    if not shutil.which("pactl"):
        raise Unsupported("Noticing calls needs PulseAudio or PipeWire with pactl.")
    try:
        found = subprocess.run(["pactl", "-f", "json", "list", "source-outputs"], capture_output=True, timeout=5, check=True).stdout
        return [" ".join(str(one.get("properties", {}).get(key, "")) for key in ("application.process.binary", "application.name"))
                for one in json.loads(found or b"[]") if not one.get("corked")]
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return []


def _windows() -> list[str]:
    """Windows notes when each app began and stopped using the microphone: the list under Privacy, Microphone."""
    import winreg

    import psutil
    place = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"

    def using(path: str) -> list[str]:
        names = []
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                for index in range(winreg.QueryInfoKey(key)[0]):
                    name = winreg.EnumKey(key, index)
                    try:
                        with winreg.OpenKey(key, name) as app:
                            if winreg.QueryValueEx(app, "LastUsedTimeStart")[0] and not winreg.QueryValueEx(app, "LastUsedTimeStop")[0]:
                                names.append(name)
                    except OSError:
                        continue  # never used it
        except OSError:
            pass
        return names

    programs = [name.rsplit("#", 1)[-1] for name in using(place + r"\NonPackaged")]
    if programs:  # an app that crashed stays in the list as if it still listened
        running = {(process.info["name"] or "").lower() for process in psutil.process_iter(["name"])}
        programs = [name for name in programs if name.lower() in running]
    return programs + using(place)


class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


def _mac() -> list[str]:
    """Core Audio's list of the programs that use sound, each with whether it records. Needs macOS 14.2, and no permission."""
    audio = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    core = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")

    def ask(thing: int, what: bytes, kind, count: int = 1):
        where = _Address(int.from_bytes(what, "big"), int.from_bytes(b"glob", "big"), 0)
        values = (kind * count)()
        size = ctypes.c_uint32(ctypes.sizeof(values))
        status = audio.AudioObjectGetPropertyData(ctypes.c_uint32(thing), ctypes.byref(where), ctypes.c_uint32(0), None,
                                                  ctypes.byref(size), ctypes.byref(values))
        return values[:size.value // ctypes.sizeof(kind)] if status == 0 else None

    programs = ask(1, b"prs#", ctypes.c_uint32, 4096)
    if programs is None:
        raise Unsupported("Noticing calls needs macOS 14.2 or newer.")
    core.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    core.CFRelease.argtypes = [ctypes.c_void_p]
    names = []
    for program in programs:
        if not (ask(program, b"piri", ctypes.c_uint32) or [0])[0]:
            continue
        text = (ask(program, b"pbid", ctypes.c_void_p) or [None])[0]
        if text:
            name = ctypes.create_string_buffer(512)
            if core.CFStringGetCString(text, name, 512, 0x08000100):
                names.append(name.value.decode("utf-8", "replace"))
            core.CFRelease(text)
    return names


class Calls:
    """Says once for each call that it started."""

    def __init__(self, look: Callable[[], set[str]] = on_microphone, clock: Callable[[], float] = time.monotonic) -> None:
        self._look, self._clock = look, clock
        self._first: dict[str, float] = {}
        self._last: dict[str, float] = {}
        self._told: set[str] = set()

    def started(self) -> str | None:
        now, using = self._clock(), self._look()
        for app in using:
            self._first.setdefault(app, now)
            self._last[app] = now
        for app in [app for app, last in self._last.items() if now - last > ENDED_SECONDS]:
            del self._last[app], self._first[app]
            self._told.discard(app)
        for app in sorted(using - self._told):
            if now - self._first[app] >= STARTED_SECONDS:
                # Two apps at once are one call to the person, for example a browser that hands over to an app.
                self._told |= using
                return app
        return None


class CallEnded:
    """For the meeting window: whether the call it was opened for is over. Some browsers let go of the microphone while the person
    is muted, so the window says beforehand that it will stop, and the person can keep it going."""

    def __init__(self, app: str, look: Callable[[], set[str]] = on_microphone, clock: Callable[[], float] = time.monotonic) -> None:
        self._app, self._look, self._clock = app, look, clock
        self._last, self.keep = clock(), False

    def stops_in(self) -> int | None:
        """Seconds left, once the microphone has been unused for a while."""
        unused = self._clock() - self._last
        return None if self.keep or unused < WARN_SECONDS else max(0, int(LEFT_SECONDS - unused))

    def __call__(self) -> bool:
        if self._app in self._look():
            self._last = self._clock()
        return not self.keep and self._clock() - self._last > LEFT_SECONDS


def run(client: Client, calls: Calls, *, sleep=wait, report: Callable[[str], None] = lambda _word: None) -> str:
    while True:
        policy = client.policy()
        chosen = policy.get("transcript") or {}
        if not chosen.get("enabled") or not chosen.get("ask_on_calls"):
            return "It was turned off."
        app = calls.started()
        if app and policy.get("recording") is True:
            report(client.ask_about_call(app))
        sleep(LOOK_SECONDS)


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m collector.meeting.calls", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default=os.getenv("WORKFLOW_OBSERVER_API", "http://127.0.0.1:8787"))
    parser.add_argument("--auth-dir", type=Path, help="the data/auth folder of the OpenWorkGraph you use",
                        default=Path(os.getenv("WORKFLOW_OBSERVER_AUTH_DIR", ROOT / "data" / "auth")))
    parser.add_argument("--status-file", type=Path)
    args = parser.parse_args()

    def report(word: str) -> None:
        if args.status_file:
            write_status(args.status_file, "running" if word == "asked" else word,
                         "A call started, but there is no speech model yet. Download one below." if word == "no_model" else "")

    from collector.instance_lock import CollectorLock
    lock, code = CollectorLock(args.auth_dir), 0
    lock.path = args.auth_dir / ".meeting_calls.lock"
    try:
        client = Client(args.url, args.auth_dir)
        if not lock.acquire():
            print("Calls are already being noticed.")
            return 1
        on_microphone()
        report("asked")
        reason = run(client, Calls(), report=report)
    except Unsupported as exc:
        reason, code = str(exc), UNSUPPORTED
        if args.status_file:
            write_status(args.status_file, "unsupported", reason + " You can still open the meeting window yourself.")
    except (ServerGone, ValueError) as exc:
        reason, code = str(exc), 1 if args.status_file else 0
    except KeyboardInterrupt:
        reason = "You stopped it."
    finally:
        lock.release()
    print(f"Noticing calls has stopped: {reason}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
