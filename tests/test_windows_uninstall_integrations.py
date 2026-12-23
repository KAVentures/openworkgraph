"""The Windows uninstaller removes OWG-managed AI app integrations first.

Like the macOS and Linux uninstallers, it must not leave MCP connections or
hooks pointing at a runtime it has just deleted, and it must not report a
removal that did not happen.
"""
from __future__ import annotations

import os
import re
import shutil
import socket
import re
import subprocess
import sys
from pathlib import Path

import pytest

from server.connections import CLIENTS

ROOT = Path(__file__).resolve().parents[1]
INSTALLERS = ROOT / "platform" / "distribution" / "installers"
SHELL = shutil.which("pwsh") or shutil.which("powershell")

FAKE_CONNECT = r'''
import os, sys
action, client = sys.argv[1], sys.argv[2]
with open(os.environ["OWG_TEST_CALLS"], "a", encoding="utf-8") as calls:
    calls.write(f"{action} {client}\n")
raise SystemExit(1 if client == os.environ.get("OWG_TEST_FAIL_CLIENT") else 0)
'''


def _port_busy() -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.2)
        return probe.connect_ex(("127.0.0.1", 8787)) == 0


needs_shell = pytest.mark.skipif(SHELL is None, reason="PowerShell is required to run the Windows uninstaller")


def _install(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    install = tmp_path / "LocalAppData" / "OpenWorkGraph"
    (install / "data" / "screenshots").mkdir(parents=True)
    (install / "data" / "workflow_observer.db").write_bytes(b"evidence")
    (install / "owg_connect.py").write_text(FAKE_CONNECT, encoding="utf-8")
    logs = tmp_path / "LocalAppData" / "OpenWorkGraph-logs"
    logs.mkdir()
    programs = tmp_path / "Programs"
    programs.mkdir()
    (programs / "OpenWorkGraph.lnk").write_bytes(b"shortcut")
    env = os.environ.copy()
    env.update({
        "LOCALAPPDATA": str(tmp_path / "LocalAppData"),
        "OWG_START_MENU_DIR": str(programs),
        "OWG_UNINSTALL_PYTHON": sys.executable,
        "OWG_TEST_CALLS": str(tmp_path / "calls.txt"),
    })
    return install, env


def _says(result: subprocess.CompletedProcess, message: str) -> bool:
    """PowerShell colours errors and wraps them to the console width, even mid-word."""
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result.stdout + result.stderr)
    text = re.sub(r"\n\s*\|", "", text)
    return "".join(message.split()) in "".join(text.split())


def _uninstall(env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALLERS / "uninstall.ps1"), "-Yes"],
        env=env, capture_output=True, text=True, timeout=120)


@needs_shell
def test_integrations_are_removed_before_the_runtime_and_data(tmp_path):
    if _port_busy():
        pytest.skip("port 8787 is in use on this machine")
    install, env = _install(tmp_path)
    result = _uninstall(env)
    assert result.returncode == 0, result.stdout + result.stderr
    calls = (tmp_path / "calls.txt").read_text(encoding="utf-8").split()
    assert calls[0::2] == ["remove"] * len(CLIENTS)
    assert sorted(calls[1::2]) == sorted(CLIENTS)
    assert not install.exists() and not (tmp_path / "LocalAppData" / "OpenWorkGraph-logs").exists()
    assert not (tmp_path / "Programs" / "OpenWorkGraph.lnk").exists()
    assert "has been removed" in result.stdout


FAKE_STORE = r"""
import os, sys
with open(os.environ["OWG_TEST_CALLS"], "a", encoding="utf-8") as calls:
    calls.write("%s %s\n" % (sys.argv[1], os.path.basename(os.environ["WORKFLOW_OBSERVER_DATA"])))
"""


def _with_saved_content(install: Path) -> None:
    (install / "server").mkdir()
    (install / "server" / "__init__.py").write_text("", encoding="utf-8")
    (install / "server" / "captured_content.py").write_text(FAKE_STORE, encoding="utf-8")
    (install / "data" / "live").mkdir()
    (install / "data" / "live" / "captured_content.db").write_bytes(b"sealed")


@needs_shell
def test_the_key_for_saved_content_is_removed_from_the_system(tmp_path):
    if _port_busy():
        pytest.skip("port 8787 is in use on this machine")
    install, env = _install(tmp_path)
    _with_saved_content(install)
    result = _uninstall(env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "calls.txt").read_text(encoding="utf-8").splitlines()[len(CLIENTS):] == ["forget live"]
    assert not install.exists()


@pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None, reason="needs bash")
def test_the_mac_uninstaller_removes_the_key_for_saved_content_too(tmp_path):
    if _port_busy():
        pytest.skip("port 8787 is in use on this machine")
    install, env = _install(tmp_path)
    _with_saved_content(install)
    env.update({"HOME": str(tmp_path), "OWG_UNINSTALL_INSTALL_DIR": str(install),
                "OWG_APPLICATIONS_DIR": str(tmp_path / "Apps"), "OWG_SYSTEM_APPLICATIONS_DIR": str(tmp_path / "Sys")})
    result = subprocess.run(["bash", str(INSTALLERS / "uninstall.sh"), "--yes"], env=env, capture_output=True,
                            text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "calls.txt").read_text(encoding="utf-8").splitlines()[-1] == "forget live"
    assert not install.exists()


@needs_shell
def test_a_failed_integration_removal_keeps_the_runtime_and_data(tmp_path):
    if _port_busy():
        pytest.skip("port 8787 is in use on this machine")
    install, env = _install(tmp_path)
    env["OWG_TEST_FAIL_CLIENT"] = "cursor"
    result = _uninstall(env)
    assert result.returncode != 0
    assert _says(result, "Could not remove the cursor integration")
    assert (install / "data" / "workflow_observer.db").read_bytes() == b"evidence"
    assert (tmp_path / "Programs" / "OpenWorkGraph.lnk").exists()
    assert "has been removed" not in result.stdout


@needs_shell
def test_a_missing_runtime_python_removes_nothing(tmp_path):
    if _port_busy():
        pytest.skip("port 8787 is in use on this machine")
    install, env = _install(tmp_path)
    env["OWG_UNINSTALL_PYTHON"] = str(tmp_path / "missing-python")
    result = _uninstall(env)
    assert result.returncode != 0
    assert _says(result, "Python was not found")
    assert (install / "data" / "workflow_observer.db").exists()
    assert not (tmp_path / "calls.txt").exists()


def test_every_uninstaller_removes_every_supported_client():
    for name in ("uninstall.sh", "uninstall_linux.sh"):
        text = (INSTALLERS / name).read_text(encoding="utf-8")
        listed = re.search(r"for client in ([a-z_ ]+); do", text).group(1).split()
        assert sorted(listed) == sorted(CLIENTS), name
    windows = (INSTALLERS / "uninstall.ps1").read_text(encoding="utf-8")
    listed = re.findall(r'"([a-z_]+)"', re.search(r"foreach \(\$ClientId in @\(([^)]*)\)\)", windows).group(1))
    assert sorted(listed) == sorted(CLIENTS)
