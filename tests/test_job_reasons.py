"""When an occasional step is needed: found only if the recording really shows it."""
from __future__ import annotations

import random
from datetime import date, timedelta

import pytest

import server.work_briefing as briefing
from evals.reasons.office import OFFICES
from mcp_server.work_briefing import in_words
from server.job_reasons import explain, names_in

STEP, EXTRA = ("desk", "Case … - Desk", "Save"), ("desk", "Check - Desk", "Run check")
NAMES = ("Oak Farm", "Pine Hall", "Birch Co", "Elm House", "Fir Lodge", "Ash Bank", "Yew Tree")


def _explained(needs, seed=1, count=40, title="Case {n} {name} - Desk", seen=None):
    rng, runs, sequences = random.Random(seed), [], []
    for number in range(count):
        name, day = rng.choice(NAMES), date(2026, 11, 23) + timedelta(days=number // 10 * 7 + number // 2 % 5)
        raw = title.format(n=number, name=name)
        runs.append({"visits": [{"surface": "desk", "raw": raw, "title": STEP[1], "stamp": number * 3600.0}], "day": day.isoformat()})
        sequences.append([STEP, EXTRA] if needs(name, day, rng) else [STEP])
    return explain(runs, sequences, [EXTRA], [], lambda _visit: STEP, seen or {}, str).get(EXTRA)


def test_a_rule_that_shows_is_found():
    few = _explained(lambda name, _day, _rng: name in {"Oak Farm", "Elm House"})
    assert few["when"] == "Always for the same few: “Elm House”, “Oak Farm”." and few["found_in_recording"]
    assert _explained(lambda _name, day, _rng: day.weekday() == 1)["when"] == "On Tuesday."


def test_no_reason_is_made_up():
    for seed in range(60):
        found = _explained(lambda _name, _day, rng: rng.random() < 0.35, seed)
        assert found is None or not found["found_in_recording"], (seed, found)


def test_what_a_title_says_about_one_case():
    assert names_in("Ticket 5231 Harbour Clinic (Urgent) - Desk", "Ticket … - Desk") == {"Harbour Clinic", "Urgent"}
    assert names_in("Rates 2026.xlsx - Excel", "Rates … - Excel") == set()


@pytest.fixture(scope="module")
def drafts():
    """The briefing's jobs per invented office, read straight from its events."""
    found, original = {}, briefing._load
    try:
        for name, office in OFFICES.items():
            events = office.build().events
            briefing._load = lambda events=events, **_kwargs: events
            found[name] = briefing.work_briefing()["jobs"]
    finally:
        briefing._load = original
    return found


def _when(jobs, button):
    return next(item for job in jobs for item in job["sometimes"] if f"“{button}”" in item["step"])


def test_rules_in_whole_offices(drafts):
    assert "Alpine Tours" in _when(drafts["travel"], "Check visa")["when"]
    assert "not been seen before" in _when(drafts["travel"], "Run credit check")["when"]
    assert "“Gold”" in _when(drafts["travel"], "Request waiver")["when"]
    assert _when(drafts["travel"], "Ask for approval")["found_in_recording"] is False
    assert _when(drafts["service"], "Book courier")["when"] == "On Thursday."


def test_what_is_looked_up_too_late_and_what_waits(drafts):
    late = _when(drafts["service"], "Change order")
    assert "came only after" in late["when"] and late["explains_runs"] == late["runs"] == 10
    parts = next(job for job in drafts["service"] if job.get("order_varies"))
    assert parts["order_varies"][0]["runs"] == 10 and parts["times_seen"] == 40
    quote = next(job for job in drafts["service"] if job.get("continues_on_a_later_day"))
    assert quote["continues_on_a_later_day"][0]["typical_days"] == 2.0


def test_two_jobs_in_one_group_are_both_drafted(drafts):
    assert any("Send reminders" in job["steps"][-1]["step"] and job["times_seen"] == 20 for job in drafts["travel"])


def test_two_buttons_on_one_page_are_two_steps(drafts):
    crew = next(job for job in drafts["theatre"] if "Submit hours" in job["steps"][-1]["step"])
    assert ["Upload hours" in step["step"] for step in crew["steps"]] == [False, True, False]


def test_a_word_in_brackets_does_not_split_a_job(drafts):
    assert sum("Open order" in step["step"] for job in drafts["theatre"] for step in job["steps"]) == 1
    assert "“Accessible”" in _when(drafts["theatre"], "Reserve places")["when"]


def test_the_reason_is_in_what_an_ai_reads_first(drafts):
    told = {name: " ".join(map(in_words, jobs)) for name, jobs in drafts.items()}
    assert "(24 of 55; seen when a title of the case says “Urgent”)" in told["service"]
    assert "Client Nomad Club" not in told["travel"] and "“Nomad Club”" in told["travel"]
    assert "came about 2 days after" in told["service"]
    # A step without a reason in the recording gets none, and a step done too late is mentioned once.
    assert "press “Ask for approval” (5 of 19). Ask" in told["travel"]
    assert told["theatre"].count("came only after") == 1
