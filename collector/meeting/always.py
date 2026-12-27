"""python -m collector.meeting.always: writes down what is said near this computer, for as long as that is on in Privacy.

Started by the app while "Keep listening" is on. Sound stays in memory and is thrown away once it is written down. It stops
listening while recording is paused, the screen is locked, the meeting window is open, or something on the never-record
list is in front or uses the microphone.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

from collector.clipboard.supervise import UNSUPPORTED, write_status

from .audio import DeviceLost, Microphone
from .client import Client, Refused, Unavailable
from .session import MAX_MINUTES, Session, Stop

ROOT = Path(__file__).resolve().parents[2]
LOOK_SECONDS, MICROPHONE_SECONDS, REST_SECONDS = 0.5, 2.0, 5.0
STATES = {
    "listening": "Listening now. Only text is kept.",
    "waiting": "Not listening: recording is paused, the screen is locked, or something you never record is open.",
    "meeting": "Not listening: the meeting window is open and writes that conversation down.",
    "no_model": "Not listening yet: download a speech model below.",
    "no_sound": "Not listening: no microphone or computer sound could be opened. Your system may ask you to allow it.",
}


class Listening(Session):
    save_every = 20.0  # a private window in between costs little of what was said before it


class SoundClient(Client):
    kind = "sound"

    def policy(self) -> dict[str, Any]:
        value = self._call("/v1/captured-content/policy")
        found = value.get("sound")
        if not isinstance(found, dict):
            raise Unavailable("no sound settings")
        return {**found, "recording": value.get("recording") is True, "meeting": value.get("meeting_window_open") is True}


def run(client: SoundClient, make_session: Callable[[str], Session | None], private: Callable[[], bool], *,
        report: Callable[[str], None] = lambda _state: None, sleep: Callable[[float], None] = time.sleep) -> str:
    while True:
        policy = client.policy()
        if policy.get("enabled") is not True:
            return "It was turned off."
        if not policy["recording"] or policy["meeting"] or private():
            report("meeting" if policy["meeting"] else "waiting")
            sleep(LOOK_SECONDS * 2)
            continue
        session = make_session(str(policy.get("listen_to") or "both"))
        if session is None:
            report("no_model")
            sleep(REST_SECONDS)
            continue
        try:
            session.start(everyone_agreed=True)  # accepted in Privacy, for as long as this is on
        except DeviceLost:
            report("no_sound")
            sleep(REST_SECONDS)
            continue
        except Refused:
            continue  # turned off or paused a moment ago
        report("listening")
        asked = time.monotonic()
        while not session.finished:
            session.seen()
            if session.listening and private():
                session.stop(Stop.PRIVATE)
            elif session.listening and time.monotonic() - asked >= 2 * LOOK_SECONDS:
                asked = time.monotonic()
                if _changed(client, policy):
                    session.stop(Stop.PERSON)
            sleep(LOOK_SECONDS)
        if session.reason not in {Stop.PERSON, Stop.PRIVATE, Stop.PAUSED, Stop.LIMIT}:
            sleep(REST_SECONDS)


def _changed(client: SoundClient, before: dict[str, Any]) -> bool:
    """The meeting window opened, or the person chose another source."""
    try:
        now = client.policy()
    except Unavailable:
        return False  # the session notices that by itself
    return now["meeting"] or now.get("listen_to") != before.get("listen_to")


class NeverRecorded:
    """Whether something the person never records is in front, or uses the microphone. Unsure counts as yes."""

    def __init__(self) -> None:
        self._asked, self._on_microphone = float("-inf"), False

    def __call__(self) -> bool:
        from collector.platform import active_window, screen_locked
        from collector.window_text.watch import never_record
        try:
            window = active_window()
            return screen_locked() or never_record(window.app, window.title) or self._microphone(never_record)
        except Exception:
            return True

    def _microphone(self, never_record: Callable[[str, str], bool]) -> bool:
        from collector.clipboard.systems import Unsupported

        from .calls import names_on_microphone
        if time.monotonic() - self._asked >= MICROPHONE_SECONDS:
            try:
                self._on_microphone = any(never_record(name, "") for name in names_on_microphone())
            except Unsupported:
                self._on_microphone = False
            self._asked = time.monotonic()
        return self._on_microphone


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m collector.meeting.always", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default=os.getenv("WORKFLOW_OBSERVER_API", "http://127.0.0.1:8787"))
    parser.add_argument("--auth-dir", type=Path, help="the data/auth folder of the OpenWorkGraph you use",
                        default=Path(os.getenv("WORKFLOW_OBSERVER_AUTH_DIR", ROOT / "data" / "auth")))
    parser.add_argument("--status-file", type=Path)
    args = parser.parse_args()
    from collector.instance_lock import CollectorLock
    from collector.platform import wait

    from . import computer_sound, models, parts

    def report(state: str) -> None:
        if args.status_file:
            write_status(args.status_file, state, STATES[state])

    engine: Any = None

    def make_session(listen_to: str) -> Session | None:
        nonlocal engine
        name = next(filter(models.installed, models.MODELS), None)
        if name is None or not parts.ready():
            return None
        if engine is None:
            parts.activate()
            from .engine import Engine
            engine = Engine(models.installed(name), models.MODELS[name].language)
        sources = [*([Microphone()] if listen_to != "computer" else []),
                   *(computer_sound.find() if listen_to != "microphone" else [])]
        return Listening(client, engine, sources, minutes=MAX_MINUTES)

    lock, code = CollectorLock(args.auth_dir), 0
    lock.path = args.auth_dir / ".sound.lock"
    try:
        client = SoundClient(args.url, (args.auth_dir / ".api_token").read_text(encoding="ascii").strip())
        if not lock.acquire():
            print("Sound is already being written down.")
            return 1
        if not parts.ready() and not parts.files():
            reason, code = parts.UNSUPPORTED, UNSUPPORTED
            if args.status_file:
                write_status(args.status_file, "unsupported", "Writing down sound is not available for this computer.")
        else:
            reason = run(client, make_session, NeverRecorded(), report=report, sleep=wait)
    except (Unavailable, OSError, ValueError) as exc:
        reason, code = f"OpenWorkGraph is not answering ({type(exc).__name__}).", 1
    except KeyboardInterrupt:
        reason = "You stopped it."
    finally:
        lock.release()
    print(f"Listening has stopped: {reason}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
