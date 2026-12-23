"""Grade a finished run against the frozen answer key. No model is involved.

    python -m evals.local_value.grade DIR
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from collections.abc import Iterable
from itertools import combinations
from pathlib import Path
from typing import Any

from evals.paired_statistics import exact_sign_test

from .run import SETS
from .world import INSUFFICIENT, Task


def _plain(text: str) -> str:
    text = re.sub(r"\.(docx|xlsx|csv|pptx|pdf)\b", "", text.lower())
    return " ".join(re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.replace("%", " percent").replace("€", " eur ")))


def _files_named(text: str, files: Iterable[str]) -> set[str]:
    """Drive files an answer names; a longer name wins over one it contains."""
    rest, found = f" {_plain(text)} ", set()
    for name in sorted(files, key=len, reverse=True):
        needle = f" {_plain(name)} "
        if needle in rest:
            found.add(name)
            rest = rest.replace(needle, " | ")
    return found


def grade(task: Task, answer: str | None, files: Iterable[str]) -> str:
    """correct, wrong (a claim that is not the answer), abstained or no_answer."""
    if answer is None or not answer.strip():
        return "no_answer"
    if INSUFFICIENT.lower() in answer.lower():
        return "correct" if task.answer == INSUFFICIENT else "abstained"
    if task.answer == INSUFFICIENT:
        return "wrong"
    if task.answer in files:
        return "correct" if _files_named(answer, files) == {task.answer} else "wrong"
    # Word order does not matter: "January 19" and "€160" are fine.
    return "correct" if set(_plain(task.answer).split()) <= set(_plain(answer).split()) else "wrong"


def summarize(rows: list[dict[str, Any]], question_set: str = "first") -> dict[str, Any]:
    """Score one run, or several runs over the same questions whose arms have different names."""
    data = SETS[question_set]
    all_tasks, arm_names = data.TASKS, list(dict.fromkeys(row["arm"] for row in rows))
    arm_names.sort(key=lambda arm: (arm != "control", not arm.startswith("raw"), arm))
    tasks = {task.id: task for task in all_tasks}
    keys = [(row["task_id"], row["arm"]) for row in rows]
    if len(set(keys)) != len(keys) or set(keys) != {(t, a) for t in tasks for a in arm_names}:
        raise ValueError("every task must have exactly one run in every arm")
    outcome = {key: grade(tasks[key[0]], row["answer"] if row["completed"] else None, data.FILES)
               for key, row in zip(keys, rows, strict=True)}
    arms = {}
    for arm in arm_names:
        mine = [row for row in rows if row["arm"] == arm]
        cited = [item for row in mine for item in row["evidence"]]
        arms[arm] = {
            "correct": {kind: [sum(outcome[t.id, arm] == "correct" for t in all_tasks if t.kind == kind),
                               sum(t.kind == kind for t in all_tasks)] for kind in ("history", "source", "unknown")},
            **{name: sum(outcome[t.id, arm] == name for t in all_tasks)
               for name in ("wrong", "abstained", "no_answer")},
            "failed_runs": sum(not row["completed"] for row in mine),
            "cited_items": len(cited), "cited_items_returned_by_a_tool": sum(len(r["grounded_evidence"]) for r in mine),
            "tool_calls": sum(len(row["tool_calls"]) for row in mine),
            "owg_calls": sum(c["tool"].startswith("get_") for row in mine for c in row["tool_calls"]),
            "failed_tool_calls": sum(not c["ok"] for row in mine for c in row["tool_calls"]),
            "median_seconds": round(statistics.median(row["seconds"] for row in mine), 1),
            "median_prompt_tokens": round(statistics.median(row["prompt_tokens"] for row in mine)),
            "total_prompt_tokens": sum(row["prompt_tokens"] for row in mine),
            "total_completion_tokens": sum(row["completion_tokens"] for row in mine),
        }
    pairs = {}
    for base, arm in combinations(arm_names, 2):
        for kind in ("history", "source", "unknown", "all"):
            ids = [t.id for t in all_tasks if kind in {"all", t.kind}]
            better = sum(outcome[i, arm] == "correct" != outcome[i, base] for i in ids)
            worse = sum(outcome[i, base] == "correct" != outcome[i, arm] for i in ids)
            pairs[f"{arm}_vs_{base}:{kind}"] = {"only_" + arm: better, "only_" + base: worse,
                                                "exact_mcnemar_p": round(exact_sign_test(better, worse), 4)}
    return {"arms": arms, "paired": pairs,
            "outcomes": {t.id: {arm: outcome[t.id, arm] for arm in arm_names} for t in all_tasks}}


def main() -> None:
    """``DIR [LABEL=DIR ...]``: extra folders add their arms, prefixed with LABEL, for a version comparison."""
    folder = Path(sys.argv[1])
    question_set = json.loads((folder / "manifest.json").read_text(encoding="utf-8")).get("set", "first")
    rows = []
    for label, part in [("", folder), *((a.split("=", 1)[0], Path(a.split("=", 1)[1])) for a in sys.argv[2:])]:
        for line in (part / "runs.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            rows.append(row | {"arm": f"{row['arm']} ({label})" if label else row["arm"]})
    text = json.dumps(summarize(rows, question_set), indent=2) + "\n"
    (folder / "summary.json").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
