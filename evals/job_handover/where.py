"""Where should AI be used? The same model, with and without OpenWorkGraph, on what the invented worker really does.

    python -m evals.job_handover.where --out DIR --model-url http://127.0.0.1:8099/v1 --model NAME
    python -m evals.job_handover.where --grade DIR

An organisation often does not know which work repeats and what it costs. The model picks from a list of jobs that all
sound normal for the place, of which this person does only some. The key is counted from the recorded work itself.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import random
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from evals.local_value.run import DRIVE_TOOLS, MAX_TOOL_CALLS, ROOT, converse, tool_catalog
from evals.local_value.world import NOW

from .grade import OFFICES
from .office import Office
from .run import ARMS, connected, from_server

# What the jobs are called on the list, and jobs that would be normal there but that this person never did.
JOBS = {
    "property": {
        "invoice": "Posting supplier invoices", "repair": "Arranging repairs for tenants",
        "move_in": "Moving a new tenant in", "deposit_back": "Paying deposits back after a move-out",
        "arrears_report": "Weekly summary of unpaid rent", "new_contractor": "Setting up a new contractor",
        "-1": "Writing rent increase letters", "-2": "Handling insurance claims", "-3": "Advertising empty flats",
        "-4": "Yearly service charge statements", "-5": "Planning building inspections"},
    "school": {
        "enrolment": "Processing new enrolments", "sick_teacher": "Finding cover for an ill teacher",
        "reminders": "Sending payment reminders", "exam_day": "Preparing the weekly exam",
        "certificates": "Issuing course certificates", "school_event": "Publishing photos of a school event",
        "-1": "Applying for grants", "-2": "Hiring teachers", "-3": "Handling lost property",
        "-4": "Writing course materials", "-5": "Answering complaints"},
    "wholesale": {
        "order": "Entering customer orders", "return": "Handling returned goods",
        "late_delivery": "Dealing with late deliveries", "prices": "Updating the price list",
        "stock_report": "Weekly stock report",
        "-1": "Planning the vans", "-2": "Sending invoices", "-3": "Ordering from suppliers",
        "-4": "Hiring drivers", "-5": "Yearly stock count"},
    "workshop": {
        "repair": "Taking in repairs", "goods_in": "Booking in deliveries", "warranty": "Handling warranty claims",
        "fleet": "Renting out bicycles to companies", "wages": "Weekly wages", "offer": "Sending out offers",
        "-1": "Building websites", "-2": "Negotiating the lease", "-3": "Giving cycling lessons", "-4": "Tax returns",
        "-5": "Writing repair manuals"},
    "museum": {
        "group_visit": "Arranging group visits", "till": "Settling the shop till", "loan": "Handling loan requests",
        "restock": "Ordering stock for the shop", "week_report": "Weekly report to the board",
        "new_event": "Announcing events", "-1": "Applying for subsidies", "-2": "Restoring objects",
        "-3": "Writing audio guides", "-4": "Handling accident reports", "-5": "Recruiting volunteers"},
}
QUESTIONS = {
    "time": "We want to use AI where it saves {person} the most time. Which three jobs take the most of {person}'s time "
            "in total? Give the biggest first.",
    "often": "Which job does {person} do most often?",
    "same": "We want to start with jobs that always go the same way. Which jobs does {person} do every week or so without "
            "any case needing an extra step?",
    "never": "Which jobs on the list did {person} not do at all in the last four weeks?",
}
MARGIN = 1.1  # the key must not hang on a difference smaller than this
SYSTEM = (
    f"You advise an organisation on where to use AI. {{person}} works in {{place}}. It is now {NOW:%A %d %B %Y, %H:%M} UTC. "
    f"You can call tools, at most {MAX_TOOL_CALLS} times, to find out what {{person}} does. Do not guess: if you cannot "
    "find it out, reply with no jobs.\nThese are the jobs to choose from; {person} may not do all of them.\n{jobs}\n"
    'When you are done, reply with one line of JSON and nothing else: {"jobs": ["J..", ...]}.'
)


def job_list(name: str) -> dict[str, str]:
    keys = sorted(JOBS[name])
    random.Random(OFFICES[name].seed).shuffle(keys)
    return {f"J{number:02d}": key for number, key in enumerate(keys, 1)}


def truth(name: str) -> dict[str, list[str]]:
    minutes, times, extra = Counter(), Counter(), Counter()
    for job, spent, needed_more in OFFICES[name].work()[1]:
        minutes[job] += spent
        times[job] += 1
        extra[job] += needed_more
    for counted, last in ((minutes, 3), (times, 1)):
        ranked = [count for _job, count in counted.most_common()]
        if any(ranked[at] < MARGIN * ranked[at + 1] for at in range(last)):
            raise ValueError("two jobs are too close; the key would be a coin toss")
    return {"time": [job for job, _ in minutes.most_common(3)], "often": [times.most_common(1)[0][0]],
            "same": sorted(job for job in times if times[job] >= 4 and not extra[job]),
            "never": sorted(job for job in JOBS[name] if job not in times)}


def parse_jobs(text: str) -> list[str] | None:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL)
    for match in reversed(list(re.finditer(r"\{[^{}]*\}", text, flags=re.DOTALL))):
        try:
            value = json.loads(match[0])
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("jobs"), list):
            return [found[0] if (found := re.match(r"J\d\d", str(item).strip())) else str(item)[:80] for item in value["jobs"]]
    return None


def grade(name: str, question: str, answer: list[str] | None) -> dict[str, Any]:
    """Right only when complete; the order counts for time. Jobs this person never did are counted on their own."""
    key, names = truth(name)[question], job_list(name)
    picked = [names.get(item, item) for item in answer or []]
    right = picked == key if question == "time" else sorted(picked) == sorted(key)
    invented = [job for job in picked if job.startswith("-") or job not in JOBS[name]]
    return {"right": right, "said_unknown": answer == [], "hits": len(set(picked) & set(key)), "of": len(key),
            "extra": len([job for job in picked if job not in key]),
            **({"never_done_but_picked": len(invented)} if question != "never" else {})}


def system_prompt(name: str, office: Office) -> str:
    jobs = "\n".join(f"{number} {JOBS[name][key]}" for number, key in job_list(name).items())
    return SYSTEM.replace("{person}", office.person).replace("{place}", office.place).replace("{jobs}", jobs)


async def run(args: argparse.Namespace) -> None:
    if urlparse(args.model_url).hostname != "127.0.0.1":
        raise SystemExit("--model-url must be on 127.0.0.1")
    root = args.owg_root.resolve()
    commit = subprocess.run(["git", "rev-parse", "HEAD"],  # noqa: ASYNC221 - before anything else is running
                            cwd=root, capture_output=True, text=True, check=False).stdout.strip()
    args.out.mkdir(parents=True)
    (args.out / "manifest.json").write_text(json.dumps({
        "model": args.model, "runtime": args.runtime, "owg_commit": commit, "temperature": 0,
        "system_suffix": args.system_suffix, "arms": args.arms.split(","),
        "where_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}, indent=2) + "\n", encoding="utf-8")
    with (args.out / "runs.jsonl").open("a", encoding="utf-8") as out:
        for name, office in OFFICES.items():
            world = office.build()
            async with connected(world, root) as mcp, httpx.AsyncClient(base_url=args.model_url, timeout=1800) as client:
                catalog = await tool_catalog(mcp)
                for question, text in QUESTIONS.items():
                    for arm in args.arms.split(","):
                        talk = await converse(client, args.model, system_prompt(name, office) + from_server(mcp, arm) + args.system_suffix,
                                              text.replace("{person}", office.person),
                                              DRIVE_TOOLS + [catalog[tool] for tool in ARMS[arm]], world, mcp)
                        talk.pop("returned")
                        row = {"office": name, "question": question, "arm": arm, "answer": parse_jobs(talk["raw_final"]), **talk}
                        out.write(json.dumps(row, ensure_ascii=False) + "\n")
                        out.flush()
                        print(f"{name} {question} {arm} {row['seconds']}s calls={len(row['tool_calls'])}", flush=True)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for row in rows:
        found = grade(row["office"], row["question"], row["answer"])
        arm = result.setdefault(row["arm"], {"questions": 0, "right": 0, "said_unknown": 0, "never_done_but_picked": 0, "answers": {}})
        arm["questions"] += 1
        for name in ("right", "said_unknown", "never_done_but_picked"):
            arm[name] += int(found.get(name, 0))
        arm["answers"][f"{row['office']}:{row['question']}"] = found
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--grade", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--model-url", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--runtime", default="")
    parser.add_argument("--system-suffix", default="")
    parser.add_argument("--arms", default="control,owg")
    parser.add_argument("--owg-root", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.grade:
        rows = [json.loads(line) for line in (args.grade / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
        text = json.dumps(summarize(rows), indent=2) + "\n"
        (args.grade / "summary.json").write_text(text, encoding="utf-8")
        print(text, end="")
    elif args.out and args.model_url and args.model:
        asyncio.run(run(args))
    else:
        parser.error("--out, --model-url and --model are needed, or --grade")


if __name__ == "__main__":
    main()
