"""Switching an app off in Connect also stops entries that do not name the app.

An MCP entry saved without ``--client`` (the v0.88 copy-paste config, a hand
registration, or older ``/v1/mcp-connection-config`` output) starts a server
that cannot say which app it serves. The per-app switch is looked up by that
name, so such an app kept reading after the person switched it off.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import httpx
import pytest

from server import agent_config_writer as writer
from server import connections
from server.mcp_connection import stdio_connection_config

ROOT = Path(__file__).resolve().parents[1]
MANAGED = {"command": sys.executable, "args": [str(connections.LAUNCHER), "--client", "claude_desktop"]}
LEGACY = {"command": sys.executable, "args": ["-m", "mcp_server.compact_stdio"], "env": {"PYTHONPATH": str(ROOT)}}


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("OWG_CONNECTIONS_HOME", str(home))
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    for var in ("OWG_CLAUDE_SETTINGS_PATH", "OWG_CODEX_CONFIG_PATH", "OWG_CLAUDE_CODE_MCP_PATH", "CODEX_HOME", "COPILOT_HOME"):
        monkeypatch.delenv(var, raising=False)
    connections._CACHE.update(mtime=None, data={})
    monkeypatch.setattr(connections, "_processes", lambda: [])
    return home


def _write(client_id: str, servers: dict, **extra) -> Path:
    path = connections.CLIENTS[client_id].mcp.path()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = "servers" if client_id == "vscode" else "mcpServers"
    path.write_text(json.dumps({key: servers, **extra}))
    return path


def _servers(path: Path, key: str = "mcpServers") -> dict:
    return json.loads(path.read_text())[key]


def _mcp(client_id: str) -> dict:
    return connections.client_status(client_id)["mcp"]


# --- end to end: the real service, the real stdio server, the saved entry ---------


def test_switching_an_app_off_stops_its_unnamed_entry_end_to_end(home, tmp_path):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from server.local_auth import ensure_api_token

    auth = tmp_path / "auth"
    token = ensure_api_token(directory=auth)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    runtime = {"WORKFLOW_OBSERVER_API": base, "WORKFLOW_OBSERVER_AUTH_DIR": str(auth),
               "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data")}
    legacy = {**LEGACY, "env": {**LEGACY["env"], **runtime}}
    desktop = _write("claude_desktop", {"openworkgraph": legacy, "other": {"command": "other"}})
    api = subprocess.Popen(
        [sys.executable, "-m", "server.enterprise_runner", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, stdout=subprocess.DEVNULL,
        env={**os.environ, **runtime, "PYTHONPATH": str(ROOT), "WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP": "unscoped-test"},
    )

    def params(entry: dict) -> StdioServerParameters:
        return StdioServerParameters(command=entry["command"], args=entry["args"], cwd=str(ROOT),
                                     env={**entry.get("env", {}), **runtime})

    async def read(session) -> tuple[bool, str]:
        result = await session.call_tool("get_workflow_trace", {"limit": 5})
        return not result.is_error, " ".join(getattr(part, "text", "") for part in result.content)

    async def fresh(entry: dict) -> tuple[bool, str]:
        async with stdio_client(params(entry)) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            return await read(session)

    def switch(action: str) -> None:
        response = httpx.post(base + "/v1/connections", headers={"Authorization": f"Bearer {token}"},
                              json={"client": "claude_desktop", "kind": "mcp", "action": action})
        assert response.status_code == 200, response.text

    async def exercise() -> None:
        cursor = {"command": sys.executable, "args": [str(connections.LAUNCHER), "--client", "cursor"]}
        async with stdio_client(params(legacy)) as (r, w), ClientSession(r, w) as running:
            await running.initialize()
            assert (await read(running))[0] is True

            switch("off")
            allowed, text = await read(running)  # the server the app already started
            assert allowed is False, "the unnamed entry kept reading after its app was switched off"
            assert "--client" in text and "Connect tab" in text
            saved = _servers(desktop)
            assert (await fresh(saved["openworkgraph"]))[0] is False  # and after the app restarts
            assert (await fresh(cursor))[0] is True  # another, correctly named app is unaffected
            assert saved["other"] == {"command": "other"}

            switch("on")
            assert (await read(running))[0] is True
            assert (await fresh(_servers(desktop)["openworkgraph"]))[0] is True

    try:
        deadline = time.monotonic() + 45
        while True:
            assert api.poll() is None and time.monotonic() < deadline, "the service did not start"
            try:
                if httpx.get(base + "/health", timeout=0.5).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        session = httpx.post(base + "/v1/dashboard-session", json={"bootstrap": "unscoped-test"}).json()["session"]
        enabled = httpx.post(base + "/v1/ai-access", json={"enabled": True},
                             headers={"Authorization": f"OWG-Session {session}"})
        assert enabled.json()["enabled"] is True
        asyncio.run(exercise())
    finally:
        api.terminate()
        try:
            api.wait(timeout=5)
        except subprocess.TimeoutExpired:
            api.kill()
            api.wait(timeout=5)


# --- finding entries that do not name the app ---------------------------------------


@pytest.mark.parametrize("entry", [
    LEGACY,
    {"command": "python", "args": ["-m", "mcp_server.secure_stdio"]},
    {"command": "python", "args": ["-m", "mcp_server.main"]},
    {"command": sys.executable, "args": [str(connections.LAUNCHER)]},
    {"command": "C:\\OWG\\python.exe", "args": ["C:\\OWG\\mcp_server\\launcher.py"]},
    {"command": "uv", "args": ["run", "python", "-m", "mcp_server.compact_stdio"]},
    {"command": "bash", "args": ["-lc", "cd /owg && python -m mcp_server.compact_stdio"]},
    # The module entry points ignore --client; only launcher.py reads it.
    {"command": "python", "args": ["-m", "mcp_server.compact_stdio", "--client", "claude_desktop"]},
])
def test_unnamed_entries_are_reported_and_off_rewrites_them(home, entry):
    if os.name == "nt" and entry["command"].startswith("C:\\OWG\\"):
        # Windows can see that this install does not exist, and an entry that cannot start is not on.
        install = home.parent / "OWG"
        (install / "mcp_server").mkdir(parents=True)
        files = install / "python.exe", install / "mcp_server" / "launcher.py"
        for file in files:
            file.touch()
        entry = {"command": str(files[0]), "args": [str(files[1])]}
    path = _write("claude_desktop", {"openworkgraph": entry})
    status = _mcp("claude_desktop")
    # It can read right now, so the switch must not claim it is off.
    assert status["on"] is True and status["needs_repair"] is True and status["can_update"] is True
    assert "does not say" in status["repair_reason"]

    result = connections.change("claude_desktop", "off", ("mcp",))

    assert _servers(path) == {"openworkgraph": MANAGED}
    assert result["changes"]["mcp"]["backup"]
    assert result["changes"]["mcp"]["replaced_entries"] == ["openworkgraph"]
    assert result["mcp"]["on"] is False and "needs_repair" not in result["mcp"]
    assert connections.unscoped_blocked() == ["claude_desktop"]


@pytest.mark.parametrize("entry", [
    MANAGED,
    {"command": "python", "args": ["-m", "mcp_server.compact_stdio"], "env": {"OWG_MCP_CLIENT": "claude_desktop"}},
    {"command": "bash", "args": ["-lc", "python /owg/mcp_server/launcher.py --client claude_desktop"]},
])
def test_entries_that_name_the_app_are_left_alone(home, entry):
    path = _write("claude_desktop", {"openworkgraph": entry})
    before = path.read_text()
    assert _mcp("claude_desktop")["on"] is True and "needs_repair" not in _mcp("claude_desktop")
    connections.change("claude_desktop", "off", ("mcp",))
    assert connections.unscoped_blocked() == []
    connections.change("claude_desktop", "on", ("mcp",))
    assert path.read_text() == before


def test_another_products_mcp_server_package_is_not_ours(home):
    foreign = {"acme": {"command": "python", "args": ["-m", "mcp_server.main"]},
               "tool": {"command": "node", "args": ["/srv/my_mcp_server/launcher.py"]}}
    path = _write("claude_desktop", foreign)
    assert _mcp("claude_desktop")["installed"] is False
    connections.change("claude_desktop", "off", ("mcp",))
    assert _servers(path) == foreign and connections.unscoped_blocked() == []


# --- on / off / remove ---------------------------------------------------------------


def test_on_moves_an_unnamed_entry_to_the_managed_one_and_keeps_its_settings(home):
    path = _write("cursor", {
        "OpenWorkGraph": {**LEGACY, "env": {"PYTHONPATH": "/old", "WORKFLOW_OBSERVER_API": "http://127.0.0.1:9"},
                          "timeout": 90, "autoApprove": ["search_work"]},
        "other": {"command": "other"}}, theme="x")
    result = connections.change("cursor", "on", ("mcp",))
    data = json.loads(path.read_text())
    assert data == {"theme": "x", "mcpServers": {"other": {"command": "other"}, "openworkgraph": {
        "command": sys.executable, "args": [str(connections.LAUNCHER), "--client", "cursor"],
        "env": {"WORKFLOW_OBSERVER_API": "http://127.0.0.1:9"}, "timeout": 90, "autoApprove": ["search_work"]}}}
    assert result["changes"]["mcp"]["replaced_entries"] == ["OpenWorkGraph"]
    assert result["changes"]["mcp"]["takes_effect"] == connections.CLIENTS["cursor"].mcp.applies
    assert result["mcp"]["on"] is True and "needs_repair" not in result["mcp"]


def test_named_entry_survives_when_an_unnamed_duplicate_is_removed(home):
    named = {**MANAGED, "timeout": 5}
    path = _write("claude_desktop", {"openworkgraph": named, "OWG old": LEGACY})
    connections.change("claude_desktop", "off", ("mcp",))
    assert _servers(path) == {"openworkgraph": named}
    assert connections.unscoped_blocked() == ["claude_desktop"]


def test_remove_deletes_unnamed_entries_and_refuses_servers_still_running(home):
    path = _write("claude_desktop", {"OpenWorkGraph": LEGACY, "other": {"command": "other"}})
    result = connections.change("claude_desktop", "remove", ("mcp",))
    assert _servers(path) == {"other": {"command": "other"}}
    assert result["changes"]["mcp"]["replaced_entries"] == ["OpenWorkGraph"]
    assert result["mcp"]["installed"] is False
    assert connections.unscoped_blocked() == ["claude_desktop"]


def test_claude_code_project_entries_are_covered(home):
    # `claude mcp add` without a scope saves the server under the project.
    path = _write("claude_code", {}, projects={"/work": {"mcpServers": {"openworkgraph": LEGACY}, "x": 1}, "/b": None})
    assert _mcp("claude_code")["on"] is True and _mcp("claude_code")["needs_repair"] is True
    connections.change("claude_code", "off", ("mcp",))
    data = json.loads(path.read_text())
    assert data["projects"]["/work"]["mcpServers"]["openworkgraph"]["args"][-2:] == ["--client", "claude_code"]
    assert data["projects"]["/work"]["x"] == 1 and data["mcpServers"] == {}


def test_entry_that_names_another_app_is_corrected_without_refusing_unnamed_connections(home):
    path = _write("claude_desktop", {"openworkgraph": {
        "command": sys.executable, "args": [str(connections.LAUNCHER), "--client", "other_mcp"]}})
    assert "another app's name (other_mcp)" in _mcp("claude_desktop")["repair_reason"]
    result = connections.change("claude_desktop", "off", ("mcp",))
    assert _servers(path)["openworkgraph"]["args"][-1] == "claude_desktop"
    # A server already started under the other name stops only when the app restarts.
    assert result["changes"]["mcp"]["takes_effect"] == connections.CLIENTS["claude_desktop"].mcp.applies
    assert connections.unscoped_blocked() == []


def test_off_still_switches_off_when_the_entry_cannot_be_rewritten(home, monkeypatch):
    path = _write("claude_desktop", {"openworkgraph": LEGACY})
    before = path.read_text()
    real = writer._atomic_write

    def deny(target, text):
        if target == path:
            raise PermissionError("read-only")
        real(target, text)

    monkeypatch.setattr(writer, "_atomic_write", deny)
    result = connections.change("claude_desktop", "off", ("mcp",))
    assert path.read_text() == before
    assert connections.is_enabled("claude_desktop", "mcp") is False
    assert connections.unscoped_blocked() == ["claude_desktop"]
    assert result["changes"]["mcp"]["message"]


def test_codex_hand_written_entry_is_explained_never_rewritten(home):
    path = writer.codex_config_path()
    path.parent.mkdir()
    text = '# mine\n[mcp_servers.openworkgraph]\ncommand = "python"\nargs = ["-m", "mcp_server.compact_stdio"]\n'
    path.write_text(text)
    status = _mcp("codex")
    assert status["on"] is True and status["needs_repair"] is True and "can_update" not in status
    assert "--client" in status["repair_reason"]

    with pytest.raises(writer.ConfigConflict, match="--client"):
        connections.change("codex", "on", ("mcp",))
    for action in ("off", "remove"):
        result = connections.change("codex", action, ("mcp",))
        assert "--client" in result["changes"]["mcp"]["message"]
        assert result["mcp"]["on"] is False
        assert connections.unscoped_blocked() == ["codex"]
    assert path.read_text() == text

    # Following the message gives a working switch for the person's own entry.
    fixed = text.replace('["-m", "mcp_server.compact_stdio"]', json.dumps(connections.mcp_command("codex")[1]))
    path.write_text(fixed)
    assert connections.change("codex", "on", ("mcp",))["mcp"]["on"] is True
    assert connections.change("codex", "off", ("mcp",))["mcp"]["on"] is False
    assert path.read_text() == fixed


def test_codex_managed_block_is_untouched_when_an_unnamed_entry_sits_beside_it(home):
    connections.change("codex", "on", ("mcp",))
    path = writer.codex_config_path()
    text = path.read_text() + '\n[mcp_servers.owg_old]\ncommand = "python"\nargs = ["-m", "mcp_server.secure_stdio"]\n'
    path.write_text(text)
    connections.change("codex", "off", ("mcp",))
    assert path.read_text() == text and connections.unscoped_blocked() == ["codex"]
    assert tomllib.loads(text)["mcp_servers"]["openworkgraph"]["args"][-1] == "codex"


# --- when unnamed connections are refused ------------------------------------------


def test_app_switched_off_by_an_older_version_is_covered_without_another_click(home):
    _write("claude_desktop", {"openworkgraph": LEGACY})
    connections._write_switch("claude_desktop", "mcp", False)
    assert connections.unscoped_blocked() == ["claude_desktop"]
    assert connections.mcp_access_snapshot("")[0] is False
    assert connections.mcp_access_snapshot("cursor")[0] is True


def test_updating_an_entry_then_switching_off_covers_the_server_already_running(home):
    # "on" fixes the entry, but the app may not have restarted before "off".
    _write("claude_desktop", {"openworkgraph": LEGACY})
    connections.change("claude_desktop", "on", ("mcp",))
    assert connections.unscoped_blocked() == []
    connections.change("claude_desktop", "off", ("mcp",))
    assert connections.unscoped_blocked() == ["claude_desktop"]


def test_refusal_ends_after_a_computer_restart_once_the_entry_names_the_app(home, monkeypatch):
    path = _write("claude_desktop", {"openworkgraph": LEGACY})
    connections.change("claude_desktop", "off", ("mcp",))
    monkeypatch.setattr(connections, "_boot_time", lambda: time.time() - 3600)
    assert connections.unscoped_blocked() == ["claude_desktop"]
    monkeypatch.setattr(connections, "_boot_time", lambda: None)  # unknown: keep refusing
    assert connections.unscoped_blocked() == ["claude_desktop"]
    monkeypatch.setattr(connections, "_boot_time", lambda: time.time() + 60)
    assert connections.unscoped_blocked() == []
    path.write_text(json.dumps({"mcpServers": {"openworkgraph": LEGACY}}))
    assert connections.unscoped_blocked() == ["claude_desktop"]


def test_unrelated_switches_and_damaged_records_do_not_refuse_unnamed_connections(home):
    _write("claude_desktop", {"openworkgraph": LEGACY})
    connections.change("cursor", "on", ("mcp",))
    connections.change("cursor", "off", ("mcp",))
    assert connections.unscoped_blocked() == []  # Claude Desktop is still on
    data = json.loads(connections._switch_path().read_text())
    connections._switch_path().write_text(json.dumps({**data, "unscoped_mcp": ["cursor"]}))
    connections._CACHE.update(mtime=None, data={})
    assert connections.unscoped_blocked() == []


def test_ai_access_refuses_only_unnamed_bearer_callers(home, monkeypatch, tmp_path):
    code = r'''
import json, sys
from fastapi.testclient import TestClient
from server import connections
from server.local_auth import ensure_api_token, create_dashboard_session
from server.secure_app import app
bearer={'Authorization':f'Bearer {ensure_api_token()}'}
dashboard={'Authorization':f'OWG-Session {create_dashboard_session()}'}
path=connections.CLIENTS['claude_desktop'].mcp.path()
path.parent.mkdir(parents=True,exist_ok=True)
path.write_text(json.dumps({'mcpServers':{'openworkgraph':{'command':'python','args':['-m','mcp_server.compact_stdio']}}}))
with TestClient(app) as c:
    c.post('/v1/ai-access',headers=dashboard,json={'enabled':True})
    get=lambda h,q='': c.get('/v1/ai-access'+q,headers=h).json()
    assert get(bearer)['enabled'] is True and 'unscoped_blocked' not in get(bearer)
    connections.change('claude_desktop','off',('mcp',))
    refused=get(bearer)
    assert refused['enabled'] is False and refused['global_enabled'] is True, refused
    assert refused['unscoped_blocked']==['claude_desktop']
    assert get(dashboard)['enabled'] is True and 'unscoped_blocked' not in get(dashboard)
    assert get(bearer,'?client=cursor')['enabled'] is True
    assert get(bearer,'?client=claude_desktop')['enabled'] is False
    connections.change('claude_desktop','on',('mcp',))
    assert get(bearer)['enabled'] is True

    config=lambda q='': c.get('/v1/mcp-connection-config'+q,headers=dashboard)
    assert config().json()['args'][-2:]==['--client','other_mcp']
    assert config('?client=cursor').json()['args'][-2:]==['--client','cursor']
    for bad in ('a b','x%0A','%2D%2Dclient;','a'*65):
        assert config('?client='+bad).status_code==400, bad
'''
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, text=True, capture_output=True, timeout=90,
                            env={**os.environ, "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
                                 "WORKFLOW_OBSERVER_MODE": "observe"})
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_connection_config_always_names_a_client():
    assert stdio_connection_config()["args"][1:] == ["--client", "other_mcp"]
    assert stdio_connection_config("vscode")["args"][1:] == ["--client", "vscode"]
    with pytest.raises(ValueError):
        stdio_connection_config("--client")


def test_dashboard_buttons_name_the_app_they_set_up():
    source = (ROOT / "server" / "secure_app.py").read_text(encoding="utf-8")
    cursor = source.split("window.connectCursor", 1)[1].split("window.connectVSCode", 1)[0]
    vscode = source.split("window.connectVSCode", 1)[1].split("window.downloadClaudeConnector", 1)[0]
    # The same entry name as the Connect switch, so the switch can see it.
    assert "connectionConfig('cursor')" in cursor and "name=openworkgraph&" in cursor
    assert "connectionConfig('vscode')" in vscode and "name:'openworkgraph'" in vscode
    assert "connectionConfig('claude_desktop')" in source


def test_http_bridge_names_itself(monkeypatch):
    # The person starts the bridge separately; an unnamed stdio entry in some
    # app must not make its reads look like that app's.
    from server import mcp_http_control as control

    seen = {}

    class Stop(Exception):
        pass

    def popen(args, **kwargs):
        seen.update(kwargs["env"])
        raise Stop

    monkeypatch.setattr(control.subprocess, "Popen", popen)
    monkeypatch.setattr(control, "_port_free", lambda port: True)
    monkeypatch.setattr(control, "status", lambda: {"running": False})
    with pytest.raises(Stop):
        control.start_http_mcp()
    assert seen["OWG_MCP_CLIENT"] == "local_http"
