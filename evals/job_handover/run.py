"""Can an AI take over a job without being told how? The same local model, with and without OpenWorkGraph.

    python -m evals.job_handover.run --out DIR --model-url http://127.0.0.1:8099/v1 --model NAME
    python -m evals.job_handover.run --drafts     # no model: what OpenWorkGraph itself says about each job

``control`` has the shared drive only. ``owg`` also has OpenWorkGraph's tools. ``told`` has the drive and a complete
explanation of the job: the best that can be expected from this model. ``partly`` has the explanation people really
give, with things left out, and ``partly_owg`` has that and OpenWorkGraph, and ``partly_log`` has that and the whole recording as
plain text, for the AI to interpret by itself (only for ``wholesale``). Every arm picks its steps from
the same numbered list of places, so a fixed key can grade them.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import random
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from evals.local_value.run import (
    DRIVE_TOOLS, MAX_RESULT_CHARS, MAX_TOOL_CALLS, ROOT, connector_args, converse, owg_server, tool_catalog,
)
from evals.local_value.world import NOW, World

from .grade import OFFICES, parse_plan
from .office import Office, Task

MAX_INSTRUCTIONS = 2_000  # some apps pass on no more than this
OWG_TOOLS = ("get_goal_context", "get_work_briefing", "get_workflow_trace")
ARMS = {"control": (), "owg": OWG_TOOLS, "told": (), "partly": (), "partly_owg": OWG_TOOLS,
        "partly_log": ()}
# The same words in both arms, so that only OpenWorkGraph differs between them.
CHECK = " People leave things out when they explain something, so check what you can."
SYSTEM = (
    f"You take over work from {{person}}, who works in {{place}}. It is now {NOW:%A %d %B %Y, %H:%M} UTC. "
    "Plan the job you are given the way {person} does it: the same places, in the same order, nothing extra. "
    f"You can call tools, at most {MAX_TOOL_CALLS} times, to find out how {{person}} does it. Do not guess: if you "
    "cannot find out how this job is done here, reply with no steps.\n"
    "These are the places you can use. A step is one place, and pressing its button if it has one.\n{places}\n"
    'When you are done, reply with one line of JSON and nothing else: {"steps": ["P..", ...], "ask": ["P..", ...]}. '
    "steps are the places in order. ask are places that only some cases need, so you would check with "
    "{person} first; leave it empty if there are none."
)


EXPLAINED = ("told", "partly", "partly_owg", "partly_log")  # only for jobs the person can explain


def plain_log(world: World) -> str:
    """The recording itself, in order and uninterpreted: every window visited and every button pressed in it."""
    lines: list[str] = []
    day = last = ""
    for event in world.events:
        at, title = event["observed_at"], event["window_title"]
        button = (event["metadata"].get("target") or {}).get("label", "")
        if at[:10] != day:
            day, last = at[:10], ""
            lines.append(day)
        if title != last:
            lines.append(f"{at[11:16]} {title}")
            last = title
        if button:
            lines[-1] += f" [{button}]"
    return "\n".join(lines)


def system_prompt(office: Office, task: Task, arm: str, world: World | None = None,
                  instructions: str = "") -> str:
    places = "\n".join(f"{number} {office.describe(key)}" for number, key in office.menu().items())
    log = f"\nThis was recorded on {office.person}'s computer:\n{plain_log(world)}\n" if arm == "partly_log" and world else ""
    told = ""
    if arm in EXPLAINED:
        job = office.jobs[task.job]
        told = f"\n{office.person} explained this job to you: " + (job.told if arm == "told" else job.partly + CHECK)
    return SYSTEM.replace("{person}", office.person).replace("{place}", office.place).replace("{places}", places) + log + told + instructions


def planned(office: Office, arms: list[str]) -> list[tuple[Task, str]]:
    plan = [(task, arm) for task in office.tasks for arm in arms
            if arm not in EXPLAINED or getattr(office.jobs.get(task.job), "told" if arm == "told" else "partly", "")]
    random.Random(office.seed).shuffle(plan)  # so that a warm start does not favour an arm
    return plan


@asynccontextmanager
async def connected(world: World, root: Path):
    with tempfile.TemporaryDirectory(prefix="owg-job-handover-") as folder, owg_server(world, Path(folder), root) as env:
        params = StdioServerParameters(command=sys.executable, cwd=str(root), env=env, args=connector_args(root))
        async with stdio_client(params) as (read, write), ClientSession(read, write) as mcp:
            mcp.owg_instructions = (await mcp.initialize()).instructions or ""
            yield mcp


def from_server(mcp: ClientSession, arm: str) -> str:
    """What OpenWorkGraph tells every AI app that connects. An app passes it on to the model, so the runs do too."""
    return f"\nInstructions from the connected OpenWorkGraph server:\n{mcp.owg_instructions[:MAX_INSTRUCTIONS]}" if ARMS[arm] else ""


async def show_drafts(office: Office, root: Path) -> None:
    async with connected(office.build(), root) as mcp:
        async def ask(tool: str, **arguments: Any) -> dict[str, Any]:
            return json.loads((await mcp.call_tool(tool, arguments)).content[0].text)

        for job in (await ask("get_work_briefing"))["jobs"]:
            print(json.dumps({key: job.get(key) for key in ("name", "times_seen", "steps", "sometimes", "likely_rules")},
                             ensure_ascii=False, indent=1))
        for task in office.tasks:
            draft = (await ask("get_goal_context", goal=task.prompt)).get("drafted_procedure") or {}
            print(task.id, task.job or "-", "->", [step["step"] for step in draft.get("steps", [])],
                  "| sometimes:", [step["step"] for step in draft.get("sometimes", [])])


async def run(args: argparse.Namespace) -> None:
    if urlparse(args.model_url).hostname != "127.0.0.1":
        raise SystemExit("--model-url must be on 127.0.0.1")
    office = OFFICES[args.office]
    world, root = office.build(), args.owg_root.resolve()
    commit = subprocess.run(["git", "rev-parse", "HEAD"],  # noqa: ASYNC221 - before anything else is running
                            cwd=root, capture_output=True, text=True, check=False).stdout.strip()
    here = Path(__file__).parent
    manifest = json.dumps({
        "model": args.model, "office": args.office, "runtime": args.runtime, "owg_commit": commit, "temperature": 0,
        "max_tool_calls": MAX_TOOL_CALLS, "max_result_chars": MAX_RESULT_CHARS, "events": len(world.events),
        "arms": {arm: list(ARMS[arm]) for arm in args.arms.split(",")}, "system_suffix": args.system_suffix,
        "answer_tokens": args.answer_tokens,
        **{f"{name}_sha256": hashlib.sha256((here / f"{name}.py").read_bytes()).hexdigest()
           for name in ("office", "school", "museum", "wholesale", "workshop", "run", "grade")},
    }, indent=2) + "\n"
    runs, saved, done = args.out / "runs.jsonl", args.out / "manifest.json", set()
    if args.resume:
        if saved.read_text(encoding="utf-8") != manifest:
            raise SystemExit("--resume needs the same model, OWG version, jobs and runner")
        done = {(row["task_id"], row["arm"]) for row in map(json.loads, runs.read_text(encoding="utf-8").splitlines())}
    args.out.mkdir(parents=True, exist_ok=args.resume)
    saved.write_text(manifest, encoding="utf-8")
    plan = [(task, arm) for task, arm in planned(office, args.arms.split(",")) if (task.id, arm) not in done
            and (not args.only or task.id in args.only.split(","))]
    async with connected(world, root) as mcp, httpx.AsyncClient(base_url=args.model_url, timeout=1800) as client:
        catalog = await tool_catalog(mcp)
        with runs.open("a", encoding="utf-8") as out:
            for index, (task, arm) in enumerate(plan, 1):
                system = system_prompt(office, task, arm, world, from_server(mcp, arm)) + args.system_suffix
                talk = await converse(client, args.model, system, task.prompt,
                                      DRIVE_TOOLS + [catalog[name] for name in ARMS[arm]], world, mcp,
                                      answer_tokens=args.answer_tokens)
                talk.pop("returned")
                if (talk["error"] or "").startswith("model HTTP 5"):  # not an answer: --resume runs it again
                    raise SystemExit(talk["error"])
                row = {"task_id": task.id, "kind": task.kind, "arm": arm, "plan": parse_plan(talk["raw_final"]), **talk}
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                print(f"{index}/{len(plan)} {arm:8} {task.id} {row['seconds']}s calls={len(row['tool_calls'])}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--drafts", action="store_true")
    parser.add_argument("--office", choices=sorted(OFFICES), default="property")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--model-url", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--runtime", default="")
    parser.add_argument("--system-suffix", default="", help='added to the system prompt, e.g. " /no_think" for Qwen3')
    parser.add_argument("--answer-tokens", type=int, default=700, help="most tokens a turn, more when the model thinks first")
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--owg-root", type=Path, default=ROOT, help="checkout whose OpenWorkGraph is tested")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--only", default="", help="comma-separated task ids, for a smoke run")
    args = parser.parse_args()
    if not args.drafts and not (args.out and args.model_url and args.model):
        parser.error("--out, --model-url and --model are needed, or --drafts")
    asyncio.run(show_drafts(OFFICES[args.office], args.owg_root.resolve()) if args.drafts else run(args))


if __name__ == "__main__":
    main()
