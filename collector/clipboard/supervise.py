"""Runs a reading process exactly while its switch in Privacy is on. Used by the app's launcher."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

CHECK_SECONDS = 2.0
RETRY_SECONDS = (5.0, 15.0, 60.0)
UNSUPPORTED = 3  # exit code: this computer cannot do it, so trying again would not help
STATUS_NAME = "captured_content_status.json"
WINDOW_STATUS_NAME = "window_text_status.json"
CALLS_STATUS_NAME = "meeting_calls_status.json"
SOUND_STATUS_NAME = "sound_status.json"


class ClipboardSupervisor:
    """A problem here never stops recording: it is shown in Privacy instead."""

    kind, module, status_name = "clipboard", "collector.clipboard", STATUS_NAME
    also = ""  # a second switch that must be on
    problem = "Reading the clipboard stopped unexpectedly. Trying again."

    def __init__(self, data_dir: Path, *, root: Path, env: dict[str, str], clock=time.monotonic, popen=subprocess.Popen):
        self._policy, self.status_path = data_dir / "captured_content_policy.json", data_dir / self.status_name
        self._root, self._env, self._clock, self._popen = root, env, clock, popen
        self._process, self._failures, self._next, self._gave_up = None, 0, 0.0, False
        self.status_path.unlink(missing_ok=True)

    def wanted(self) -> bool:
        try:
            chosen = json.loads(self._policy.read_text(encoding="utf-8"))[self.kind]
            return chosen["enabled"] is True and chosen["acknowledged"] is True and chosen.get(self.also, True) is True
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def tick(self) -> None:
        if self._clock() < self._next:
            return
        self._next = self._clock() + CHECK_SECONDS
        try:
            self._update()
        except OSError:
            self._failed()

    def _update(self) -> None:
        if not self.wanted():
            if self._process or self._failures or self._gave_up:
                self.stop()
            return
        if self._gave_up:
            return
        code = self._process.poll() if self._process else None
        if self._process and code is None:
            return
        if code == UNSUPPORTED:
            self._process, self._gave_up = None, True
            return  # the process has written why
        if self._process:
            self._process = None
            if code:
                self._failed()
                return
        self._process = self._popen(
            [sys.executable, "-m", self.module, "--status-file", str(self.status_path)],
            cwd=self._root, env=self._env)

    def _failed(self) -> None:
        self._next = self._clock() + RETRY_SECONDS[min(self._failures, len(RETRY_SECONDS) - 1)]
        self._failures += 1
        write_status(self.status_path, "failed", self.problem)

    def stop(self) -> None:
        process, self._process = self._process, None
        self._failures, self._gave_up = 0, False
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
        self.status_path.unlink(missing_ok=True)


class WindowTextSupervisor(ClipboardSupervisor):
    kind, module, status_name = "window_text", "collector.window_text", WINDOW_STATUS_NAME
    problem = "Reading desktop apps stopped unexpectedly. Trying again."


class CallsSupervisor(ClipboardSupervisor):
    kind, module, status_name, also = "transcript", "collector.meeting.calls", CALLS_STATUS_NAME, "ask_on_calls"
    problem = "Noticing calls stopped unexpectedly. Trying again."


class SoundSupervisor(ClipboardSupervisor):
    kind, module, status_name = "sound", "collector.meeting.always", SOUND_STATUS_NAME
    problem = "Listening stopped unexpectedly. Trying again."


def write_status(path: Path, state: str, detail: str = "") -> None:
    try:
        path.write_text(json.dumps({"state": state, "detail": detail}), encoding="utf-8")
    except OSError:
        pass
