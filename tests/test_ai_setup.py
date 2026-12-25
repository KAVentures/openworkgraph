"""One yes in the dashboard connects the chosen AI apps and turns on what they need; an AI app cannot give it."""
from __future__ import annotations

import json

import pytest

from server import agent_config_writer as writer, ai_access, ai_setup, connections, learning_access
from shared import history_policy as history


@pytest.fixture
def home(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    monkeypatch.setenv("OWG_CONNECTIONS_HOME", str(tmp_path / "home"))
    for name in ("OWG_CLAUDE_CODE_MCP_PATH", "COPILOT_HOME", "CODEX_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(connections, "_CACHE", {"mtime": None, "data": {}})
    ai_access.reset_for_tests()
    history.initialize_policy(has_existing_evidence=False)
    for folder in (".cursor", ".gemini"):
        (tmp_path / "home" / folder).mkdir(parents=True)
    yield tmp_path / "home"
    ai_access.reset_for_tests()


def _on(client):
    return connections.client_status(client)["mcp"]["on"]


def _answer(allow, *apps):
    return ai_setup.respond(ai_setup.Answer(allow=allow, apps=list(apps), changes=ai_setup.status()["changes"]))


def test_a_yes_never_covers_what_was_not_shown(home):
    with pytest.raises(ai_setup.ShownSomethingElse):
        ai_setup.respond(ai_setup.Answer(allow=True, apps=["cursor"], changes=[]))
    assert not ai_access.ai_access_enabled() and not _on("cursor")


def test_one_yes_connects_the_ticked_apps_and_nothing_else(home):
    before = ai_setup.status()
    assert before["answered"] is False and len(before["changes"]) == 4
    result = _answer(True, "cursor")
    assert [app["label"] for app in result["connected"]] == ["Cursor"] and result["failed"] == []
    assert "openworkgraph" in json.loads((home / ".cursor" / "mcp.json").read_text())["mcpServers"]
    assert _on("cursor") and not _on("gemini_cli") and not (home / ".gemini" / "settings.json").exists()
    assert ai_access.ai_access_enabled() and history.active_ai_history_access()["mode"] == "all_saved"
    after = ai_setup.status()
    assert after["answered"] and after["changes"] == [] and {"cursor", "gemini_cli"} <= set(after["apps_asked_about"])


def test_a_no_changes_nothing_and_can_become_a_yes(home):
    assert _answer(False)["status"] == "saved"
    assert not ai_access.ai_access_enabled() and not _on("cursor") and ai_setup.status()["answered"]
    assert _answer(True, "cursor")["connected"] and ai_access.ai_access_enabled()


def test_an_app_that_is_no_longer_ticked_is_switched_off(home):
    _answer(True, "cursor", "gemini_cli")
    _answer(True, "cursor")
    assert _on("cursor") and not _on("gemini_cli")


def test_one_broken_settings_file_does_not_stop_the_others(home):
    (home / ".gemini" / "settings.json").write_text("{not json")
    result = _answer(True, "cursor", "gemini_cli")
    assert [app["id"] for app in result["connected"]] == ["cursor"]
    assert [app["id"] for app in result["failed"]] == ["gemini_cli"] and result["failed"][0]["reason"]
    assert (home / ".gemini" / "settings.json").read_text() == "{not json"


def test_nothing_is_widened_when_an_app_cannot_be_switched_off(home, monkeypatch):
    connections.change("gemini_cli", "on", ("mcp",))
    real = connections.change

    def change(client, action, kinds):
        if action == "off":
            raise writer.ConfigConflict("busy")
        return real(client, action, kinds)

    monkeypatch.setattr(connections, "change", change)
    assert _answer(True, "cursor")["status"] == "not_saved"
    assert not ai_access.ai_access_enabled() and not _on("cursor")


def test_only_apps_found_here_can_be_chosen(home):
    with pytest.raises(ValueError):
        _answer(True, "windsurf")
    assert not ai_access.ai_access_enabled()


def test_only_the_dashboard_may_answer(home, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from server.local_auth import create_dashboard_session, ensure_api_token
    # Its own app: the check is in the endpoints themselves, and the shared app may already be running in another test.
    app = FastAPI()
    app.add_api_route("/v1/ai-setup", ai_setup.get_ai_setup, methods=["GET"])
    app.add_api_route("/v1/ai-setup", ai_setup.post_ai_setup, methods=["POST"])
    monkeypatch.setattr(ai_setup, "respond", lambda answer: pytest.fail("answered without the person"))
    client = TestClient(app, base_url="http://127.0.0.1:8787")
    for headers in ({}, {"Authorization": f"Bearer {ensure_api_token()}"}):
        assert client.get("/v1/ai-setup", headers=headers).status_code in {401, 403}
        assert client.post("/v1/ai-setup", headers=headers, json={"allow": True, "apps": []}).status_code in {401, 403}
    person = {"Authorization": "owg-session " + create_dashboard_session()}
    assert client.get("/v1/ai-setup", headers=person).status_code == 200


def test_the_person_can_tell_their_ai_to_show_the_question_again(home, monkeypatch):
    opened = []
    monkeypatch.setattr(learning_access, "_open_browser", lambda url: opened.append(url) or True)
    monkeypatch.setattr(learning_access, "_question", None)
    learning_access.remember_answer(False)
    assert learning_access.ask("http://x")["status"] == "answered_recently" and not opened
    assert learning_access.ask("http://x", person_asked=True)["status"] == "question_opened" and len(opened) == 1
    assert not ai_access.ai_access_enabled()


def test_an_answer_from_an_older_version_still_counts(home):
    learning_access._answer_path().parent.mkdir(parents=True, exist_ok=True)
    learning_access._answer_path().write_text(json.dumps({"answered_at": "2026-12-01T00:00:00+00:00", "allowed": False}))
    assert ai_setup.status()["answered"] and ai_setup.status()["apps_asked_about"] == []
    learning_access._answer_path().write_text("[]")
    assert ai_setup.status()["answered"] is False
