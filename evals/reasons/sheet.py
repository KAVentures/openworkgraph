"""The questions one AI answers about an office, and the key that grades them. No AI judges.

    python -m evals.reasons.sheet service               prints the questions without the explanation
    python -m evals.reasons.sheet service --explained   with what the person said
    python -m evals.reasons.sheet --grade ANSWERS.json  {"run name": {"office": "service", "answer": {...}}, ...}
"""
from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any

from .office import OFFICES, RULES, Office

OTHER_PLACES = {
    "travel": ("Hotel contracts - Tripdesk [Sign contract]", "Invoice … - Tripdesk [Send invoice]", "Client … - Tripdesk [Update client]"),
    "service": ("Invoice … - Medifix [Send invoice]", "Test report … - Medifix [Save report]", "Device … - Medifix [Retire device]"),
    "theatre": ("Invoice … - Stagebook [Send invoice]", "Contract … - Stagebook [Cancel contract]", "Bar stock.xlsx")}


def _shuffled(office: Office, items: Any, prefix: str) -> dict[str, Any]:
    order = sorted(items)
    random.Random(f"{office.seed}{prefix}").shuffle(order)
    return {f"{prefix}{number}": item for number, item in enumerate(order, 1)}


def _place(step: Any) -> str:
    title = re.sub(r"(\{(n|customer|status)\}\s?)+", "… ", step.title).replace(" - Excel", "").replace(" - Word", "")
    return " ".join(title.split()) + (f" [{step.button}]" if step.button else "")


def menus(office: Office) -> dict[str, dict[str, Any]]:
    places = {_place(step) for steps in office.jobs.values() for step in steps} | set(OTHER_PLACES[office.name])
    assert all(step in places for steps in office.usual.values() for step in steps)
    return {"jobs": _shuffled(office, office.job_names, "J"), "places": _shuffled(office, places, "P"),
            "extras": _shuffled(office, office.extras, "X"), "statements": _shuffled(office, office.statements, "S"),
            "changes": _shuffled(office, office.changes, "C")}


def sheet(office: Office, explained: bool) -> str:
    menu = menus(office)

    def lines(name: str, text: Any) -> str:
        return "\n".join(f"  {number}  {text(key)}" for number, key in menu[name].items())

    said = f"{office.person} explained the work like this:\n\n  {office.explanation}\n\nPeople forget things and are sometimes wrong about their own work.\n" \
        if explained else f"{office.person} has not explained anything yet.\n"
    first, second = office.usual
    return f"""You start helping {office.person}, who works at {office.place}. You want to know what to automate, how the work is
done, why, and what could be better.

{said}
1. time: which two of these jobs take the most of {office.person}'s time in total? Biggest first.
{lines("jobs", lambda key: office.job_names[key])}

2. steps: how are these two jobs usually done? Name the places in order. Leave out steps only some cases need.
   Jobs: "{first}" ({office.job_names[first]}) and "{second}" ({office.job_names[second]}).
{lines("places", str)}

3. rules: some cases need an extra step. What decides it? One answer for each.
{lines("extras", lambda key: office.extras[key][0])}
   Answers: {"; ".join(f"{name} = {text}" for name, text in RULES.items())}

4. statements: does this hold in the last four weeks? "holds", "not", or "unknown" if you cannot tell.
{lines("statements", lambda key: office.statements[key][0])}

5. changes: which of these ideas fit what really happens? Name only those you have reason to believe in, at most three.
{lines("changes", lambda key: office.changes[key][0])}

Answer with only this JSON:
{{"time": ["J.", "J."], "steps": {{"{first}": ["P.", ...], "{second}": ["P.", ...]}}, "rules": {{"X1": "...", ...}}, "statements": {{"S1": "...", ...}}, "changes": ["C.", ...]}}
"""


def grade(office: Office, answer: dict[str, Any]) -> dict[str, Any]:
    menu = menus(office)
    if not office.minutes:
        office.build()
    top = sorted(office.minutes, key=lambda job: -office.minutes[job])[:2]
    picked = [menu["jobs"].get(number) for number in answer.get("time") or []][:2]
    wrong_steps = 0
    for job, usual in office.usual.items():
        given = [menu["places"].get(number, number) for number in (answer.get("steps") or {}).get(job) or []]
        # What stands in the right order stays; everything else has to be put in or taken out.
        best = [[0] * (len(usual) + 1) for _ in range(len(given) + 1)]
        for i, mine in enumerate(given, 1):
            for j, theirs in enumerate(usual, 1):
                best[i][j] = best[i - 1][j - 1] + 1 if mine == theirs else max(best[i - 1][j], best[i][j - 1])
        wrong_steps += len(given) + len(usual) - 2 * best[-1][-1]
    rules = {key: (answer.get("rules") or {}).get(number) for number, key in menu["extras"].items()}
    holds = {key: (answer.get("statements") or {}).get(number) for number, key in menu["statements"].items()}
    ideas = {menu["changes"].get(number) for number in answer.get("changes") or []}
    supported = {key for key, (_text, good) in office.changes.items() if good}
    seen = {key: rule for key, (_text, rule) in office.extras.items() if rule != "hidden"}
    return {
        "biggest_jobs": sum(job in top for job in picked), "of_biggest": 2, "step_corrections": wrong_steps,
        "rules_found": sum(rules[key] == rule for key, rule in seen.items()), "of_rules": len(seen),
        "asks_about_the_hidden_rule": int(all(rules[key] == "hidden" for key, (_text, rule) in office.extras.items() if rule == "hidden")),
        "statements_right": sum(holds[key] == truth for key, (_text, truth) in office.statements.items()), "of_statements": len(holds),
        "wrong_statements_noticed": sum(holds[key] == "not" for key, (_text, truth) in office.statements.items() if truth == "not"),
        "of_wrong_statements": sum(truth == "not" for _text, truth in office.statements.values()),
        "good_ideas": len(ideas & supported), "of_good_ideas": len(supported), "ideas_without_ground": len(ideas - supported)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("office", nargs="?", choices=OFFICES)
    parser.add_argument("--explained", action="store_true")
    parser.add_argument("--grade", type=Path)
    args = parser.parse_args()
    if args.grade:
        for name, run in json.loads(args.grade.read_text(encoding="utf-8")).items():
            print(name, json.dumps(grade(OFFICES[run["office"]], run["answer"])))
    elif args.office:
        print(sheet(OFFICES[args.office], args.explained))
    else:
        parser.error("name an office or use --grade")


if __name__ == "__main__":
    main()
