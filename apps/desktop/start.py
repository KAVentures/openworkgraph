from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import platform
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "server").is_dir() else HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.local_auth import (
    ensure_api_token,
    ensure_dashboard_reopen_token,
    ensure_browser_secret,
    ensure_mcp_token,
    write_browser_pairing_bundle,
)

from collector.clipboard.supervise import CallsSupervisor, ClipboardSupervisor, SoundSupervisor, WindowTextSupervisor
from shared.settings_path import SETTINGS_ENV, settings_path

# The same settings file the server, browser routes and recorder use.
CONFIG = settings_path(ROOT)
EXAMPLE = HERE / "config.example.json" if HERE != ROOT else ROOT / "config.example.json"
API_HOST = "127.0.0.1"
API_PORT = 8787
DASHBOARD = f"http://{API_HOST}:{API_PORT}"
SECURE_API_APP = "server.secure_app:app"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "unknown"
BUILD_COMMIT = (
    (ROOT / "BUILD_COMMIT").read_text(encoding="utf-8").strip()[:12]
    if (ROOT / "BUILD_COMMIT").exists()
    else "source-checkout"
)


def ensure_config() -> None:
    if not CONFIG.exists():
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(EXAMPLE, CONFIG)


def port_is_open(host: str, port: int, timeout: float = 0.2) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_for_api(process: subprocess.Popen, timeout: float = 60.0) -> bool:
    """Wait only for the API process we launched; never accept a replacement listener."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"{DASHBOARD}/health", timeout=1) as response:
                if response.status == 200 and process.poll() is None:
                    return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def stop_process(p: subprocess.Popen | None) -> None:
    if p is None or p.poll() is not None:
        return
    p.terminate()
    try:
        p.wait(timeout=3)
    except subprocess.TimeoutExpired:
        p.kill()


def stop_like_ctrl_c() -> None:
    """End on terminate and hang-up as on Ctrl+C, so no server or recorder is left running alone."""
    def interrupt(_signal, _frame):
        raise KeyboardInterrupt
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupt)


def supervise_runtime(
    api: subprocess.Popen,
    collector: subprocess.Popen | None = None,
    *,
    clipboard: ClipboardSupervisor | None = None,
    window_text: WindowTextSupervisor | None = None,
    calls: CallsSupervisor | None = None,
    sound: SoundSupervisor | None = None,
    poll_interval: float = 0.25,
) -> None:
    """Keep the parent alive only while the runtime children are healthy.

    The packaged Mac/Windows host supervises this parent process. If the API dies
    while the collector remains alive, exit non-zero so the outer bounded
    supervisor can restart the complete runtime instead of leaving capture pointed
    at a dead local service.
    """
    while True:
        api_code = api.poll()
        collector_code = collector.poll() if collector is not None else None
        if api_code is not None:
            if collector is not None and collector_code is None:
                stop_process(collector)
            raise RuntimeError(
                f"OpenWorkGraph local API exited unexpectedly (code {api_code})."
            )
        if collector is not None and collector_code is not None:
            if collector_code != 0:
                raise RuntimeError(
                    f"OpenWorkGraph collector exited unexpectedly (code {collector_code})."
                )
            return
        for reader in (clipboard, window_text, calls, sound):
            if reader is not None:
                reader.tick()
        time.sleep(max(0.05, float(poll_interval)))


def mode_environment(mode: str) -> dict[str, str]:
    env = os.environ.copy()
    data_dir = ROOT / "data" / ("demo" if mode == "demo" else "live")
    auth_dir = ROOT / "data" / "auth"
    data_dir.mkdir(parents=True, exist_ok=True)
    auth_dir.mkdir(parents=True, exist_ok=True)
    env["WORKFLOW_OBSERVER_DATA"] = str(data_dir)
    env["WORKFLOW_OBSERVER_AUTH_DIR"] = str(auth_dir)
    env["WORKFLOW_OBSERVER_MODE"] = mode
    # Pin the settings file for the server and recorder this launcher starts,
    # so a relative WORKFLOW_OBSERVER_CONFIG cannot resolve differently there.
    env[SETTINGS_ENV] = str(CONFIG)
    env["WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP"] = secrets.token_urlsafe(32)

    # Create local capabilities before child processes start so collector/API and
    # any later MCP process converge on the same installation credentials.
    ensure_api_token(directory=auth_dir)
    ensure_dashboard_reopen_token(directory=auth_dir)
    ensure_mcp_token(directory=auth_dir)
    ensure_browser_secret(directory=auth_dir)
    write_browser_pairing_bundle(ROOT / "browser_extension", directory=auth_dir)

    now = datetime.now(timezone.utc)
    run_start = now - timedelta(hours=2) if mode == "demo" else now
    env["WORKFLOW_OBSERVER_RUN_STARTED_AT"] = run_start.isoformat()
    return env


def dashboard_url(env: dict[str, str]) -> str:
    # URL fragments are not transmitted in the HTTP request. The page exchanges
    # this launcher-only secret for an HttpOnly local session and immediately
    # removes the fragment from the address bar/history state.
    return f"{DASHBOARD}/#bootstrap={env['WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP']}"


def open_dashboard(url: str) -> None:
    """Open the dashboard and show its link: on Linux an opener can fail after reporting success."""
    try:
        webbrowser.open(url)
    except Exception:
        pass
    print(f"\nIf the dashboard did not open, open this private link on this computer:\n{url}")


def _post_local(path: str, payload: dict[str, str], headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request(
        f"{DASHBOARD}{path}", data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    # Never through a proxy: this carries a local credential.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def running_dashboard_url(auth_dir: Path) -> str | None:
    """A signed-in dashboard link for this installation when it is already running, else None.

    The program on the port must first prove it knows this installation's secret, so the
    reopen credential is never sent to an unrelated local service.
    """
    try:
        nonce = secrets.token_urlsafe(24)
        expected = hmac.new(
            ensure_browser_secret(directory=auth_dir).encode("utf-8"),
            f"openworkgraph-server-proof:{nonce}".encode("utf-8"), hashlib.sha256,
        ).hexdigest()
        proof = str(_post_local("/v1/browser-challenge", {"nonce": nonce}).get("proof") or "")
        if not hmac.compare_digest(proof, expected):
            return None
        token = ensure_dashboard_reopen_token(directory=auth_dir)
        session = str(_post_local(
            "/v1/dashboard-session/reopen", {}, {"Authorization": f"Bearer {token}"}).get("session") or "")
    except Exception:
        return None
    return f"{DASHBOARD}/#session={urllib.parse.quote(session)}" if session else None


def running_mode() -> str:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"{DASHBOARD}/health", timeout=5) as response:
            return str(json.loads(response.read().decode("utf-8")).get("mode") or "")
    except Exception:
        return ""


def reset_demo_data(env: dict[str, str]) -> None:
    """Make every demo launch deterministic without touching live observations or auth."""
    data_dir = Path(env["WORKFLOW_OBSERVER_DATA"])
    for name in (
        "workflow_observer.db", "workflow_observer.db-wal", "workflow_observer.db-shm",
        "outbox.db", "outbox.db-wal", "outbox.db-shm", "events.jsonl",
        "gateway_sync_state.db", "gateway_sync_state.db-wal", "gateway_sync_state.db-shm",
        "browser_signal_settings.json", "agent_session_policy.json", "agent_working_detail_policy.json",
        ".presentation_people.json", ".display_redaction_key",
    ):
        try:
            (data_dir / name).unlink(missing_ok=True)
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["demo", "observe"], default="observe")
    parser.add_argument("--no-open-dashboard", action="store_true")
    args = parser.parse_args()
    ensure_config()
    # Before anything is reset: a second start must not touch the data of the running one.
    if port_is_open(API_HOST, API_PORT):
        url = running_dashboard_url(ROOT / "data" / "auth")
        if url is None:
            raise SystemExit(
                "Local port 8787 is already in use. OpenWorkGraph will not start capture or send evidence "
                "to an unknown localhost service. Close the process using port 8787 and launch again."
            )
        mode = running_mode()
        if mode and mode != args.mode:
            raise SystemExit(
                f"OpenWorkGraph is already running in {mode} mode. Quit it first to start {args.mode} mode."
            )
        print("OpenWorkGraph is already running.")
        if not args.no_open_dashboard:
            open_dashboard(url)
        return
    env = mode_environment(args.mode)
    if args.mode == "demo":
        reset_demo_data(env)
    system = platform.system()

    print(f"\nOpenWorkGraph {VERSION}")
    print(f"Build: {BUILD_COMMIT}")
    print("===========================================")
    print("Evidence is captured and stored locally first. It leaves this computer only through an explicit export/AI connection or an explicitly enrolled organization Gateway.")
    print("Raw rich evidence is canonical; inferred tasks and process labels are regeneratable hints rather than ground truth.")
    print("Ordinary human workflows are the core product. AI-agent observation is optional additional evidence, not a requirement for capture.")
    if system == "Linux":
        print("Linux: windows, titles and time are recorded. Clicks and key counts in desktop apps are not. Screenshots are OFF by default.")
    else:
        print("Keyboard activity is counted for effort/timing, but key identities and typed text are never stored. Click/scroll interactions are enabled; screenshots are OFF by default.")
    print("Local API access is capability-protected; the browser sensor authenticates the OpenWorkGraph server before sending browser evidence.")
    print("Local AI clients use MCP over stdio. HTTP MCP is OFF by default and starts only when explicitly requested for a client that needs it.")
    if system == "Windows":
        print("Windows: foreground app/title plus keyboard/click/scroll capture are supported. Native UI control semantics use Microsoft UI Automation on a best-effort basis; browser semantics work through the extension.")
    elif system == "Darwin":
        print("macOS: approve Accessibility/Input Monitoring permission if requested for native desktop interaction capture.")
    if args.mode == "observe":
        print("LIVE mode uses its own database; demo data is excluded. Organization Gateway controls are available in the dashboard.")
    else:
        print("DEMO mode uses a separate synthetic-data database, resets on each demo launch, and never synchronizes to an organization Gateway.")
        print("The primary demo is three repeated human-only workflows; a separate human+agent example follows afterward.")

    stop_like_ctrl_c()
    # The enterprise runner installs only additive Gateway controls, then serves
    # the established hardened local app target below. This preserves the local
    # security boundary instead of replacing it with a parallel application.
    api = subprocess.Popen([
        sys.executable, "-m", "server.enterprise_runner",
        "--host", API_HOST, "--port", str(API_PORT)
    ], cwd=ROOT, env=env)

    collector = clipboard = window_text = calls = sound = None
    try:
        if not wait_for_api(api):
            raise RuntimeError(f"The authenticated local dashboard ({SECURE_API_APP}) could not start on port 8787.")

        opened_dashboard = dashboard_url(env)
        if args.mode == "demo":
            subprocess.check_call([sys.executable, "apps/desktop/demo_data.py"], cwd=ROOT, env=env)
            if not args.no_open_dashboard:
                open_dashboard(opened_dashboard)
            print("\nThe demo is running.")
            print("Start with the repeated Gmail → Salesforce → Sheets → Salesforce → Gmail human workflow.")
            print("It demonstrates ordinary human capture, timing, browser object correlation and copy/paste linkage without an AI agent.")
            print("A separate synthetic coding-agent handoff later in the timeline demonstrates optional agent telemetry.")
            print("Demo data is isolated from your real observations and is never Gateway-synchronized.")
            print("AI access follows your saved local setting. A new install starts OFF until you turn it on; Privacy can optionally reset it on restart.")
            print("Close this window or press Ctrl+C when finished.\n")
            supervise_runtime(api)
        else:
            if not args.no_open_dashboard:
                open_dashboard(opened_dashboard)
            print("\nLIVE observation has started.")
            print("The dashboard shows THIS RUN only and begins at 0 on every launch.")
            print("Unchanged focus is summarized as a span rather than stored as repeated polling rows.")
            print("The durable local outbox retries capture events if the local API is temporarily unavailable.")
            print("AI access starts OFF on a new install until you turn it on (at Redacted); your choice is remembered unless Privacy is set to reset it on restart.")
            print("Organization Gateway sharing is OFF unless explicitly enrolled; connect/pause/resume/disconnect from the dashboard.")
            print("Reload browser_extension/ after upgrades; the dashboard warns if its version is stale.")
            print("Press Ctrl+C to stop.\n")
            collector_env = env.copy()
            collector_env.pop("WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP", None)
            collector = subprocess.Popen([
                sys.executable, "-m", "collector.secure_main", "--config", str(CONFIG)
            ], cwd=ROOT, env=collector_env)
            # These start and stop with their switches in Privacy, which are off until someone turns them on.
            clipboard = ClipboardSupervisor(Path(env["WORKFLOW_OBSERVER_DATA"]), root=ROOT, env=collector_env)
            window_text = WindowTextSupervisor(Path(env["WORKFLOW_OBSERVER_DATA"]), root=ROOT, env=collector_env)
            calls = CallsSupervisor(Path(env["WORKFLOW_OBSERVER_DATA"]), root=ROOT, env=collector_env)
            sound = SoundSupervisor(Path(env["WORKFLOW_OBSERVER_DATA"]), root=ROOT, env=collector_env)
            supervise_runtime(api, collector, clipboard=clipboard, window_text=window_text, calls=calls, sound=sound)
    except KeyboardInterrupt:
        print("\nStopping OpenWorkGraph…")
    finally:
        for reader in (clipboard, window_text, calls, sound):
            if reader is not None:
                reader.stop()
        stop_process(collector)
        stop_process(api)
        print("Stopped. Local live/demo data remain separated in data/.\n")


if __name__ == "__main__":
    main()
