"""Speech recognition's own libraries. They are large, so they are fetched only when someone turns transcription on.

speech_parts.json names each file with its size and SHA-256. Nothing else is ever fetched or loaded from here.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform
import shutil
import sys
import sysconfig
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from .models import ModelError, folder as models_folder

LIST = Path(__file__).with_name("speech_parts.json")
PYTHON = (3, 12)  # what the installers use
DONE = "complete"
UNSUPPORTED = "Meeting transcription is not available for this computer. Everything else works."


def built_in() -> bool:
    """Whether this Python already has them, as with the "desktop" extra."""
    return all(importlib.util.find_spec(name) is not None for name in ("faster_whisper", "sounddevice"))


def _system() -> str:
    name = sysconfig.get_platform()
    if name.startswith("macosx-"):  # macosx-11.0-arm64: which macOS Python was built for says nothing about this one
        new_enough = int((platform.mac_ver()[0] or "0").split(".")[0]) >= 14
        machine = platform.machine()
        return f"macosx-{machine}" if new_enough else ""
    if name.startswith("linux-"):
        library, version = platform.libc_ver()
        return name if library == "glibc" and tuple(map(int, version.split(".")[:2])) >= (2, 28) else ""
    return name


def files() -> list[dict[str, Any]]:
    """What this computer needs, or nothing when it is not supported."""
    if sys.version_info[:2] != PYTHON:
        return []
    return json.loads(LIST.read_text(encoding="utf-8")).get(_system(), [])


def _place(wanted: list[dict[str, Any]]) -> Path:
    # Named after its contents, so an update with other files never mixes with older ones.
    name = hashlib.sha256("".join(file["sha256"] for file in wanted).encode()).hexdigest()[:16]
    return models_folder().parent / "speech" / name


def installed() -> Path | None:
    wanted = files()
    return place if wanted and ((place := _place(wanted)) / DONE).is_file() else None


def missing_bytes() -> int:
    """How much there is still to download."""
    return 0 if built_in() or installed() else sum(file["bytes"] for file in files())


def ready() -> bool:
    return built_in() or installed() is not None


def activate() -> None:
    """Let this process load them. OpenWorkGraph's own libraries stay first."""
    if not built_in() and (place := installed()) and str(place) not in sys.path:
        sys.path.append(str(place))
        importlib.invalidate_caches()


def download(*, opener=urllib.request.urlopen, progress=lambda _done, _total: None) -> None:
    """Fetch and unpack every file, or leave nothing behind."""
    wanted = files()
    if not wanted:
        raise ModelError(UNSUPPORTED)
    place, total, done = _place(wanted), sum(file["bytes"] for file in wanted), 0
    if (place / DONE).is_file():
        return
    try:
        place.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".new-", dir=place.parent, ignore_cleanup_errors=True) as work:
            ready_to_use = Path(work) / "parts"
            ready_to_use.mkdir()
            for file in wanted:
                name, seen, check = file["url"].rsplit("/", 1)[1], 0, hashlib.sha256()
                archive = Path(work) / "archive.zip"
                with opener(file["url"], timeout=60) as response, archive.open("wb") as out:
                    while block := response.read(1 << 20):
                        seen += len(block)
                        if seen > file["bytes"]:
                            break
                        check.update(block)
                        out.write(block)
                        progress(done + seen, total)
                if seen != file["bytes"] or check.hexdigest() != file["sha256"]:
                    raise ModelError(f"{name} did not match its expected size and checksum. It was not kept.")
                with zipfile.ZipFile(archive) as wheel:
                    wheel.extractall(ready_to_use)
                done += seen
            (ready_to_use / DONE).touch()
            if place.exists():  # unfinished, or it would have been used above
                shutil.rmtree(place)
            os.replace(ready_to_use, place)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ModelError(f"Could not download speech recognition: {type(exc).__name__}") from exc
    for old in place.parent.iterdir():  # an earlier version's files
        if old != place and old.is_dir():
            shutil.rmtree(old, ignore_errors=True)
