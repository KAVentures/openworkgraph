"""Old-to-new package identity upgrade acceptance in a private environment.

Reproduces the desktop launcher's upgrade on this machine, end to end:

1. Installs a pre-migration tree (``workflow-observer`` distribution) into a
   private ``.venv`` with ``uv``, the way the launcher does.
2. Records evidence, never/always-redact settings and AI access with that
   old code.
3. Copies the new tree over it with the launcher's exclude rules, then runs
   the launcher's package-identity branch (``legacy``: uninstall the old
   distribution, reinstall ``openworkgraph``).
4. Checks with the new code that the events, settings and AI access survived,
   that the configuration file is unchanged, and that the private data files
   were not removed.
5. Starts the production entry point (``server.enterprise_runner``) and opens
   a real MCP stdio session: tool listing, ``openworkgraph://index``, and a
   saved-history trace that must return the evidence recorded before the
   upgrade. Saved client configurations keep working too: the launcher file
   that client installers write, started from another directory, and the
   legacy ``mcp_server.secure_stdio`` entry point.
6. Installs the new tree from scratch in a second directory, turns capture
   on and records evidence, and checks that AI access is off by default: the
   API reports it off, the local bearer cannot switch it on, and the MCP
   evidence tool is refused. After AI access is switched on, the same tool
   returns the captured work.
7. Connects Claude Code, Codex and Cursor to the upgraded installation in a
   private home directory that already holds unrelated MCP servers and hooks,
   then runs ``uninstall.sh --yes``. The installation and every OpenWorkGraph
   entry must be gone and the unrelated settings unchanged. The report also
   counts how many untouched originals remain in ``*.owg-backup-*`` copies.

    python scripts/package_migration_acceptance.py [--old-ref REF] [--new-ref REF] [--work DIR]

Needs ``git``, ``uv`` and network access to the Python package index. Port
8787 must be free. Exit code 0 means every check passed; the JSON report is
printed and written to ``<work>/report.json``. This runs the launcher's steps
on the current operating system; it does not run the macOS or Windows launcher
scripts themselves.
"""
from __future__ import annotations

import argparse
from fnmatch import fnmatchcase
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The last commit before the distribution was renamed to ``openworkgraph``.
DEFAULT_OLD_REF = "20133e873^"
# rsync --exclude patterns from platform/distribution/launchers/START_ON_MAC.command.
# A pattern without a leading slash matches at any depth, as in rsync.
LAUNCHER_EXCLUDES = (".venv/", ".runtime/", ".pytest_cache/", "__pycache__/", "data/", "config.json",
                     "config.json.last-good", ".config.json.lock", ".config-*.tmp")
# Files the launcher copies from their source-checkout location to the root.
ROOT_COPIES = ("apps/desktop/start.py", "apps/desktop/config.example.json",
               "integrations/agents/owg_connect.py", "platform/distribution/installers/uninstall.sh")

SEED = r"""
import json, sys
from datetime import datetime, timedelta, timezone
from server import db
from server.ai_access import set_ai_access, ai_access_enabled
from server.ai_context import save_user_settings, user_settings

db.init_db()
start = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
apps = [("Visual Studio Code", "budget.py - finance-tools"), ("Google Chrome", "Quarterly forecast - Sheets"),
        ("Slack", "#finance - Acme"), ("Microsoft Excel", "Q4_Forecast.xlsx")]
events = []
for i in range(40):
    app, title = apps[i % len(apps)]
    events.append({
        "event_id": f"migr-{i:03d}", "observed_at": (start + timedelta(minutes=3 * i)).isoformat(),
        "schema_version": "1.0", "organization_id": "local", "actor_id": "local", "device_id": "device",
        "sensor_id": "desktop", "source": "desktop_collector", "session_id": "s1", "app": app,
        "window_title": title, "event_type": "app_focus", "duration_seconds": 180.0,
        "screenshot_path": None, "metadata": {},
    })
db.insert_events(events)
save_user_settings(detail="redacted", never_redact=["Anna Svensson"], always_redact=["Project Falcon"])
set_ai_access(True)
json.dump({
    "event_ids": sorted(r["event_id"] for r in db.rows("SELECT event_id FROM events")),
    "ai_access": ai_access_enabled(),
    "user_settings": user_settings(),
    "db_path": str(db.DB_PATH),
}, open(sys.argv[1], "w"), default=str)
"""

