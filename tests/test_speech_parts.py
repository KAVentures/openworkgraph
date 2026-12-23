"""Speech recognition is fetched on request: only the pinned files, all of them or none."""
from __future__ import annotations

import hashlib
import io
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from collector.meeting import models, parts

ROOT = Path(__file__).resolve().parents[1]


def _wheel(name: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(f"{name}/__init__.py", f"NAME = {name!r}\n")
    return out.getvalue()


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setenv("OWG_MEETING_MODELS", str(tmp_path / "models"))
    monkeypatch.setattr(parts, "built_in", lambda: False)
    served = {f"https://files.pythonhosted.org/{name}-1-py3-none-any.whl": _wheel(name)
              for name in ("owg_part_one", "owg_part_two")}
    wanted = [{"url": url, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} for url, data in served.items()]
    monkeypatch.setattr(parts, "files", lambda: wanted)
    monkeypatch.setattr(sys, "path", list(sys.path))
    return served, wanted, (lambda url, timeout: io.BytesIO(served[url])), tmp_path / "speech"


def test_the_parts_are_unpacked_once_and_loaded_last(world):
    _served, wanted, opener, folder = world
    total = sum(file["bytes"] for file in wanted)
    seen = []
    assert not parts.ready() and parts.missing_bytes() == total
    (folder / "older-version").mkdir(parents=True)
    parts.download(opener=opener, progress=lambda done, of: seen.append((done, of)))
    assert seen[-1] == (total, total) and parts.ready() and parts.missing_bytes() == 0
    assert list(folder.iterdir()) == [parts.installed()]
    parts.download(opener=None)  # nothing left to fetch
    parts.activate()
    parts.activate()
    assert sys.path[-1] == str(parts.installed()) and sys.path.count(sys.path[-1]) == 1
    import owg_part_two
    assert owg_part_two.NAME == "owg_part_two"


@pytest.mark.parametrize("change", [lambda data: data[:-1] + b"x", lambda data: data[:-1], lambda data: data + b"x"])
def test_a_changed_file_leaves_nothing_behind(world, change):
    served, wanted, opener, folder = world
    served[wanted[1]["url"]] = change(served[wanted[1]["url"]])
    with pytest.raises(models.ModelError):
        parts.download(opener=opener)
    assert not parts.ready() and list(folder.iterdir()) == []


def test_a_lost_connection_is_reported_and_can_be_tried_again(world):
    _served, _wanted, opener, folder = world

    def broken(_url, timeout):
        raise OSError

    with pytest.raises(models.ModelError):
        parts.download(opener=broken)
    parts.download(opener=opener)
    assert parts.ready() and len(list(folder.iterdir())) == 1


@pytest.mark.parametrize("platform_name,mac,libc,expected", [
    ("macosx-11.0-arm64", "14.5", ("", ""), "macosx-arm64"), ("macosx-11.0-arm64", "13.6", ("", ""), ""),
    ("linux-x86_64", "", ("glibc", "2.39"), "linux-x86_64"), ("linux-x86_64", "", ("glibc", "2.27"), ""),
    ("linux-x86_64", "", ("", ""), ""), ("win-amd64", "", ("", ""), "win-amd64")])
def test_only_systems_the_files_run_on_are_offered_them(monkeypatch, platform_name, mac, libc, expected):
    monkeypatch.setattr(parts.sysconfig, "get_platform", lambda: platform_name)
    monkeypatch.setattr(parts.platform, "mac_ver", lambda: (mac, ("", "", ""), ""))
    monkeypatch.setattr(parts.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(parts.platform, "libc_ver", lambda: libc)
    assert parts._system() == expected
    monkeypatch.setattr(parts.sys, "version_info", (3, 12, 1))
    assert bool(parts.files()) == bool(expected)
    monkeypatch.setattr(parts.sys, "version_info", (3, 11, 9))
    assert parts.files() == []


def test_the_pinned_files_match_the_lock_file():
    result = subprocess.run([sys.executable, "scripts/pin_speech_parts.py"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
