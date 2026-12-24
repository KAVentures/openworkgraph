"""The first-day briefing, on invented work it was not tuned on: a support desk with names, chat and German windows."""
import dataclasses
import itertools
import json
import random
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from evals.job_handover.office import PROPERTY
from evals.job_handover.wholesale import WHOLESALE
from mcp_server.work_briefing import drafts_for, matching_draft
from server import work_briefing as briefing

NAMES = ("Anna Berg", "Tom Fischer", "Lea Kurz", "Jonas Wolf", "Mia Lang", "Paul Roth", "Ida Sommer")
NOW = datetime(2026, 12, 23, 17, tzinfo=timezone.utc)


def _support_desk(seed, noise=0.25, days=16):
    rng, events, counts = random.Random(seed), [], {"ticket": 0, "refund": 0}

    def look(at, app, title, seconds, label=None, host=None, kind="browser_click"):
        base = {"session_id": f"day-{at.date()}", "app": app, "window_title": title, "device_id": "desk", "actor_id": ""}
        events.append({**base, "event_id": f"e{len(events)}", "observed_at": at.isoformat(), "source": "desktop",
                       "event_type": "focus_span", "duration_seconds": seconds, "metadata": {}})
        if label:
            events.append({**base, "event_id": f"e{len(events)}", "source": "browser_extension", "event_type": kind,
                           "observed_at": (at + timedelta(seconds=seconds * 0.7)).isoformat(), "duration_seconds": 0,
                           "metadata": {"page": {"hostname": host, "title": title}, "target": {"label": label}}})
        return at + timedelta(seconds=seconds + rng.randint(1, 6))

    def distraction(at):
        if rng.random() >= noise:
            return at
        app, title = rng.choice((("Slack", "team-chat - Slack"), ("WhatsApp", "Familie Geheim"), ("Finder", "Downloads"),
                                 ("Google Chrome", "Wetter - wetter.de")))
        return look(at, app, title, rng.randint(5, 60))

    for back in range(days, -1, -1):
        day = NOW - timedelta(days=back)
        if day.weekday() >= 5:
            continue
        at = day.replace(hour=8, minute=rng.randint(0, 40))
        for _ in range(rng.randint(3, 6)):
            counts["ticket"] += 1
            who = rng.choice(NAMES)
            ticket = f"Ticket #{rng.randint(10000, 99999)} {who} - Zendesk"
            at = distraction(look(at, "Google Chrome", ticket, rng.randint(30, 200), "Ticket öffnen", "acme.zendesk.com"))
            at = look(at, "KundenVerwaltung", f"Kunde {who} – KundenVerwaltung", rng.randint(20, 120))
            if rng.random() < 0.3:
                counts["refund"] += 1
                at = look(at, "Google Chrome", "Erstattung - Stripe", 45, "Erstatten", "dashboard.stripe.com", "browser_submit")
            at = look(distraction(at), "Google Chrome", ticket, rng.randint(60, 300), "Antwort senden", "acme.zendesk.com",
                      "browser_submit")
            at = distraction(distraction(at)) + timedelta(minutes=rng.choice((0, 1, 2, 12, 20)))
        if rng.random() < 0.6:
            who = rng.choice(NAMES)
            at = look(at, "Microsoft Word", f"Angebot {who}.docx - Word", rng.randint(300, 900))
            look(at, "Microsoft Outlook", f"Angebot für {who} - Outlook", rng.randint(60, 200))
    return sorted(events, key=lambda event: event["observed_at"]), counts


@pytest.fixture
def brief(monkeypatch):
    def run(events):
        monkeypatch.setattr(briefing, "_load", lambda **_: events)
        return briefing.work_briefing()
    return run


@pytest.mark.parametrize("seed, noise", [(1, 0.25), (4, 0.25), (5, 0.25), (6, 0.25), (7, 0), (8, 0.6)])
def test_jobs_are_described_without_the_details_of_one_case(brief, seed, noise):
    events, counts = _support_desk(seed, noise)
    result = brief(events)
    ticket, *others = result["jobs"]
    assert [step["step"] for step in ticket["steps"]] == [
        "Ticket #… - Zendesk → “Ticket öffnen”", "Kunde … – KundenVerwaltung", "Ticket #… - Zendesk → “Antwort senden”"]
    assert [bool(step.get("changes_something")) for step in ticket["steps"]] == [False, False, True]
    assert ticket["times_seen"] == counts["ticket"]
    assert [[step["step"] for step in offer["steps"]] for offer in others] in (
        [], [["Angebot … - Word", "Angebot für … - Outlook"]])
    # The exception is found in every history, first in the list, with its exact count.
    refund = ticket["sometimes"][0]
    assert (refund["step"], refund["runs"], refund["changes_something"]) == (
        "Erstattung - Stripe → “Erstatten”", counts["refund"], True)
    assert "Erstattung" in ticket["ask_the_person"][0]
    # No customer is part of a job, a private chat is nowhere, and ordinary tickets are no one-off work.
    text = json.dumps(result, ensure_ascii=False)
    jobs = json.dumps(result["jobs"], ensure_ascii=False)
    assert "Geheim" not in text and not [name for name in NAMES if name.split()[1] in jobs]
    assert not [item for item in result["recent_one_off_work"] if "Ticket" in item["title"]]


