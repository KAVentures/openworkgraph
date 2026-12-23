"""Upgrading through the Windows setup program keeps AI app connections working.

Older setup programs bundled CPython in a folder named after its exact patch
version (``.runtime/python/cpython-3.12.X-windows-...``) and never removed old
files. After an upgrade that moved to a newer CPython, MCP entries and hooks
registered by OpenWorkGraph could keep launching the old interpreter and its
old packages. These tests cover the three parts of the fix:

* the generated Inno Setup script removes the old runtime folder, uses a
  version-independent runtime path, closes OpenWorkGraph before replacing
  files, re-points existing connections and never deletes user data;
* ``owg_connect.py repair-runtime`` re-points only this installation's own
  entries whose interpreter no longer exists;
* the tray repeats the repair at start so machine-wide installs and silent
  upgrades are covered too.

Nothing here runs on real Windows: the installer test generates the ``.iss``
file with PowerShell and a stand-in for ``ISCC.exe``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from server import agent_config_writer as writer
from server import connections

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts" / "build_windows_installer.ps1"
ENTERPRISE_INSTALLER = ROOT / "scripts" / "build_windows_enterprise_installer.ps1"
EMBED = ROOT / "scripts" / "embed_windows_runtime.ps1"
UPGRADE_CODE = ROOT / "scripts" / "windows_installer_upgrade.iss"
TRAY = ROOT / "apps" / "desktop" / "windows_tray.py"


# --- generated Inno Setup script ------------------------------------------------------


def _pwsh() -> str | None:
    candidates = [os.getenv("OWG_PWSH", ""), shutil.which("pwsh") or ""]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def _generate_iss(tmp_path: Path, pythonw_relative: str) -> subprocess.CompletedProcess[str]:
    """Run the real build script against a fake payload and a fake ISCC."""
    pwsh = _pwsh()
    if pwsh is None:
        pytest.skip("PowerShell (pwsh) is not available")
    (tmp_path / "scripts").mkdir()
    shutil.copy2(INSTALLER, tmp_path / "scripts" / INSTALLER.name)
    shutil.copy2(UPGRADE_CODE, tmp_path / "scripts" / UPGRADE_CODE.name)
    (tmp_path / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    package = tmp_path / "dist" / "OpenWorkGraph-Windows-v9.9.9"
    payload = package / ".openworkgraph-src"
    pythonw = payload / Path(*pythonw_relative.split("\\"))
    pythonw.parent.mkdir(parents=True)
    pythonw.write_text("", encoding="utf-8")
    (payload / "EMBEDDED_PYTHONW.txt").write_text(pythonw_relative + "\n", encoding="ascii")
    (payload / "windows_tray.py").write_text("", encoding="utf-8")
    (package / "LICENSE").write_text("license", encoding="utf-8")
    if os.name == "nt":
        iscc = tmp_path / "fake_iscc.cmd"
        iscc.write_text(
            '@echo off\n'
            'copy /Y "%~1" "%~dp1captured.iss" >nul || exit /b 1\n'
            'type nul > "%~dp1OpenWorkGraph-Windows-Setup-v9.9.9.exe"\n',
            encoding="ascii",
        )
    else:
        iscc = tmp_path / "fake_iscc.sh"
        iscc.write_text(
            "#!/bin/sh\n"
            "cp \"$1\" \"$(dirname \"$1\")/captured.iss\"\n"
            "touch \"$(dirname \"$1\")/OpenWorkGraph-Windows-Setup-v9.9.9.exe\"\n",
            encoding="utf-8",
        )
        iscc.chmod(0o755)
    env = {**os.environ, "ISCC_PATH": str(iscc)}
    return subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-File", str(tmp_path / "scripts" / INSTALLER.name)],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )


SECTIONS = ("Setup", "Files", "Tasks", "Icons", "Registry", "Run", "InstallDelete", "Code")


def _section(iss: str, name: str) -> str:
    """Body of one Inno Setup section (header on its own line)."""
    text = iss.replace("\r\n", "\n")
    start = text.index(f"\n[{name}]\n") + len(name) + 3
    rest = text[start:]
    ends = [e for e in (rest.find(f"\n[{other}]\n") for other in SECTIONS) if e >= 0]
    return rest[: min(ends)] if ends else rest


def _entries(section: str) -> list[str]:
    return [line for line in section.splitlines() if line.strip() and not line.lstrip().startswith(";")]


def test_generated_setup_script_upgrades_without_stale_runtime_or_running_processes(tmp_path):
    result = _generate_iss(tmp_path, r".runtime\python\current\pythonw.exe")
    assert result.returncode == 0, result.stdout + result.stderr
    iss = (tmp_path / "dist" / "captured.iss").read_text(encoding="utf-8-sig")

    # (2) The previous bundled runtime, whatever it was named, is removed
    # before new files are copied, so no stale interpreter or packages remain.
    # (4) User data and settings stay: that folder is the only thing deleted.
    assert _entries(_section(iss, "InstallDelete")) == [
        r'Type: filesandordirs; Name: "{app}\.openworkgraph-src\.runtime\python"'
    ]
    assert "[UninstallDelete]" not in iss

    # (1) The interpreter path is version independent, and existing AI app
    # connections are re-pointed with the product's own integration code.
    assert r"{app}\.openworkgraph-src\.runtime\python\current\pythonw.exe" in iss
    run = _section(iss, "Run")
    repair = next(line for line in run.splitlines() if "repair-runtime" in line)
    assert r'Filename: "{app}\.openworkgraph-src\.runtime\python\current\python.exe"' in repair
    assert r'owg_connect.py"" repair-runtime' in repair
    assert "runhidden" in repair and "waituntilterminated" in repair
    assert "skipifsilent" not in repair and "postinstall" not in repair
    assert run.index("repair-runtime") < run.index("windows_tray.py")

    # (3) OpenWorkGraph processes running from the install are closed (with
    # consent) before files are replaced.
    setup = _section(iss, "Setup")
    assert "CloseApplications=yes" in setup
    assert "RestartApplications=no" in setup
    code = _section(iss, "Code")
    assert "function PrepareToInstall(var NeedsRestart: Boolean): String;" in code
    assert "Win32_Process" in code
    assert "ExpandConstant('{app}')" in code
    assert "SuppressibleMsgBox" in code
    assert "Your data and settings are kept." in code
    assert ".Terminate()" in code


def test_build_refuses_a_payload_with_a_version_named_runtime_folder(tmp_path):
    result = _generate_iss(tmp_path, r".runtime\python\cpython-3.12.7-windows-x86_64-none\pythonw.exe")
    assert result.returncode != 0
    assert "version-independent" in (result.stdout + result.stderr)
    assert not (tmp_path / "dist" / "captured.iss").exists()


def test_installer_scripts_static_contract():
    installer = INSTALLER.read_text(encoding="utf-8")
    enterprise = ENTERPRISE_INSTALLER.read_text(encoding="utf-8")
    embed = EMBED.read_text(encoding="utf-8")

    # The runtime is moved to a stable folder before packages are installed,
    # so the path recorded in EMBEDDED_PYTHONW.txt never changes across
    # CPython patch releases.
    assert 'Join-Path $RuntimeRoot "current"' in embed
    assert "Rename-Item" in embed
    assert embed.index("Rename-Item") < embed.index("uv pip install")

    for text in (installer, enterprise):
        assert "[InstallDelete]" in text
        assert r'Name: "{app}\.openworkgraph-src\.runtime\python"' in text
        assert "CloseApplications=yes" in text
        assert '"windows_installer_upgrade.iss"' in text and "$UpgradeCode" in text
        assert "cpython-" in text  # the version-named folder guard
    assert "function PrepareToInstall(var NeedsRestart: Boolean): String;" in UPGRADE_CODE.read_text(encoding="utf-8")
    # Per-user setup re-points connections right after install.
    assert "repair-runtime" in installer


def test_tray_repairs_connections_at_start():
    tray = TRAY.read_text(encoding="utf-8")
    assert '"repair-runtime"' in tray
    assert "_repair_connections_in_background()" in tray.split("def main()", 1)[1]


# --- owg_connect.py repair-runtime ------------------------------------------------------


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("OWG_CONNECTIONS_HOME", str(home))
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    for var in ("OWG_CLAUDE_SETTINGS_PATH", "OWG_CODEX_CONFIG_PATH", "OWG_CLAUDE_CODE_MCP_PATH", "CODEX_HOME"):
        monkeypatch.delenv(var, raising=False)
    connections._CACHE.update(mtime=None, data={})
    return home


def _old_python(tmp_path: Path) -> str:
    """An interpreter path from a previous release that the upgrade removed."""
    return str(tmp_path / "install" / ".runtime" / "python" / "cpython-3.12.7-windows-x86_64-none" / "python.exe")


def test_repair_repoints_mcp_entries_whose_interpreter_was_removed(home, tmp_path):
    old = _old_python(tmp_path)
    desktop = connections.CLIENTS["claude_desktop"].mcp.path()
    desktop.parent.mkdir(parents=True)
    desktop.write_text(json.dumps({
        "mcpServers": {
            "openworkgraph": {"command": old, "args": [str(connections.LAUNCHER), "--client", "claude_desktop"]},
            "other": {"command": old, "args": ["unrelated.py"]},
        },
        "theme": "dark",
    }))
    claude_code = home / ".claude.json"
    claude_code.write_text(json.dumps({"mcpServers": {"openworkgraph": {
        "type": "stdio", "command": old, "args": [str(connections.LAUNCHER), "--client", "claude_code"], "env": {"KEEP": "1"},
    }}}))

    result = connections.repair_runtime_paths()

    desktop_data = json.loads(desktop.read_text())
    assert desktop_data["mcpServers"]["openworkgraph"]["command"] == sys.executable
    assert desktop_data["mcpServers"]["openworkgraph"]["args"] == [str(connections.LAUNCHER), "--client", "claude_desktop"]
    # Entries that are not OpenWorkGraph's, and other settings, are untouched.
    assert desktop_data["mcpServers"]["other"] == {"command": old, "args": ["unrelated.py"]}
    assert desktop_data["theme"] == "dark"
    code_entry = json.loads(claude_code.read_text())["mcpServers"]["openworkgraph"]
    assert code_entry["command"] == sys.executable and code_entry["env"] == {"KEEP": "1"}
    repaired = {(item["client"], item["kind"]) for item in result["repaired"]}
    assert {("claude_desktop", "mcp"), ("claude_code", "mcp")} <= repaired
    assert result["errors"] == []
    # A backup of each rewritten file is kept.
    assert list(desktop.parent.glob(desktop.name + ".owg-backup-*"))


def test_repair_leaves_valid_and_foreign_entries_alone(home, tmp_path):
    old = _old_python(tmp_path)
    valid_python = tmp_path / "elsewhere" / "python.exe"
    valid_python.parent.mkdir(parents=True)
    valid_python.write_text("")
    cursor = home / ".cursor" / "mcp.json"
    cursor.parent.mkdir(parents=True)
    cursor_payload = {"mcpServers": {"openworkgraph": {"command": str(valid_python), "args": [str(connections.LAUNCHER), "--client", "cursor"]}}}
    cursor.write_text(json.dumps(cursor_payload))
    windsurf = home / ".codeium" / "windsurf" / "mcp_config.json"
    windsurf.parent.mkdir(parents=True)
    # Another OpenWorkGraph checkout owns this entry; do not take it over.
    windsurf_payload = {"mcpServers": {"openworkgraph": {"command": old, "args": [str(tmp_path / "other" / "launcher.py"), "--client", "windsurf"]}}}
    windsurf.write_text(json.dumps(windsurf_payload))

    result = connections.repair_runtime_paths()

    assert json.loads(cursor.read_text()) == cursor_payload
    assert json.loads(windsurf.read_text()) == windsurf_payload
    assert result["repaired"] == []
    assert not list(cursor.parent.glob("mcp.json.owg-backup-*"))


def _hook_commands(path):
    def commands(value):
        if isinstance(value, dict):
            if isinstance(value.get("command"), str):
                yield value["command"]
            for child in value.values():
                yield from commands(child)
        elif isinstance(value, list):
            for child in value:
                yield from commands(child)

    return list(commands(json.loads(path.read_text())))


def test_repair_repoints_codex_block_and_observation_hooks(home, tmp_path):
    from adapters import claude_code_brief, claude_code_hook, cursor_hook
    from server import agent_brief

    old = _old_python(tmp_path)
    connections.change("codex", "on", ("mcp",))
    codex = writer.codex_config_path()
    codex.write_text(codex.read_text().replace(json.dumps(sys.executable), json.dumps(old)))

    claude_settings = writer.claude_settings_path()
    writer.claude_connect(lambda: claude_code_hook.settings_fragment(old))
    writer.claude_brief_connect(lambda: claude_code_brief.hook_handler(old))
    # The person later switched briefs off without removing the hook.
    agent_brief.set_enabled("claude-code", False, install_hook=False)

    cursor = home / ".cursor" / "hooks.json"
    cursor.parent.mkdir(parents=True)
    cursor.write_text(json.dumps(cursor_hook.hooks_fragment(old)))

    assert claude_code_hook.hook_command(old) in _hook_commands(claude_settings)
    assert cursor_hook.hook_command(old) in _hook_commands(cursor)
    assert tomllib.loads(codex.read_text())["mcp_servers"]["openworkgraph"]["command"] == old

    result = connections.repair_runtime_paths()

    codex_server = tomllib.loads(codex.read_text())["mcp_servers"]["openworkgraph"]
    assert codex_server["command"] == sys.executable
    assert codex_server["args"] == [str(connections.LAUNCHER), "--client", "codex"]
    settings = _hook_commands(claude_settings)
    assert all(old not in command for command in settings)
    assert claude_code_hook.hook_command(sys.executable) in settings
    assert claude_code_brief.hook_command(sys.executable) in settings
    assert all(old not in command for command in _hook_commands(cursor))
    assert cursor_hook.hook_command(sys.executable) in _hook_commands(cursor)
    repaired = {(item["client"], item["kind"]) for item in result["repaired"]}
    assert {("codex", "mcp"), ("claude_code", "observe"), ("claude_code", "brief"), ("cursor", "observe")} <= repaired
    # Repair only re-points; it never changes what the person switched on or off.
    assert agent_brief._settings().get("enabled", {}).get("claude-code") is False

    # Running it again changes nothing.
    assert connections.repair_runtime_paths()["repaired"] == []


def test_repair_runtime_cli_prints_json(home, tmp_path):
    old = _old_python(tmp_path)
    desktop = connections.CLIENTS["claude_desktop"].mcp.path()
    desktop.parent.mkdir(parents=True)
    desktop.write_text(json.dumps({"mcpServers": {"openworkgraph": {
        "command": old, "args": [str(connections.LAUNCHER), "--client", "claude_desktop"]}}}))
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    proc = subprocess.run([sys.executable, str(ROOT / "integrations" / "agents" / "owg_connect.py"), "repair-runtime"],
                          cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["repaired"][0]["client"] == "claude_desktop"
    assert json.loads(desktop.read_text())["mcpServers"]["openworkgraph"]["command"] == sys.executable


# --- status and "on" for entries that can no longer start --------------------------------


def _write_desktop_entry(command: str, launcher: str) -> Path:
    desktop = connections.CLIENTS["claude_desktop"].mcp.path()
    desktop.parent.mkdir(parents=True, exist_ok=True)
    desktop.write_text(json.dumps({"mcpServers": {"openworkgraph": {
        "command": command, "args": [launcher, "--client", "claude_desktop"]}}}))
    return desktop


def test_status_reports_missing_interpreter_as_needing_repair_and_on_repairs_it(home, tmp_path):
    desktop = _write_desktop_entry(_old_python(tmp_path), str(connections.LAUNCHER))

    status = connections.client_status("claude_desktop")["mcp"]
    assert status["installed"] is True and status["enabled"] is True
    assert status["on"] is False
    assert status["needs_repair"] is True
    assert "no longer exists" in status["repair_reason"]

    result = connections.change("claude_desktop", "on", ("mcp",))

    entry = json.loads(desktop.read_text())["mcpServers"]["openworkgraph"]
    assert entry == {"command": sys.executable, "args": [str(connections.LAUNCHER), "--client", "claude_desktop"]}
    assert result["changes"]["mcp"]["repaired"]
    assert result["changes"]["mcp"]["backup"]
    assert result["mcp"]["on"] is True
    assert "needs_repair" not in result["mcp"]


def test_status_reports_missing_launcher_as_needing_repair_and_on_repairs_it(home, tmp_path):
    gone = tmp_path / "old-install" / "mcp_server" / "launcher.py"
    desktop = _write_desktop_entry(sys.executable, str(gone))

    status = connections.client_status("claude_desktop")["mcp"]
    assert status["on"] is False and status["needs_repair"] is True
    assert "launcher" in status["repair_reason"].lower()

    connections.change("claude_desktop", "on", ("mcp",))
    entry = json.loads(desktop.read_text())["mcpServers"]["openworkgraph"]
    assert entry["args"][0] == str(connections.LAUNCHER)
    assert connections.client_status("claude_desktop")["mcp"]["on"] is True


def test_healthy_and_switched_off_entries_are_not_flagged(home):
    connections.change("claude_desktop", "on", ("mcp",))
    status = connections.client_status("claude_desktop")["mcp"]
    assert status["on"] is True and "needs_repair" not in status
    connections.change("claude_desktop", "off", ("mcp",))
    status = connections.client_status("claude_desktop")["mcp"]
    assert status["on"] is False and "needs_repair" not in status


def test_codex_and_observe_hooks_report_and_repair_stale_interpreters(home, tmp_path):
    from adapters import claude_code_hook, cursor_hook
    from server import agent_brief

    old = _old_python(tmp_path)
    connections.change("codex", "on", ("mcp",))
    codex = writer.codex_config_path()
    codex.write_text(codex.read_text().replace(json.dumps(sys.executable), json.dumps(old)))
    writer.claude_connect(lambda: claude_code_hook.settings_fragment(old))
    agent_brief.set_enabled("claude-code", False, install_hook=False)
    cursor = home / ".cursor" / "hooks.json"
    cursor.parent.mkdir(parents=True)
    cursor.write_text(json.dumps(cursor_hook.hooks_fragment(old)))

    assert connections.client_status("codex")["mcp"]["needs_repair"] is True
    assert connections.client_status("claude_code")["observe"]["needs_repair"] is True
    assert connections.client_status("cursor")["observe"]["needs_repair"] is True
    assert connections.client_status("claude_code")["observe"]["on"] is False

    connections.change("codex", "on", ("mcp",))
    connections.change("claude_code", "on", ("observe",))
    connections.change("cursor", "on", ("observe",))

    assert tomllib.loads(codex.read_text())["mcp_servers"]["openworkgraph"]["command"] == sys.executable
    assert all(old not in command for command in _hook_commands(writer.claude_settings_path()))
    assert all(old not in command for command in _hook_commands(cursor))
    for client_id, kind in (("codex", "mcp"), ("claude_code", "observe"), ("cursor", "observe")):
        status = connections.client_status(client_id)[kind]
        assert status["on"] is True and "needs_repair" not in status, (client_id, kind)
    # Repairing Observe does not switch the session brief back on.
    assert agent_brief._settings().get("enabled", {}).get("claude-code") is False


def _check_codex_repair_preserves_settings(home, tmp_path, automatic):
    old = _old_python(tmp_path)
    connections.change("codex", "on", ("mcp",))
    path = writer.codex_config_path()
    original = path.read_text().replace(json.dumps(sys.executable), json.dumps(old))
    original = original.replace(
        connections.CODEX_MCP_END,
        'startup_timeout_sec = 45\nenv = { OWG_CUSTOM = "keep" }\n'
        + connections.CODEX_MCP_END,
    )
    original = original.replace('"codex"]', '"codex", "--extra"]')
    original = original.replace(f'command = {json.dumps(old)}', f'command = {json.dumps(old)} # keep comment')
    original += '\n[mcp_servers.other]\ncommand = "other-command"\n'
    path.write_text(original)
    expected = original.replace(json.dumps(old), json.dumps(sys.executable))
    if automatic:
        connections.repair_runtime_paths()
    else:
        assert connections.change("codex", "on", ("mcp",))["changes"]["mcp"]["backup"]
    assert path.read_text() == expected
    assert not connections.repair_runtime_paths()["repaired"]
    assert path.read_text() == expected


def test_auto_codex_repair_preserves_settings(home, tmp_path):
    _check_codex_repair_preserves_settings(home, tmp_path, True)


def test_manual_codex_repair_preserves_settings(home, tmp_path):
    _check_codex_repair_preserves_settings(home, tmp_path, False)


def test_auto_codex_repair_refuses_ambiguous_command(home, tmp_path):
    old = _old_python(tmp_path)
    connections.change("codex", "on", ("mcp",))
    path = writer.codex_config_path()
    # Valid TOML, but not the generated command representation. Do not
    # rewrite the whole block or silently drop custom configuration.
    original = path.read_text().replace(
        json.dumps(sys.executable), "'" + old + "'"
    )
    path.write_text(original)
    result = connections.repair_runtime_paths()
    assert not result["repaired"]
    assert any(e["client"] == "codex" and e["kind"] == "mcp" for e in result["errors"])
    assert path.read_text() == original


def test_wmi_values_are_stored_as_text_before_string_functions_use_them():
    """Inno Setup rejects a Variant passed to a String parameter, so Setup would not build."""
    code = UPGRADE_CODE.read_text(encoding="utf-8")
    assert "ExePath := Item.ExecutablePath;" in code
    assert not re.search(r"\b(?:Lowercase|Uppercase|Pos|Copy|Length)\([^)]*\bItem\.", code)
