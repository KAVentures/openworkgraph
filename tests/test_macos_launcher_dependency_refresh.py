"""The macOS launcher refreshes dependencies when an upgrade changes them.

Runs the launcher's own dependency block with a stub uv and a stub package
identity, so the behaviour is checked on any POSIX runner, not only on macOS.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "platform" / "distribution" / "launchers" / "START_ON_MAC.command"

pytestmark = pytest.mark.skipif(os.name == "nt" or not shutil.which("bash") or not shutil.which("shasum"),
                                reason="needs a POSIX bash and shasum")


def _dependency_block() -> str:
    source = LAUNCHER.read_text(encoding="utf-8")
    start = source.index('DEPS_STAMP=".venv/.owg-deps-stamp"')
    end = source.index('printf \'%s\\n\' "$DEPS_HASH" > "$DEPS_STAMP"')
    end = source.index("\n", end) + 1
    return source[start:end].replace("/usr/bin/shasum", shutil.which("shasum"))


def _executable(path: Path, body: str) -> None:
    path.write_text("#!/bin/bash\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _install(tmp_path: Path, state: str = "current", uv_status: int = 0) -> Path:
    (tmp_path / ".venv" / "bin").mkdir(parents=True, exist_ok=True)
    _executable(tmp_path / ".venv" / "bin" / "python", f'echo {state}\n')
    _executable(tmp_path / "uv", f'echo "$*" >> "$(dirname "$0")/uv.log"\nexit {uv_status}\n')
    if not (tmp_path / "pyproject.toml").exists():
        (tmp_path / "pyproject.toml").write_text('[project]\nname = "openworkgraph"\ndependencies = ["httpx"]\n')
    return tmp_path


def _launch(install: Path) -> subprocess.CompletedProcess[str]:
    script = "set -u\ntrap 'exit 1' ERR\nUV_BIN=./uv\n" + _dependency_block()
    return subprocess.run([shutil.which("bash")], input=script, cwd=install, capture_output=True, text=True)


def _uv_calls(install: Path) -> list[str]:
    log = install / "uv.log"
    return log.read_text().splitlines() if log.exists() else []


def test_upgrade_refreshes_dependencies_only_when_pyproject_changes(tmp_path):
    install = _install(tmp_path)

    # An install from before this check has no stamp: refresh once.
    assert _launch(install).returncode == 0
    assert _uv_calls(install) == ["pip install --python .venv/bin/python -e .[desktop]"]
    assert (install / ".venv" / ".owg-deps-stamp").exists()

    # A restart with unchanged dependencies does not reinstall.
    assert _launch(install).returncode == 0
    assert len(_uv_calls(install)) == 1

    # An upgrade that adds a dependency reinstalls.
    (install / "pyproject.toml").write_text('[project]\nname = "openworkgraph"\ndependencies = ["httpx", "rich"]\n')
    result = _launch(install)
    assert result.returncode == 0
    assert "Updating OpenWorkGraph dependencies" in result.stdout
    assert len(_uv_calls(install)) == 2


def test_failed_refresh_is_retried_on_next_launch(tmp_path):
    install = _install(tmp_path, uv_status=1)
    assert _launch(install).returncode != 0
    assert not (install / ".venv" / ".owg-deps-stamp").exists()

    _install(tmp_path, uv_status=0)
    assert _launch(install).returncode == 0
    assert len(_uv_calls(install)) == 2
    assert (install / ".venv" / ".owg-deps-stamp").exists()


def test_legacy_and_missing_installs_still_migrate_and_record_the_stamp(tmp_path):
    legacy = _install(tmp_path / "legacy", state="legacy")
    assert _launch(legacy).returncode == 0
    assert _uv_calls(legacy) == ["pip uninstall --python .venv/bin/python workflow-observer",
                                 "pip install --python .venv/bin/python --reinstall-package openworkgraph -e .[desktop]"]
    missing = _install(tmp_path / "missing", state="missing")
    assert _launch(missing).returncode == 0
    assert _uv_calls(missing) == ["pip install --python .venv/bin/python -e .[desktop]"]
    for install in (legacy, missing):
        assert (install / ".venv" / ".owg-deps-stamp").exists()
