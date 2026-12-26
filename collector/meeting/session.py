"""One transcription session, without any window code so that it can be tested."""
from __future__ import annotations

import enum
import threading
import time
from datetime import UTC, datetime

from .audio import DeviceLost
from .client import MAX_CHARS, NotSaved, Refused, Unavailable
from .engine import Piece

DEFAULT_MINUTES = 120
MAX_MINUTES = 240
SAVE_EVERY_SECONDS = 60.0
CHECK_EVERY_SECONDS = 2.0
CHECKS_BEFORE_GONE = 2
INDICATOR_SECONDS = 3.0  # the indicator must have been seen on screen this recently
PRIVATE_SECONDS = 5.0    # how long something private may have been open before it was noticed, and more
SLEEP_SECONDS = 15.0     # a jump in the clock this large means the computer slept


class Stop(enum.Enum):
    """Why a session ended: the text shown, and whether sound already heard is still transcribed."""

    PERSON = "Stopped.", True
    CALL = "Stopped: the call ended.", True
    LIMIT = "Stopped: the longest session time was reached.", True
    DEVICE = "Stopped: the microphone or sound source was lost.", True
    SLEEP = "Stopped: the computer slept.", False
    PAUSED = "Stopped: OpenWorkGraph is paused or transcripts are turned off.", False
    GONE = "Stopped: OpenWorkGraph is not answering.", False
    PRIVATE = "Stopped: something on a never-record list is in use.", False
    REFUSED = "Stopped: this meeting name is on a never-record list, or OpenWorkGraph refused it.", False
    LOCKED = "Stopped: OpenWorkGraph cannot open its encrypted store. Unlock the system keychain.", False
    INDICATOR = "Stopped: the recording indicator was not visible.", False
    ENGINE = "Stopped: transcription failed.", False

    @property
    def message(self) -> str:
        return self.value[0]

    @property
    def finishes(self) -> bool:
        return self.value[1]


def _iso(moment: float) -> str:
    return datetime.fromtimestamp(moment, UTC).isoformat(timespec="milliseconds")


