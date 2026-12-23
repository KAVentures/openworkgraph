"""The speech models the add-on accepts, and the one command that downloads them."""
from __future__ import annotations

import hashlib
import os
import sys
import urllib.request
from pathlib import Path
from typing import NamedTuple

_TOKENIZER = ("tokenizer.json", 2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab")
_VOCABULARY = ("vocabulary.txt", 459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913")


class Model(NamedTuple):
    repository: str
    revision: str
    files: tuple[tuple[str, int, str], ...]  # name, bytes, SHA-256
    note: str
    license: str = "MIT (OpenAI Whisper, converted by Systran)"
    language: str | None = None  # the only language it is good at

    @property
    def size(self) -> int:
        return sum(size for _name, size, _digest in self.files)


# Whisper weights in CTranslate2 format, each pinned to one revision. The first installed one is the default.
MODELS = {
    "small": Model("Systran/faster-whisper-small", "536b0662742c02347bc0e980a01041f333bce120", (
        ("config.json", 2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
        ("model.bin", 483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
        _TOKENIZER, _VOCABULARY), "recommended, about 100 languages"),
    "swedish": Model("KBLab/kb-whisper-small", "3564d61a42fc210ceaa55a22a96dd64478959c78", (
        ("config.json", 3690, "140db3a6a718f234e0b6ddbd12841fde9180b97b8689840601d4f4acc8c1d4e1"),
        ("model.bin", 483547016, "58bf16e6878108f898c4db7983d0f4ec01c4891500f7a2b3a2c9ce98b3c0029d"),
        ("tokenizer.json", 3931232, "b2eda7f36f7ca45f3be94a568f1623453b4246083013dfe5db3fe43b9b35dd1b"),
        ("vocabulary.json", 1068103, "5ad28279db5e546349708b9a74736e2c018737ac5a600f1048f1f26c99b85b47")),
        "recommended for meetings in Swedish", "Apache-2.0 (National Library of Sweden, KBLab)", "sv"),
    "base": Model("Systran/faster-whisper-base", "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66", (
        ("config.json", 2309, "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a"),
        ("model.bin", 145217532, "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9"),
        _TOKENIZER, _VOCABULARY), "faster and clearly less accurate, especially outside English"),
}


class ModelError(Exception):
    """The message is shown to the person."""


def folder() -> Path:
    if override := os.getenv("OWG_MEETING_MODELS"):
        return Path(override)
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "openworkgraph-meeting" / "models"


def installed(name: str) -> Path | None:
    """The model's folder when every file is there at its full size. Checksums were checked on download."""
    place = folder() / name
    complete = all((place / file).is_file() and (place / file).stat().st_size == size
                   for file, size, _digest in MODELS[name].files)
    return place if complete else None


def describe(name: str) -> str:
    model = MODELS[name]
    lines = [f"Speech model:  {name} ({model.note})",
             f"Download:      {model.size / 1e6:.0f} MB from https://huggingface.co/{model.repository}",
             f"Revision:      {model.revision}",
             f"License:       {model.license}",
             f"Saved in:      {folder() / name}", "SHA-256:"]
    return "\n".join(lines + [f"  {digest}  {file}" for file, _size, digest in model.files])


def download(name: str, *, opener=urllib.request.urlopen, progress=lambda _done, _total: None) -> Path:
    """Fetch each file, keeping it only if its size and SHA-256 match."""
    model, place, done = MODELS[name], folder() / name, 0
    place.mkdir(parents=True, exist_ok=True)
    for file, size, digest in model.files:
        partial = place / (file + ".part")
        address = f"https://huggingface.co/{model.repository}/resolve/{model.revision}/{file}"
        seen, check = 0, hashlib.sha256()
        try:
            with opener(address, timeout=60) as response, partial.open("wb") as out:
                while block := response.read(1 << 20):
                    seen += len(block)
                    if seen > size:
                        break
                    check.update(block)
                    out.write(block)
                    progress(done + seen, model.size)
            if seen != size or check.hexdigest() != digest:
                raise ModelError(f"{file} did not match its expected size and checksum. It was not kept.")
            os.replace(partial, place / file)
        except OSError as exc:
            raise ModelError(f"Could not download {file}: {type(exc).__name__}") from exc
        finally:
            partial.unlink(missing_ok=True)
        done += size
    return place
