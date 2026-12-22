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


class VoiceError(ValueError):
    """A take ended without a usable interval. ``status`` is shown to the person."""

    status = "No valid interval. Check times, date and UTC offset."


class NoRecording(VoiceError):
    status = "No recording in progress."


class NoAudio(VoiceError):
    status = "No audio received. Check that a microphone is connected and allowed, then try again."


class DeviceStopped(VoiceError):
    status = "Microphone stopped or was disconnected. Recording discarded."


class TimeLimit(VoiceError):
    status = "Time limit reached or the computer slept. Recording discarded."


class ModelFailed(VoiceError):
    status = "Local speech model failed. Recording discarded. Check the Vosk model directory."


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
        self.failed = None

    def _expired(self):
        # time.monotonic() stops during system sleep on Linux and macOS, so
        # wall time also bounds the take. A clock jump ends it early; never late.
        return time.monotonic() >= self.deadline or time.time() >= self.wall_deadline

    def start(self, device, *, consent: bool):
        if consent is not True or self.stream is not None:
            raise ValueError("Explicit microphone consent required")
        token = object()
        with self._lock:
            self._active = token
            self.failed = None
            self.deadline = time.monotonic() + SECONDS
            self.wall_deadline = time.time() + SECONDS

        def receive(data, frames, timing, status):
            # A device may deliver an old callback during teardown or after
            # another take starts. It must not write or invalidate the new take.
            with self._lock:
                if self._active is not token:
                    raise device.CallbackAbort
                if self._expired() or len(self.audio) + len(data) > MAX_BYTES:
                    self.failed = TimeLimit
                elif status or len(data) != frames * 2:
                    self.failed = DeviceStopped
                if self.failed:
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

    def check(self):
        """Return None while the take is healthy. Otherwise discard it and return the reason."""
        stream = self.stream
        if stream is None:
            return None
        if self.failed:
            reason = self.failed
        elif self._expired():
            reason = TimeLimit
        elif getattr(stream, "active", True) is False:
            # A removed device can stop calling back without reporting an error.
            reason = DeviceStopped
        else:
            return None
        self.cancel()
        return reason

    def finish(self, model, day, offset, zone):
        try:
            if self.stream is None:
                raise NoRecording()
            self._close()
            if self.failed:
                raise self.failed()
            if self._expired():
                raise TimeLimit()
            if not self.audio:
                raise NoAudio()
            try:
                text = decode(model, self.audio)
            except Exception as exc:
                raise ModelFailed() from exc
            try:
                return interval(text, day, offset, zone)
            except ValueError as exc:
                raise VoiceError(str(exc)) from exc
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


class Session:
    """Push-to-talk state for the helper window, kept free of Tk for testing.

    Consent covers one take. The microphone is open only between press and
    release, and never after consent is withdrawn, focus is lost, the device
    fails or the time limit passes.
    """

    def __init__(self, args, model, device, take=None):
        self.args, self.model, self.device = args, model, device
        self.take = take or Take()
        self.consent = False
        self.pending = None
        self.status = "No microphone active."

    @property
    def recording(self):
        return self.take.stream is not None

    def discard(self, status):
        self.take.cancel()
        self.pending = None
        self.consent = False
        self.status = status

    def set_consent(self, allowed):
        allowed = allowed is True
        if allowed == self.consent:
            return
        if allowed:
            self.consent = True
            self.status = "Voice allowed for one take. Hold to speak."
        elif self.recording or self.pending is not None:
            self.discard("Voice consent turned off. Recording and draft discarded.")
        else:
            self.discard("Voice consent turned off. No microphone active.")

    def press(self):
        if self.recording:
            return
        if not self.consent:
            self.status = "Check the microphone consent box first. No microphone active."
            return
        self.pending = None
        self.take.cancel()
        try:
            self.take.start(self.device, consent=self.consent)
        except Exception:
            self.take.cancel()
            self.status = "Microphone unavailable. Check that one is connected and allowed in OS settings."
            return
        self.status = f"Recording locally · release to review ({SECONDS} s maximum)"

    def release(self):
        if not self.recording:
            return
        self.consent = False
        try:
            draft = self.take.finish(self.model, self.args.day, self.args.offset, self.args.zone)
        except VoiceError as exc:
            self.status = exc.status
            return
        except Exception:
            self.take.cancel()
            self.status = "Recording failed and was discarded."
            return
        self.pending = draft
        self.status = f"Review {draft['category']} · {draft['started_at'][11:16]} to {draft['ended_at'][11:16]}"

    def tick(self):
        try:
            reason = self.take.check()
        except Exception:
            self.take.cancel()
            reason = DeviceStopped
        if reason is not None:
            self.discard(reason.status)

    def focus_lost(self):
        if self.recording or self.pending is not None:
            self.discard("Window lost focus. Recording and draft discarded.")

    def cancel(self):
        self.discard("Cancelled. Recording and draft discarded.")

    def confirm(self):
        if self.pending is None:
            return
        try:
            saved = save(self.args, self.pending)
        except (ValueError, OSError):
            self.status = ("Save failed. Check output path and existing files." if self.args.out is not None else
                           "Save failed. The time may overlap a saved interval, or be outside your history retention.")
            return
        self.discard(saved)


