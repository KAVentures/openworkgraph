"""Real computer work in OpenWorkGraph: the public RLKWiC recordings of eight knowledge workers.

Invented offices repeat a job neatly. These people did not work for a benchmark, and they marked which project they
were on, which OpenWorkGraph never sees here. Nothing is downloaded and no AI model is used. Titles are real, so
``--show`` prints them only on this screen and the saved results hold numbers alone.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import sys
import tempfile
import time
import zipfile
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from evals.job_handover.run import connector_args
from evals.local_value.run import NOW, ROOT, World, owg_server
from shared.core.browser_utils import is_browser_app

PEOPLE = tuple(f"p{n}" for n in range(1, 9))
CHECKPOINT_SECONDS, IDLE_SECONDS = 120, 300  # as the recorder splits a long visit; no change for longer counts as away
OWN_TOOLS = {"cspaces", "javaw", "db browser for sqlite"}  # the study's own software
NAMES = {"msedge": "Microsoft Edge", "chrome": "Google Chrome", "winword": "Microsoft Word", "excel": "Microsoft Excel",
         "powerpnt": "Microsoft PowerPoint", "outlook": "Microsoft Outlook", "code": "Visual Studio Code"}
MIN_PROJECT_EVENTS = 100


def read(archive: Path, person: str) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str], dict[str, str]]:
    """OWG events, the project marked for each event id, the projects' names, and the text of each copy by event id."""
    csv.field_size_limit(10**9)
    with zipfile.ZipFile(archive) as files:
        def table(name: str) -> list[dict[str, str]]:
            with files.open(f"RLKWiC/{person}/{name}.csv") as raw:
                return list(csv.DictReader(io.TextIOWrapper(raw, "utf-8", errors="replace")))
        rows = sorted(table("events"), key=lambda row: int(row["timestamp_received"]))
        labels = {row["id"]: row["label"].strip() for row in table("contexts")}
    # Moved by whole weeks to just before the benchmark's clock, so weekdays and times of day stay as they were.
    last = datetime.fromtimestamp(int(rows[-1]["timestamp_received"]) / 1000, UTC)
    shift = timedelta(weeks=(NOW - last) // timedelta(weeks=1))
    events: list[dict[str, Any]] = []
    project: dict[str, str] = {}
    copied: dict[str, str] = {}

    def add(at: datetime, row: dict[str, str], app: str, title: str, kind: str, seconds: float, source: str, **metadata: Any) -> None:
        key = f"{person}-{len(events):06d}"
        project[key] = row["selected_context_id"]
        events.append({"event_id": key, "observed_at": at.isoformat().replace("+00:00", "Z"), "device_id": f"device-{person}",
                       "sensor_id": f"{person}-{source}", "source": source, "session_id": f"day-{at:%Y-%m-%d}", "app": app,
                       "window_title": title[:500], "event_type": kind, "duration_seconds": round(seconds, 1),
                       "metadata": {"source": source, **metadata}})

    seen = [row for row in rows if row["reporter"] != "cSpaces sidebar app"]
    # A page is recorded by the browser too, without saying which browser: the one last in front, or the usual one.
    fronts = Counter(row["active_app"] for row in seen if row["reporter"] == "window tracker" and is_browser_app(row["active_app"]))
    browser = fronts.most_common(1)[0][0] if fronts else "chrome"
    front = ("Unknown", "")
    for number, row in enumerate(seen):
        title = "" if row["title"] in {"", "None"} else row["title"]
        app = row["active_app"] if row["active_app"] not in {"", "None"} else "Unknown"
        if app.lower() in OWN_TOOLS or not title:
            continue
        at = datetime.fromtimestamp(int(row["timestamp_received"]) / 1000, UTC) + shift
        if row["reporter"] == "window tracker" and is_browser_app(app):
            browser = app
        app = browser if app == "default browser" else app
        app = NAMES.get(app.lower(), app)
        if row["reporter"] == "clipboard tracker":
            # Its title is the copied text, which OpenWorkGraph never puts in a title: the event names the window copied from.
            if front[1]:
                add(at, row, *front, "clipboard_copy", 0, "desktop", action="copy", clipboard_contents_captured=False)
                copied[events[-1]["event_id"]] = title
        elif row["reporter"] == "cSpaces browser companion":
            page = urlparse(row["address"])
            if page.scheme in {"http", "https"} and page.hostname not in {None, "localhost"}:  # localhost: not a page but a window
                add(at, row, app, title, "browser_navigation", 0,
                    "browser_extension", action="navigate", page={"origin": f"{page.scheme}://{page.hostname}",
                                                                  "hostname": page.hostname, "pathname": page.path, "title": title})
        elif row["reporter"] == "window tracker" and app != "LockApp":
            front = (app, title)
            after = next((other for other in seen[number + 1:] if other["reporter"] == "window tracker"), None)
            left = min(IDLE_SECONDS, (int(after["timestamp_received"]) - int(row["timestamp_received"])) / 1000 if after else 60)
            while left > 0:
                part = min(CHECKPOINT_SECONDS, left)
                add(at, row, app, title, "focus_span", part, "desktop", activity={"engaged_seconds": round(part, 1)})
                at, left = at + timedelta(seconds=part), left - part
    events.sort(key=lambda event: (event["observed_at"], event["event_id"]))
    return events, project, labels, copied


def _ids(value: Any) -> list[str]:
    if isinstance(value, dict):
        own = [value["event_id"]] if isinstance(value.get("event_id"), str) else []
        return own + [key for part in value.values() for key in _ids(part)]
    return [key for part in value for key in _ids(part)] if isinstance(value, list) else []


async def measure(archive: Path, person: str, show: bool) -> dict[str, Any]:
    events, project, labels, _ = read(archive, person)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="owg-rlkwic-") as folder, owg_server(World(events=events), Path(folder), ROOT) as env:
        loaded = time.monotonic() - start
        params = StdioServerParameters(command=sys.executable, cwd=str(ROOT), env=env, args=connector_args(ROOT))
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as mcp:
            await mcp.initialize()
            slowest: dict[str, float] = {}

            async def ask(tool: str, **arguments: Any) -> dict[str, Any]:
                began = time.monotonic()
                reply = await mcp.call_tool(tool, arguments)
                slowest[tool] = max(slowest.get(tool, 0), round(time.monotonic() - began, 1))
                text = reply.content[0].text
                if getattr(reply, "is_error", None) or getattr(reply, "isError", None):
                    raise RuntimeError(f"{person} {tool}: {text[:300]}")
                return json.loads(text)

            briefing = await ask("get_work_briefing")
            moments = [(event["observed_at"], project[event["event_id"]]) for event in events]
            drafts = []
            for job in briefing["jobs"]:
                examples = []
                for example in job.get("examples") or []:
                    since, until = (datetime.fromisoformat(example[key]).astimezone(UTC).isoformat() for key in ("since", "until"))
                    examples.append(Counter(key for at, key in moments if since[:19] <= at[:19] <= until[:19]).most_common(1))
                drafts.append({"times_seen": job["times_seen"], "steps": len(job["steps"]),
                               "projects_of_examples": [found[0][0] for found in examples if found]})
                if show:
                    print(json.dumps({"person": person, "name": job["name"], "seen": job["times_seen"], "steps": [s["step"] for s in job["steps"]],
                                      "projects": [labels.get(p, p) for p in drafts[-1]["projects_of_examples"]]}, ensure_ascii=False))
            total = Counter(project.values())
            goals = []
            for key, label in labels.items():
                if total[key] < MIN_PROJECT_EVENTS or not label:
                    continue
                found = await ask("get_goal_context", goal=f"Continue my work on {label}", scope="all")
                ids = [i for i in _ids(found.get("examples") or []) if i in project]
                goals.append({"project": key, "share_of_all_events": round(total[key] / len(events), 3), "events_shown": len(ids),
                              "of_that_project": sum(project[i] == key for i in ids)})
                if show:
                    print(json.dumps({"person": person, "goal": label, **goals[-1]}, ensure_ascii=False))
            recording, pages, rows, cursor = 0, 0, 0, None
            while True:
                page = await ask("get_workflow_trace", since=events[0]["observed_at"], until=events[-1]["observed_at"],
                                 scope="all", detail="plain", **({"cursor": cursor} if cursor else {}))
                pages, recording, rows = pages + 1, recording + sum(len(line) + 1 for line in page["recording"]), rows + page["recorded_rows_read"]
                cursor = page["next_cursor"]
                if show and pages == 1:
                    print("\n".join(page["recording"][:25]))
                if not page["has_more"]:
                    break
    return {"person": person, "events": len(events), "days": len({event["observed_at"][:10] for event in events}),
            "seconds_to_load": round(loaded, 1), "slowest_answer_seconds": slowest, "briefing_chars": len(json.dumps(briefing)),
            "drafts": drafts, "more_drafts": briefing.get("more_jobs_not_shown"), "goals": goals,
            "recording": {"chars": recording, "pages": pages, "rows": rows}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="RLKWiC.zip from https://zenodo.org/records/11059573")
    parser.add_argument("--people", default=",".join(PEOPLE))
    parser.add_argument("--show", action="store_true", help="print real titles on this screen")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    for person in args.people.split(","):
        row = json.dumps(asyncio.run(measure(args.archive, person, args.show)))
        print(row, flush=True)
        if args.out:
            with args.out.open("a", encoding="utf-8") as out:
                out.write(row + "\n")


if __name__ == "__main__":
    main()