class Session:
    """Sound is open only between start() and the first reason to stop.

    The window calls seen() while the indicator is on screen. If those calls end, for
    whatever reason, so does the session.
    """

    save_every: float | None = None  # SAVE_EVERY_SECONDS unless set

    def __init__(self, client, engine, sources, *, title: str = "", minutes: int = DEFAULT_MINUTES,
                 call_ended=lambda: False):
        if not 1 <= minutes <= MAX_MINUTES:
            raise ValueError(f"The time limit must be 1 to {MAX_MINUTES} minutes")
        self._client, self._engine, self._sources = client, engine, sources
        self._title, self._limit, self._call_ended = title, minutes * 60, call_ended
        self._lock = threading.Lock()
        self._ended = threading.Event()
        self._threads: list[threading.Thread] = []
        if not sources:
            raise DeviceLost
        self.reason: Stop | None = None
        self.started_at = 0.0
        self.saved = 0
        self.withheld = 0  # notes OpenWorkGraph turned down for what they hold
        self.unsaved = False

    def start(self, *, everyone_agreed: bool) -> None:
        if everyone_agreed is not True:
            raise ValueError("Confirm first that everyone taking part has been told and agrees where needed")
        if self._threads:
            raise ValueError("A session is used once")
        if not self._client.allowed():
            raise Refused
        self.started_at = self._last_wall = time.time()
        self._deadline = time.monotonic() + self._limit
        self._seen = time.monotonic()
        try:
            for source in self._sources:
                source.open()
        except DeviceLost:
            self._close()
            raise
        for work in (self._watch, self._transcribe):
            thread = threading.Thread(target=work, daemon=True)
            self._threads.append(thread)
            thread.start()

    @property
    def listening(self) -> bool:
        return bool(self._threads) and not self._ended.is_set()

    @property
    def finished(self) -> bool:
        return self._ended.is_set() and not any(thread.is_alive() for thread in self._threads)

    @property
    def skipped_seconds(self) -> float:
        return sum(source.buffer.dropped_seconds for source in self._sources)

    def seen(self) -> None:
        self._seen = time.monotonic()

    def stop(self, reason: Stop = Stop.PERSON) -> None:
        with self._lock:
            if self.reason is not None:
                return
            self.reason, self._stopped_at = reason, time.time()
        self._close()
        if not reason.finishes:
            for source in self._sources:
                source.buffer.clear()
        self._ended.set()

    def wait(self, timeout: float | None = None) -> None:
        for thread in self._threads:
            thread.join(timeout)

    def _close(self) -> None:
        for source in self._sources:
            source.close()

    # Closing the devices never waits for the model, so these checks run in their own thread.

    def check(self) -> Stop | None:
        """The checks that need no answer from OpenWorkGraph."""
        wall, last = time.time(), self._last_wall
        self._last_wall = wall
        if abs(wall - last) > SLEEP_SECONDS:
            return Stop.SLEEP
        now = time.monotonic()
        if now - self._seen > INDICATOR_SECONDS:
            return Stop.INDICATOR
        if now >= self._deadline or wall - self.started_at >= self._limit:
            return Stop.LIMIT
        if not all(source.working() for source in self._sources):
            return Stop.DEVICE
        return None

    def _watch(self) -> None:
        unanswered, next_question = 0, 0.0
        while not self._ended.wait(0.2):
            try:
                reason = self.check()
            except Exception:
                reason = Stop.DEVICE  # never go on without these checks
            if reason:
                self.stop(reason)
                return
            if time.monotonic() < next_question:
                continue
            next_question = time.monotonic() + CHECK_EVERY_SECONDS
            try:
                if self._call_ended():
                    self.stop(Stop.CALL)
                    return
                if not self._client.allowed():
                    self.stop(Stop.PAUSED)
                    return
                unanswered = 0
            except Unavailable:
                unanswered += 1
                if unanswered >= CHECKS_BEFORE_GONE:
                    self.stop(Stop.GONE)
                    return
            except Exception:
                self.stop(Stop.GONE)
                return

    def _transcribe(self) -> None:
        chunkers = [self._engine.chunker() for _source in self._sources]
        waiting: list[Piece] = []
        last_save = time.monotonic()
        try:
            while True:
                ended = self._ended.wait(0.5)
                if ended and not self.reason.finishes:
                    if self.reason is Stop.PRIVATE:  # what was written down well before it is not about it
                        self._save([piece for piece in waiting if piece.ended_at <= self._stopped_at - PRIVATE_SECONDS])
                    return
                for source, chunker in zip(self._sources, chunkers, strict=True):
                    sound = source.buffer.take()
                    waiting += chunker.feed(sound, time.time(), flush=ended)
                if self._ended.is_set() and not self.reason.finishes:
                    if self.reason is Stop.PRIVATE:
                        continue
                    return  # stopped for a reason that also covers what was just heard
                if waiting and (ended or time.monotonic() - last_save >= (self.save_every or SAVE_EVERY_SECONDS)):
                    self._save(waiting)
                    last_save = time.monotonic()
                if ended:
                    return
        except Refused as exc:
            self.unsaved = True
            self.stop({"disabled": Stop.PAUSED, "paused": Stop.PAUSED, "locked": Stop.LOCKED}.get(
                exc.reason, Stop.REFUSED))
        except Unavailable:
            self.unsaved = True
            self.stop(Stop.GONE)
        except Exception:
            # Never report the error itself: it could hold what was said.
            self.unsaved = True
            self.stop(Stop.ENGINE)
        finally:
            for chunker in chunkers:
                chunker.clear()
            for source in self._sources:
                source.buffer.clear()

    def _save(self, waiting: list[Piece]) -> None:
        """Send whole pieces, as many as fit in each note, and forget each one once it is stored."""
        waiting.sort()
        while waiting:
            count, length = 1, len(waiting[0].text)
            while count < len(waiting) and length + 1 + len(waiting[count].text) <= MAX_CHARS:
                length += 1 + len(waiting[count].text)
                count += 1
            note = waiting[:count]
            try:
                self._client.save(" ".join(piece.text for piece in note), _iso(note[0].started_at),
                                  _iso(max(piece.ended_at for piece in note)), self._title)
                self.saved += 1
            except NotSaved:
                self.withheld += 1
            del waiting[:count]
