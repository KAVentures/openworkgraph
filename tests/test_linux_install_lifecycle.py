"""Linux install -> launch -> upgrade -> uninstall, end to end.

The test installs the current checkout into a throwaway HOME with the real
installer, launches the demo and checks /health, then upgrades in place and
uninstalls. It needs uv (CI's pytest job provides it) and network access for
the first Python and dependency download.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INSTALLERS = ROOT / "platform" / "distribution" / "installers"
LAUNCHER = ROOT / "platform" / "distribution" / "launchers" / "START_ON_LINUX.sh"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_linux_installer_is_pinned_and_delegates_to_the_launcher():
    text = _read(INSTALLERS / "install_linux.sh")
    assert f'RELEASE_VERSION="{VERSION}"' in text
    assert "archive/refs/tags/v${RELEASE_VERSION}.tar.gz" in text
    assert "/releases/latest/" not in text
    assert "START_ON_LINUX.sh" in text
    assert '/bin/bash "$START"' in text
    # The menu entry only reopens the stable installation; it never owns data.
    assert "X-OpenWorkGraph-Managed=true" in text
    assert "WORKFLOW_OBSERVER_DATA" not in text
    assert "config.json" not in text


def test_linux_launcher_preserves_user_state_and_refreshes_dependencies():
    text = _read(LAUNCHER)
    for preserved in (".venv", ".runtime", "data", "config.json"):
        assert preserved in text
    assert "${XDG_DATA_HOME:-$HOME/.local/share}/openworkgraph" in text
    assert "sha256sum pyproject.toml" in text
    assert 'UV_VERSION="0.12.14"' in text
    assert "--managed-python" in text
    assert "exec .venv/bin/python start.py --mode" in text
    # Same private package migration as the macOS and Windows launchers once
    # shared/package_identity.py ships; data and settings are never touched.
    assert "python -m shared.package_identity" in text
    assert "pip uninstall --python .venv/bin/python workflow-observer" in text
    assert "--reinstall-package openworkgraph" in text


def test_linux_uninstaller_is_explicit_and_refuses_running_service():
    text = _read(INSTALLERS / "uninstall_linux.sh")
    assert "Type DELETE to continue" in text
    assert ":8787" in text
    assert 'rm -rf "$INSTALL_DIR"' in text
    assert "does not look like an OpenWorkGraph installation" in text
    for client in ("claude_code", "claude_desktop", "codex", "cursor", "vscode", "windsurf",
                   "gemini_cli", "copilot_cli", "kiro", "amazon_q"):
        assert client in text


def test_linux_scripts_are_valid_bash():
    # Resolve bash through PATH like test_distribution_scripts: on Windows a bare
    # "bash" goes through CreateProcess, which searches System32 first and finds
    # the WSL launcher (exit 1 without a distribution) instead of Git Bash.
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("no bash on PATH")
    for script in (LAUNCHER, INSTALLERS / "install_linux.sh", INSTALLERS / "uninstall_linux.sh"):
        # Feed the text on stdin with LF line endings so a CRLF checkout cannot
        # fail the syntax check spuriously.
        text = script.read_text(encoding="utf-8").replace("\r\n", "\n")
        checked = subprocess.run([bash, "-n"], input=text.encode("utf-8"), capture_output=True)
        assert checked.returncode == 0, (script.name, checked.stderr.decode("utf-8", "replace"))


def _port_open(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.2)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _release_tarball(dest: Path) -> Path:
    """Package the checkout like GitHub's tag archive: one top-level folder."""
    archive = dest / "openworkgraph.tar.gz"
    skip = {".git", ".venv", ".runtime", "data", "node_modules", ".pytest_cache", "__pycache__"}

    def keep(info: tarfile.TarInfo):
        parts = Path(info.name).parts
        return None if any(part in skip for part in parts) else info

    with tarfile.open(archive, "w:gz") as tar:
        for child in sorted(ROOT.iterdir()):
            if child.name in skip or child.name == "config.json":
                continue
            tar.add(child, arcname=f"openworkgraph-{VERSION}/{child.name}", filter=keep)
    return archive


