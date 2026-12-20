"""Real-browser privacy smoke test for the OWG browser extension.

Starts the local server (``server.enterprise_runner``, the production entrypoint) on 127.0.0.1:8787 with a fresh
temporary data directory, pairs an unpacked copy of the extension through the
normal ``pairing.json`` bundle, drives Chromium (Playwright) through provider
URLs and then scans every column of every table for strings that must never be
stored (title slugs, IDs, query values).

Page responses are stubbed by the browser, so provider sites are never contacted.
This validates the extension -> server -> storage path in a real browser; it is
not a substitute for testing against real provider pages.

    python scripts/browser_privacy_smoke.py [--profile privacy_first|context]
Exit code 0 = events stored and no sensitive string found in the database. With
``--profile context`` it also requires opaque ``owg:r:`` references for the
recognised providers; raw locators may exist only in the separate local-only
``.local_reference_lookup.json`` resolver file, which is reported, not scanned.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CASES = [
    "https://acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan",
    "https://trello.com/c/AbCd1234/57-fire-jane-doe",
    "https://acme.sharepoint.com/:w:/r/sites/HR/_layouts/15/Doc.aspx"
    "?sourcedoc=%7B0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9%7D&file=Layoff.docx",
    "https://acme.sharepoint.com/sites/Finance/Shared%20Documents/Salary%20review.docx",
    "https://acme.slack.com/archives/C0456FGHIJ/p1700000000123456",
    "https://app.asana.com/0/home/1201234567890",
    "https://www.dropbox.com/s/a1b2c3d4e5f6g7h/Board%20minutes.pdf",
    "https://www.figma.com/design/AbCdEf1234567890/Merger-Deck?node-id=1-2",
    "https://mail.google.com/mail/u/0/#inbox/FMfcgzQXJWDsKmlnPqrStuVwXyZaBcDe",
    "https://docs.google.com/document/d/1QwErTyUiOpAsDfGhJkLzXcVbNm1234567890/edit",
    "https://github.com/acme/secret-repo/pull/4521",
    "https://acme.lightning.force.com/lightning/r/Opportunity/0065g00000XyZaBAAZ/view",
    "https://acme.atlassian.net/browse/HRX-4521",
    "https://app.hubspot.com/contacts/48151623/record/0-3/9988776655",
    "https://acme.zendesk.com/agent/tickets/77123",
    "https://outlook.office.com/mail/inbox/id/AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ",
    "https://teams.microsoft.com/l/message/19%3AabcDEF0123456789%40thread.tacv2/1700000000123?tenantId=t",
    "https://www.notion.so/acme/Reorg-Plan-0123456789abcdef0123456789abcdef",
]
FORBIDDEN = [
    "Layoff", "jane-doe", "C0456FGHIJ", "0a1b2c3d", "AbCd1234", "123456789",
    "1201234567890", "sourcedoc", "Salary", "Finance", "Board%20minutes", "a1b2c3d4e5f6g7h",
    "Merger", "AbCdEf1234567890", "node-id",
    "Svensson", "anna.svensson@example.com", "70 123 45 67",
    "FMfcgzQXJWDsKmlnPqrStuVwXyZaBcDe", "1QwErTyUiOpAsDfGhJkLzXcVbNm1234567890", "secret-repo/pull/4521",
    "0065g00000XyZaB", "HRX-4521", "48151623", "9988776655", "77123", "AAQkADAwATM0MDAAMS1iNTcw",
    "abcDEF0123456789", "1700000000123", "Reorg", "0123456789abcdef0123456789abcdef",
]

DRIVER = r"""
const { chromium } = require('playwright');
const [ext, urls, profile] = [process.argv[2], JSON.parse(process.argv[3]), process.argv[4]];
(async () => {
  const ctx = await chromium.launchPersistentContext(profile, {channel: 'chromium', headless: true,
    args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`]});
  // Every page loads with a title carrying personal data, as real mail and CRM
  // pages do; title protection must tokenize it before storage.
  await ctx.route(/^https:\/\//, r => r.fulfill({status: 200, contentType: 'text/html',
    body: '<html><head><title>Re: Offer for Anna Svensson anna.svensson@example.com +46 70 123 45 67</title>'
      + '</head><body><p>content</p></body></html>'}));
  if (!ctx.serviceWorkers().length) await ctx.waitForEvent('serviceworker', {timeout: 15000});
  await new Promise(r => setTimeout(r, 3000));
  const page = await ctx.newPage();
  for (const u of urls) { await page.goto(u, {waitUntil: 'load'}); await new Promise(r => setTimeout(r, 2500)); }
  await new Promise(r => setTimeout(r, 4000));
  await ctx.close();
})().catch(e => { console.error(e.message); process.exit(1); });
"""


def _port_in_use(port: int = 8787) -> bool:
    import socket
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _post_json(path: str, body: dict, headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request("http://127.0.0.1:8787" + path, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json", **(headers or {})}, method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def _turn_on_ai_access(bootstrap: str) -> None:
    """Switch AI access on the way a person does: from a dashboard session.

    AI access starts OFF on every run, so without this the MCP read below is
    refused and the smoke could not check what an AI client receives.
    """
    session = _post_json("/v1/dashboard-session", {"bootstrap": bootstrap})["session"]
    state = _post_json("/v1/ai-access", {"enabled": True}, {"Authorization": f"OWG-Session {session}"})
    if state.get("enabled") is not True:
        raise SystemExit("could not turn AI access on for the MCP check")


def _wait_health(server: subprocess.Popen | None = None, timeout: float = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server is not None and server.poll() is not None:
            raise SystemExit(f"local server exited early with code {server.returncode}")
        try:
            with urllib.request.urlopen("http://127.0.0.1:8787/health", timeout=2):
                return
        except Exception:
            time.sleep(0.5)
    raise SystemExit("local server did not become healthy")


EXPECTED_CONTEXT_PROVIDERS = {"confluence", "trello", "sharepoint", "slack", "figma", "gmail", "google_drive",
                              "github", "salesforce", "jira", "hubspot", "zendesk", "outlook", "teams",
                              "notion"}


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=("privacy_first", "context"), default="privacy_first")
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="owg-browser-smoke-"))
    data, ext, profile = work / "data", work / "ext", work / "profile"
    data.mkdir(parents=True)
    from server.browser_signal_settings import PROFILES
    (data / "browser_signal_settings.json").write_text(json.dumps(PROFILES[args.profile]), encoding="utf-8")
    from datetime import datetime, timezone
    # Set exactly as apps/desktop/start.py does; it bounds "current work".
    run_start = datetime.now(timezone.utc).isoformat()
    bootstrap = secrets.token_urlsafe(24)
    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(data), WORKFLOW_OBSERVER_AUTH_DIR=str(data / "auth"),
               WORKFLOW_OBSERVER_RUN_STARTED_AT=run_start, WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP=bootstrap,
               PYTHONPATH=str(ROOT))
    shutil.copytree(ROOT / "browser_extension", ext, ignore=shutil.ignore_patterns("pairing.json"))
    subprocess.run([sys.executable, "-c", "from pathlib import Path; import sys;"
                    "from server.local_auth import write_browser_pairing_bundle as w;"
                    "sys.exit(0 if w(Path(sys.argv[1])) else 1)", str(ext)], env=env, check=True, cwd=ROOT)
    # The production entrypoint: it installs the signal-settings, browser
    # projection and other route modules on top of server.secure_app.
    # The extension talks to 127.0.0.1:8787 only. Never check against a server
    # that is already running there (for example the user's own OpenWorkGraph).
    if _port_in_use():
        raise SystemExit("127.0.0.1:8787 is already in use; stop the running OpenWorkGraph and retry")
    server = subprocess.Popen([sys.executable, "-m", "server.enterprise_runner", "--host", "127.0.0.1",
                               "--port", "8787"], env=env, cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        _wait_health(server)
        _turn_on_ai_access(bootstrap)
        driver = work / "drive.js"
        driver.write_text(DRIVER, encoding="utf-8")
        subprocess.run(["node", str(driver), str(ext), json.dumps(CASES), str(profile)], check=True,
                       cwd=work, timeout=300)
        # What an AI client receives over MCP for "what was I just doing?".
        mcp = subprocess.run([sys.executable, "-c",
                              "import json; from mcp_server.compact import get_current_work_context as g;"
                              "print(json.dumps(g(), default=str))"],
                             env=env, cwd=ROOT, capture_output=True, text=True, timeout=120)
        mcp_text = mcp.stdout if mcp.returncode == 0 else ""
        if os.getenv("OWG_SMOKE_DUMP"):
            Path(os.environ["OWG_SMOKE_DUMP"]).write_text(mcp_text or mcp.stderr, encoding="utf-8")
    finally:
        server.terminate()
        server.wait(timeout=30)
    db = sqlite3.connect(data / "workflow_observer.db")
    stored = db.execute("select count(*) from events").fetchone()[0]
    leaks = []
    for (table,) in db.execute("select name from sqlite_master where type='table'").fetchall():
        for column in [row[1] for row in db.execute(f"pragma table_info('{table}')")]:
            for needle in FORBIDDEN:
                try:
                    count = db.execute(f"select count(*) from '{table}' where cast(\"{column}\" as text) like ?",
                                       (f"%{needle}%",)).fetchone()[0]
                except sqlite3.Error:
                    continue
                if count:
                    leaks.append((table, column, needle, count))
    titles = sorted({row[0] for row in db.execute("select window_title from events")})
    refs: dict[str, set[str]] = {}
    for (raw,) in db.execute("select metadata_json from events"):
        reference = (json.loads(raw or "{}") or {}).get("resource_reference") or {}
        if reference:
            refs.setdefault(reference.get("provider", ""), set()).add(reference.get("resource_ref", ""))
    opaque = all(ref.startswith("owg:r:") for values in refs.values() for ref in values)
    resolver = data / ".local_reference_lookup.json"
    missing = sorted(EXPECTED_CONTEXT_PROVIDERS - set(refs)) if args.profile == "context" else []
    mcp_leaks = [needle for needle in FORBIDDEN if needle in mcp_text]
    mcp_refs = sorted(set(re.findall(r"owg:r:[0-9a-f]{32}", mcp_text)))
    try:
        continuity = json.loads(mcp_text).get("continuity_context") or {}
    except ValueError:
        continuity = {}
    coverage = continuity.get("coverage") or {}
    # The continuity graph is bounded to the most recent resources; it must then
    # say how many were observed, so the check uses the observed count.
    continuity_resources = int(coverage.get("distinct_stable_resources_observed")
                               or coverage.get("distinct_stable_resources") or 0)
    continuity_honest = (int(coverage.get("distinct_stable_resources") or 0) == continuity_resources
                         or bool(coverage.get("resources_truncated")))
    print(json.dumps({
        "mcp_context_ok": bool(mcp_text), "mcp_leaks": mcp_leaks, "mcp_resource_refs": len(mcp_refs),
        "mcp_continuity_resources": continuity_resources,
        "mcp_continuity_returned": int(coverage.get("distinct_stable_resources") or 0),
        "mcp_continuity_truncation_reported": continuity_honest,
        "profile": args.profile, "events_stored": stored, "leaks": leaks, "window_titles": titles,
        "references": {k: len(v) for k, v in sorted(refs.items())}, "references_opaque": opaque,
        "missing_expected_references": missing,
        "local_resolver_file_entries": len(json.loads(resolver.read_text())) if resolver.exists() else 0,
    }, indent=2))
    shutil.rmtree(work, ignore_errors=True)
    if args.profile == "privacy_first" and refs:
        return 1
    if not mcp_text or mcp_leaks or not continuity_honest or (
            args.profile == "context" and continuity_resources < len(EXPECTED_CONTEXT_PROVIDERS)):
        return 1
    return 0 if stored and not leaks and opaque and not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
