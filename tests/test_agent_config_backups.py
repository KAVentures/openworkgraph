"""AI-client config backups keep the file as it was before OpenWorkGraph changed it."""
from __future__ import annotations

import os
import sys

import pytest

from server import agent_config_writer as writer
from server import connections


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("OWG_CONNECTIONS_HOME", str(home))
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    for var in ("OWG_CLAUDE_SETTINGS_PATH", "OWG_CODEX_CONFIG_PATH", "OWG_CLAUDE_CODE_MCP_PATH", "CODEX_HOME", "COPILOT_HOME"):
        monkeypatch.delenv(var, raising=False)
    connections._CACHE.update(mtime=None, data={})
    connections._PROCESS_CACHE.update(at=0.0, procs=[])
    monkeypatch.setattr(connections, "_processes", lambda: [])
    return home


def _same_second(monkeypatch):
    monkeypatch.setattr(writer.time, "strftime", lambda fmt, *args: "20261219-100056")


def test_backups_written_in_the_same_second_never_overwrite_each_other(tmp_path, monkeypatch):
    _same_second(monkeypatch)
    config = tmp_path / "config.toml"
    config.write_text("original\n")
    first = writer._backup(config)
    config.write_text("changed once\n")
    second = writer._backup(config)
    assert first != second
    assert open(first).read() == "original\n"
    assert open(second).read() == "changed once\n"


def test_retention_keeps_the_original_and_the_newest_copies(tmp_path, monkeypatch):
    _same_second(monkeypatch)
    config = tmp_path / "settings.json"
    made = []
    for n in range(12):
        config.write_text(f"version {n}\n")
        made.append(writer._backup(config))
    kept = sorted(tmp_path.glob("settings.json.owg-backup-*"), key=writer._backup_order)
    assert [p.read_text() for p in kept] == ["version 0\n", "version 9\n", "version 10\n", "version 11\n"]
    assert str(kept[-1]) == made[-1]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_backup_is_owner_only_even_when_the_config_is_world_readable(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text("token = 'secret'\n")
    os.chmod(config, 0o644)
    backup = writer._backup(config)
    assert os.stat(backup).st_mode & 0o777 == 0o600


def test_connecting_codex_keeps_a_backup_of_the_untouched_config(home, monkeypatch):
    # Turning Codex on writes the MCP entry and then the observation block,
    # normally within the same second. The user's original file must survive
    # in a backup, or uninstalling cannot give it back.
    _same_second(monkeypatch)
    config = home / ".codex" / "config.toml"
    config.parent.mkdir()
    original = '[mcp_servers.other]\ncommand = "/usr/bin/other"\n'
    config.write_text(original)
    connections.change("codex", "on")
    assert "openworkgraph" in config.read_text()
    backups = [p.read_text() for p in config.parent.glob("config.toml.owg-backup-*")]
    assert original in backups
    assert len(backups) == 2


def test_a_valid_inline_mcp_table_is_not_reported_as_invalid_toml(home):
    config = home / ".codex" / "config.toml"
    config.parent.mkdir()
    original = 'mcp_servers = { other = { command = "/usr/bin/other" } }\n'
    config.write_text(original)
    with pytest.raises(writer.ConfigConflict) as refused:
        connections.change("codex", "on", ("mcp",))
    assert "is valid" in str(refused.value) and "not valid TOML" not in str(refused.value)
    assert config.read_text() == original
    assert not list(config.parent.glob("config.toml.owg-backup-*"))
