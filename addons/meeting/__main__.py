"""python -m addons.meeting            open the transcription window
python -m addons.meeting model      show and download a speech model
"""
from __future__ import annotations

import argparse
import sys

from . import models
from .audio import ComputerSound, Microphone
from .client import DEFAULT_SERVER, NOTICE, Client, Unavailable
from .session import DEFAULT_MINUTES, MAX_MINUTES


def get_model(name: str, *, yes: bool) -> int:
    if models.installed(name):
        print(f"The {name} model is already in {models.folder() / name}")
        return 0
    print(models.describe(name))
    if not yes and input("Download it now? [y/N] ").strip().lower() not in {"y", "yes"}:
        print("Nothing was downloaded.")
        return 1

    def progress(done: int, total: int) -> None:
        print(f"\r{done / 1e6:.0f} of {total / 1e6:.0f} MB", end="", flush=True)

    try:
        place = models.download(name, progress=progress if sys.stdout.isatty() else lambda *_: None)
    except models.ModelError as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 1
    print(f"\nChecked and saved in {place}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m addons.meeting", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", choices=sorted(models.MODELS), default="small")
    parser.add_argument("--language", help="for example sv or en; without it each part's language is guessed")
    parser.add_argument("--microphone", help="part of an input device's name; the default is the system's choice")
    parser.add_argument("--title", default="", help="a name for the meeting")
    parser.add_argument("--minutes", type=int, default=DEFAULT_MINUTES, help=f"stop after this long, 1 to {MAX_MINUTES}")
    parser.add_argument("--server", default=DEFAULT_SERVER)
    commands = parser.add_subparsers(dest="command")
    fetch = commands.add_parser("model", help="show and download a speech model")
    fetch.add_argument("name", choices=sorted(models.MODELS), nargs="?", default="small")
    fetch.add_argument("--yes", action="store_true", help="download without asking")
    args = parser.parse_args(argv)
    if args.command == "model":
        return get_model(args.name, yes=args.yes)
    if not 1 <= args.minutes <= MAX_MINUTES:
        parser.error(f"--minutes must be 1 to {MAX_MINUTES}")
    if (model := models.installed(args.model)) is None:
        parser.error(f"The {args.model} speech model is not installed. Run: python -m addons.meeting model {args.model}")
    try:
        client = Client(args.server)
        client.policy()
    except ValueError as exc:
        parser.error(str(exc))
    except Unavailable:
        parser.error(NOTICE)
    try:
        import tkinter

        from .engine import Engine
        from .window import Window

        root = tkinter.Tk()
    except (ImportError, OSError) as exc:
        parser.error(f"A needed part is missing: {exc}. See docs/MEETING_TRANSCRIPTION.md.")
    except Exception:
        parser.error("No window could be opened, so nothing was started.")
    try:
        engine = Engine(model, args.language)
        if args.language and args.language not in engine.languages:
            parser.error(f"Unknown language: {args.language}")
    except Exception as exc:
        parser.error(f"The speech model could not be loaded: {type(exc).__name__}")
    monitor = ComputerSound.find()

    def sources(computer_sound: bool) -> list:
        found = [Microphone(args.microphone)]
        return [*found, ComputerSound(monitor)] if computer_sound and monitor else found

    Window(root, client, engine, sources, monitor=monitor, minutes=args.minutes, title=args.title)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