VERIFY = r"""
import json, sys
from pathlib import Path
from server import db
from server.ai_access import ai_access_enabled
from server.ai_context import user_settings
from shared.package_identity import installation_state, product_version

base = json.load(open(sys.argv[1]))
db.init_db()
ids = sorted(r["event_id"] for r in db.rows("SELECT event_id FROM events"))
settings = user_settings()
print(json.dumps({
    "package_state_current": installation_state() == "current",
    "product_version": product_version(Path("VERSION")),
    "same_database_path": str(db.DB_PATH) == base["db_path"],
    "all_events_kept": ids == base["event_ids"] and len(ids) == 40,
    "ai_access_kept_on": base["ai_access"] is True and ai_access_enabled() is True,
    "never_redact_kept": "Anna Svensson" in settings.get("never_redact", []),
    "always_redact_kept": "Project Falcon" in settings.get("always_redact", []),
    "detail_kept": settings.get("detail") == base["user_settings"].get("detail"),
}))
"""

LIVE = r"""
import asyncio, json, subprocess, sys, time
import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from server.local_auth import ensure_api_token, ensure_dashboard_reopen_token

python = sys.executable
api = subprocess.Popen([python, "-m", "server.enterprise_runner", "--host", "127.0.0.1", "--port", "8787"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
out = {"health": False}
try:
    for _ in range(240):
        try:
            if httpx.get("http://127.0.0.1:8787/health", timeout=2).status_code == 200:
                out["health"] = True
                break
        except httpx.HTTPError:
            pass
        if api.poll() is not None:
            break
        time.sleep(0.5)
    auth = {"Authorization": f"Bearer {ensure_api_token()}"}
    opened = httpx.post("http://127.0.0.1:8787/v1/dashboard-session/reopen", timeout=10,
                        headers={"Authorization": f"Bearer {ensure_dashboard_reopen_token()}"})
    person = {"Authorization": f"OWG-Session {opened.json()['session']}"}
    lease = httpx.post("http://127.0.0.1:8787/v1/history/ai-access",
                       json={"mode": "all_saved", "expires_minutes": 30}, headers=person, timeout=10)
    out["history_lease_granted"] = lease.status_code == 200

    async def session():
        params = StdioServerParameters(command=python, args=["-m", "mcp_server.compact_stdio"])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as mcp:
                await mcp.initialize()
                tools = [t.name for t in (await mcp.list_tools()).tools]
                index = await mcp.read_resource("openworkgraph://index")
                # The first start after an upgrade re-protects stored evidence;
                # until that finishes the overview fence fails closed. Record how
                # many attempts it took rather than hiding a refusal.
                attempts, first_error = 0, ""
                while True:
                    attempts += 1
                    current = await mcp.call_tool("get_current_work_context", {})
                    if not current.is_error or attempts >= 24:
                        break
                    if not first_error:
                        first_error = "".join(getattr(c, "text", "") for c in current.content)[:300]
                    await asyncio.sleep(5)
                trace = await mcp.call_tool("get_workflow_trace", {
                    "since": "2026-12-10T00:00:00Z", "until": "2026-12-11T00:00:00Z"})
                text = "".join(getattr(c, "text", "") for c in trace.content)
                return {
                    "mcp_tool_count": len(tools),
                    "mcp_has_work_context_tool": "get_current_work_context" in tools,
                    "index_resource_read": sum(len(getattr(c, "text", "")) for c in index.contents) > 0,
                    "current_context_call_ok": not current.is_error,
                    "current_context_attempts": attempts,
                    "current_context_first_refusal": first_error,
                    "trace_call_ok": not trace.is_error,
                    "trace_returns_pre_upgrade_evidence": "Forecast" in text or "budget.py" in text,
                }
    out.update(asyncio.run(session()))

    async def saved_client(args, cwd, prefix):
        # Client configurations saved before the upgrade keep their command
        # line; they must still start and reach the same evidence.
        params = StdioServerParameters(command=python, args=args, cwd=cwd)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as mcp:
                await mcp.initialize()
                tools = [t.name for t in (await mcp.list_tools()).tools]
                trace = await mcp.call_tool("get_workflow_trace", {
                    "since": "2026-12-10T00:00:00Z", "until": "2026-12-11T00:00:00Z"})
                text = "".join(getattr(c, "text", "") for c in trace.content)
                return {
                    f"{prefix}_tool_count": len(tools),
                    f"{prefix}_trace_returns_pre_upgrade_evidence": (
                        not trace.is_error and ("Forecast" in text or "budget.py" in text)),
                }

    import os
    root = os.getcwd()
    # The saved-config shape written by every release: absolute interpreter
    # plus the installation's launcher file, started from another directory.
    out.update(asyncio.run(saved_client([os.path.join(root, "mcp_server", "launcher.py")], "/", "saved_launcher")))
    # The legacy 24-tool entry point kept for configurations from before v0.87.
    out.update(asyncio.run(saved_client(["-m", "mcp_server.secure_stdio"], root, "legacy_secure_stdio")))
finally:
    api.terminate()
    try:
        api.wait(timeout=20)
    except subprocess.TimeoutExpired:
        api.kill()
print(json.dumps(out))
"""

