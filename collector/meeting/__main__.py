"""python -m collector.meeting            open the transcription window
python -m collector.meeting model      show and download a speech model
"""
from __future__ import annotations

import argparse
import sys

from . import computer_sound, models, parts
from .audio import Microphone
from .client import DEFAULT_SERVER, NOTICE, Client, Unavailable
from .session import DEFAULT_MINUTES, MAX_MINUTES


def get_model(name: str, *, yes: bool) -> int:
    if models.installed(name) and parts.ready():
        print(f"The {name} model is already in {models.folder() / name}")
        return 0
    print(models.describe(name))
    if engine := parts.missing_bytes():
        print(f"Also needed once: {engine / 1e6:.0f} MB of speech recognition from https://pypi.org")
    if not yes and input("Download it now? [y/N] ").strip().lower() not in {"y", "yes"}:
        print("Nothing was downloaded.")
        return 1

    def progress(done: int, total: int) -> None:
        print(f"\r{done / 1e6:.0f} of {total / 1e6:.0f} MB", end="", flush=True)

    try:
        show = progress if sys.stdout.isatty() else lambda *_: None
        if not parts.ready():
            parts.download(progress=show)
        place = models.installed(name) or models.download(name, progress=show)
    except models.ModelError as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 1
    print(f"\nChecked and saved in {place}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m collector.meeting", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", choices=list(models.MODELS), help="the default is the first one installed")
    parser.add_argument("--language", help="the language spoken, for example sv or en; "
                        "without it the language of each part is guessed")
    parser.add_argument("--microphone", help="part of an input device's name; the default is the system's choice")
    parser.add_argument("--title", default="", help="a name for the meeting")
    parser.add_argument("--minutes", type=int, default=DEFAULT_MINUTES, help=f"stop after this long, 1 to {MAX_MINUTES}")
    parser.add_argument("--call", default="", help="the app of a call that started: ask about it, and stop when it ends")
    parser.add_argument("--server", default=DEFAULT_SERVER)
    commands = parser.add_subparsers(dest="command")
    fetch = commands.add_parser("model", help="show and download a speech model")
    fetch.add_argument("name", choices=list(models.MODELS), nargs="?", default="small")
    fetch.add_argument("--yes", action="store_true", help="download without asking")
    args = parser.parse_args(argv)
    if args.command == "model":
        return get_model(args.name, yes=args.yes)
    if not 1 <= args.minutes <= MAX_MINUTES:
        parser.error(f"--minutes must be 1 to {MAX_MINUTES}")
    name = args.model or next(filter(models.installed, models.MODELS), "small")
    if (model := models.installed(name)) is None:
        parser.error(f"The {name} speech model is not installed. Run: python -m collector.meeting model {name}")
    only = models.MODELS[name].language
    if only and args.language not in {None, only}:
        parser.error(f"The {name} speech model is only for the language {only}. Add --model small")
    language = args.language or only
    try:
        client = Client(args.server)
        client.policy()
    except ValueError as exc:
        parser.error(str(exc))
    except Unavailable:
        parser.error(NOTICE)
    parts.activate()
    try:
        import tkinter

        from .engine import Engine, LaterEngine
        from .window import Window

        root = tkinter.Tk()
    except (ImportError, OSError) as exc:
        parser.error(f"A needed part is missing: {exc}. See docs/MEETING_TRANSCRIPTION.md.")
    except Exception:
        parser.error("No window could be opened, so nothing was started.")
    try:
        engine = (LaterEngine if args.call and not language else Engine)(model, language)
        if language and language not in engine.languages:
            parser.error(f"Unknown language: {language}")
    except Exception as exc:
        parser.error(f"The speech model could not be loaded: {type(exc).__name__}")
    playing = bool(computer_sound.find())

    def sources(with_computer: bool) -> list:
        return [Microphone(args.microphone), *(computer_sound.find() if with_computer else [])]

    Window(root, client, engine, sources, monitor=playing, minutes=args.minutes, title=args.title, call=args.call)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
