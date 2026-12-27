"""An AI app earns the right to do a job alone case by case, and one correction takes it back."""
import asyncio
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from mcp_server.job_freedom import add_freedom
from server import db, job_freedom as freedom
from server.workflow_evidence_routes import before_policy_router
from shared.workflow_knowledge import KnowledgeWrite

JOB = "job-invoices"


@pytest.fixture
def days(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "work.db")
    now = {"day": date(2026, 12, 1)}
    monkeypatch.setattr(freedom, "_today", lambda: now["day"].isoformat())
    freedom.keep_notes(False)  # looking again at finished work has its own tests, in test_job_notes.py
    return now


def _confirm(procedure="1. Open the mail\n2. Post the invoice", revision=0):
    freedom.knowledge.save("local", KnowledgeWrite(workflow_id=JOB, title="Post supplier invoice", procedure=procedure,
                                                   source_client="test", expected_revision=revision, user_confirmed=True))


def _report(case, result="unchanged", client="claude_code"):
    return freedom.record_result(freedom.JobResult(workflow_id=JOB, client=client, case=str(case), result=result))


def _set(alone=True, confirmed=True, client="claude_code", limits="up to 500 euros"):
    return freedom.change(freedom.FreedomChange(workflow_id=JOB, client=client, may_do_alone=alone,
                                                user_confirmed=confirmed, limits=limits))


def _earn(days, start=0, client="claude_code"):
    for number in range(freedom.NEEDED):
        state = _report(start + number, client=client)
        days["day"] += timedelta(days=1)
    return state


def _level(client="claude_code"):
    return [(item["level"], item["unchanged_in_a_row"]) for item in freedom.states(client)["jobs"]]


def test_freedom_is_earned_then_given_by_the_person_for_one_app(days):
    _confirm()
    with pytest.raises(ValueError, match="0 cases in a row"):
        _set()
    state = _earn(days)
    assert state["level"] == "ask_first" and state["may_ask_to_do_it_alone"]
    with pytest.raises(ValueError, match="Ask the person"):
        _set(confirmed=False)
    given = _set()
    assert (given["level"], given["limits"]) == ("alone", "up to 500 euros")
    assert _level("codex") == []
    with pytest.raises(ValueError):
        _set(client="codex")


@pytest.mark.parametrize("result", ["corrected", "mistake"])
def test_one_correction_takes_it_back_and_the_count_starts_again(days, result):
    _confirm()
    _earn(days)
    _set()
    # Even for a case that was fine at first.
    assert _report(0, result)["level"] == "ask_first" and _level() == [("ask_first", 0)]
    assert not _report(100)["may_ask_to_do_it_alone"]


def test_only_different_cases_the_person_accepted_count(days):
    _confirm()
    for _ in range(9):
        _report("Invoice 7")
        _report("invoice  7 ")
        days["day"] += timedelta(days=1)
    assert _level() == [("ask_first", 1)]
    _report("8", "not_reviewed")
    assert _level() == [("ask_first", 1)]
    assert _report("8")["unchanged_in_a_row"] == 2  # looked at later
    _report("9", "corrected")
    assert _report("9")["counted"] is False and _level() == [("ask_first", 0)]


def test_a_busy_single_day_is_not_enough(days):
    _confirm()
    state = [_report(number) for number in range(20)][-1]
    assert state["unchanged_in_a_row"] == 20 and not state["may_ask_to_do_it_alone"]


def test_the_steps_must_be_confirmed_and_a_change_to_them_starts_over(days):
    assert not _earn(days)["may_ask_to_do_it_alone"]
    with pytest.raises(ValueError, match="save_workflow_knowledge"):
        _set()
    _confirm()
    _set()
    _confirm("1. Post without checking", revision=1)
    state = freedom.states()["jobs"][0]
    assert state["level"] == "ask_first" and "changed" in state["why"]


def test_not_yet_is_an_answer_and_starts_the_count_again(days):
    _confirm()
    _earn(days)
    assert _set(alone=False, confirmed=False)["unchanged_in_a_row"] == 0
    assert _earn(days, start=50)["may_ask_to_do_it_alone"]


@pytest.mark.parametrize("client", ["", "local_http"])
def test_a_connection_that_apps_may_share_stays_at_ask_first(days, client):
    _confirm()
    assert not _earn(days, client=client)["may_ask_to_do_it_alone"]
    with pytest.raises(ValueError, match="which AI app"):
        _set(client=client)


def test_over_http_and_gone_with_the_job(days):
    app = FastAPI()
    app.include_router(before_policy_router)
    web = TestClient(app)
    _confirm()
    sent = {"workflow_id": JOB, "client": "codex", "case": "Rechnung Müller 42", "result": "unchanged"}
    assert web.post("/v1/job-freedom/result", json=sent).json()["unchanged_in_a_row"] == 1
    assert b"ller" not in (db.DB_PATH.read_bytes()) and web.post("/v1/job-freedom/result", json={**sent, "result": "fine"}).status_code == 422
    assert web.post("/v1/job-freedom/level", json={"workflow_id": JOB, "client": "codex", "may_do_alone": True}).status_code == 409
    assert web.post("/v1/workflow-knowledge/forget", json={"workflow_id": JOB}).status_code == 200
    assert web.get("/v1/job-freedom").json()["jobs"] == []


def test_what_is_unknown_or_unreadable_means_ask_first():
    def broken(*_):
        raise RuntimeError("down")
    for get in (broken, lambda *_: {"jobs": []}):
        jobs = [{"workflow_id": JOB}]
        add_freedom(get, "claude_code", jobs, "workflow_id")
        assert jobs[0]["freedom"]["level"] == "ask_first" and "only after they agree" in jobs[0]["freedom"]["what_it_means"]
    jobs = [{"workflow_id": JOB}]
    add_freedom(lambda _path, given: {"jobs": [{"workflow_id": JOB, "level": "alone", "limits": "x"}]}
                if given == {"client": "claude_code"} else {}, "claude_code", jobs, "workflow_id")
    assert "without showing them first" in jobs[0]["freedom"]["what_it_means"]


def test_the_local_key_alone_cannot_widen_what_ai_apps_see():
    # The guard itself, because sending a request would start the app that other tests still add to.
    from starlette.requests import Request

    from server.local_auth import create_dashboard_session, ensure_api_token
    from server.secure_app import local_capability_guard

    async def reached(_request):
        return "reached"

    def ask(method, path, authorization=""):
        return asyncio.run(local_capability_guard(Request({
            "type": "http", "method": method, "path": path, "query_string": b"", "scheme": "http",
            "server": ("127.0.0.1", 8787), "headers": [(b"host", b"127.0.0.1:8787"),
                                                       (b"authorization", authorization.encode())]}), reached))

    for method, path in (("PUT", "/v1/history-policy"), ("POST", "/v1/history/ai-access"), ("POST", "/v1/ai-context"),
                         ("POST", "/v1/job-freedom/notes")):
        assert ask(method, path).status_code == 401
        assert ask(method, path, f"Bearer {ensure_api_token()}").status_code == 403
        assert ask(method, path, f"OWG-Session {create_dashboard_session()}") == "reached"
    assert ask("GET", "/v1/history-policy", f"Bearer {ensure_api_token()}") == "reached"