FRESH = r"""
import asyncio, json, subprocess, sys, time
from datetime import datetime, timedelta, timezone
import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from server import db
from server.ai_access import ai_access_enabled
from server.local_auth import ensure_api_token, ensure_dashboard_reopen_token
from shared.capture_control import read_state, set_state

python = sys.executable
db.init_db()
set_state("start")
out = {
    "fresh_capture_recording": read_state().get("state") == "recording",
    "fresh_ai_access_default_off": ai_access_enabled() is False,
}


def capture(auth, prefix):
    # Delivered the way the desktop recorder delivers: POST /v1/events with
    # the local bearer, after the server (and so the current run) started.
    # Timestamps stay inside the current run: it began when the server started.
    time.sleep(2)
    now = datetime.now(timezone.utc)
    events = [{
        "event_id": f"{prefix}-{i:02d}", "observed_at": (now - timedelta(seconds=(10 - i) / 10)).isoformat(),
        "schema_version": "1.0", "organization_id": "local", "actor_id": "local", "device_id": "device",
        "sensor_id": "desktop", "source": "desktop_collector", "session_id": "s1", "app": "Visual Studio Code",
        "window_title": "fresh_install.py - acceptance", "event_type": "app_focus", "duration_seconds": 3.0,
        "screenshot_path": None, "metadata": {},
    } for i in range(10)]
    response = httpx.post("http://127.0.0.1:8787/v1/events", json={"events": events}, headers=auth, timeout=10)
    stored = db.rows("SELECT event_id FROM events WHERE event_id LIKE ?", (prefix + "-%",))
    return response.status_code == 200 and len(stored) == 10


def serve():
    api = subprocess.Popen([python, "-m", "server.enterprise_runner", "--host", "127.0.0.1", "--port", "8787"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(240):
        try:
            if httpx.get("http://127.0.0.1:8787/health", timeout=2).status_code == 200:
                return api
        except httpx.HTTPError:
            pass
        if api.poll() is not None:
            break
        time.sleep(0.5)
    stop(api)
    raise RuntimeError("API did not become healthy")


def stop(api):
    api.terminate()
    try:
        api.wait(timeout=20)
    except subprocess.TimeoutExpired:
        api.kill()


async def context_call():
    params = StdioServerParameters(command=python, args=["-m", "mcp_server.compact_stdio"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as mcp:
            await mcp.initialize()
            result = await mcp.call_tool("get_current_work_context", {})
            return result.is_error, "".join(getattr(c, "text", "") for c in result.content)


auth = {"Authorization": f"Bearer {ensure_api_token()}"}
api = serve()
try:
    opened = httpx.post("http://127.0.0.1:8787/v1/dashboard-session/reopen", timeout=10,
                        headers={"Authorization": f"Bearer {ensure_dashboard_reopen_token()}"})
    person = {"Authorization": f"OWG-Session {opened.json()['session']}"}
    policy = httpx.put("http://127.0.0.1:8787/v1/history-policy", headers=person, timeout=10, json={
        "human_mode": "forever", "agent_mode": "forever", "onboarding_complete": True})
    out["fresh_history_policy_saved"] = policy.status_code == 200
    out["fresh_capture_stored_while_ai_off"] = capture(auth, "fresh-off")
    out["fresh_api_reports_ai_access_off"] = httpx.get(
        "http://127.0.0.1:8787/v1/ai-access", headers=auth, timeout=10).json().get("enabled") is False
    # The local MCP/API bearer must not be able to switch AI access on.
    widen = httpx.post("http://127.0.0.1:8787/v1/ai-access", json={"enabled": True}, headers=auth, timeout=10)
    out["fresh_bearer_cannot_enable_ai_access"] = widen.status_code in (401, 403)
    refused, text = asyncio.run(context_call())
    out["fresh_tool_refused_while_off"] = refused
    out["fresh_refusal_text"] = text[:300]
    out["fresh_refusal_leaks_no_title"] = "fresh_install.py" not in text
finally:
    stop(api)

# The person turns AI access on (the dashboard switch persists the same state).
subprocess.run([python, "-c", "from server.ai_access import set_ai_access; set_ai_access(True)"], check=True)
api = serve()
try:
    out["fresh_api_reports_ai_access_on"] = httpx.get(
        "http://127.0.0.1:8787/v1/ai-access", headers=auth, timeout=10).json().get("enabled") is True
    out["fresh_capture_stored_after_enable"] = capture(auth, "fresh-on")
    attempts = 0
    while True:
        attempts += 1
        refused, text = asyncio.run(context_call())
        if not refused or attempts >= 12:
            break
        time.sleep(5)
    out["fresh_tool_ok_after_enable"] = not refused
    out["fresh_tool_attempts_after_enable"] = attempts
    out["fresh_tool_sees_capture"] = "fresh_install.py" in text or "Visual Studio Code" in text
finally:
    stop(api)
print(json.dumps(out))
"""


