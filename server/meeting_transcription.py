"""Opens the meeting window and downloads what it needs, when the person asks for it in Privacy.

The window is its own process, which ends soon after OpenWorkGraph does. It asks for consent before each session and shows that it is recording.
Nothing here listens to anything.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from .captured_content import Declined, get_policy

ROOT = Path(__file__).resolve().parents[1]
LABELS = {"small": "Most languages", "swedish": "Swedish only, more accurate", "base": "Most languages, small and less accurate"}
_LOCK = threading.RLock()
_download: dict[str, Any] = {}
_window: subprocess.Popen | None = None
_errors: Any = None


def missing_part() -> str:
    """What this computer lacks and OpenWorkGraph cannot download, or an empty text. Loads no engine."""
    from collector.meeting import parts
    if importlib.util.find_spec("tkinter") is None or not (parts.ready() or parts.files()):
        return parts.UNSUPPORTED
    if sys.platform.startswith("linux"):
        from ctypes.util import find_library
        if not find_library("portaudio"):
            return "Linux needs one more package for the microphone: libportaudio2 (portaudio on Fedora and Arch)."
    return ""


def status() -> dict[str, Any]:
    from collector.meeting import models, parts
    engine = parts.missing_bytes()

    def there(name: str) -> bool:
        return models.installed(name) is not None

    with _LOCK:
        running = _window is not None and _window.poll() is None
        return {
            "missing": missing_part(), "window_open": running, "problem": "" if running else _problem(),
            # "megabytes" is all there is to download: the model, and speech recognition itself the first time.
            "models": [{"name": name, "label": LABELS[name],
                        "megabytes": round(((0 if engine and there(name) else model.size) + engine) / 1e6),
                        "source": f"huggingface.co/{model.repository}" + (" and pypi.org" if engine else ""),
                        "license": model.license, "installed": there(name) and not engine}
                       for name, model in models.MODELS.items()],
            "download": dict(_download) or None}


def window_open() -> bool:
    return _window is not None and _window.poll() is None


def _problem() -> str:
    """The window's own last words when it could not open. They never hold what was said."""
    if _window is None or _window.poll() in (None, 0) or _errors is None:
        return ""
    try:
        _errors.seek(0)
        lines = _errors.read(20_000).decode("utf-8", "replace").strip().splitlines()
    except (OSError, ValueError):
        lines = []
    said = lines[-1].partition("error: ")[2] if lines else ""
    return said or "The meeting window could not be opened."


def _model(name: Any) -> str:
    from collector.meeting import models
    if not isinstance(name, str) or name not in models.MODELS:
        raise ValueError("Unknown speech model")
    return name


def start_download(name: Any) -> dict[str, Any]:
    name = _model(name)
    with _LOCK:
        if not any(get_policy()[kind]["enabled"] for kind in ("transcript", "sound")):
            raise Declined("disabled", "Turn on meeting transcripts or listening first")
        if not _download.get("running"):
            _download.clear()
            _download.update(name=name, running=True, done=0, total=0, error="")
            threading.Thread(target=_fetch, args=(name,), name="owg-speech-model", daemon=True).start()
    return status()


def _fetch(name: str) -> None:
    from collector.meeting import models, parts
    before = 0
    engine = parts.missing_bytes()
    everything = engine + (models.MODELS[name].size if models.installed(name) is None else 0)

    def progress(done: int, _total: int) -> None:
        _download.update(done=before + done, total=everything)

    error = ""
    try:
        if engine:
            parts.download(progress=progress)
            before = engine
        if models.installed(name) is None:
            models.download(name, progress=progress)
    except models.ModelError as exc:
        error = str(exc)
    except Exception as exc:
        error = f"The download failed: {type(exc).__name__}"
    with _LOCK:
        _download.update(running=False, error=error)


def ask_about_call(app: Any, port: int) -> dict[str, Any]:
    """Open the window for a call that started, unless it is open already. It asks, and does nothing by itself."""
    from collector.meeting import models
    from collector.meeting.calls import APPS
    if app not in APPS.values():
        raise ValueError("Unknown meeting app")
    if not get_policy()["transcript"]["ask_on_calls"]:
        raise Declined("disabled", "Asking about calls is turned off")
    open_window(next(filter(models.installed, models.MODELS), "small"), port, call=app)
    return {"asked": True}


def open_window(name: Any, port: int, *, call: str = "") -> dict[str, Any]:
    global _window, _errors
    from collector.meeting import models, parts
    name = _model(name)
    with _LOCK:
        if os.getenv("WORKFLOW_OBSERVER_MODE") == "demo":
            raise Declined("demo", "Meetings cannot be transcribed in demo mode")
        if not get_policy()["transcript"]["enabled"]:
            raise Declined("disabled", "Turn on meeting transcripts first")
        if missing := missing_part():
            raise Declined("missing", missing)
        if models.installed(name) is None or not parts.ready():
            raise Declined("no_model", "Download the speech model first")
        if _window is None or _window.poll() is not None:
            if _errors is not None:
                _errors.close()
            _errors = tempfile.TemporaryFile()
            env = {key: value for key, value in os.environ.items() if key != "WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP"}
            _window = subprocess.Popen(
                [sys.executable, "-m", "collector.meeting", "--model", name, "--server", f"http://127.0.0.1:{port}",
                 *(["--call", call] if call else [])],
                cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=_errors)
    return status()