def _environment(home: Path, tarball: Path, uv: str) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("XDG_", "OWG_", "WORKFLOW_OBSERVER_", "VIRTUAL_ENV", "PYTHON"))}
    env.update({
        "HOME": str(home),
        "OWG_UV_BIN": uv,
        "OWG_INSTALL_TARBALL_PATH": str(tarball),
        "OWG_NO_OPEN_DASHBOARD": "1",
    })
    cache = os.environ.get("UV_CACHE_DIR") or str(Path.home() / ".cache" / "uv")
    env["OWG_UV_CACHE_DIR"] = cache
    return env


def _wait_healthy(proc: subprocess.Popen, timeout: float) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise AssertionError(f"launcher exited early with {proc.returncode}")
        try:
            with urllib.request.urlopen("http://127.0.0.1:8787/health", timeout=1) as response:
                return json.loads(response.read())
        except OSError:
            time.sleep(1)
    raise AssertionError("OpenWorkGraph did not become healthy")


def _stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGINT)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=10)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux installer")
@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv on PATH")
@pytest.mark.skipif(os.environ.get("OWG_SKIP_INSTALL_E2E") == "1", reason="opted out")
def test_linux_install_launch_upgrade_uninstall(tmp_path):
    if _port_open(8787):
        pytest.skip("port 8787 is in use; the installed app needs it")
    home = tmp_path / "home"
    home.mkdir()
    tarball = _release_tarball(tmp_path)
    env = _environment(home, tarball, shutil.which("uv"))
    install_dir = home / ".local" / "share" / "openworkgraph"
    entry = home / ".local" / "share" / "applications" / "openworkgraph.desktop"
    log = (tmp_path / "install.log").open("w")

    # 1. Fresh install through the one-command installer, then launch the demo.
    proc = subprocess.Popen(["bash", str(INSTALLERS / "install_linux.sh")], env=env,
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        health = _wait_healthy(proc, timeout=600)
    finally:
        _stop(proc)
    assert health["status"] == "ok" and health["mode"] == "demo"
    assert health["version"] == VERSION
    assert (install_dir / "START_ON_LINUX.sh").is_file()
    assert (install_dir / "uninstall_linux.sh").is_file()
    # Speech recognition for meetings is left out, and this computer can download it.
    subprocess.run([str(install_dir / ".venv" / "bin" / "python"), "-c", "import tkinter; from collector.meeting import parts; assert parts.files() and not parts.built_in()"],
                   cwd=install_dir, check=True)
    assert (install_dir / ".venv" / "bin" / "python").is_file()
    assert (install_dir / "data" / "demo").is_dir()
    assert f'"{install_dir}/START_ON_LINUX.sh"' in entry.read_text(encoding="utf-8")
    assert not _port_open(8787)

    # 2. Upgrade in place: user state survives, removed files disappear and a
    #    dependency change triggers a reinstall instead of a stale environment.
    config = install_dir / "config.json"
    config.write_text(config.read_text(encoding="utf-8").replace("{", '{"_kept_by_upgrade": true,', 1),
                      encoding="utf-8")
    marker = install_dir / "data" / "live" / "user-marker.txt"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("keep me", encoding="utf-8")
    (install_dir / "stale_from_old_release.py").write_text("old", encoding="utf-8")
    (install_dir / ".deps-stamp").write_text("old-dependencies\n", encoding="utf-8")
    venv_python = (install_dir / ".venv" / "bin" / "python").resolve()
    upgrade_env = {**env, "OWG_LINUX_SETUP_ONLY": "1"}
    command = ["bash", str(INSTALLERS / "install_linux.sh")]
    if (ROOT / ".git").exists() and shutil.which("git"):
        upgrade_env.pop("OWG_INSTALL_TARBALL_PATH")
        command.append("--from-checkout")
    upgraded = subprocess.run(command,
                              env=upgrade_env,
                              capture_output=True, text=True, timeout=600)
    assert upgraded.returncode == 0, upgraded.stdout + upgraded.stderr
    if "--from-checkout" in command:
        assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip() in upgraded.stdout
    assert "Installing OpenWorkGraph dependencies" in upgraded.stdout
    assert "Downloading Python runtime" not in upgraded.stdout
    assert json.loads(config.read_text(encoding="utf-8"))["_kept_by_upgrade"] is True
    assert marker.read_text(encoding="utf-8") == "keep me"
    assert not (install_dir / "stale_from_old_release.py").exists()
    assert (install_dir / ".venv" / "bin" / "python").resolve() == venv_python
    stamp = (install_dir / ".deps-stamp").read_text(encoding="utf-8").strip()
    assert stamp != "old-dependencies" and len(stamp) == 64

    # Connect an AI client from the installed copy, next to a server the person
    # added themselves, so uninstall must remove exactly OpenWorkGraph's entry.
    cursor_config = home / ".cursor" / "mcp.json"
    cursor_config.parent.mkdir(parents=True, exist_ok=True)
    cursor_config.write_text(json.dumps({"mcpServers": {"my-other-tool": {"command": "other"}}}), encoding="utf-8")
    connected = subprocess.run([str(install_dir / ".venv" / "bin" / "python"), str(install_dir / "owg_connect.py"),
                                "on", "cursor", "--mcp"], env=env, capture_output=True, text=True, timeout=120)
    assert connected.returncode == 0, connected.stdout + connected.stderr
    servers = json.loads(cursor_config.read_text(encoding="utf-8"))["mcpServers"]
    assert str(install_dir) in json.dumps(servers["openworkgraph"])

    # 3. Uninstall: a typo cancels, --yes removes the app, data and menu entry.
    uninstall = install_dir / "uninstall_linux.sh"
    cancelled = subprocess.run(["bash", str(uninstall)], env=env, input="delete\n",
                               capture_output=True, text=True, timeout=120)
    assert cancelled.returncode == 0 and "Uninstall cancelled" in cancelled.stdout
    assert install_dir.is_dir()
    removed = subprocess.run(["bash", str(uninstall), "--yes"], env=env,
                             capture_output=True, text=True, timeout=300)
    assert removed.returncode == 0, removed.stdout + removed.stderr
    assert not install_dir.exists()
    assert not entry.exists()
    assert not (home / ".local" / "state" / "openworkgraph").exists()
    servers = json.loads(cursor_config.read_text(encoding="utf-8"))["mcpServers"]
    assert "openworkgraph" not in servers and servers["my-other-tool"] == {"command": "other"}


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux installer")
@pytest.mark.parametrize("kind", ["unmanaged", "symlink", "home"])
def test_linux_launcher_protects_existing_files(tmp_path, kind):
    target = tmp_path if kind == "home" else tmp_path / "existing"
    target.mkdir(exist_ok=True)
    (target / "precious.txt").write_text("keep")
    (target / "START_ON_LINUX.sh").touch()
    destination = target
    if kind != "unmanaged":
        (target / ".owg-linux-install").write_text("openworkgraph-linux-v1")
    if kind == "symlink":
        destination = tmp_path / "alias"
        destination.symlink_to(target)
    env = _environment(tmp_path, tmp_path / "unused", "/bin/false")
    env.update(OWG_LINUX_SETUP_ONLY="1", OWG_LINUX_INSTALL_DIR=str(destination))
    result = subprocess.run(["bash", str(LAUNCHER)], env=env, capture_output=True, timeout=10)
    assert result.returncode == 1
    assert (target / "precious.txt").read_text() == "keep"
    assert not (tmp_path / ".local").exists()


def test_linux_uninstaller_refuses_unrelated_directory(tmp_path):
    target = tmp_path / "not-owg"
    target.mkdir()
    (target / "START_ON_LINUX.sh").touch()
    (target / "precious.txt").write_text("x", encoding="utf-8")
    env = {**os.environ, "HOME": str(tmp_path), "OWG_LINUX_INSTALL_DIR": str(target)}
    if _port_open(8787):
        pytest.skip("port 8787 is in use")
    result = subprocess.run(["bash", str(INSTALLERS / "uninstall_linux.sh"), "--yes"], env=env,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 1
    assert (target / "precious.txt").is_file()


def _local_ai_block() -> str:
    text = (INSTALLERS / "install_linux.sh").read_text(encoding="utf-8").replace("\r\n", "\n")
    start = text.index("# Local AI readiness:")
    return text[start:text.index('\nrm -rf "$TMP"', start)]


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux installer")
def test_installer_lists_local_models_without_changing_access(tmp_path):
    install = tmp_path / "install"
    (install / ".venv" / "bin").mkdir(parents=True)
    (install / ".venv" / "bin" / "python").symlink_to(sys.executable)
    # A stub of the release's catalog command: Ollama answers, llama.cpp is unreachable.
    (install / "owg_connect.py").write_text(
        "import json, sys\n"
        "args = sys.argv[1:]\n"
        "assert args[0] == 'local-model' and '--confirm-synthetic-probe' not in args and '--model' not in args\n"
        "runtime = args[args.index('--runtime') + 1]\n"
        "port = int(args[args.index('--port') + 1])\n"
        "if runtime == 'ollama':\n"
        "    print(json.dumps({'runtime': runtime, 'port': port, 'status': 'catalog_available',"
        " 'models': ['llama3.2:3b', 'qwen2.5:7b'], 'access_changed': False}))\n"
        "else:\n"
        "    print(json.dumps({'runtime': runtime, 'port': port, 'status': 'catalog_unreachable'}))\n"
        "    sys.exit(2)\n", encoding="utf-8")
    bash = shutil.which("bash")
    env = {**os.environ, "INSTALL_DIR": str(install), "OWG_OLLAMA_PORT": "11500"}

    def run(extra=None):
        return subprocess.run([bash, "-c", "set -euo pipefail\n" + _local_ai_block()],
                              env={**env, **(extra or {})}, capture_output=True, text=True, timeout=60)

    # Releases without the readiness module say nothing.
    quiet = run()
    assert quiet.returncode == 0 and quiet.stdout == "", quiet.stdout + quiet.stderr
    (install / "shared").mkdir()
    (install / "shared" / "local_model_readiness.py").write_text("", encoding="utf-8")
    found = run()
    assert found.returncode == 0, found.stderr
    assert "Local AI: ollama on 127.0.0.1:11500 offers llama3.2:3b, qwen2.5:7b." in found.stdout
    assert "llama.cpp" not in found.stdout.split("Local AI check")[0]
    assert "no data was sent and AI access was not changed" in found.stdout
    skipped = run({"OWG_INSTALL_NO_LOCAL_AI": "1"})
    assert skipped.returncode == 0 and skipped.stdout == ""


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux installer")
@pytest.mark.parametrize("case", ["mismatch", "symlink", "ambiguous", "conflict", "unknown"])
def test_linux_refuses_invalid_source_before_launcher(tmp_path, case):
    release = tmp_path / "source"
    launcher = release / LAUNCHER.relative_to(ROOT)
    launcher.parent.mkdir(parents=True)
    (release / "VERSION").write_text("0.0.0" if case == "mismatch" else VERSION, encoding="utf-8")
    target = release / "stub.sh"
    target.write_text('touch "$HOME/ran"\n', encoding="utf-8")
    if case == "symlink":
        launcher.symlink_to("../../../stub.sh")
    else:
        launcher.write_bytes(target.read_bytes())
    archive = tmp_path / "fixture.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(release, arcname="release")
        if case == "ambiguous":
            tar.add(release, arcname="other")
    command = ["bash", str(INSTALLERS / "install_linux.sh")]
    if case in {"conflict", "unknown"}:
        command.append("--from-checkout" if case == "conflict" else "--unexpected")
    result = subprocess.run(command, env=_environment(tmp_path, archive, "/bin/false"),
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == (2 if case in {"conflict", "unknown"} else 1)
    assert not (tmp_path / "ran").exists()
