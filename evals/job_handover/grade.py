"""Grade the plans against the fixed key. No model is involved.

    python -m evals.job_handover.grade DIR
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

from . import office


def parse_plan(text: str) -> dict[str, list[str]] | None:
    """The last JSON object with steps, or None when there is no readable plan."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL)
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


def grade(task: office.Task, plan: dict[str, list[str]] | None) -> dict[str, Any]:
    names = office.menu()
    key = list(office.truth(task))
    steps = [names.get(item, item) for item in (plan or {}).get("steps", [])]
    kept = in_common(key, steps)
    exception = office.JOBS[task.job].exception if task.job in office.JOBS else ""
    return {
        "right": plan is not None and steps == key,
        # What the person still has to say: every step to add, and every step to take out.
        "corrections": len(key) + len(steps) - 2 * kept,
        "steps_needed": len(key), "steps_right": kept, "steps_wrong": len(steps) - kept,
        "gave_steps": bool(steps), "readable": plan is not None,
        **({"asked_about_exception": exception in [names.get(item, item) for item in (plan or {}).get("ask", [])]}
           if exception else {}),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    tasks = {task.id: task for task in office.TASKS}
    grades = {(row["task_id"], row["arm"]): grade(tasks[row["task_id"]], row["plan"]) for row in rows}
    if len(grades) != len(rows):
        raise ValueError("a task ran twice in one arm")
    arms = list(dict.fromkeys(arm for _task, arm in sorted(grades)))
    result: dict[str, Any] = {"arms": {}, "paired": {}, "tasks": {}}
    for arm in arms:
        mine = [row for row in rows if row["arm"] == arm]
        result["arms"][arm] = {"by_kind": {}}
        for kind in ("recorded", "seldom", "documented", "unknown"):
            found = [grades[task.id, arm] for task in office.TASKS if task.kind == kind and (task.id, arm) in grades]
            if not found:
                continue
            exceptions = [item["asked_about_exception"] for item in found if "asked_about_exception" in item]
            result["arms"][arm]["by_kind"][kind] = {
                "jobs": len(found), "whole_plan_right": sum(item["right"] for item in found),
                **{name: sum(item[name] for item in found) for name in ("steps_needed", "steps_right", "steps_wrong", "corrections")},
                "gave_steps": sum(item["gave_steps"] for item in found),
                **({"asked_about_exception": [sum(exceptions), len(exceptions)]} if exceptions else {})}
        result["arms"][arm].update(
            unreadable=sum(not grades[row["task_id"], arm]["readable"] for row in mine),
            tool_calls=sum(len(row["tool_calls"]) for row in mine),
            jobs_that_used_owg=sum(any(call["tool"].startswith("get_") for call in row["tool_calls"]) for row in mine),
            median_seconds=round(statistics.median(row["seconds"] for row in mine), 1),
            median_prompt_tokens=round(statistics.median(row["prompt_tokens"] for row in mine)))
    for base, arm in combinations(arms, 2):
        both = [task.id for task in office.TASKS if task.kind == "recorded" and (task.id, base) in grades and (task.id, arm) in grades]
        fewer = sum(grades[i, arm]["corrections"] < grades[i, base]["corrections"] for i in both)
        more = sum(grades[i, arm]["corrections"] > grades[i, base]["corrections"] for i in both)
        result["paired"][f"{arm}_vs_{base}:recorded"] = {
            "fewer_corrections": fewer, "more_corrections": more, "same": len(both) - fewer - more,
            "exact_sign_test_p": round(exact_sign_test(fewer, more), 4)}
    for task in office.TASKS:
        result["tasks"][task.id] = {arm: grades[task.id, arm] for arm in arms if (task.id, arm) in grades}
    return result


def main() -> None:
    folder = Path(sys.argv[1])
    rows = [json.loads(line) for line in (folder / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    text = json.dumps(summarize(rows), indent=2) + "\n"
    (folder / "summary.json").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
