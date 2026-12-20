"""One native hold-to-talk interval for an offline-work declaration."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import threading
import time
from zoneinfo import ZoneInfo

from .offline_work_log import CATEGORIES, build_day_log, write_new

DIGITS = "zero one two three four five six seven eight nine".split()
RATE = 16000
SECONDS = 15
MAX_BYTES = RATE * 2 * SECONDS


def interval(text: str, day: str, offset: str, zone: str) -> dict:
    if not isinstance(text, str) or len(text) > 160 or not re.fullmatch(r"[+-](?:0\d|1[0-4]):[0-5]\d", offset):
        raise ValueError("Invalid declaration")
    words = text.split()
    category = "_".join(words[:-9])
    if category not in CATEGORIES or len(words) < 10 or words[-5] != "until":
        raise ValueError("Unrecognized phrase")

    def stamp(tokens):
        digits = "".join(str(DIGITS.index(t)) for t in tokens)
        value = datetime.fromisoformat(f"{day}T{digits[:2]}:{digits[2:]}:00{offset}")
        if value.astimezone(ZoneInfo(zone)).isoformat() != value.isoformat():
            raise ValueError("Offset does not match local time")
        return value.isoformat()

    start, end = stamp(words[-9:-5]), stamp(words[-4:])
    if end <= start:
        raise ValueError("Expected increasing times")
    return {"category": category, "started_at": start, "ended_at": end}


def decode(model, audio: bytearray) -> str:
    from vosk import KaldiRecognizer
    if not 0 < len(audio) <= MAX_BYTES or len(audio) % 2:
        raise ValueError("Invalid recording")
    grammar = [name.replace("_", " ") for name in CATEGORIES]
    grammar.extend([" ".join(DIGITS + ["until"]), "[unk]"])
    recognizer = KaldiRecognizer(model, RATE, json.dumps(grammar))
    recognizer.AcceptWaveform(bytes(audio))
    return json.loads(recognizer.FinalResult())["text"]


class Take:
    """One bounded PortAudio input stream. Never write PCM or transcript files."""

    def __init__(self):
        self._lock = threading.Lock()
        self._active = None
        self.audio = bytearray()
        self.stream = None
        self.failed = False

    def start(self, device, *, consent: bool):
        if consent is not True or self.stream is not None:
            raise ValueError("Explicit microphone consent required")
        token = object()
        with self._lock:
            self._active = token
            self.failed = False
            self.deadline = time.monotonic() + SECONDS

        def receive(data, frames, timing, status):
            # A device may deliver an old callback during teardown or after
            # another take starts. It must not write or invalidate the new take.
            with self._lock:
                if self._active is not token:
                    raise device.CallbackAbort
                if (status or time.monotonic() >= self.deadline or len(data) != frames * 2
                        or len(self.audio) + len(data) > MAX_BYTES):
                    self.failed = True
                    self._active = None
                    self.audio.clear()
                    raise device.CallbackAbort
                self.audio.extend(data)

        try:
            self.stream = device.RawInputStream(samplerate=RATE, channels=1, dtype="int16",
                                                blocksize=800, callback=receive)
            self.stream.start()
        except Exception:
            self.cancel()
            raise

    def _close(self):
        with self._lock:
            self._active = None
            stream, self.stream = self.stream, None
        # PortAudio may wait for an in-flight callback when closing.
        if stream is not None:
            stream.close()

    def cancel(self):
        try:
            self._close()
        finally:
            self.audio.clear()

    def finish(self, model, day, offset, zone):
        try:
            if self.stream is None:
                raise ValueError("No recording")
            self._close()
            if self.failed or time.monotonic() >= self.deadline:
                raise ValueError("Incomplete recording")
            return interval(decode(model, self.audio), day, offset, zone)
        finally:
            self.audio.clear()


JOURNAL_NOTE = ("Saved to the offline work journal on this computer. "
                "Your history retention and time-range deletion apply to it.")


def journal_available() -> bool:
    """Whether the managed journal accepts a declaration now (history set up, not session-only)."""
    from server.offline_work_store import list_days

    try:
        return list_days()["storage_allowed"] is True
    except (ValueError, OSError):
        return False


def save(args, draft) -> str:
    """Store one confirmed interval and return the status to show.

    By default it goes to the managed offline work journal, the store the
    dashboard uses, so history retention and time-range deletion remove it.
    Only an explicit ``--out`` writes a portable file outside those controls.
    """
    if getattr(args, "out", None) is None:
        from server.offline_work_store import add_to_day

        # Several takes a day add to that day's entry instead of failing.
        add_to_day(day=args.day, zone=args.zone, intervals=[draft], confirm_self_report=True)
        return "Saved one self-reported interval to the offline work journal."
    packet = build_day_log(day=args.day, zone=args.zone, intervals=[draft], confirm_self_report=True)
    write_new(args.out, packet)
    return "Saved one self-reported interval. Delete the file yourself when no longer needed."


def window(args, model, device):
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("OpenWorkGraph · Offline work")
    frame = ttk.Frame(root, padding=20)
    frame.pack()
    take = Take()
    consent = tk.BooleanVar(value=False)
    status = tk.StringVar(value="No microphone active.")
    pending = timer = None

    def reset(*_):
        nonlocal pending, timer
        if timer is not None:
            root.after_cancel(timer)
            timer = None
        pending = None
        save.state(["disabled"])
        consent.set(False)
        take.cancel()
        status.set("Recording and draft cleared.")

    def press(event):
        nonlocal timer
        if not consent.get() or take.stream is not None:
            return
        allowed = consent.get()
        reset()
        try:
            take.start(device, consent=allowed)
            timer = root.after(SECONDS * 1000, reset)
            status.set("Recording locally · release to review")
        except Exception:
            status.set("Microphone unavailable. Check OS permissions and device settings.")

    def release(event):
        nonlocal pending
        if take.stream is None:
            return
        try:
            draft = take.finish(model, args.day, args.offset, args.zone)
        except Exception:
            reset()
            status.set("No valid interval. Check times, date and UTC offset.")
            return
        reset()
        pending = draft
        status.set(f"Review {draft['category']} · {draft['started_at'][11:16]} to {draft['ended_at'][11:16]}")
        save.state(["!disabled"])

    def confirm():
        if pending is None:
            return
        try:
            saved = save(args, pending)
        except (ValueError, OSError):
            status.set("Save failed. Check output path and existing files." if args.out is not None else
                       "Save failed. The time may overlap a saved interval, or be outside your history retention.")
            return
        reset()
        status.set(saved)

    ttk.Label(frame, text=f"{args.day} · {args.zone} · UTC{args.offset}").pack()
    ttk.Label(frame, text="Say a category and digits, e.g. meeting zero nine zero zero until one zero zero zero.").pack(pady=8)
    ttk.Checkbutton(frame, text="Allow one local microphone recording while held (15 s maximum)",
                    variable=consent).pack()
    hold = ttk.Button(frame, text="Hold to speak")
    hold.pack(pady=8)
    hold.bind("<ButtonPress-1>", press)
    hold.bind("<ButtonRelease-1>", release)
    ttk.Label(frame, textvariable=status).pack(pady=8)
    ttk.Label(frame, text=JOURNAL_NOTE if args.out is None else
              f"Portable file outside managed retention: {args.out}", wraplength=480).pack()
    save = ttk.Button(frame, text="I confirm this self-report · save new file", command=confirm)
    save.state(["disabled"])
    save.pack(pady=8)
    ttk.Button(frame, text="Cancel and discard", command=reset).pack()
    root.bind("<Escape>", reset)
    root.bind("<FocusOut>", lambda e: reset() if e.widget == root else None)
    root.bind("<Unmap>", lambda e: reset() if e.widget == root else None)
    try:
        root.mainloop()
    finally:
        take.cancel()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None,
                        help="Write a new portable file instead of the managed journal. "
                             "Retention and deletion do not cover it.")
    for name in ("day", "offset", "zone"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    if not args.model_dir.is_dir():
        parser.error("Choose an installed Vosk model directory")
    if args.out is not None and (not args.out.is_absolute() or args.out.exists()):
        parser.error("Choose a new absolute file path for --out")
    # Never open the microphone for a take that could not be kept under retention.
    if args.out is None and not journal_available():
        parser.error("The offline work journal is unavailable. Finish history setup and choose a "
                     "history retention other than \"This session only\", or pass --out.")
    try:
        import sounddevice
        import vosk
        vosk.SetLogLevel(-1)
        model = vosk.Model(model_path=str(args.model_dir.resolve()))
        window(args, model, sounddevice)
    except Exception:
        parser.error("Local voice unavailable. Check Tk, PortAudio, sounddevice and the local Vosk model.")


if __name__ == "__main__":
    main()
