"""Re-running or upgrading the Windows ZIP install keeps the person's data.

install.ps1 downloads the release ZIP and runs START_ON_WINDOWS.ps1 from it,
which mirrors the new application files into %LOCALAPPDATA%\\OpenWorkGraph and
refreshes the private Python environment. These tests run that launcher under
PowerShell with stand-ins for robocopy, uv and the private Python, and check
that an upgrade:

* keeps the data folder, config.json (settings and never-record lists), the
  private runtime and logs;
* leaves AI app integrations pointing at paths that still exist;
* refuses, before changing anything, while OpenWorkGraph is still running;
* restores the previous version if the upgrade fails part way;
* never mirrors over an install made by the Windows setup program.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "platform" / "distribution" / "launchers" / "START_ON_WINDOWS.ps1"
SHELL = shutil.which("pwsh") or shutil.which("powershell")

needs_shell = pytest.mark.skipif(SHELL is None, reason="PowerShell is required to run the Windows launcher")

# robocopy stand-in: /MIR copies the source tree and purges destination entries
# missing from it; /XD and /XF names are skipped for both copy and purge, as
# robocopy documents. OWG_TEST_ROBOCOPY_FAIL_FROM makes a copy from that source
# stop with exit code 8 after the first file, leaving a half-copied folder.
FAKE_ROBOCOPY = r'''
import os, shutil, sys
from fnmatch import fnmatchcase
from pathlib import Path

args = sys.argv[1:]
src, dst = Path(args[0]), Path(args[1])
xd, xf, mode = set(), set(), None
for arg in args[2:]:
    if arg.upper() in ("/XD", "/XF"):
        mode = arg.upper()
    elif arg.startswith("/"):
        mode = None
    elif mode == "/XD":
        xd.add(arg)
    elif mode == "/XF":
        xf.add(arg)
with open(os.environ["OWG_TEST_CALLS"], "a", encoding="utf-8") as calls:
    calls.write(f"robocopy {src} {dst}\n")
fail = os.environ.get("OWG_TEST_ROBOCOPY_FAIL_FROM")
fail = fail and os.path.realpath(fail) == os.path.realpath(src)
copied = 0

class Failed(Exception):
    pass

def mirror(s, d):
    global copied
    d.mkdir(parents=True, exist_ok=True)
    for entry in sorted(s.iterdir()):
        if entry.is_dir():
            if entry.name not in xd:
                mirror(entry, d / entry.name)
        elif not any(fnmatchcase(entry.name, pattern) for pattern in xf):
            if fail and copied:
                raise Failed()
            target = d / entry.name
            if target.is_dir():
                shutil.rmtree(target)
            shutil.copy2(entry, target)
            copied += 1
    for entry in sorted(d.iterdir()):
        if (s / entry.name).exists():
            continue
        if entry.is_dir():
            if entry.name not in xd:
                shutil.rmtree(entry)
        elif not any(fnmatchcase(entry.name, pattern) for pattern in xf):
            entry.unlink()

try:
    mirror(src, dst)
except Failed:
    raise SystemExit(8)
raise SystemExit(1 if copied else 0)
'''

# Private Python stand-in: reports the package identity and records start.py.
FAKE_PYTHON = r'''
import os, sys
from pathlib import Path
args = sys.argv[1:]
if args[:2] == ["-m", "shared.package_identity"]:
    print(os.environ.get("OWG_TEST_IDENTITY", "current"))
    raise SystemExit(0)
if args[:1] == ["start.py"]:
    version = Path("VERSION").read_text(encoding="utf-8").strip()
    with open(os.environ["OWG_TEST_CALLS"], "a", encoding="utf-8") as calls:
        calls.write(f"start {version} {' '.join(args[1:])}\n")
raise SystemExit(0)
'''

# uv stand-in: `pip install` records the installed version inside .venv, or,
# with OWG_TEST_UV_FAIL=1, leaves the environment half-updated and fails.
FAKE_UV = r'''
import os, sys
from pathlib import Path
args = sys.argv[1:]
with open(os.environ["OWG_TEST_CALLS"], "a", encoding="utf-8") as calls:
    calls.write("uv " + " ".join(args[:2]) + "\n")
if args[:2] == ["pip", "install"]:
    marker = Path(".venv") / "installed_version"
    if os.environ.get("OWG_TEST_UV_FAIL") == "1":
        marker.write_text("half-installed", encoding="utf-8")
        (Path(".venv") / "half_new_dependency.py").write_text("new", encoding="utf-8")
        raise SystemExit(2)
    marker.write_text(Path("VERSION").read_text(encoding="utf-8").strip(), encoding="utf-8")
raise SystemExit(0)
'''


def _script(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        # PowerShell needs native executables for the launcher's literal .exe
        # paths. Use the same console launcher as pip-installed entry points.
        import platform
        import zipfile
        from io import BytesIO
        from pip._vendor import distlib

        arch = "32" if sys.maxsize <= 2**32 else "64"
        if arch == "64" and platform.machine().lower() == "arm64":
            arch = "64-arm"
        stub = Path(distlib.__file__).with_name(f"t{arch}.exe")
        path = path.with_suffix(".exe")
        with path.open("wb") as stream:
            stream.write(stub.read_bytes())
            stream.write(f'#!"{sys.executable}"\n'.encode())
            # distlib locates the shebang using offsets relative to the ZIP payload.
            payload = BytesIO()
            with zipfile.ZipFile(payload, "w") as archive:
                archive.writestr(zipfile.ZipInfo("__main__.py"), body)
            stream.write(payload.getvalue())
        return path
    path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    path.chmod(0o755)
    return path


def _app_files(root: Path, version: str) -> None:
    """The application files a release ships (not user state)."""
    (root / "mcp_server").mkdir(parents=True, exist_ok=True)
    (root / "VERSION").write_text(version + "\n", encoding="utf-8")
    (root / "pyproject.toml").write_text(f'[project]\nname = "openworkgraph"\nversion = "{version}"\n', encoding="utf-8")
    (root / "start.py").write_text(f"# start {version}\n", encoding="utf-8")
    (root / "config.example.json").write_text(json.dumps({"excluded_apps": ["1Password"]}), encoding="utf-8")
    (root / "mcp_server" / "launcher.py").write_text(f"# launcher {version}\n", encoding="utf-8")
    (root / "owg_connect.py").write_text(f"# connect {version}\n", encoding="utf-8")
    (root / f"only_in_{version.replace('.', '_')}.py").write_text(version, encoding="utf-8")


def _release(tmp_path: Path, version: str) -> Path:
    """An unpacked release ZIP: the launcher sits in the application payload."""
    payload = tmp_path / f"OpenWorkGraph-Windows-v{version}" / ".openworkgraph-src"
    _app_files(payload, version)
    shutil.copy2(LAUNCHER, payload / "START_ON_WINDOWS.ps1")
    return payload


USER_STATE = {
    "config.json.last-good": b'{"excluded_apps":["Private"]}',
    ".config.json.lock": b"lock",
    ".config-save.tmp": b"pending settings",
    "data/workflow_observer.db": b"evidence database",
    "data/history_policy.json": b'{"keep_days": 30}',
    "data/collector_outbox.db": b"events not yet stored",
    "data/screenshots/capture-1.png": b"capture file",
    "data/auth/local_token": b"local secret",
    "config.json": json.dumps({
        "excluded_apps": ["1Password", "My Bank App"],
        "excluded_title_patterns": ["payroll"],
        "excluded_browser_host_patterns": ["*.hospital.example"],
        "ai_context": {"detail": "redacted"},
    }).encode(),
    ".venv/installed_version": b"0.1.0",
    ".runtime/python/cpython-3.12/python.exe": b"private interpreter",
    "logs/collector.log": b"log line",
}


def _existing_install(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    local = tmp_path / "LocalAppData"
    install = local / "OpenWorkGraph"
    _app_files(install, "0.1.0")
    (install / "START_ON_WINDOWS.ps1").write_text("# old launcher\n", encoding="utf-8")
    for relative, content in USER_STATE.items():
        target = install / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    _script(install / ".venv" / "Scripts" / "python.exe", FAKE_PYTHON)
    _script(install / ".runtime" / "bin" / "uv.exe", FAKE_UV)

    # A connected AI app: its MCP entry names the private Python and launcher.
    app_config = tmp_path / "AppData" / "Claude" / "claude_desktop_config.json"
    app_config.parent.mkdir(parents=True)
    app_config.write_text(json.dumps({"mcpServers": {"openworkgraph": {
        "command": str(install / ".venv" / "Scripts" / "python.exe"),
        "args": [str(install / "mcp_server" / "launcher.py"), "--client", "claude_desktop"],
    }}}), encoding="utf-8")

    bin_dir = tmp_path / "bin"
    _script(bin_dir / "robocopy", FAKE_ROBOCOPY)
    env = os.environ.copy()
    env.update({
        "LOCALAPPDATA": str(local),
        "APPDATA": str(tmp_path / "AppData"),
        "PATH": str(bin_dir) + os.pathsep + env.get("PATH", ""),
        "OWG_TEST_CALLS": str(tmp_path / "calls.txt"),
    })
    return install, env


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*")) if path.is_file()
    }


def _launch(payload: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(payload / "START_ON_WINDOWS.ps1")],
        env=env, capture_output=True, text=True, timeout=120)


def _says(result: subprocess.CompletedProcess, message: str) -> bool:
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result.stdout + result.stderr)
    return "".join(message.split()) in "".join(text.split())


def _calls(tmp_path: Path) -> list[str]:
    path = tmp_path / "calls.txt"
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def _port_busy() -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.2)
        return probe.connect_ex(("127.0.0.1", 8787)) == 0


@pytest.fixture
def port_free():
    if _port_busy():
        pytest.skip("port 8787 is in use on this machine")


@needs_shell
def test_upgrade_keeps_data_settings_runtime_and_replaces_the_application(tmp_path, port_free):
    install, env = _existing_install(tmp_path)
    payload = _release(tmp_path, "0.2.0")

    result = _launch(payload, env)

    assert result.returncode == 0, result.stdout + result.stderr
    for relative, content in USER_STATE.items():
        if relative != ".venv/installed_version":
            assert (install / relative).read_bytes() == content, relative
    settings = json.loads((install / "config.json").read_text(encoding="utf-8"))
    assert settings["excluded_apps"] == ["1Password", "My Bank App"]
    assert settings["excluded_title_patterns"] == ["payroll"]
    assert settings["excluded_browser_host_patterns"] == ["*.hospital.example"]
    # The application itself is the new version, without files the new release dropped.
    assert (install / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert (install / ".venv" / "installed_version").read_text(encoding="utf-8") == "0.2.0"
    assert (install / "only_in_0_2_0.py").exists()
    assert not (install / "only_in_0_1_0.py").exists()
    assert "start 0.2.0 --mode observe" in _calls(tmp_path)
    # No upgrade backup is left behind after success.
    assert not (tmp_path / "LocalAppData" / "OpenWorkGraph-upgrade-backup").exists()


@needs_shell
def test_reinstalling_the_same_version_keeps_everything(tmp_path, port_free):
    install, env = _existing_install(tmp_path)
    first = _launch(_release(tmp_path / "first", "0.2.0"), env)
    assert first.returncode == 0, first.stdout + first.stderr
    before = _snapshot(install)

    again = _launch(_release(tmp_path / "again", "0.2.0"), env)

    assert again.returncode == 0, again.stdout + again.stderr
    assert _snapshot(install) == before


@needs_shell
def test_upgrade_leaves_connected_ai_apps_pointing_at_paths_that_exist(tmp_path, port_free):
    install, env = _existing_install(tmp_path)
    app_config = tmp_path / "AppData" / "Claude" / "claude_desktop_config.json"
    before = app_config.read_bytes()

    result = _launch(_release(tmp_path, "0.2.0"), env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert app_config.read_bytes() == before
    entry = json.loads(before)["mcpServers"]["openworkgraph"]
    assert Path(entry["command"]).is_file()
    assert Path(entry["args"][0]).read_text(encoding="utf-8") == "# launcher 0.2.0\n"


@needs_shell
def test_upgrade_refuses_while_openworkgraph_is_running_and_changes_nothing(tmp_path, port_free):
    install, env = _existing_install(tmp_path)
    # An OpenWorkGraph process (for example an AI app's MCP server) running from the install.
    running = install / ".runtime" / "python" / ("owg-running" if sys.platform == "win32" else "sleep")
    if sys.platform == "win32":
        running = running.with_suffix(".exe")
        shutil.copyfile(Path(os.environ["SystemRoot"]) / "System32" / "ping.exe", running)
        command = [str(running), "-n", "60", "127.0.0.1"]
    else:
        # macOS can refuse to copy protected metadata from /bin/sleep.
        shutil.copyfile(shutil.which("sleep"), running)
        running.chmod(0o755)
        command = [str(running), "60"]
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL)
    try:
        time.sleep(0.3)
        assert process.poll() is None, "test process exited before the upgrade"
        before = _snapshot(install)
        result = _launch(_release(tmp_path, "0.2.0"), env)
    finally:
        process.kill()
        process.wait()

    assert result.returncode != 0
    assert _says(result, "OpenWorkGraph is still running")
    assert _snapshot(install) == before
    assert not any(call.startswith(("robocopy", "uv", "start")) for call in _calls(tmp_path))


@needs_shell
def test_a_copy_that_fails_part_way_restores_the_previous_version(tmp_path, port_free):
    install, env = _existing_install(tmp_path)
    before = _snapshot(install)
    payload = _release(tmp_path, "0.2.0")
    env["OWG_TEST_ROBOCOPY_FAIL_FROM"] = str(payload)

    result = _launch(payload, env)

    assert result.returncode != 0
    assert _says(result, "previous version was restored")
    assert _snapshot(install) == before
    assert not any(call.startswith("start") for call in _calls(tmp_path))
    assert not (tmp_path / "LocalAppData" / "OpenWorkGraph-upgrade-backup").exists()


@needs_shell
def test_a_failed_dependency_update_restores_the_previous_version(tmp_path, port_free):
    install, env = _existing_install(tmp_path)
    before = _snapshot(install)
    env["OWG_TEST_UV_FAIL"] = "1"

    result = _launch(_release(tmp_path, "0.2.0"), env)

    assert result.returncode != 0
    assert _says(result, "Dependency installation failed")
    assert _says(result, "previous version was restored")
    assert _snapshot(install) == before
    assert not any(call.startswith("start") for call in _calls(tmp_path))


@needs_shell
def test_an_interrupted_upgrade_is_restored_on_the_next_run(tmp_path, port_free):
    install, env = _existing_install(tmp_path)
    before = _snapshot(install)
    # Power was lost after the backup was complete and while new files were copied.
    backup = tmp_path / "LocalAppData" / "OpenWorkGraph-upgrade-backup"
    shutil.copytree(install, backup / "app",
                    ignore=shutil.ignore_patterns(".venv", ".runtime", "data", "logs", "config.json"))
    shutil.copytree(install / ".venv", backup / "venv")
    (backup / "COMPLETE").write_text("", encoding="utf-8")
    (install / "VERSION").write_text("half\n", encoding="utf-8")
    (install / "only_in_0_2_0.py").write_text("half", encoding="utf-8")
    (install / ".venv" / "installed_version").write_text("half", encoding="utf-8")
    # This run's own upgrade also fails, so the recovered version must stay in place.
    env["OWG_TEST_UV_FAIL"] = "1"

    result = _launch(_release(tmp_path, "0.2.0"), env)

    assert result.returncode != 0
    assert _says(result, "restored the version that was installed before")
    assert _snapshot(install) == before


@needs_shell
def test_an_install_made_by_the_setup_program_is_not_mirrored_over(tmp_path, port_free):
    local = tmp_path / "LocalAppData"
    install = local / "OpenWorkGraph"
    # The Windows setup program keeps the application and its data in .openworkgraph-src.
    signed = install / ".openworkgraph-src"
    _app_files(signed, "0.1.0")
    (signed / "EMBEDDED_PYTHONW.txt").write_text(".runtime\\python\\pythonw.exe", encoding="utf-8")
    (signed / "data").mkdir()
    (signed / "data" / "workflow_observer.db").write_bytes(b"evidence database")
    shutil.copy2(LAUNCHER, signed / "START_ON_WINDOWS.ps1")
    (install / "START_OPENWORKGRAPH.cmd").write_text("@echo off\n", encoding="utf-8")
    _, env = _existing_install(tmp_path / "unused")
    env["LOCALAPPDATA"] = str(local)
    before = _snapshot(install)

    # Both a newer ZIP and the setup program's own copy of the launcher must refuse.
    for payload in (_release(tmp_path, "0.2.0"), signed):
        result = _launch(payload, env)
        assert result.returncode != 0, result.stdout + result.stderr
        assert _says(result, "installed with the OpenWorkGraph Windows setup program")
        assert _snapshot(install) == before
    assert not any(call.startswith("robocopy") for call in _calls(tmp_path / "unused"))


def test_the_launcher_checks_for_a_running_openworkgraph_before_copying():
    text = LAUNCHER.read_text(encoding="utf-8")
    backup = text.index("            Backup-Install\n")
    mirror = text.index("Invoke-AppMirror $SourceDir $InstallDir")
    assert text.index('BeginConnect("127.0.0.1", 8787') < backup < mirror
    assert text.index("Assert-NotRunning $installFull") < backup
