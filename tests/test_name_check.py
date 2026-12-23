"""Replies say when the named thing is not recorded, or only in messages, and claim nothing beyond that."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from gateway.name_check import ascii_part, name_check, named_words
from test_mcp_empty_scope_widens import compact, owg  # noqa: F401
from test_public_plugin_oauth import _insert_personal_events, public_client, rpc  # noqa: F401

INVITE = {"event_id": "invite", "observed_at": "2026-12-15T11:00:00+00:00", "app": "Outlook",
          "event_type": "app_focus", "window_title": "Invitation: Ardmore quay launch - Outlook"}


@pytest.mark.parametrize("question, words, each", [
    ("Which file did I prepare for the Ardmore quay launch?", ["ardmore"], True),
    ("Which file did I use for ticket INC-1234 on 9 December 2026?", ["inc-1234"], True),
    ("ardmore quay launch", ["ardmore", "quay", "launch"], False),
    ("Ardmore", ["ardmore"], False),
    ("What did I do on Monday?", [], True),
    ("Continue the PR", [], False),
    ("please help me to tidy the shared folder today", [], False),
])
def test_only_words_that_name_something_are_checked(question, words, each):
    assert named_words(question)[0] == words
    assert not words or named_words(question)[1] is each


def _rows(*pairs):
    return [({"app": app}, title) for app, title in pairs]


@pytest.mark.parametrize("rows, result", [
    ([], "not_found"),
    (_rows(("Outlook", "Invitation: Ardmore - Outlook")), "only_in_message_titles"),
    (_rows(("Google Chrome", "Ardmore launch - Google Calendar")), "only_in_message_titles"),
    (_rows(("Outlook", "Ardmore plan.docx - Outlook")), None),  # an attachment is a file
    (_rows(("Outlook", "Re: Ardmore - Outlook"), ("Word", "Ardmore plan.docx - Word")), None),
    (_rows(("Outlook", "Re: Ardmore - Outlook"), ("Word", "PROJECT_AB12 - Word")), None),  # maybe a hidden name
    (None, None),  # not every match was read
])
def test_what_is_said_about_a_name(rows, result):
    check = name_check({"ardmore": rows}, searched="the current recording")
    assert (check is None) if result is None else check[result] == ["ardmore"]
    assert check is None or "the current recording" in check["means"]


def test_a_phrase_is_reported_only_when_all_its_words_agree():
    found = _rows(("Word", "Supplier list.docx - Word"))
    assert name_check({"supplier": found, "audit": []}, searched="x", each=False) is None
    assert name_check({"supplier": [], "audit": []}, searched="x", each=False)["not_found"] == ["supplier", "audit"]


def test_letters_the_database_does_not_fold_are_left_out_of_the_lookup():
    assert ascii_part("örebro") == "rebro" and ascii_part("åäö") == ""


def test_local_replies_start_with_the_check(owg):  # noqa: F811
    owg["rows"].insert(0, INVITE)
    goal = compact.get_goal_context("Which file did I prepare for the Ardmore quay launch?")
    assert next(iter(goal)) == "name_check" and goal["name_check"]["only_in_message_titles"] == ["ardmore"]
    assert "invite" in {e["event_id"] for x in goal["examples"] for e in x["events"]}  # still shown
    for reply in (compact.get_goal_context("Which file did I use for the Pellworth tender?"),
                  compact.search_work("Pellworth"), compact.get_workflow_trace(query="Pellworth")):
        assert reply["name_check"]["not_found"] == ["pellworth"]
        assert "does not show it did not happen" in reply["name_check"]["means"]
    assert compact.search_work("Ardmore")["name_check"]["only_in_message_titles"] == ["ardmore"]


def test_a_file_only_in_earlier_shared_history_is_not_reported_missing(owg):  # noqa: F811
    assert "name_check" not in compact.get_goal_context("Which budget sheet did I use for Kestrel?")
    owg["grant"] = {"mode": "off"}
    assert compact.get_goal_context("Which budget sheet did I use for Kestrel?")["name_check"]["not_found"] == ["kestrel"]


def test_a_narrowed_search_makes_no_claim(owg):  # noqa: F811
    assert "name_check" not in compact.search_work("Pellworth", app_name="Word")
    assert "name_check" not in compact.search_work("Pellworth", seen_event_ids=["x"])


def _hosted(client, mint, tool, **arguments):
    reply = rpc(client, mint(), "tools/call", {"name": tool, "arguments": arguments})
    assert reply.status_code == 200, reply.text
    return reply.json()["result"]["structuredContent"]


def test_hosted_replies_use_only_what_the_caller_may_see(public_client):  # noqa: F811
    client, mint = public_client
    now = datetime.now(UTC) - timedelta(hours=1)
    titles = [("Outlook", "Invitation: launch of new harbour site - Outlook"), ("Contacts", "Zyxwander"),
              ("Word", "Quarterly budget overview.docx - Word")]
    _insert_personal_events([
        {"event_id": f"e{n}", "observed_at": (now + timedelta(minutes=n)).isoformat(), "session_id": "s", "app": app,
         "window_title": title, "source": "desktop", "event_type": "app_focus", "metadata": {}}
        for n, (app, title) in enumerate(titles)])
    only = _hosted(client, mint, "get_goal_context", goal="harbour launch")
    assert only["name_check"]["only_in_message_titles"] == ["harbour", "launch"]
    assert "name_check" not in _hosted(client, mint, "get_goal_context", goal="quarterly budget")
    # A recorded name that redaction hides must look exactly like one that was never recorded.
    checks = []
    for name in ("Zyxwander", "Qwertander"):
        goal = _hosted(client, mint, "get_goal_context", goal=f"Which file did I use for {name}?")["name_check"]
        search = _hosted(client, mint, "search_work", query=name)["name_check"]
        checks.append([{**part, "not_found": len(part["not_found"]), "means": part["means"].lower().count("some names")}
                       for part in (goal, search)])
    assert checks[0] == checks[1] and checks[0][0]["not_found"] == 1


def test_hosted_tools_accept_days_in_words(public_client):  # noqa: F811
    client, mint = public_client
    now = datetime.now(UTC)
    _insert_personal_events([{
        "event_id": "yesterday", "observed_at": (now - timedelta(days=1)).isoformat(), "session_id": "s", "app": "Word",
        "window_title": "Quarterly budget overview.docx - Word", "source": "desktop", "event_type": "app_focus",
        "metadata": {}}])
    trace = _hosted(client, mint, "get_workflow_trace", since="yesterday", until="yesterday")
    assert [row["event_id"] for row in trace["rows"]] == ["yesterday"]
    assert _hosted(client, mint, "search_work", query="budget", since="yesterday", until="yesterday")["returned"] == 1
    assert _hosted(client, mint, "get_goal_context", goal="quarterly budget", since="today")["status"] != "possible_matches"
