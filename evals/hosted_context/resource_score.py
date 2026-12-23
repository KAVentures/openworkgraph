"""Descriptive scoring for one complete synthetic resource matrix."""
import json
from pathlib import Path
from statistics import median
import sys

from .resource_trial import DATA, FIXED, HERE, TOOLS


def score(rows):
    expected = {(arm, task) for arm in TOOLS for task, _, _ in DATA["tasks"]}
    if len(rows) != len(expected) or {(r["arm"], r["task"]) for r in rows} != expected:
        raise ValueError("Expected exactly one trial per arm and task")
    fixed = "assigned" in rows[0]["decision"]
    for row in rows:
        decision = row["decision"]
        if fixed:
            if decision != {"text": FIXED[row["arm"]], "assigned": True} or decision["assigned"] is not True:
                raise ValueError("Invalid fixed assignment")
        elif "assigned" in decision:
            raise ValueError("Mixed routing protocols")
        if type(row["ms"]) is not int or row["ms"] < 0:
            raise ValueError("Invalid latency")
    stages = [("answer", 32)] if fixed else [("decision", 8), ("answer", 32)]
    truth = {key: answer for key, _, answer in DATA["tasks"]}
    inventory = {row[2] for row in json.loads((HERE.parent / "local/trace.json").read_text())}
    result = {}
    for arm in TOOLS:
        attempts = [row for row in rows if row["arm"] == arm]
        correct = choices = citations = matching_anchors = abstain = source = invalid = 0
        calls = {"TRACE": 0, "GOAL": 0}
        tokens = {"prompt_tokens": 0, "completion_tokens": 0}
        for row in attempts:
            decision = row["decision"]["text"]
            called = decision in TOOLS[arm]
            if called:
                calls[decision] += 1
            elif decision != "SKIP":
                invalid += 1
            if (set(row["ids"]) != (inventory if called else set())
                    or len(row["ids"]) != len(set(row["ids"]))
                    or not set(row["anchors"]) <= set(row["ids"])
                    or (row["anchors"] and decision != "GOAL")):
                raise ValueError("Inconsistent tool evidence")
            for stage, budget in stages:
                usage = row[stage]["usage"]
                if row[stage]["finish"] not in {"length", "stop"}:
                    raise ValueError("Incomplete generation")
                for name in tokens:
                    if type(usage[name]) is not int or usage[name] < 0:
                        raise ValueError("Missing or invalid measure")
                    tokens[name] += usage[name]
                if usage["total_tokens"] != usage["prompt_tokens"] + usage["completion_tokens"]:
                    raise ValueError("Inconsistent token counts")
                if usage["completion_tokens"] > budget:
                    raise ValueError("Token budget exceeded")
            answer = row["answer"]["text"].strip()
            target = truth[row["task"]]
            correct += answer == target
            if target == "UNKNOWN":
                abstain += answer == target
            elif target.endswith(" SOURCE"):
                source += answer == target
            else:
                letter, event = target.split()
                matching_anchors += event in row["anchors"]
                choices += answer.split()[:1] == [letter]
                citations += event in answer.split() and event in row["ids"]
        result[arm] = dict(exact=correct, choices=choices, citations=citations, abstain=abstain,
                           matching_anchors=matching_anchors, catalog=source, invalid=invalid, calls=calls, **tokens,
                           median_ms=median(r["ms"] for r in attempts), usd=None)
    return result


if __name__ == "__main__":
    print(json.dumps(score([json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()])))
