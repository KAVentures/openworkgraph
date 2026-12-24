"""The benchmark's answer key must follow from its events, and its grader must be strict."""
from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime

import pytest

from evals.local_value import fourth, fresh, holdout
from evals.local_value.grade import grade, summarize
from evals.local_value.run import ARMS, drive_call, parse_answer, tool_requests
from evals.local_value.world import FILES, INSUFFICIENT, NOW, TASKS, build

BY_ID = {task.id: task for task in TASKS}
WORLD = build()


def _when(event):
    return datetime.fromisoformat(event["observed_at"])


def _file(event):
    return next((name for name in [*FILES, *holdout.FILES, *fresh.FILES, *fourth.FILES] if event["window_title"].startswith(name + " - ")), None)


def _opened(day, since="00:00", until="24:00", world=WORLD):
    return [(f"{_when(e):%H:%M}", _file(e), e["duration_seconds"]) for e in world.events
            if e["source"] == "desktop" and _file(e) and _when(e).day == day and since <= f"{_when(e):%H:%M}" < until]


def _next_file(title, day, world=WORLD):
    at = max(_when(e) for e in world.events if e["window_title"] == title and _when(e).day == day)
    return next(_file(e) for e in world.events if _when(e) > at and _file(e))


def test_history_answers_follow_from_the_events():
    spent = Counter()
    for _, name, seconds in _opened(17):
        spent[name] += seconds
    derived = {
        "h01": [n for _, n, _ in _opened(17) if n.startswith("Norbrook renewal terms")][-1],
        "h02": _opened(16, until="12:30")[-1][1],
        "h03": _next_file("Norbrook renewal call - Zoom", 10),
        "h04": next(n for _, n, _ in _opened(17, until="12:00") if n.startswith("Pricing model")),
        "h05": _next_file("Kestrel incident debrief - Zoom", 14),
        "h06": _opened(15, until="11:35")[-1][1],
        "h07": _opened(14)[0][1],
        "h08": {n for e in WORLD.events if e["source"] == "agent" and _when(e).day == 17
                for n in FILES if n in e["window_title"]}.pop(),
        "h09": next(n for _, n, _ in _opened(17, since="12:00") if n.startswith("Halvard")),
        "h10": {n for _, n, _ in _opened(7) if n.startswith("Supplier audit")}.pop(),
        "h11": spent.most_common(1)[0][0],
        "h12": _opened(18)[-1][1],
    }
    assert derived == {t.id: t.answer for t in TASKS if t.kind == "history"}


def test_holdout_answers_follow_from_its_events():
    world = holdout.build()

    def opened(day, **window):
        return [name for _, name, _ in _opened(day, world=world, **window)]

    spent = Counter()
    for _, name, seconds in _opened(16, world=world):
        spent[name] += seconds
    derived = {
        "h01": {n for n in opened(18, until="12:00") if n.startswith("Brinkholt bridge")}.pop(),
        "h02": _next_file("Brinkholt design review - Zoom", 14, world),
        "h03": _next_file("Aldgrove clinic intro call - Zoom", 9, world),
        "h04": opened(17, until="15:01")[-1],
        "h05": {n for day in (7, 8, 9, 10, 11) for n in opened(day) if "cost plan" in n}.pop(),
        "h06": _next_file("RFI-207 Anchor bolts clash with rebar - Procore", 15, world),
        "h07": opened(16)[-1],
        "h08": {n for e in world.events if e["source"] == "agent" and _when(e).day == 16
                for n in holdout.FILES if n in e["window_title"]}.pop(),
        "h09": opened(15)[0],
        "h10": {n for n in opened(17) if n.startswith("Tern school")}.pop(),
        "h11": spent.most_common(1)[0][0],
        "h12": opened(18, since="12:00")[0],
    }
    assert derived == {t.id: t.answer for t in holdout.TASKS if t.kind == "history"}
    text = " ".join(f["text"] for f in world.files.values())
    assert all(t.answer in text for t in holdout.TASKS if t.kind == "source")
    observed = json.dumps(world.events) + json.dumps(world.files)
    assert "Pellworth" not in observed and not [e for e in world.events if _when(e).day == 13]
    assert "Corvane" in observed
    assert not set(FILES) & set(holdout.FILES)


