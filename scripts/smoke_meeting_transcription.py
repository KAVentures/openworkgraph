"""Real window, sound system, model and OpenWorkGraph server, with recorded speech instead of a microphone.

Linux only. Needs a PulseAudio server whose null sinks "mic" and "speaker" are the default source's
origin and the default sink, a display, and the "desktop" extra. The caller starts them:

    pactl load-module module-null-sink sink_name=mic
    pactl load-module module-null-sink sink_name=speaker
    pactl set-default-source mic.monitor; pactl set-default-sink speaker
    python scripts/smoke_meeting_transcription.py --server http://127.0.0.1:PORT --language sv said.wav [heard.wav]

``said.wav`` is played into the microphone and ``heard.wav``, if given, through the speakers.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tkinter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collector.meeting import models
from collector.meeting.audio import ComputerSound, Microphone
from collector.meeting.client import Client
from collector.meeting.engine import Engine
from collector.meeting.window import Window


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--server", required=True)
    parser.add_argument("--language")
    parser.add_argument("--model", default="small")
    parser.add_argument("said")
    parser.add_argument("heard", nargs="?")
    args = parser.parse_args()
    root = tkinter.Tk()
    failed = []

    def fail(kind, error, _trace):  # end instead of leaving a window open
        failed.append(f"{kind.__name__}: {error}")
        root.destroy()

    root.report_callback_exception = fail
    monitor = ComputerSound.find()

    def sources(computer_sound: bool) -> list:
        return [Microphone(), *([ComputerSound(monitor)] if computer_sound else [])]

    window = Window(root, Client(args.server), Engine(models.installed(args.model), args.language), sources,
                    monitor=bool(monitor), minutes=10, title="Smoke test")
    players: list[subprocess.Popen] = []

    def begin():
        window.start()  # without agreement this must do nothing
        assert window.session is None
        window.computer.set(bool(args.heard))
        window.agreed.set(True)
        window.start()
        assert window.session and window.session.listening, window.status.get()
        print("listening to", [source.label for source in window.session._sources], flush=True)
        for sink, sound in (("mic", args.said), ("speaker", args.heard)):
            if sound:
                players.append(subprocess.Popen(["paplay", f"--device={sink}", sound]))
        root.after(1000, playing)

    def playing():
        if window.session.listening and any(player.poll() is None for player in players):
            root.after(500, playing)
            return
        root.after(1500, stop)

    def stop():
        window.stop_button.invoke()
        assert not window.session.listening
        done()

    def done():
        if not window.session.finished:
            root.after(200, done)
            return
        root.after(600, root.destroy)

    root.after(500, begin)
    root.mainloop()
    if failed:
        print("Failed:", failed[0])
        return 1
    session = window.session
    print(session.reason.message, f"saved {session.saved}, withheld {session.withheld}, unsaved {session.unsaved}, "
          f"skipped {session.skipped_seconds:.1f} s, left out {window._engine.left_out}")
    return 0 if session.saved and not session.unsaved else 1


if __name__ == "__main__":
    raise SystemExit(main())