def test_a_habit_has_its_count(brief):
    ticket = brief(_support_desk(5)[0])["jobs"][0]
    habit = ticket["likely_rules"][0]
    assert "Kunde …" in habit["rule"] and habit["held_in_runs"] / habit["of_runs"] >= 0.9


def test_too_little_work_says_so_and_guesses_nothing(brief):
    for events in ([], _support_desk(5, days=0)[0]):
        result = brief(events)
        assert (result["status"], result["jobs"]) == ("too_early", []) and "ask the person" in result["what_is_missing"]


def test_an_answer_from_the_person_replaces_the_draft(monkeypatch):
    from server import workflow_evidence_routes as routes
    from shared import history_policy
    monkeypatch.setattr(routes, "work_briefing", lambda **_: {"jobs": [{"draft_id": "job-a"}, {"draft_id": "job-b"}]})
    monkeypatch.setattr(routes._knowledge, "list", lambda _owner, key, _limit: {
        "workflows": [{"title": "Tickets"}] if key == "job-a" else []})
    monkeypatch.setattr(history_policy, "retention_for_kind", lambda _kind: {"mode": "days"})
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: {"mode": "all_saved"})
    result = routes.get_work_briefing()
    assert result["jobs"] == [{"draft_id": "job-b"}]
    assert result["already_reviewed"] == [{"workflow_id": "job-a", "title": "Tickets"}] and result["setup"]["complete"]
    monkeypatch.setattr(history_policy, "retention_for_kind", lambda _kind: {"mode": "ephemeral"})
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: {"mode": "off"})
    assert len(routes.get_work_briefing()["setup"]["the_person_can_change"]) == 2


def test_a_goal_gets_only_the_draft_that_fits(brief):
    jobs = brief(_support_desk(1)[0])["jobs"]

    def get(_path, _params):
        return {"jobs": jobs}
    assert matching_draft(get, "Answer the open ticket")["draft_id"] == jobs[0]["draft_id"]
    assert matching_draft(get, "Angebot schreiben")["draft_id"] == jobs[1]["draft_id"]
    assert matching_draft(get, "Book a flight to Rome") is None

    def broken(*_):
        raise RuntimeError("down")
    assert matching_draft(broken, "Answer the open ticket") is None


@pytest.mark.parametrize("seed", [PROPERTY.seed, 1, 2, 3, 4, 5])
def test_whole_jobs_are_found_with_their_exceptions(brief, seed):
    office = dataclasses.replace(PROPERTY, seed=seed)
    events = office.build().events
    jobs = brief(events)["jobs"]

    def place(step):
        """Which place of the invented office a step names: the fixed words of its window, and its button."""
        window, _, button = step.partition(" → ")
        return [key for key, (_app, title, label, _site) in office.places.items() if label == button.strip("“”")
                and all(part.split(".docx")[0].strip() in window for part in re.split(r"\{\w+\}", title))]

    # Whole, also when the last step follows the one that sends something, and nothing that is no job.
    drafted = {tuple(key for step in job["steps"] for key in place(step["step"])): job for job in jobs}
    assert set(drafted) == {job.steps for name, job in office.jobs.items() if name != "new_contractor"}
    visits = Counter(title for title, _group in itertools.groupby(event["window_title"] for event in events))
    for job in office.jobs.values():
        sometimes = [place(step["step"]) for step in drafted.get(job.steps, {}).get("sometimes", [])]
        assert [] not in sometimes  # every one can be recognised
        if job.exception and visits[office.places[job.exception][1]] >= 5:  # a rarer name could be one case's detail
            assert [job.exception] in sometimes


def test_a_request_in_other_words_still_shows_the_persons_jobs(brief):
    jobs = brief(PROPERTY.build().events)["jobs"]

    def ask(goal):
        found = drafts_for(lambda _path, _params: {"jobs": jobs}, goal)
        return found.get("drafted_procedure", {}).get("name"), found["other_jobs_seen"]

    name, others = ask("Accounts say the bill from Oakline Plumbing still has to be posted")
    assert name is None and len(others["jobs"]) == len(jobs) and "say so" in others["means"]
    name, others = ask("Tenant Petra Holm sent a new repair request. Please handle the request.")
    assert name == "New visit" and len(others["jobs"]) == len(jobs) - 1
    # "New" and "order" are in many requests; one such word does not make a job fit.
    assert ask("Please order new smoke alarms")[0] is None
    assert drafts_for(lambda _path, _params: {"jobs": []}, "Post the invoice") == {}


