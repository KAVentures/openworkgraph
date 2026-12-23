"""Writes collector/meeting/speech_parts.json: the exact files meeting transcription downloads when someone turns it on.

They come from uv.lock, so an update there is all it takes: python scripts/pin_speech_parts.py --write
Only what the "desktop" extra adds to the normal install is listed, for the Python 3.12 that the installers use.
"""
from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "collector" / "meeting" / "speech_parts.json"
# Newest acceptable system version first in each list. Everything here runs on the version named in SYSTEMS.
SYSTEMS = {
    "macosx-arm64": ("macosx_14_0_arm64", "macosx_11_0_arm64", "macosx_10_6_universal2", "macosx_10_9_universal2"),
    "win-amd64": ("win_amd64",),
    "linux-x86_64": ("manylinux_2_28_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64"),
    "linux-aarch64": ("manylinux_2_28_aarch64", "manylinux_2_17_aarch64", "manylinux2014_aarch64"),
}


def _closure(packages: dict, start: list[str]) -> set[str]:
    found: set[str] = set()
    waiting = list(start)
    while waiting:
        name = waiting.pop()
        if name not in found:
            found.add(name)
            waiting += [item["name"] for package in packages[name] for item in package.get("dependencies", [])]
    return found


def _for_312(name: str, versions: list[dict]) -> dict:
    """The version meant for Python 3.12 when the lock holds more than one."""
    fitting = [package for package in versions if not package.get("resolution-markers")
               or any("python_full_version < '3.12'" not in marker for marker in package["resolution-markers"])]
    if len(fitting) != 1:
        raise SystemExit(f"Cannot tell which {name} is for Python 3.12")
    return fitting[0]


def _wheel(package: dict, systems: tuple[str, ...]) -> dict | None:
    best = None
    for wheel in package.get("wheels", []):
        python, abi, platform = wheel["url"].rsplit("/", 1)[1].removesuffix(".whl").rsplit("-", 3)[1:]
        if abi == "cp312" and python == "cp312" or abi == "abi3" and int(python[3:]) <= 12 or abi == "none" and "py3" in python:
            tags = platform.split(".")
            rank = min([systems.index(tag) for tag in tags if tag in systems] or ([len(systems)] if platform == "any" else [99]))
            if rank < 99 and (best is None or rank < best[0]):
                best = (rank, wheel)
    return best and best[1]


def build() -> dict:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    packages: dict[str, list[dict]] = {}
    for package in lock["package"]:
        packages.setdefault(package["name"], []).append(package)
    project = packages["openworkgraph"][0]
    base = _closure(packages, [item["name"] for item in project["dependencies"]])
    extra = _closure(packages, [item["name"] for item in project["optional-dependencies"]["desktop"]]) - base
    out = {}
    for system, tags in SYSTEMS.items():
        files = []
        for name in sorted(extra):
            wheel = _wheel(_for_312(name, packages[name]), tags)
            if wheel is None:
                raise SystemExit(f"{name} has no file for {system}")
            files.append({"url": wheel["url"], "bytes": wheel["size"], "sha256": wheel["hash"].removeprefix("sha256:")})
        out[system] = files
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    write = parser.parse_args().write
    text = json.dumps(build(), indent=1) + "\n"
    if write:
        OUT.write_text(text, encoding="utf-8")
    elif not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
        print("speech_parts.json does not match uv.lock. Run: python scripts/pin_speech_parts.py --write", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
