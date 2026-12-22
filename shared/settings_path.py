"""Where OpenWorkGraph's settings file (config.json) lives.

config.json holds the never-record lists, full screen capture and the AI
context level, so every component that reads or saves it (dashboard routes,
browser routes, the recorder, the launcher, organization connector commands)
must agree on one file. They all ask here.

``WORKFLOW_OBSERVER_CONFIG`` names the file when set. Otherwise the file is
``config.json`` in the caller's default folder: the installation folder for
the app and recorder, the working folder for the organization connector
commands (their documented default).
"""

from __future__ import annotations

import os
from pathlib import Path

SETTINGS_ENV = "WORKFLOW_OBSERVER_CONFIG"
INSTALL_ROOT = Path(__file__).resolve().parents[1]


def settings_path(default_dir: Path | str | None = None) -> Path:
    """Return the absolute path of config.json, by the one rule above."""
    override = os.environ.get(SETTINGS_ENV, "").strip()
    if override:
        return Path(override).expanduser().absolute()
    folder = INSTALL_ROOT if default_dir is None else Path(default_dir)
    return (folder / "config.json").absolute()