@pytest.mark.parametrize("seed", [WHOLESALE.seed, 2, 3, 4, 5, 6])
def test_two_sends_in_one_job_and_two_jobs_in_the_same_programs(brief, seed):
    """Taking an order saves it and then confirms it: grouping cuts it in two, and the first piece looked like two jobs
    at once. Changing prices uses the same programs as taking an order, and was filed under it."""
    office = dataclasses.replace(WHOLESALE, seed=seed)
    events = office.build().events
    done = Counter((event["metadata"].get("target") or {}).get("label") for event in events)
    jobs = brief(events)["jobs"]
    assert [job["times_seen"] for job in jobs] == sorted((job["times_seen"] for job in jobs), reverse=True)

    def buttons(job):
        return [step["step"].split(" → ")[-1].strip("“”") for step in job["steps"]]

    order = [job for job in jobs if "Save order" in buttons(job)]
    prices = [job for job in jobs if "Publish prices" in buttons(job)]
    refund = [job for job in jobs if "Send credit note" in buttons(job)]
    assert (len(order), len(refund)) == (1, 1)
    # Six times in four weeks is little: with some schedules it is missing or lacks its first step, but it is never double.
    assert len(prices) == 1 if seed == WHOLESALE.seed else len(prices) <= 1
    assert buttons(order[0])[1:] == ["Open account", "Stock on hand.xlsx - Excel", "Save order", "Send confirmation"]
    assert [item["step"].split(" → ")[-1] for item in order[0]["sometimes"]] == ["“Request release”"]
    assert buttons(refund[0]) == ["Open return", "Download note", "Send credit note", "Close return"]
    assert [item["step"].split(" → ")[-1] for item in refund[0]["sometimes"]] == ["“Ask for approval”"]
    for job in prices:
        assert buttons(job)[-3:] == ["Purchase prices.xlsx - Excel", "Margins.xlsx - Excel", "Publish prices"]
        assert job["times_seen"] <= done["Publish prices"]


def _as_two_sensors_see_it(events, suffix):
    """The desktop reads the browser's window title, the extension the page's own."""
    return [{**event, "window_title": event["window_title"] + suffix}
            if event["event_type"] == "focus_span" and event["app"] == "Google Chrome" else event for event in events]


def test_a_browser_window_and_its_page_are_one_step(brief):
    events = WHOLESALE.build().events
    assert any(event["app"] == "Google Chrome" and event["event_type"] == "focus_span" for event in events)

    def seen(recorded):
        return [(job["times_seen"], [step["step"] for step in job["steps"]]) for job in brief(recorded)["jobs"]]

    assert seen(_as_two_sensors_see_it(events, " - Google Chrome")) == seen(events) != []


def test_reading_one_page_again_and_again_is_no_job(brief):
    start = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    events = []
    for n in range(40):
        at = start + timedelta(days=n % 8, minutes=25 * (n // 8))
        for offset, kind, source, title in ((0, "focus_span", "desktop", "Long chat - Google Chrome"),
                                            (1, "browser_navigation", "browser_extension", "Long chat")):
            events.append({
                "event_id": f"page-{len(events)}", "observed_at": (at + timedelta(seconds=offset)).isoformat(), "device_id": "d",
                "sensor_id": source, "source": source, "session_id": f"s{n % 8}", "app": "Google Chrome", "window_title": title,
                "event_type": kind, "duration_seconds": 60 if kind == "focus_span" else 0,
                "metadata": {"source": source, "page": {"origin": "https://chat.example", "hostname": "chat.example", "pathname": "/",
                                                        "title": title}} if source != "desktop" else {"source": source}})
    assert brief(events)["jobs"] == []


@pytest.mark.parametrize(("window", "page"), [
    ("Post - SAP - Google Chrome", "Post - SAP"), ("Post - SAP - Google Chrome - Anna", "Post - SAP"),
    ("(3) Song - YouTube - Google Chrome", "Song - YouTube"), ("Orders — Mozilla Firefox", "Orders"),
    ("Mail - Personal - Microsoft\u200b Edge", "Mail"), ("Orders and 3 more pages - Work - Microsoft\u200b Edge", "Orders"),
    ("Mail - PERSON_C93A05 - Outlook and 2 more pages - Work - PERSON_A2CC6C", "Mail - PERSON_C93A05 - Outlook"),
    ("Mail - PERSON_C93A05", "Mail - PERSON_C93A05"),
    ("Orders", "Orders"), ("Tips for Google Chrome", "Tips for Google Chrome"), ("How to - Safari - Apple Support", "How to - Safari - Apple Support"),
    ("Rice and 3 more recipes - Google Chrome", "Rice and 3 more recipes"), ("", ""),
])
def test_page_title(window, page):
    from shared.core.browser_utils import page_title

    assert page_title(window) == page
