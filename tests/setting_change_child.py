"""An AI app may turn settings off for the person. Turning one on, or deleting saved work, needs the person's own yes."""
import pytest
from fastapi.testclient import TestClient

from server import ai_access, captured_content, enterprise_app, learning_access, setting_change
from server import screen_capture_settings as screen
from shared import capture_control, history_policy


@pytest.fixture
def web(monkeypatch, tmp_path):
    from server import capture_exclusions
    from server.local_auth import ensure_api_token
    from server.secure_app import app
    import server.basic_mode_routes  # noqa: F401
    import server.browser_signal_routes  # noqa: F401
    from server.workflow_evidence_routes import before_policy_router

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    monkeypatch.setenv("WORKFLOW_OBSERVER_MODE", "observe")
    config = tmp_path / "config.json"
    config.write_text("{}")
    monkeypatch.setattr(screen, "_config_path", lambda: config)
    monkeypatch.setattr(capture_exclusions, "_config_path", lambda: config)
    for name, file in (("DATA_DIR", ""), ("_DB", "captured.db"), ("_POLICY", "captured.json")):
        monkeypatch.setattr(captured_content, name, tmp_path / file if file else tmp_path)
    monkeypatch.setattr(captured_content, "_vault", lambda: None)
    ai_access.reset_for_tests()
    history_policy.initialize_policy(has_existing_evidence=False)
    opened = []
    monkeypatch.setattr(learning_access, "_open_browser", lambda url: opened.append(url) or True)
    monkeypatch.setattr(learning_access, "_question", None)
    monkeypatch.setattr(setting_change, "_refused", {})
    if not any(getattr(route, "path", "") == "/v1/setting-change/ask" for route in app.routes):
        app.include_router(before_policy_router)
    client = TestClient(app, base_url="http://127.0.0.1:8787")
    client.key = {"Authorization": "Bearer " + ensure_api_token()}
    client.opened = opened
    yield client
    ai_access.reset_for_tests()


def ask(web, setting, on):
    reply = web.post("/v1/setting-change/ask", headers=web.key, json={"setting": setting, "on": on})
    assert reply.status_code == 200, reply.text
    return reply.json()["status"]


def answer(web, allow):
    code = web.opened[-1].split("#code=")[1]
    shown = web.post("/learning-access/question", json={"code": code}).json()
    assert web.post("/learning-access/answer", json={"code": code, "allow": allow}).status_code == 200
    return shown


def test_pausing_is_instant_and_resuming_needs_the_person(web):
    assert ask(web, "recording", False) == "turned_off" and web.opened == []
    assert capture_control.read_state()["state"] == "paused"
    assert ask(web, "recording", False) == "already_off"
    assert ask(web, "recording", True) == "question_opened"
    assert capture_control.read_state()["state"] == "paused"
    assert ask(web, "recording", True) == "waiting_for_the_person"
    assert ask(web, "screen_capture", True) == "another_question_is_open" and len(web.opened) == 1
    assert answer(web, True)["title"] == "Start recording again?"
    assert ask(web, "recording", True) == "already_on"
    enterprise_app.stop_capture()
    ask(web, "recording", True)
    answer(web, True)
    assert capture_control.read_state()["state"] == "recording"


@pytest.mark.parametrize("setting", ["screen_capture", "copied_text", "meeting_transcripts"])
def test_the_person_says_yes_or_no_to_what_the_page_shows(web, setting):
    assert ask(web, setting, True) == "question_opened" and not setting_change.is_on(setting)
    assert len(answer(web, False)["changes"]) == 1
    assert not setting_change.is_on(setting) and ask(web, setting, True) == "the_person_said_no"
    setting_change._refused.clear()
    ask(web, setting, True)
    answer(web, True)
    assert setting_change.is_on(setting)
    if setting == "screen_capture":
        assert ask(web, setting, False) == "turned_off"
    else:
        # Saved for the person only; and stopping deletes, so that is asked too.
        assert captured_content.get_policy()[setting_change._KINDS[setting]]["ai_read_enabled"] is False
        assert ask(web, setting, False) == "question_opened" and setting_change.is_on(setting)
        assert "delete" in answer(web, True)["changes"][0]
    assert not setting_change.is_on(setting)


def test_ai_access_can_be_switched_off_but_not_on(web):
    assert ask(web, "ai_access", True) == "use_ask_to_learn_how_i_work"
    ai_access.set_ai_access(True)
    history_policy.set_ai_history_access(mode="all_saved", expires_minutes=None)
    assert ask(web, "ai_access", False) == "turned_off"
    assert ai_access.ai_access_enabled() is False and history_policy.active_ai_history_access()["mode"] == "off"


@pytest.mark.parametrize("method,path,body", [
    ("PUT", "/v1/screen-capture", {"mode": "full", "acknowledge": screen.ACK_VERSION}),
    ("PUT", "/v1/capture-exclusions", {"apps": []}),
    ("POST", "/v1/browser-signal-settings", {"profile": "rich_enterprise"}),
    ("PUT", "/v1/semantic-linker", {"enabled": True}),
    ("POST", "/v1/capture/resume", None),
    ("POST", "/v1/capture/start", None),
])
def test_the_local_key_alone_cannot_record_more(web, method, path, body):
    assert web.request(method, path, headers=web.key, json=body).status_code == 403
    assert web.request(method, path, json=body).status_code == 401


def test_the_dashboard_still_can(web):
    from server.local_auth import create_dashboard_session
    owner = {"Authorization": "OWG-Session " + create_dashboard_session()}
    assert web.put("/v1/screen-capture", headers=owner,
                   json={"mode": "full", "acknowledge": screen.ACK_VERSION}).json()["mode"] == "full"
    assert web.put("/v1/capture-exclusions", headers=owner, json={"apps": ["Signal"]}).json()["apps"] == ["Signal"]
    assert web.post("/v1/capture/resume", headers=owner).status_code == 200
