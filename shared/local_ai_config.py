"""The saved local AI setting (``local_ai.json``) written by dashboard setup.

Readers use it only as a default when nothing explicit is configured. A file
that is not exactly what setup writes (loopback base URL that matches the
port, known runtime, strict model ID) is ignored, so a damaged or edited file
can never point OpenWorkGraph at another host.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .ai_implementation_local_model import MODEL

FORMAT = "owg.local-ai.v1"
FILENAME = "local_ai.json"
RUNTIMES = ("ollama", "llama.cpp")
_ROOT = Path(__file__).resolve().parents[1]


def default_path() -> Path:
    """Same data folder as the server (``WORKFLOW_OBSERVER_DATA`` or ``<repo>/data``)."""
    return Path(os.getenv("WORKFLOW_OBSERVER_DATA", _ROOT / "data")) / FILENAME


def load(path: Path | None = None) -> dict[str, Any] | None:
    try:
        data = json.loads((path or default_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return None
    runtime, port, model = data.get("runtime"), data.get("port"), data.get("model")
    if (runtime not in RUNTIMES or type(port) is not int or not 1 <= port <= 65535
            or not isinstance(model, str) or not MODEL.fullmatch(model)
            or data.get("base_url") != f"http://127.0.0.1:{port}/v1"):
        return None
    return {"format": FORMAT, "runtime": runtime, "port": port, "base_url": data["base_url"], "model": model,
            "checked_at": data.get("checked_at") if isinstance(data.get("checked_at"), str) else None}