def excluded(relative: str, *, is_dir: bool) -> bool:
    """Whether the launcher's rsync excludes skip this path (and, for a directory, its contents)."""
    parts = Path(relative).parts
    for pattern in LAUNCHER_EXCLUDES:
        if pattern.endswith("/"):
            name = pattern[:-1]
            if name in (parts if is_dir else parts[:-1]):
                return True
        elif any(fnmatchcase(part, pattern) for part in parts):
            return True
    return False


def launcher_copy(source: Path, target: Path) -> None:
    """``rsync -a --delete`` with the launcher's excludes: excluded paths stay as they are."""
    target.mkdir(parents=True, exist_ok=True)
    wanted: set[str] = set()
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source).as_posix()
        if excluded(relative, is_dir=path.is_dir()):
            continue
        wanted.add(relative)
        destination = target / relative
        if path.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
    for path in sorted(target.rglob("*"), reverse=True):
        relative = path.relative_to(target).as_posix()
        if relative in wanted or excluded(relative, is_dir=path.is_dir()) or not path.exists():
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    for name in ROOT_COPIES:
        if (target / name).exists():
            shutil.copy2(target / name, target / Path(name).name)


# Unrelated AI-client settings a person already had; uninstall must keep them.
CLIENT_FILES = {
    ".claude.json": '{"mcpServers": {"other-tool": {"command": "/usr/bin/other", "args": []}}, "theme": "dark"}',
    ".claude/settings.json": ('{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": '
                              '[{"type": "command", "command": "/usr/bin/my-own-hook"}]}]}, "model": "opus"}'),
    ".codex/config.toml": 'model = "x"\n\n[mcp_servers.other]\ncommand = "/usr/bin/other"\n',
    ".cursor/mcp.json": '{"mcpServers": {"other": {"command": "/usr/bin/other"}}}',
}
UNINSTALL_CLIENTS = ("claude_code", "codex", "cursor")


def _parsed(relative: str, text: str) -> object:
    return tomllib.loads(text) if relative.endswith(".toml") else json.loads(text)


def uninstall_leg(python: Path, install: Path, work: Path) -> dict[str, object]:
    """Connect AI clients in a private home, then run the uninstaller with --yes."""
    home = work / "home"
    for relative, text in CLIENT_FILES.items():
        (home / relative).parent.mkdir(parents=True, exist_ok=True)
        (home / relative).write_text(text, encoding="utf-8")
    env = {**os.environ, "HOME": str(home)}
    for client in UNINSTALL_CLIENTS:
        # The dashboard's Connections switch: MCP context and observation.
        subprocess.run([str(python), "owg_connect.py", "on", client], cwd=install, env=env,
                       capture_output=True, check=True, timeout=300)
    connected = all(str(install) in (home / relative).read_text(encoding="utf-8")
                    for relative in (".claude.json", ".claude/settings.json", ".codex/config.toml", ".cursor/mcp.json"))
    for name in ("apps", "system-apps"):
        (work / name).mkdir(exist_ok=True)
    done = subprocess.run(["bash", str(install / "uninstall.sh"), "--yes"], cwd=work, capture_output=True, text=True,
                          timeout=600, env={**env, "OWG_UNINSTALL_INSTALL_DIR": str(install),
                                            "OWG_APPLICATIONS_DIR": str(work / "apps"),
                                            "OWG_SYSTEM_APPLICATIONS_DIR": str(work / "system-apps")})
    leftovers = [relative for relative in CLIENT_FILES
                 if "openworkgraph" in (home / relative).read_text(encoding="utf-8").lower()
                 or str(install) in (home / relative).read_text(encoding="utf-8")]
    restored = [relative for relative, text in CLIENT_FILES.items()
                if _parsed(relative, (home / relative).read_text(encoding="utf-8")) == _parsed(relative, text)]
    originals_backed_up = sum(
        any(candidate.read_text(encoding="utf-8") == CLIENT_FILES[relative]
            for candidate in (home / relative).parent.glob(Path(relative).name + ".owg-backup-*"))
        for relative in CLIENT_FILES)
    return {
        "uninstall_clients_connected": connected,
        "uninstall_exit_ok": done.returncode == 0,
        "uninstall_removed_installation": not install.exists(),
        "uninstall_removed_client_integrations": not leftovers,
        "uninstall_kept_unrelated_client_settings": len(restored) == len(CLIENT_FILES),
        # Informational: how many untouched originals remain in *.owg-backup-* copies.
        "uninstall_original_configs_in_backups": f"{originals_backed_up}/{len(CLIENT_FILES)}",
    }