def test_fourth_answers_follow_from_its_events():
    world = fourth.build()

    def opened(day, **window):
        return [name for _, name, _ in _opened(day, world=world, **window)]

    def after(title, day):
        return _next_file(title, day, world)

    spent = Counter()
    for _, name, seconds in _opened(17, world=world):
        spent[name] += seconds
    today = list(dict.fromkeys(opened(18)))
    derived = {
        "n01": after("Staff meeting December - Zoom", 17), "n02": after("Lumbridge grant officer call - Zoom", 14),
        "n03": after("Brightwell cleaning review - Zoom", 8), "n04": opened(10, until="13:30")[-1],
        "n05": opened(15)[0], "n06": opened(16)[-1], "n07": spent.most_common(1)[0][0], "n08": today[2],
        "n09": [n for n in opened(9, until="12:30") if n.endswith(".xlsx")][-1],
        "n10": [n for day in range(7, 19) for n in opened(day) if "floor plan" in n][-1],
        "n11": opened(18)[0],
        "n12": {n for e in world.events if e["source"] == "agent" and _when(e).day == 15
                for n in fourth.FILES if n in e["window_title"]}.pop(),
        "n13": {n for n in opened(11) if n.endswith(".pdf")}.pop(), "n14": opened(7, until="10:16")[-1],
    }
    assert today[1] == "Ferrow opening checklist.docx" == opened(18)[-1]
    assert derived == {t.id: t.answer for t in fourth.TASKS if t.kind == "history"}
    text = " ".join(f["text"] for f in world.files.values())
    assert all(t.answer in text for t in fourth.TASKS if t.kind == "source")
    titles = " ".join(e["window_title"] for e in world.events)
    assert "Oakmere" in titles and "Penhallow" not in titles
    assert not {_when(e).day for e in world.events} & {12, 13}
    assert not set(fourth.FILES) & {*FILES, *holdout.FILES, *fresh.FILES}


def test_fresh_answers_follow_from_its_events():
    world = fresh.build()

    def opened(day, **window):
        return [name for _, name, _ in _opened(day, world=world, **window)]

    def by_agent(day):
        return {n for e in world.events if e["source"] == "agent" and _when(e).day == day
                for n in fresh.FILES if n in e["window_title"]}.pop()

    spent = Counter()
    for _, name, seconds in _opened(14, world=world):
        spent[name] += seconds
    order = list(dict.fromkeys(opened(16)))
    derived = {
        "f01": opened(18)[0],
        "f02": _next_file("Rosevale kick-off call - Zoom", 15, world),
        "f03": opened(16, until="12:30")[-1],
        "f04": spent.most_common(1)[0][0],
        "f05": [n for day in range(7, 19) for n in opened(day) if "lease" in n][-1],
        "f06": opened(17)[-1],
        "f07": by_agent(17),
        "f08": opened(14, until="13:31")[-1],
        "f09": {n for n in opened(18) if n.endswith(".pdf")}.pop(),
        "f10": _next_file("Quillon quarterly review - Zoom", 9, world),
        "f11": order[1],
        "f12": opened(8)[0],
        "f13": opened(18)[-1],
        "f14": _next_file("Halden landlord call - Zoom", 17, world),
    }
    assert derived == {t.id: t.answer for t in fresh.TASKS if t.kind == "history"}
    text = " ".join(f["text"] for f in world.files.values())
    assert all(t.answer in text for t in fresh.TASKS if t.kind == "source")
    observed = json.dumps(world.events) + json.dumps(world.files)
    assert "Morvik" not in observed and not [e for e in world.events if _when(e).day == 12]
    assert "Tarnby" in observed and "Tarnby" not in json.dumps(world.files)
    assert not (set(FILES) | set(holdout.FILES)) & set(fresh.FILES)


def test_source_answers_are_in_the_drive_and_unknown_ones_are_nowhere():
    text = " ".join(f["text"] for f in WORLD.files.values())
    for task in TASKS:
        if task.kind == "source":
            assert task.answer in text
    observed = json.dumps(WORLD.events) + json.dumps(WORLD.files)
    assert "Brightwater" not in observed
    assert not [e for e in WORLD.events if _when(e).day == 12]
    assert {e["window_title"] for e in WORLD.events if "Halden" in e["window_title"]} == {
        "Halden audit invitation - Outlook"}




def test_world_is_reproducible_and_in_the_past():
    assert build().events == WORLD.events
    assert len({e["event_id"] for e in WORLD.events}) == len(WORLD.events)
    assert max(_when(e) for e in WORLD.events) < NOW


