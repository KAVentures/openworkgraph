"""Sound in memory only. Nothing here writes audio to disk."""
from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time

RATE = 16000
SAMPLE_BYTES = 2
MAX_BACKLOG_SECONDS = 180
LOOK_SECONDS = 1.0
SILENT_DEVICE_SECONDS = 5.0


class DeviceLost(Exception):
    pass


class Buffer:
    """Signed 16-bit mono audio waiting to be transcribed, at most three minutes of it."""

    def __init__(self, limit_seconds: int = MAX_BACKLOG_SECONDS):
        self._lock, self._data = threading.Lock(), bytearray()
        self._limit = limit_seconds * RATE * SAMPLE_BYTES
        self.dropped_seconds = 0.0
        self.last_data = time.monotonic()

    def add(self, data: bytes) -> None:
        with self._lock:
            self._data.extend(data)
            self.last_data = time.monotonic()
            if (extra := len(self._data) - self._limit) > 0:
                extra += extra % SAMPLE_BYTES
                self._data[:extra] = bytes(extra)
                del self._data[:extra]
                self.dropped_seconds += extra / SAMPLE_BYTES / RATE

    def take(self) -> bytearray:
        with self._lock:
            data = self._data
            whole = len(data) - len(data) % SAMPLE_BYTES
            self._data = bytearray(data[whole:])
            del data[whole:]
            return data

    def clear(self) -> None:
        with self._lock:
            self._data[:] = bytes(len(self._data))
            self._data.clear()


class Microphone:
    """The chosen or default input device, through PortAudio."""

    label = "microphone"

    def __init__(self, device: int | str | None = None):
        self.buffer, self._device, self._stream = Buffer(), device, None

    def open(self) -> None:
        import sounddevice

        token = self._token = object()

        def receive(data, _frames, _timing, _status):
            # A callback may still arrive while the device closes. It must not add sound.
            if self._token is not token:
                raise sounddevice.CallbackAbort
            self.buffer.add(bytes(data))

        try:
            self._stream = sounddevice.RawInputStream(
                samplerate=RATE, channels=1, dtype="int16", blocksize=RATE // 10, device=self._device, callback=receive)
            self.buffer.last_data = time.monotonic()
            self._stream.start()
        except Exception as exc:
            self.close()
            raise DeviceLost from exc

    def working(self) -> bool:
        stream = self._stream
        try:
            return (stream is not None and stream.active
                    and time.monotonic() - self.buffer.last_data < SILENT_DEVICE_SECONDS)
        except Exception:  # closed a moment ago by another thread, or the device is gone
            return False

    def close(self) -> None:
        self._token = None
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.close()


class ComputerSound:
    """What the computer plays, on Linux with PulseAudio or PipeWire's PulseAudio service."""

    label = "computer sound"

    def __init__(self, monitor: str):
        self.buffer, self._monitor, self._process = Buffer(), monitor, None

    @classmethod
    def find(cls) -> str | None:
        """The monitor of the current default output, or None where this is not supported."""
        if not sys.platform.startswith("linux") or not shutil.which("parec") or not shutil.which("pactl"):
            return None
        wanted = cls._ask("get-default-sink").strip() + ".monitor"
        return wanted if cls._exists(wanted) else None

    @staticmethod
    def _ask(*question: str) -> str:
        try:
            return subprocess.run(["pactl", *question], capture_output=True, text=True, timeout=5, check=True).stdout
        except (OSError, subprocess.SubprocessError):
            return ""

    @classmethod
    def _exists(cls, monitor: str) -> bool:
        lines = cls._ask("list", "short", "sources").splitlines()
        return monitor in {line.split("\t")[1] for line in lines if "\t" in line}

    def open(self) -> None:
        try:
            self._process = subprocess.Popen(
                ["parec", f"--device={self._monitor}", "--format=s16le", f"--rate={RATE}", "--channels=1",
                 "--latency-msec=100"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise DeviceLost from exc
        self._next_look = 0.0
        threading.Thread(target=self._read, args=(self._process,), daemon=True).start()

    def _read(self, process) -> None:
        while data := process.stdout.read1(RATE // 5):
            if self._process is not process:
                return
            self.buffer.add(data)

    def working(self) -> bool:
        # Silence proves nothing here. When an output disappears, the sound system quietly moves
        # its listeners to another source, such as the microphone, so look for the output itself.
        process = self._process
        if process is None or process.poll() is not None:
            return False
        if time.monotonic() >= self._next_look:
            self._next_look = time.monotonic() + LOOK_SECONDS
            return self._exists(self._monitor)
        return True

    def close(self) -> None:
        process, self._process = self._process, None
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