def _run(command: list[str], cwd: Path) -> str:
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=1800)
    if done.returncode != 0:
        raise RuntimeError(f"{' '.join(command[:4])} failed ({done.returncode}):\n{done.stderr[-4000:]}")
    return done.stdout


def _export(ref: str, destination: Path) -> None:
    destination.mkdir(parents=True)
    archive = subprocess.run(["git", "archive", ref], cwd=ROOT, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(destination)], input=archive, check=True)


def _tree_digest(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*")) if path.is_file()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--old-ref", default=DEFAULT_OLD_REF)
    parser.add_argument("--new-ref", default="HEAD")
    parser.add_argument("--work", type=Path, default=None)
    args = parser.parse_args()
    uv = shutil.which("uv")
    if uv is None:
        print("uv is required (the launcher installs it the same way).", file=sys.stderr)
        return 2
    work = (args.work or Path(tempfile.mkdtemp(prefix="owg-package-migration-"))).resolve()
    install = work / "install"
    python = install / ".venv" / "bin" / "python"
    report: dict[str, object] = {"old_ref": args.old_ref, "new_ref": args.new_ref, "platform": sys.platform}

    _export(args.old_ref, work / "old")
    _export(args.new_ref, work / "new")
    launcher_copy(work / "old", install)
    shutil.copy2(install / "config.example.json", install / "config.json")
    _run([uv, "venv", "--python", "3.12", ".venv"], install)
    _run([uv, "pip", "install", "--python", str(python), "-e", ".[desktop]"], install)
    report["old_distribution"] = "workflow-observer" in _run([uv, "pip", "list", "--python", str(python)], install)
    _run([str(python), "-c", SEED, str(work / "baseline.json")], install)
    data_before = _tree_digest(install / "data")
    config_before = hashlib.sha256((install / "config.json").read_bytes()).hexdigest()

    launcher_copy(work / "new", install)
    state = _run([str(python), "-m", "shared.package_identity"], install).strip()
    report["state_before_migration"] = state
    if state != "legacy":
        raise RuntimeError(f"expected the legacy package state, got {state!r}")
    _run([uv, "pip", "uninstall", "--python", str(python), "workflow-observer"], install)
    _run([uv, "pip", "install", "--python", str(python), "--reinstall-package", "openworkgraph", "-e", ".[desktop]"], install)
    listing = _run([uv, "pip", "list", "--python", str(python)], install)
    report["new_distribution_only"] = "openworkgraph" in listing and "workflow-observer" not in listing
    report["config_unchanged"] = hashlib.sha256((install / "config.json").read_bytes()).hexdigest() == config_before
    data_after = _tree_digest(install / "data")
    report["private_data_files_kept"] = set(data_before) <= set(data_after)

    report.update(json.loads(_run([str(python), "-c", VERIFY, str(work / "baseline.json")], install).splitlines()[-1]))
    report.update(json.loads(_run([str(python), "-c", LIVE], install).splitlines()[-1]))

    # A fresh install of the new tree: AI access starts off even with capture on.
    fresh = work / "fresh"
    fresh_python = fresh / ".venv" / "bin" / "python"
    launcher_copy(work / "new", fresh)
    shutil.copy2(fresh / "config.example.json", fresh / "config.json")
    _run([uv, "venv", "--python", "3.12", ".venv"], fresh)
    _run([uv, "pip", "install", "--python", str(fresh_python), "-e", ".[desktop]"], fresh)
    report.update(json.loads(_run([str(fresh_python), "-c", FRESH], fresh).splitlines()[-1]))
    # Last: uninstall removes the upgraded installation and its AI-client entries.
    report.update(uninstall_leg(python, install, work))
    failed = [k for k, v in report.items() if v is False]
    report["passed"] = not failed
    (work / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    if failed:
        print("Failed checks: " + ", ".join(failed), file=sys.stderr)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
