"""What an external AI gets from the MCP evidence tools on one long synthetic history, with known ground truth.

Run with: python -m evals.mcp_evidence_quality [--days 20] [--json]

``evals.goal_context_quality`` scores the ranking function alone on small fixtures. This starts the real local
service and the real compact stdio MCP server on temporary data, stores several weeks of interleaved cases, rare
exceptions, cross-app handoffs, idle gaps and equal timestamps, and calls the tools as an MCP client does. It
measures recall, whether paging visits every stored event once, response bytes against raw rows, and wall time.

The history is synthetic and made here: the numbers describe these tools on this history, not real work, not a
real model's answers, and not the speed of any other machine. Nothing leaves this computer.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
CASES = {  # goal, then the (app, title, browser host) steps of one case; {n} is the case's own customer
    "invoice": ("Process a supplier invoice from Northwind", (
        ("Microsoft Outlook", "Supplier invoice from {n} - Inbox", ""),
        ("SAP GUI", "Enter supplier invoice {n}", ""),
        ("Microsoft Excel", "Purchase order match {n}.xlsx - Excel", ""),
        ("Microsoft Outlook", "Invoice approval request {n} - Message", ""))),
    "renewal": ("Renew the customer contract with Fabrikam", (
        ("Google Chrome", "{n} renewal opportunity - Salesforce", "acme.lightning.force.com"),
        ("Microsoft Word", "Contract renewal draft {n}.docx - Word", ""),
        ("Google Chrome", "{n} contract renewal - Oneflow", "app.oneflow.com"),
        ("Slack", "deal-desk | {n} renewal terms - Slack", ""))),
    "ticket": ("Resolve a support ticket about export", (
        ("Google Chrome", "Export ticket {n} - Zendesk", "acme.zendesk.com"),
        ("Google Chrome", "Export bug {n} - Jira", "acme.atlassian.net"),
        ("Google Chrome", "Reply to export ticket {n} - Zendesk", "acme.zendesk.com"))),
}
CUSTOMERS = ("Northwind", "Fabrikam", "Contoso", "Tailspin", "Litware", "Adatum")
# day, case, app, title or None for the case's own window, extra: rare events that must not be lost
EXCEPTIONS = (
    (1, "invoice", "Google Chrome", "Payment rejected - Fortnox"),
    (3, "renewal", "Google Chrome", "Signature declined Fabrikam contract - Oneflow"),
    (6, "invoice", "SAP GUI", "Posting failed: blocked vendor Northwind"),
    (9, "ticket", "Google Chrome", "Export job timed out - Admin console"),
    (12, "invoice", "Microsoft Outlook", "Undeliverable: remittance bounced - Message"),
    (15, "invoice", "SAP GUI", "Credit hold placed on Contoso"),  # no word a list of failure words would know
    (17, "renewal", "Google Chrome", "Upload failed - Drive"),
)
AGENT_ERRORS = ((4, "ticket"), (14, "ticket"))  # an agent tool call whose only sign of failure is its status
NOISE = ("Weather forecast - News", "Team lunch - Slack", "Sprint board - Jira", "Music playlist", "Calendar - Outlook")


def synthetic_history(days: int, end: datetime) -> dict[str, Any]:
    """Events plus the labels: which belong to each case type, which are exceptions, which are handoffs."""
    rng = random.Random(1663)
    first = (end - timedelta(days=days)).replace(hour=7, minute=0, second=0, microsecond=0)
    events: list[dict[str, Any]] = []
    relevant: dict[str, set[str]] = {name: set() for name in CASES}
    exceptions: dict[str, str] = {}
    handoffs: list[tuple[str, str]] = []
    rare: set[str] = set()

    def add(at: datetime, app: str, title: str, kind: str = "focus_span", *, host: str = "", session: str,
            seconds: float = 0, **metadata: Any) -> str:
        event_id = f"syn-{len(events):05d}"
        meta = {"capture": {"sensor": "desktop", "schema": 3}, "foreground_seconds": seconds, **metadata}
        if host:
            meta["page"] = {"hostname": host, "pathname": "/work", "title": title}
        events.append({"event_id": event_id, "observed_at": at.isoformat(), "device_id": "synthetic",
                       "session_id": session, "source": "agent" if kind.startswith("agent_") else "desktop",
                       "app": app, "window_title": title, "event_type": kind, "duration_seconds": seconds,
                       "metadata": meta})
        return event_id

    for day in range(days):
        if day in (7, 8, 9, 10) and days > 12 and day != 9:
            continue  # a long idle stretch, with one lone day in the middle
        at = first + timedelta(days=day)
        if day == 2:  # one customer, handled once, weeks before anyone asks
            rare.update(add(at + timedelta(seconds=n * 60 - 1800), "Microsoft Word", "Contract renewal Kestrel.docx - Word",
                            session="rare", seconds=60) for n in range(6))
        for block in range(5):
            session = f"day{day}-{block}"
            open_cases = [[name, rng.choice(CUSTOMERS), 0, None] for name in rng.sample(sorted(CASES), 2)]
            while any(case[2] < len(CASES[case[0]][1]) for case in open_cases):
                case = rng.choice([c for c in open_cases if c[2] < len(CASES[c[0]][1])])
                name, customer, step, previous = case
                app, title, host = CASES[name][1][step]
                title = title.format(n=customer)
                visit = [add(at + timedelta(seconds=120 * n), app, title, host=host, session=session, seconds=120)
                         for n in range(rng.randint(1, 4))]
                visit += [add(at + timedelta(seconds=7 * n + 3), app, title, "screen_click", host=host,
                              session=session) for n in range(rng.randint(1, 5))]
                relevant[name].update(visit)
                # Direct: nothing else happened between two steps of one case in different apps.
                if previous and previous == events[-len(visit) - 1]["event_id"] and events[-len(visit) - 1]["app"] != app:
                    handoffs.append((previous, visit[0]))
                case[2], case[3] = step + 1, visit[-1]
                at += timedelta(seconds=120 * 4 + rng.randint(5, 60))
                if rng.random() < 0.5:
                    for _ in range(rng.randint(2, 8)):
                        add(at, "Google Chrome", rng.choice(NOISE), rng.choice(("focus_span", "screen_scroll")),
                            session=session, seconds=20)
                        at += timedelta(seconds=21)
            if block == 2:
                for when, name, app, title in EXCEPTIONS:
                    if when == day:
                        exceptions[add(at, app, title, "screen_click", session=session)] = name
                for when, name in AGENT_ERRORS:
                    if when == day:
                        exceptions[add(at, "Claude Code", "", "agent_tool_call", session=f"agent-{day}",
                                       source="agent", operation="tool_call", status="error",
                                       tool={"name": "export_api", "category": "api"},
                                       agent={"name": "Claude Code", "framework": "claude_code"})] = name
                burst = at + timedelta(seconds=30)
                for _ in range(40):  # one exporter flush: many rows with one timestamp
                    add(burst, "Google Chrome", rng.choice(NOISE), "browser_navigation", session=session)
            at += timedelta(minutes=rng.choice((15, 25, 150)))
    order = {row["event_id"]: (row["observed_at"], n) for n, row in enumerate(events)}
    events.sort(key=lambda row: order[row["event_id"]])
    return {"events": events, "relevant": relevant, "exceptions": exceptions, "handoffs": handoffs,
            "rare": rare}


def size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"))


class Owg:
    """One isolated service plus one MCP session; every call is timed and measured."""

    def __init__(self, session: ClientSession, http: httpx.Client, person: dict[str, str]) -> None:
        self.session, self.http, self.person = session, http, person  # person: the dashboard's sign-in
        self.calls: list[dict[str, Any]] = []

    async def call(self, tool: str, **arguments: Any) -> dict[str, Any]:
        started = time.perf_counter()
        answer = await self.session.call_tool(tool, arguments)
        seconds = time.perf_counter() - started
        if answer.is_error:
            raise RuntimeError(f"{tool}: " + " ".join(getattr(part, "text", "") for part in answer.content)[:400])
        payload = answer.structured_content or {}
        self.calls.append({"tool": tool, "seconds": round(seconds, 3), "bytes": size(payload)})
        return payload

    def store(self, events: list[dict[str, Any]]) -> None:
        for start in range(0, len(events), 250):
            self.http.post("/v1/events", json={"events": events[start:start + 250]}).raise_for_status()


@asynccontextmanager
async def running_owg(folder: Path):
    from server.local_auth import ensure_api_token

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{probe.getsockname()[1]}"
    env = {key: value for key, value in os.environ.items() if not key.startswith(("OWG_", "WORKFLOW_OBSERVER_"))}
    env.update({"WORKFLOW_OBSERVER_DATA": str(folder / "data"), "WORKFLOW_OBSERVER_AUTH_DIR": str(folder / "auth"),
                "WORKFLOW_OBSERVER_CONFIG": str(folder / "config.json"), "PYTHONPATH": str(ROOT),
                "WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP": "synthetic", "WORKFLOW_OBSERVER_API": base,
                "WORKFLOW_OBSERVER_RUN_STARTED_AT": datetime.now(UTC).isoformat()})
    token = ensure_api_token(directory=folder / "auth")
    quiet = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - closed with the process
    service = subprocess.Popen(
        [sys.executable, "-m", "server.enterprise_runner", "--host", "127.0.0.1", "--port", base.rsplit(":", 1)[1]],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with httpx.Client(base_url=base, headers={"Authorization": f"Bearer {token}"}, timeout=120) as http:
            for _ in range(300):
                try:
                    if http.get("/health").status_code < 500:
                        break
                except httpx.HTTPError:
                    pass
                if service.poll() is not None:
                    raise RuntimeError("the isolated service did not start")
                await asyncio.sleep(0.1)
            opened = http.post("/v1/dashboard-session", json={"bootstrap": "synthetic"}).json()["session"]
            person = {"Authorization": f"OWG-Session {opened}"}
            http.put("/v1/history-policy", json={"human_mode": "forever", "agent_mode": "forever",
                                                 "onboarding_complete": True}, headers=person).raise_for_status()
            http.post("/v1/ai-access", json={"enabled": True}, headers=person).raise_for_status()
            http.post("/v1/history/ai-access", json={"mode": "all_saved", "expires_minutes": 60},
                      headers=person).raise_for_status()
            server = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.compact_stdio"],
                                           cwd=str(ROOT), env=env)
            async with stdio_client(server, errlog=quiet) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                yield Owg(session, http, person)
    finally:
        service.terminate()
        service.wait(timeout=10)


async def all_pages(owg: Owg, tool: str = "get_workflow_trace", between=None, **arguments: Any) -> list[dict[str, Any]]:
    pages = [await owg.call(tool, **arguments)]
    while pages[-1].get("has_more"):
        if between:
            between(len(pages))
        pages.append(await owg.call(tool, **arguments, cursor=pages[-1]["next_cursor"]))
    return pages


def _share(found: int, total: int) -> float | None:
    return round(found / total, 4) if total else None


async def measure(owg: Owg, history: dict[str, Any], since: str, until: str) -> dict[str, Any]:
    events, exceptions = history["events"], history["exceptions"]
    stored = {row["event_id"]: row for row in events}
    window = {"scope": "all", "since": since, "until": until}
    report: dict[str, Any] = {"events": len(events), "exceptions": len(exceptions)}

    # Raw: every row in full. The reference for size, and the check that paging visits each event once.
    raw = await all_pages(owg, detail="rich", limit=500, **window)
    ids = [row["event_id"] for page in raw for row in page["rows"]]
    raw_bytes = sum(map(size, raw))
    report["raw_trace"] = {"pages": len(raw), "bytes": raw_bytes, "missing": len(set(stored) - set(ids)),
                           "repeated": len(ids) - len(set(ids))}

    compact = await all_pages(owg, limit=100, **window)
    rows = [row for page in compact for row in page["rows"]]
    marked = {i for page in compact for i in page["page_budget"]["exception_like_event_ids"]}
    report["compact_trace"] = {
        "pages": len(compact), "bytes": sum(map(size, compact)), "bytes_vs_raw": _share(sum(map(size, compact)), raw_bytes),
        "recorded_rows_covered": sum(row.get("rows_merged", 1) for row in rows),
        "exceptions_visible": _share(len(set(exceptions) & {r["event_id"] for r in rows}), len(exceptions)),
        "exceptions_marked": _share(len(set(exceptions) & marked), len(exceptions)),
        "non_row_bytes_per_page": round(statistics.mean(size(p) - size(p["rows"]) for p in compact)),
    }

    offered = {tool.name: tool.input_schema for tool in (await owg.session.list_tools()).tools}
    if "exceptions_only" in offered["get_workflow_trace"]["properties"]:
        listed = await all_pages(owg, limit=100, exceptions_only=True, **window)
        got = {row["event_id"] for page in listed for row in page["rows"]}
        report["exceptions_only_trace"] = {
            "pages": len(listed), "bytes": sum(map(size, listed)), "recall": _share(len(set(exceptions) & got), len(exceptions)),
            "precision": _share(len(set(exceptions) & got), len(got))}

    # Handoffs: both sides of an app change inside one case must be next to each other in the compact trace.
    pairs = {(a["window_title"], b["window_title"], b["observed_at"][:19]) for a, b in zip(rows, rows[1:], strict=False)
             if a.get("window_title") and b.get("window_title")}
    handoffs = [(stored[a]["window_title"], stored[b]["window_title"], stored[b]["observed_at"][:19])
                for a, b in history["handoffs"]]
    report["compact_trace"]["handoffs_visible"] = _share(sum(h in pairs for h in handoffs), len(handoffs))
    report["compact_trace"]["handoffs"] = len(handoffs)

    # Late arrivals: a device syncs rows behind and ahead of the reader while it is paging.
    added: list[str] = []

    def arrive(page: int) -> None:
        if page == 2:
            first, last = events[0]["observed_at"], events[-1]["observed_at"]
            late = [{**events[0], "event_id": f"late-{where}", "observed_at": at, "window_title": f"Late {where}"}
                    for where, at in (("behind", first), ("ahead", last))]
            added.extend(row["event_id"] for row in late)
            owg.store(late)
    pages = await all_pages(owg, detail="rich", limit=500, between=arrive, **window)
    seen = [row["event_id"] for page in pages for row in page["rows"]]
    lost = set(added) - set(seen)
    report["paging_while_events_arrive"] = {
        "stored_missing": len(set(stored) - set(seen)), "repeated": len(seen) - len(set(seen)),
        "late_missed": sorted(lost), "late_missed_declared": any(
            page.get("rows_added_behind_cursor") for page in pages)}

    goals = {}
    for name, (goal, _steps) in CASES.items():
        relevant = history["relevant"][name]
        mine = {i for i, case in exceptions.items() if case == name}
        found = await owg.call("get_goal_context", goal=goal, **window)
        shown = {e["event_id"] for ex in found["examples"] for e in ex["events"]}
        listed = {r["event_id"] for r in found["context_budget"]["omitted_exception_like_rows"]}
        customer = next((c for c in CUSTOMERS if c in goal), None)
        anchors = [stored[ex["anchor_event_id"]]["window_title"] for ex in found["examples"]]
        goals[name] = {
            "examples_naming_the_customer": _share(sum(customer in t for t in anchors), len(anchors)) if customer else None,
            "bytes": size(found), "examples": found["returned"],
            "precision": _share(len(shown & (relevant | mine)), len(shown)),
            "exceptions_shown_or_listed": _share(len(mine & (shown | listed)), len(mine)),
            "all_exceptions_shown_or_listed": _share(len(set(exceptions) & (shown | listed)), len(exceptions)),
            "source_limit_reached": found["coverage"]["source_limit_reached"],
            "exceptions_declared_incomplete": found["context_budget"].get("exception_search_complete") is False,
        }
    found = await owg.call("get_goal_context", goal="How did we renew the customer contract with Kestrel?", **window)
    goals["one_old_case"] = {"bytes": size(found), "found": bool(
        {e["event_id"] for ex in found["examples"] for e in ex["events"]} & history["rare"])}
    report["goal_context"] = goals

    searches = {}
    for query in ("Northwind", "Northwind invoice", "rejected", "failed"):
        want = {i for i, row in stored.items()
                if all(word in (row["window_title"] + json.dumps(row["metadata"])).casefold()
                       for word in query.casefold().split())}
        pages = [await owg.call("search_work", query=query, limit=50, **window)]
        while pages[-1]["trace"]["has_more"]:
            pages.append(await owg.call("search_work", query=query, limit=50, **window,
                                        cursor=pages[-1]["trace"]["next_cursor"]))
        covered = sum(r.get("rows_merged", 1) for p in pages for r in p["trace"]["rows"])
        searches[query] = {"events_with_every_word": len(want), "events_covered": covered, "pages": len(pages),
                           "bytes": sum(map(size, pages)), "state": pages[-1]["completeness"]["state"]}
    report["search_work"] = searches

    overview = await owg.call("get_current_work_context")
    report["current_work_context"] = {"bytes": size(overview), "largest_sections": dict(sorted(
        ((key, size(value)) for key, value in overview.items()), key=lambda kv: -kv[1])[:6])}

    repeated = await owg.call("find_repeated_workflows", since=since, until=until)
    clusters = repeated["candidate_clusters"]
    report["repeated_workflows"] = {
        "bytes": size(repeated), "clusters": repeated["returned"], "total": repeated["candidate_total"],
        "passages": [row["steps"] for row in repeated.get("repeated_passages", [])],
        "source_limit_reached": repeated["source_limit_reached"]}
    picked = list(dict.fromkeys(i for c in clusters for i in c["execution_ids"]))[:20]
    if picked:
        bundle = await owg.call("get_workflow_evidence", execution_ids=",".join(picked), since=since, until=until)
        report["workflow_evidence"] = {
            "bytes": size(bundle), "requested_runs": len(picked), "returned_runs": len(bundle["executions"]),
            "dropped_runs_declared": bool(bundle.get("requested_executions_not_returned")),
            "largest_sections": dict(sorted(((k, size(v)) for k, v in bundle.items()), key=lambda kv: -kv[1])[:6])}
    timing: dict[str, list[float]] = {}
    for item in owg.calls:
        timing.setdefault(item["tool"], []).append(item["seconds"])
    report["seconds_per_call"] = {tool: {"calls": len(v), "median": statistics.median(v), "max": max(v)}
                                  for tool, v in timing.items()}
    report["synthetic_only"] = True
    return report


async def run(days: int = 20) -> dict[str, Any]:
    now = datetime.now(UTC)
    history = synthetic_history(days, now)
    since = (now - timedelta(days=days + 1)).isoformat()
    until = history["events"][-1]["observed_at"]
    with tempfile.TemporaryDirectory(prefix="owg-evidence-quality-") as folder:
        async with running_owg(Path(folder)) as owg:
            owg.store(history["events"])
            return await measure(owg, history, since, until)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--days", type=int, default=20)
    print(json.dumps(asyncio.run(run(parser.parse_args().days)), indent=2))
