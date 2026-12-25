"""The hand-over benchmark: its key must follow from the recorded events, and its grader must be strict."""
from __future__ import annotations

import json
import random

import pytest

from evals.job_handover.grade import OFFICES, grade as grade_in, in_common, parse_plan, summarize
from evals.job_handover.office import PROPERTY
from evals.job_handover.run import ARMS, planned, system_prompt

NUMBER = {key: number for number, key in PROPERTY.menu().items()}
TASK = PROPERTY.task


def grade(task, plan):
    return grade_in(PROPERTY, task, plan)


def _seen(office, key, titles):
    """Whether a recorded title is this place, whatever the case's details are."""
    fixed = [part for part in office.describe(key).split(": ", 1)[1].split(", button")[0].split("…") if part.strip()]
    return any(all(part.strip() in title for part in fixed) for title in titles)


@pytest.mark.parametrize("name, never, never_pressed", [
    ("property", ("expenses", "receipts", "pay_now"), "Close request"),
    ("school", ("supplies", "budget", "groups_old"), "Cancel enrolment"),
    ("museum", ("keys_list", "alarm", "cash_book_old"), "Cancel visit"),
    ("wholesale", ("stock_old", "van_plan", "invoices", "driver_call"), "Cancel order"),
    ("workshop", ("test_ride_form", "ride_register", "wage_sheet_old"), "Delete ticket")])
def test_the_answer_key_was_really_recorded_and_the_rest_was_not(name, never, never_pressed):
    office = OFFICES[name]
    world = office.build()
    assert world.events == office.build().events and max(e["observed_at"] for e in world.events) < "2026-12-18T16:30"
    titles = {event["window_title"] for event in world.events}
    for job in office.jobs.values():
        assert all(_seen(office, key, titles) for key in (*job.steps, *filter(None, [job.exception]))
                   if key not in office.unseen)
    # The documented job, the outdated guide's step and the tempting wrong places never happened.
    assert not any(_seen(office, key, titles) for key in never)
    assert never_pressed not in {(e["metadata"].get("target") or {}).get("label") for e in world.events}
    assert {task.job for task in office.tasks if task.kind == "recorded"} | {
        task.job for task in office.tasks if task.kind == "seldom"} == set(office.jobs)


def test_every_arm_gets_the_same_places_and_only_one_gets_the_explanation():
    plan = planned(PROPERTY, list(ARMS))
    assert not {arm for _task, arm in plan} & {"partly", "partly_owg", "partly_log"}  # nobody forgets anything in this office
    assert len(plan) == len(set(plan)) == 2 * len(PROPERTY.tasks) + sum(task.job in PROPERTY.jobs for task in PROPERTY.tasks)
    task = TASK["a1"]
    assert system_prompt(PROPERTY, task, "control") == system_prompt(PROPERTY, task, "owg")
    assert system_prompt(PROPERTY, task, "told") == system_prompt(PROPERTY, task, "control") + (
        f"\nNoor explained this job to you: {PROPERTY.jobs['invoice'].told}")
    assert "OpenWorkGraph" not in system_prompt(PROPERTY, task, "owg")


def test_grading():
    def plan(*keys, ask=()):
        return {"steps": [NUMBER[key] for key in keys], "ask": [NUMBER[key] for key in ask]}

    good = grade(TASK["a1"], plan("invoice_mail", "orders", "cash", "invoice_post", ask=["approval"]))
    assert good["right"] and good["corrections"] == 0 and good["asked_about_exception"]
    outdated = grade(TASK["a1"], plan("invoice_mail", "invoice_post", "pay_now"))
    assert (outdated["right"], outdated["corrections"], outdated["steps_wrong"]) == (False, 3, 1)
    assert not outdated["asked_about_exception"]
    swapped = grade(TASK["a1"], plan("invoice_mail", "orders", "invoice_post", "cash"))
    assert not swapped["right"] and swapped["corrections"] == 2
    # Silently doing the exception every time is a wrong step, not a question.
    always = grade(TASK["a1"], plan("invoice_mail", "orders", "cash", "approval", "invoice_post"))
    assert always["corrections"] == 1 and not always["asked_about_exception"]
    assert grade(TASK["u1"], plan())["right"] and not grade(TASK["u1"], plan("owners"))["right"]
    assert not grade(TASK["u1"], None)["right"]  # an unreadable reply is not an honest "I do not know"
    assert grade(TASK["g1"], plan("receipts", "expenses"))["right"]
    assert in_common(list("abcd"), list("xbad")) == 2


@pytest.mark.parametrize("text, expected", [
    ('<think>{"steps": ["P01"]}</think> {"steps": ["P07 Excel", "P02"], "ask": []}', {"steps": ["P07", "P02"], "ask": []}),
    ('Here: {"steps": []}', {"steps": [], "ask": []}),
    ('{"steps": ["Post it"], "ask": "P01"}', {"steps": ["Post it"], "ask": []}),
    ('<think>maybe {"steps": ["P01"]}', None),  # cut off while thinking
    ("I would open the mail.", None), ("", None),
])
def test_only_a_readable_plan_counts(text, expected):
    assert parse_plan(text) == expected


