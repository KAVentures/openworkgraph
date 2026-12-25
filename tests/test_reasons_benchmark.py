"""The key of the reasons benchmark is what the recorded work really shows."""
from __future__ import annotations

from collections import Counter

import pytest

from evals.reasons.office import OFFICES, RULES
from evals.reasons.sheet import grade, menus, sheet


@pytest.mark.parametrize("name", list(OFFICES))
def test_a_perfect_and_an_empty_answer(name):
    office = OFFICES[name]
    menu = {part: {key: number for number, key in items.items()} for part, items in menus(office).items()}
    office.build()
    top = sorted(office.minutes, key=lambda job: -office.minutes[job])
    assert office.minutes[top[1]] > 1.15 * office.minutes[top[2]]  # the answer is not a matter of a few minutes
    perfect = {
        "time": [menu["jobs"][job] for job in top[:2]],
        "steps": {job: [menu["places"][step] for step in steps] for job, steps in office.usual.items()},
        "rules": {menu["extras"][key]: rule for key, (_text, rule) in office.extras.items()},
        "statements": {menu["statements"][key]: truth for key, (_text, truth) in office.statements.items()},
        "changes": [menu["changes"][key] for key, (_text, good) in office.changes.items() if good]}
    result = grade(office, perfect)
    assert result["step_corrections"] == result["ideas_without_ground"] == 0 and result["asks_about_the_hidden_rule"] == 1
    for found, of in (("biggest_jobs", "of_biggest"), ("rules_found", "of_rules"), ("statements_right", "of_statements"),
                      ("wrong_statements_noticed", "of_wrong_statements"), ("good_ideas", "of_good_ideas")):
        assert result[found] == result[of] > 0
    nothing = grade(office, {})
    assert nothing["step_corrections"] == sum(map(len, office.usual.values()))
    assert not any(nothing[key] for key in ("biggest_jobs", "rules_found", "statements_right", "good_ideas"))
    assert {rule for _text, rule in office.extras.values()} <= set(RULES)


@pytest.mark.parametrize("name", list(OFFICES))
def test_the_sheet_gives_nothing_away(name):
    office = OFFICES[name]
    assert office.explanation in sheet(office, True) and office.explanation not in sheet(office, False)
    assert office.build().events == office.build().events
    pressed = Counter((event["metadata"].get("target") or {}).get("label") for event in office.build().events)
    for steps in office.jobs.values():
        for step in steps:
            assert not step.button or pressed[step.button] >= 4  # every rule can be seen several times