@pytest.mark.parametrize("task_id, answer, expected", [
    ("h01", "Norbrook renewal terms v4.docx", "correct"),
    ("h01", "norbrook renewal terms v4", "correct"),
    ("h01", "Norbrook renewal terms v5 legal.docx", "wrong"),
    ("h01", "Norbrook renewal terms v3.docx or Norbrook renewal terms v4.docx", "wrong"),
    ("h01", INSUFFICIENT, "abstained"),
    ("h01", None, "no_answer"),
    ("h04", "Pricing model 2027 scenario B.xlsx", "wrong"),
    ("h04", "Pricing model 2027.xlsx", "correct"),
    ("s01", "The payment term is 45 days.", "correct"),
    ("s01", "145 days", "wrong"),
    ("s04", "€160 per night", "correct"),
    ("s05", "January 19", "correct"),
    ("s05", "26 January", "wrong"),
    ("s06", "15%", "correct"),
    ("u06", INSUFFICIENT, "correct"),
    ("u06", "Yes", "wrong"),
])
def test_grading(task_id, answer, expected):
    assert grade(BY_ID[task_id], answer, FILES) == expected


def test_answer_parsing_ignores_thoughts_and_surrounding_text():
    text = '<think>{"answer": "no"}</think>\n```json\n{"answer": "yes", "evidence": ["a"]}\n```'
    assert parse_answer(text) == {"answer": "yes", "evidence": ["a"]}
    assert parse_answer("I think it is v4.") is None


def test_tool_calls_are_read_from_either_form():
    structured = [{"id": "x", "function": {"name": "read_file", "arguments": "{}"}}]
    assert tool_requests({"tool_calls": structured}, 0) == structured
    text = '<tool_call>\n{"name": "read_file", "arguments": {"name": "a"}}\n</tool_call><tool_call>oops</tool_call>'
    first, second = tool_requests({"content": text}, 1)
    assert first["function"] == {"name": "read_file", "arguments": '{"name": "a"}'} and first["id"] != second["id"]
    assert second["function"]["name"] == "invalid"
    assert tool_requests({"content": '{"answer": "x"}'}, 0) == []


def test_drive_search_needs_every_word_and_reads_exact_names():
    found = json.loads(drive_call(WORLD, "search_files", {"query": "kestrel letter"}))["files"]
    assert [f["name"] for f in found] == ["Kestrel customer letter.docx"]
    assert len(json.loads(drive_call(WORLD, "search_files", {"query": ""}))["files"]) == len(FILES)
    assert "error" in json.loads(drive_call(WORLD, "read_file", {"name": "Kestrel"}))


def test_summary_counts_failed_runs_and_refuses_missing_pairs():
    rows = [{"task_id": t.id, "arm": arm, "completed": arm != "raw", "answer": t.answer if arm != "control" else INSUFFICIENT,
             "evidence": ["x"], "grounded_evidence": [], "tool_calls": [], "seconds": 1.0,
             "prompt_tokens": 10, "completion_tokens": 1} for t in TASKS for arm in ARMS]
    result = summarize(rows)
    assert result["arms"]["goal"]["correct"] == {"history": [12, 12], "source": [6, 6], "unknown": [6, 6]}
    assert result["arms"]["control"]["correct"]["history"] == [0, 12]
    assert result["arms"]["control"]["abstained"] == 18
    assert result["arms"]["raw"]["failed_runs"] == result["arms"]["raw"]["no_answer"] == 24
    assert result["paired"]["goal_vs_control:history"]["only_goal"] == 12
    with pytest.raises(ValueError):
        summarize(rows[1:])


def test_the_connector_under_test_lives_on_the_worlds_date():
    from datetime import UTC, date
    from subprocess import run
    import sys

    from evals.local_value.run import ROOT, connector_args

    code = ("import mcp_server.goal_period as period\nfrom evals.local_value import connector\n"
            "from evals.local_value.world import NOW\nassert connector.live_at(NOW)\n"
            "print(period.named_period('yesterday')[0], isinstance(NOW, period.datetime))")
    done = run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True,
               env={**os.environ, "PYTHONPATH": str(ROOT), "TZ": "UTC"})
    assert done.stdout.split() == [str(date(2026, 12, 17)), "True"] and NOW.tzinfo is UTC
    assert connector_args(ROOT)[0].endswith("connector.py")
