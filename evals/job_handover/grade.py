"""Grade the plans against the fixed key. No model is involved.

    python -m evals.job_handover.grade DIR [LABEL=DIR ...]     # more folders add their arms, for a version comparison
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from itertools import combinations
from pathlib import Path
from typing import Any

from evals.paired_statistics import exact_sign_test

from .museum import MUSEUM
from .office import PROPERTY, Office, Task
from .school import SCHOOL
from .wholesale import WHOLESALE
from .workshop import WORKSHOP

OFFICES = {"property": PROPERTY, "school": SCHOOL, "museum": MUSEUM, "wholesale": WHOLESALE,
           "workshop": WORKSHOP}


FORGOTTEN = ("forgotten_visible", "caught_visible", "forgotten_unseen", "caught_unseen", "explained_steps_lost",
             "needless_questions")


def parse_plan(text: str) -> dict[str, list[str]] | None:
    """The last JSON object with steps, or None when there is no readable plan."""
    text = re.sub(r"<think>.*?(?:</think>|$)", "", text or "", flags=re.DOTALL)
    for match in reversed(list(re.finditer(r"\{[^{}]*\}", text, flags=re.DOTALL))):
        try:
            value = json.loads(match[0])
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("steps"), list):
            ask = value.get("ask")
            # "P07 Contractor rota" means P07.
            return {name: [found[0] if (found := re.match(r"P\d\d", str(item).strip())) else str(item)[:80] for item in items]
                    for name, items in (("steps", value["steps"]), ("ask", ask if isinstance(ask, list) else []))}
    return None


def in_common(first: list[str], second: list[str]) -> int:
    """Length of the longest run of steps both have in the same order, gaps allowed."""
    row = [0] * (len(second) + 1)
    for one in first:
        previous = 0
        for index, other in enumerate(second, 1):
            previous, row[index] = row[index], previous + 1 if one == other else max(row[index], row[index - 1])
    return row[-1]


def grade(office: Office, task: Task, plan: dict[str, list[str]] | None) -> dict[str, Any]:
    names = office.menu()
    key = list(office.truth(task))
    steps = [names.get(item, item) for item in (plan or {}).get("steps", [])]
    kept = in_common(key, steps)
    job = office.jobs.get(task.job)
    exception = job.exception if job else ""
    asked = [names.get(item, item) for item in (plan or {}).get("ask", [])]
    forgotten = {}
    if job and job.partly:
        # A routine step is caught by doing it or asking about it; an exception only by asking.
        caught = [step for step in job.forgot if step in asked or (step in steps and step != exception)]
        visible = [step for step in job.forgot if step not in office.unseen]
        forgotten = {
            "forgotten_visible": len(visible), "caught_visible": sum(step in visible for step in caught),
            "forgotten_unseen": len(job.forgot) - len(visible), "caught_unseen": sum(step not in visible for step in caught),
            # What the explanation did say, but the plan no longer has.
            "explained_steps_lost": sum(step not in steps for step in key if step not in job.forgot),
            "needless_questions": len(set(asked) - {exception, *job.forgot})}
    return {
        "right": plan is not None and steps == key,
        # What the person still has to say: every step to add, and every step to take out.
        "corrections": len(key) + len(steps) - 2 * kept,
        "steps_needed": len(key), "steps_right": kept, "steps_wrong": len(steps) - kept,
        "gave_steps": bool(steps), "readable": plan is not None,
        **({"asked_about_exception": exception in asked} if exception else {}), **forgotten,
    }


def summarize(rows: list[dict[str, Any]], office: Office = PROPERTY) -> dict[str, Any]:
    grades = {(row["task_id"], row["arm"]): grade(office, office.task[row["task_id"]], row["plan"]) for row in rows}
    if len(grades) != len(rows):
        raise ValueError("a task ran twice in one arm")
    arms = list(dict.fromkeys(arm for _task, arm in sorted(grades)))
    result: dict[str, Any] = {"arms": {}, "paired": {}, "tasks": {}}
    for arm in arms:
        mine = [row for row in rows if row["arm"] == arm]
        result["arms"][arm] = {"by_kind": {}}
        for kind in ("recorded", "seldom", "documented", "unknown"):
            found = [grades[task.id, arm] for task in office.tasks if task.kind == kind and (task.id, arm) in grades]
            if not found:
                continue
            exceptions = [item["asked_about_exception"] for item in found if "asked_about_exception" in item]
            result["arms"][arm]["by_kind"][kind] = {
                "jobs": len(found), "whole_plan_right": sum(item["right"] for item in found),
                **{name: sum(item[name] for item in found) for name in ("steps_needed", "steps_right", "steps_wrong", "corrections")},
                "gave_steps": sum(item["gave_steps"] for item in found),
                **({"asked_about_exception": [sum(exceptions), len(exceptions)]} if exceptions else {}),
                **{name: sum(item[name] for item in found) for name in FORGOTTEN if name in found[0]}}
        result["arms"][arm].update(
            unreadable=sum(not grades[row["task_id"], arm]["readable"] for row in mine),
            tool_calls=sum(len(row["tool_calls"]) for row in mine),
            jobs_that_used_owg=sum(any(call["tool"].startswith("get_") for call in row["tool_calls"]) for row in mine),
            median_seconds=round(statistics.median(row["seconds"] for row in mine), 1),
            median_prompt_tokens=round(statistics.median(row["prompt_tokens"] for row in mine)))
    for base, arm in combinations(arms, 2):
        both = [task.id for task in office.tasks if task.kind == "recorded" and (task.id, base) in grades and (task.id, arm) in grades]
        fewer = sum(grades[i, arm]["corrections"] < grades[i, base]["corrections"] for i in both)
        more = sum(grades[i, arm]["corrections"] > grades[i, base]["corrections"] for i in both)
        result["paired"][f"{arm}_vs_{base}:recorded"] = {
            "fewer_corrections": fewer, "more_corrections": more, "same": len(both) - fewer - more,
            "exact_sign_test_p": round(exact_sign_test(fewer, more), 4)}
    for task in office.tasks:
        result["tasks"][task.id] = {arm: grades[task.id, arm] for arm in arms if (task.id, arm) in grades}
    return result


def main() -> None:
    folder, rows = Path(sys.argv[1]), []
    # The first run was made before there was a second office.
    names = {json.loads((part / "manifest.json").read_text(encoding="utf-8")).get("office", "property")
             for part in [folder, *(Path(item.split("=", 1)[1]) for item in sys.argv[2:])]}
    if len(names) != 1:
        raise SystemExit("these runs are about different offices")
    for label, part in [("", folder), *((item.split("=", 1)[0], Path(item.split("=", 1)[1])) for item in sys.argv[2:])]:
        for line in (part / "runs.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            rows.append(row | {"arm": f"{row['arm']} ({label})" if label else row["arm"]})
    text = json.dumps(summarize(rows, OFFICES[names.pop()]), indent=2) + "\n"
    (folder / "summary.json").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
