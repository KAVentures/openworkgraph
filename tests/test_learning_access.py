"""One yes/no question lets AI apps learn how the person works; the AI can open it but never answer it."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_access, learning_access as access
from server.workflow_evidence_routes import before_policy_router
from shared import history_policy as history


@pytest.fixture
def opened(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    ai_access.reset_for_tests()
    history.initialize_policy(has_existing_evidence=False)
    urls = []
    monkeypatch.setattr(access, "_open_browser", lambda url: urls.append(url) or True)
    monkeypatch.setattr(access, "_question", None)
    yield urls
    ai_access.reset_for_tests()


@pytest.fixture
def web():
    app = FastAPI()
    app.include_router(before_policy_router)
    return TestClient(app, base_url="http://127.0.0.1:8787")


def _code(urls):
    return urls[-1].split("#code=")[1]


def _state():
    policy = history.read_policy()
    return (policy["human_retention"], policy["agent_retention"], ai_access.ai_access_enabled(),
            history.active_ai_history_access()["mode"])


def test_a_yes_changes_exactly_what_the_page_said(opened, web):
    before = _state()
    asked = web.post("/v1/learning-access/ask", json={"client": "claude_code"})
    assert asked.json() == {"status": "question_opened"}
    # The code is only in the address given to the browser, in the part that is never sent to a server.
    assert opened == [f"http://127.0.0.1:8787/learning-access#code={_code(opened)}"] and _code(opened) not in asked.text
    shown = web.post("/learning-access/question", json={"code": _code(opened)}).json()
    assert shown["app"] == "claude_code" and len(shown["changes"]) == 4 and "now: 7 days" in shown["changes"][0]
    assert _state() == before  # Looking at the question changes nothing.
    assert web.post("/learning-access/answer", json={"code": _code(opened), "allow": True}).status_code == 200
    kept = {"mode": "days", "days": 90}
    assert _state() == (kept, kept, True, "all_saved")
    assert history.active_ai_history_access()["expires_at"] is None
    assert access.ask("http://x")["status"] == "allowed" and len(opened) == 1


def test_a_no_changes_nothing_and_is_respected(opened, web, monkeypatch):
    before = _state()
    access.ask("http://x")
    assert web.post("/learning-access/answer", json={"code": _code(opened), "allow": False}).status_code == 200
    assert _state() == before
    assert access.ask("http://x")["status"] == "answered_recently" and len(opened) == 1
    old = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    access._answer_path().write_text(json.dumps({"answered_at": old}))
    assert access.ask("http://x")["status"] == "question_opened"


@pytest.mark.parametrize("code", ["", "guess", "é"])
def test_nobody_can_answer_without_the_code(opened, web, code):
    assert web.post("/learning-access/answer", json={"code": code, "allow": True}).status_code == 410
    access.ask("http://x")
    assert web.post("/learning-access/answer", json={"code": code, "allow": True}).status_code == 410
    assert web.post("/learning-access/question", json={"code": code}).status_code == 410
    assert ai_access.ai_access_enabled() is False
    # A wrong guess does not use up the question, but an answer does.
    assert web.post("/learning-access/answer", json={"code": _code(opened), "allow": "true"}).status_code == 422
    assert access.answer(_code(opened), False) and not access.answer(_code(opened), True)


def test_the_question_expires_and_is_opened_only_once_meanwhile(opened, monkeypatch):
    access.ask("http://x")
    assert access.ask("http://x")["status"] == "waiting_for_the_person" and len(opened) == 1
    now = access.time.monotonic()
    monkeypatch.setattr(access.time, "monotonic", lambda: now + access.OPEN_SECONDS + 1)
    assert access.question(_code(opened)) is None and not access.answer(_code(opened), True)
    assert access.ask("http://x")["status"] == "question_opened" and len(opened) == 2


def test_history_is_only_ever_kept_longer_and_a_chosen_number_of_days_stays(opened):
    for human, agent, expected in (
            (("forever", None), ("days", 30), ({"mode": "forever", "days": None}, {"mode": "days", "days": 30})),
            (("ephemeral", None), ("days", 365), ({"mode": "days", "days": 90}, {"mode": "days", "days": 365}))):
        history.update_retention(human_mode=human[0], human_days=human[1], agent_mode=agent[0], agent_days=agent[1])
        assert access.answer(access.new_question("http://x").split("#code=")[1], True)
        assert _state()[:2] == expected


def test_a_switched_off_app_or_damaged_settings_never_open_the_question(opened, monkeypatch):
    monkeypatch.setattr("server.connections.is_enabled", lambda *_: False)
    assert access.ask("http://x", "cursor") == {"status": "app_switched_off"}
    monkeypatch.setattr("server.connections.unscoped_blocked", lambda: ["cursor"])
    assert access.ask("http://x") == {"status": "app_switched_off"}
    monkeypatch.setattr("server.connections.unscoped_blocked", lambda: [])
    history.policy_path().write_text("{broken")
    assert access.ask("http://x")["status"] == "history_settings_damaged" and opened == []


def test_without_a_screen_no_browser_is_started(opened, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(access.webbrowser, "open", lambda _url: pytest.fail("opened"))
    monkeypatch.setenv("WORKFLOW_OBSERVER_NO_BROWSER", "1")
    assert access._open_browser("http://x") is False


def test_only_the_dashboard_can_get_the_address(opened, web):
    for headers in ({}, {"Authorization": "Bearer x"}, {"Authorization": "OWG-Session wrong"}):
        assert web.post("/v1/learning-access/open", headers=headers).status_code == 403
    from server.local_auth import create_dashboard_session
    given = web.post("/v1/learning-access/open", headers={"Authorization": f"OWG-Session {create_dashboard_session()}"}).json()
    assert given["needed"] and "/learning-access#code=" in given["url"]


def test_the_page_cannot_be_framed_and_runs_only_its_own_script(web):
    page = web.get("/learning-access")
    rules = page.headers["content-security-policy"]
    assert page.headers["x-frame-options"] == "DENY" and "frame-ancestors 'none'" in rules
    assert "script-src 'self'" in rules and page.text.count("<script") == 1 and "onclick" not in page.text
    script = web.get("/learning-access.js")
    assert script.headers["content-type"].startswith("application/javascript") and "innerHTML" not in script.text


def test_the_setup_command_opens_the_question_and_tells_the_agent_not_to_answer():
    from server.agent_bootstrap import _ai_access_action
    shown = _ai_access_action({"status": "question_opened"})
    assert shown["question"] == "question_opened" and "Do not answer it for them" in shown["instruction"]
    assert "dashboard" in _ai_access_action(None)["instruction"]