TICK_MS = 200


def window(args, model, device):
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("OpenWorkGraph · Offline work")
    frame = ttk.Frame(root, padding=20)
    frame.pack()
    session = Session(args, model, device)
    consent = tk.BooleanVar(value=False)
    status = tk.StringVar(value=session.status)
    timer = None

    def sync():
        nonlocal timer
        if consent.get() != session.consent:
            consent.set(session.consent)
        status.set(session.status)
        save.state(["!disabled"] if session.pending is not None else ["disabled"])
        if session.recording and timer is None:
            timer = root.after(TICK_MS, tick)
        elif not session.recording and timer is not None:
            root.after_cancel(timer)
            timer = None

    def tick():
        nonlocal timer
        timer = None
        session.tick()
        sync()

    def act(method):
        def handler(*_):
            method()
            sync()
        return handler

    def focus_out(event):
        # Tk reports focus loss on the focused child. A lost ButtonRelease
        # must not leave the microphone open, so check where focus went.
        if event.widget == root:
            act(session.focus_lost)()
            return

        def check():
            try:
                outside = root.focus_get() is None
            except Exception:
                outside = True
            if outside:
                act(session.focus_lost)()
        root.after_idle(check)

    consent.trace_add("write", lambda *_: (session.set_consent(consent.get()), sync()))
    ttk.Label(frame, text=f"{args.day} · {args.zone} · UTC{args.offset}").pack()
    ttk.Label(frame, text="Say a category and digits, e.g. meeting zero nine zero zero until one zero zero zero.").pack(pady=8)
    ttk.Checkbutton(frame, text=f"Allow one local microphone recording while held ({SECONDS} s maximum)",
                    variable=consent).pack()
    hold = ttk.Button(frame, text="Hold to speak")
    hold.pack(pady=8)
    hold.bind("<ButtonPress-1>", act(session.press))
    hold.bind("<ButtonRelease-1>", act(session.release))
    ttk.Label(frame, textvariable=status).pack(pady=8)
    ttk.Label(frame, text=JOURNAL_NOTE if args.out is None else
              f"Portable file outside managed retention: {args.out}", wraplength=480).pack()
    save = ttk.Button(frame, text="I confirm this self-report · save new file", command=act(session.confirm))
    save.state(["disabled"])
    save.pack(pady=8)
    ttk.Button(frame, text="Cancel and discard", command=act(session.cancel)).pack()
    root.bind("<Escape>", act(session.cancel))
    root.bind("<FocusOut>", focus_out)
    root.bind("<Unmap>", lambda e: act(session.focus_lost)() if e.widget == root else None)
    try:
        root.mainloop()
    finally:
        session.take.cancel()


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
