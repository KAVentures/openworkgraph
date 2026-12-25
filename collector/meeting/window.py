"""The one window: consent before a session, and the visible indicator during it."""
from __future__ import annotations

import threading
import time
import tkinter as tk
from tkinter import ttk

from .audio import DeviceLost
from .calls import CallEnded
from .client import NOTICE, Refused, Unavailable
from .session import Session, Stop

TICK_MS = 250
ASK_SECONDS = 2.0
READ_MS = 20_000  # then a window that asked about a call goes, so that the next call can be asked about
GONE_ANSWERS = 10  # long enough to read why a session ended, or for OpenWorkGraph to restart
DURING = "Everyone nearby can be heard. Press Stop at any time."
AGREED = "Everyone taking part has been told that this is transcribed, and agrees where that is needed."


class Window:
    def __init__(self, root, client, engine, make_sources, *, monitor: bool, minutes: int, title: str = "",
                 call: str = "", ended=CallEnded):
        self.root, self._client, self._engine, self._make_sources = root, client, engine, make_sources
        self._minutes, self.session = minutes, None
        self._call, self._ended = call, ended(call) if call else None
        root.title("OpenWorkGraph · Meeting transcription")
        root.attributes("-topmost", True)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.agreed = tk.BooleanVar(value=False)
        self.computer = tk.BooleanVar(value=bool(call and monitor))  # in a call, the others are what matters
        self.title = tk.StringVar(value=title)
        self.status = tk.StringVar(value="Not recording.")
        self.clock = tk.StringVar()

        self._before = ttk.Frame(root, padding=16)
        if call:
            ttk.Label(self._before, wraplength=380, font=("TkDefaultFont", 13, "bold"),
                      text=f"A call seems to have started in {call}. Transcribe it?").pack(anchor="w", pady=(0, 6))
            ttk.Label(self._before, wraplength=380, text="Nothing is recorded unless you say yes below.").pack(anchor="w", pady=(0, 6))
        ttk.Label(self._before, wraplength=380, text=(
            "Turns speech into text on this computer. The sound is never saved. The text goes to OpenWorkGraph.")
        ).pack(anchor="w")
        row = ttk.Frame(self._before)
        row.pack(anchor="w", fill="x", pady=(10, 0))
        ttk.Label(row, text="Meeting name (optional)").pack(side="left")
        ttk.Entry(row, textvariable=self.title, width=24).pack(side="left", padx=6)
        if monitor:
            ttk.Checkbutton(self._before, variable=self.computer, text="Also transcribe the sound this computer plays: the others in a call"
                            ).pack(anchor="w", pady=(8, 0))
        else:
            ttk.Label(self._before, wraplength=380, text=(
                "Only the microphone is heard. With headphones on, that is only you.")).pack(anchor="w", pady=(8, 0))
        tk.Checkbutton(self._before, variable=self.agreed, text=AGREED, wraplength=350, justify="left",
                       command=self._refresh).pack(anchor="w", pady=8)
        self.start_button = ttk.Button(self._before, text="Start transcribing", command=self.start)
        self.start_button.pack(side="left")
        if call:
            self.no_button = ttk.Button(self._before, text="No, not this call", command=self.close)
            self.no_button.pack(side="left", padx=8)

        self._during = tk.Frame(root, background="#b00020", padx=14, pady=10)
        tk.Label(self._during, textvariable=self.clock, background="#b00020", foreground="white",
                 font=("TkDefaultFont", 13, "bold")).pack(side="left")
        self.stop_button = tk.Button(self._during, text="Stop", command=self.stop)
        self.stop_button.pack(side="left", padx=(14, 0))
        self.keep_button = tk.Button(self._during, text="Keep transcribing", command=self.keep)

        self._before.pack()
        ttk.Label(root, textvariable=self.status, wraplength=380, padding=(16, 6)).pack(anchor="w")
        self._refresh()
        self._app_gone = threading.Event()
        threading.Thread(target=self._follow_app, daemon=True).start()
        self._close_with_app()

    def _follow_app(self) -> None:
        """Notice when OpenWorkGraph has quit, however that happened. Asked here so the window never waits."""
        unanswered = 0
        while unanswered < GONE_ANSWERS:
            time.sleep(ASK_SECONDS)
            if self.session is None and self._ended and self._ended():
                break  # the question is no longer about anything
            try:
                self._client.policy()
                unanswered = 0
            except Exception:
                unanswered += 1
        self._app_gone.set()

    def _close_with_app(self) -> None:
        if self._app_gone.is_set():
            self.close()
        else:
            self._closing = self.root.after(1000, self._close_with_app)

    def _refresh(self) -> None:
        busy = self.session is not None and not self.session.finished
        self.start_button.state(["!disabled"] if self.agreed.get() and not busy else ["disabled"])

    def _visible(self) -> bool:
        return bool(self.root.winfo_viewable()) and bool(self._during.winfo_viewable()) and self.root.state() == "normal"

    def start(self) -> None:
        if not self.agreed.get() or (self.session is not None and not self.session.finished):
            return
        session = Session(self._client, self._engine, self._make_sources(self.computer.get()),
                          title=self.title.get().strip()[:200], minutes=self._minutes,
                          call_ended=self._ended or (lambda: False))
        self.agreed.set(False)  # each session needs its own confirmation
        self._refresh()
        # The indicator is on screen before any sound is opened.
        self._before.pack_forget()
        self._during.pack(before=self.root.pack_slaves()[0], fill="x")
        self.clock.set("● Transcribing 0:00:00")
        self.root.deiconify()
        self.root.lift()
        self.root.update()
        try:
            if not self._visible():
                raise RuntimeError
            session.start(everyone_agreed=True)
        except Refused:
            return self._show_before("OpenWorkGraph is paused, or transcripts are turned off in its Privacy settings.")
        except Unavailable:
            return self._show_before(NOTICE)
        except DeviceLost as exc:
            return self._show_before(str(exc) or "No sound source could be opened. Check that a microphone is connected and allowed.")
        except RuntimeError:
            return self._show_before("Not started: the recording indicator could not be shown.")
        self.session = session
        self.status.set(DURING)
        self._tick()

    def _show_before(self, message: str) -> None:
        self._during.pack_forget()
        self._before.pack(before=self.root.pack_slaves()[0])
        self.status.set(message)
        self._refresh()

    def _tick(self) -> None:
        session = self.session
        if session.listening:
            if self._visible():
                session.seen()
            passed = int(time.time() - session.started_at)
            self.clock.set(f"● Transcribing {passed // 3600}:{passed // 60 % 60:02d}:{passed % 60:02d}")
            left = self._ended.stops_in() if self._ended else None
            if left is not None:
                self.keep_button.pack(side="left", padx=(8, 0))
                self.status.set(f"{self._call} no longer uses the microphone. Stopping in {left} s. Only muted? Press Keep transcribing.")
            elif self.keep_button.winfo_manager():
                self.keep_button.pack_forget()
                self.status.set(DURING)
            elif session.skipped_seconds:
                self.status.set(f"This computer is too slow to keep up: {session.skipped_seconds:.0f} s were skipped.")
        elif not session.finished:
            self._show_before(f"{session.reason.message} Not recording. Finishing the last words…")
        else:
            kept = f"{session.saved} note{'' if session.saved == 1 else 's'} saved in OpenWorkGraph."
            if session.withheld:
                kept += f" {session.withheld} left out: they may hold a password or key."
            lost = ("" if session.reason.finishes and not session.unsaved
                    else " What was said in about the last minute was not kept.")
            self._show_before(f"{session.reason.message} Not recording. {kept}{lost}")
            if self._call:
                self.root.after(READ_MS, self._leave)
            return
        self._next = self.root.after(TICK_MS, self._tick)

    def _leave(self) -> None:
        if self.session.finished:  # not if the person started again
            self.close()

    def keep(self) -> None:
        """The call goes on. From now on only the person, the time limit or a pause ends it."""
        self._ended.keep = True

    def stop(self) -> None:
        if self.session is not None:
            self.session.stop()

    def close(self) -> None:
        if self.session is not None and not self.session.finished:
            self.session.stop(Stop.INDICATOR)
            self.root.after_cancel(self._next)
        self.root.after_cancel(self._closing)
        self.root.destroy()