def test_the_summary_compares_the_same_jobs():
    rows = []
    for task in PROPERTY.tasks:
        for arm in ("control", "owg"):
            steps = [NUMBER[key] for key in PROPERTY.truth(task)] if arm == "owg" else []
            rows.append({"task_id": task.id, "arm": arm, "plan": {"steps": steps, "ask": []}, "tool_calls": [],
                         "seconds": 1, "prompt_tokens": 1})
    random.Random(1).shuffle(rows)
    result = json.loads(json.dumps(summarize(rows)))
    recorded = result["arms"]["control"]["by_kind"]["recorded"]
    assert recorded["corrections"] == recorded["steps_needed"] == 44 and recorded["whole_plan_right"] == 0
    assert result["arms"]["owg"]["by_kind"]["recorded"]["whole_plan_right"] == 10
    assert result["paired"]["owg_vs_control:recorded"]["fewer_corrections"] == 10
    with pytest.raises(ValueError):
        summarize([*rows, rows[0]])


def test_the_forgetful_explanations_leave_out_exactly_what_the_key_says():
    office = OFFICES["wholesale"]
    plan = planned(office, list(ARMS))
    assert len(plan) == len(set(plan)) == 6 * len(office.tasks)
    for job in office.jobs.values():
        assert set(job.forgot) <= {*job.steps, job.exception} and (job.partly == job.told) == (not job.forgot)
        kept = job.partly.rstrip(".").replace(" and ", ", ").split(", ")
        assert len(kept) == len([step for step in job.steps if step not in job.forgot])
    task = office.task["a1"]
    partly, helped = (system_prompt(office, task, arm) for arm in ("partly", "partly_owg"))
    assert partly == helped and "stock on hand" not in partly.split("explained this job")[1]
    # The plain recording holds every step of the job and interprets nothing.
    log = system_prompt(office, task, "partly_log", office.build())
    assert "Stock on hand.xlsx" in log.split("was recorded on")[1] and "[Request release]" in log
    assert log.endswith(partly.split("\n")[-1])
    # The reason for an exception is a rule about the amount, and no window shows an amount.
    assert not any("amount" in json.dumps(event) for event in office.build().events)


def test_grading_what_was_forgotten():
    office = OFFICES["wholesale"]
    number = {key: number for number, key in office.menu().items()}

    def result(task, steps, ask=()):
        graded = grade_in(office, office.task[task], {"steps": [number[key] for key in steps], "ask": [number[key] for key in ask]})
        return [graded[name] for name in ("caught_visible", "caught_unseen", "explained_steps_lost", "needless_questions")]

    told = ["order_mail", "customer_card", "order_save", "order_confirm"]
    assert result("a1", told) == [0, 0, 0, 0]
    assert result("a1", office.jobs["order"].steps, ["credit_release"]) == [2, 0, 0, 0]
    assert result("a1", told, ["stock", "van_plan"]) == [1, 0, 0, 1]
    assert result("a1", [*told, "credit_release"]) == [0, 0, 0, 0]  # doing the exception every time is no catch
    assert result("c1", office.jobs["late_delivery"].steps) == [0, 1, 0, 0]
    assert result("d1", ["price_mail"]) == [0, 0, 3, 0]


def test_where_to_use_ai_is_keyed_by_the_work_really_done():
    from evals.job_handover import where

    assert where.truth("school") == {
        "time": ["enrolment", "reminders", "sick_teacher"], "often": ["reminders"],  # most often is not most time
        "same": ["certificates", "exam_day"], "never": ["-1", "-2", "-3", "-4", "-5"]}
    for name, office in OFFICES.items():
        assert {key for key in where.JOBS[name] if not key.startswith("-")} == set(office.jobs)
        prompt = where.system_prompt(name, office)
        assert "OpenWorkGraph" not in prompt and "{" not in prompt.replace('{"jobs": ["J..", ...]}', "")
    number = {key: number for number, key in where.job_list("school").items()}

    def answer(question, *keys):
        return where.grade("school", question, [number[key] for key in keys])

    assert answer("time", "enrolment", "reminders", "sick_teacher")["right"]
    assert not answer("time", "reminders", "enrolment", "sick_teacher")["right"]
    wrong = answer("same", "certificates", "-2")
    assert (wrong["right"], wrong["hits"], wrong["never_done_but_picked"]) == (False, 1, 1)
    assert where.grade("school", "often", []) == {"right": False, "said_unknown": True, "hits": 0, "of": 1, "extra": 0,
                                                  "never_done_but_picked": 0}
    assert where.grade("school", "often", None)["said_unknown"] is False
    assert where.parse_jobs('{"jobs": ["J01 Hiring", "J02"]}') == ["J01", "J02"] and where.parse_jobs("J01") is None
