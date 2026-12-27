"""Requests that used to end in a server error, or in an error without a reason."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from server import db
from server.local_auth import ensure_api_token
from server.secure_app import app


@pytest.fixture
def ask(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "events.db")
    db.init_db()
    client = TestClient(app, base_url="http://127.0.0.1:8787", raise_server_exceptions=False,
                        headers={"Authorization": f"Bearer {ensure_api_token()}"})
    return client.request


@pytest.mark.parametrize("path", ["/v1/process-catalog/revision", "/v1/process-catalog/export",
                                  "/v1/process-catalog/agent-project"])
def test_a_revision_no_database_can_hold_is_not_found(ask, path):
    assert ask("GET", path, params={"workflow_id": "invoices", "revision": 10**30}).status_code == 404


@pytest.mark.parametrize("name", ["since", "until"])
def test_a_trace_bound_that_is_not_a_date_is_refused_with_its_name(ask, name):
    answer = ask("GET", "/v1/workflow-trace", params={name: "lunch"})
    assert answer.status_code == 422 and name in answer.text


def test_the_earliest_date_is_a_valid_trace_bound(ask):
    assert ask("GET", "/v1/workflow-trace", params={"until": "0001-01-01"}).status_code == 200


def test_a_damaged_cursor_is_refused_instead_of_repeating_the_first_page(ask):
    db.insert_events([{
        "event_id": f"e{hour}", "session_id": "s", "observed_at": f"2026-12-18T{hour}:00:00+00:00",
        "device_id": "d", "source": "desktop", "app": "Excel", "window_title": f"Order {hour}",
        "event_type": "app_focus", "duration_seconds": 5, "metadata": {}} for hour in (11, 13)])
    cursor = ask("GET", "/v1/workflow-trace", params={"scope": "all", "limit": 1}).json()["next_cursor"]
    for damaged in (cursor[:-9], cursor[5:], "page 2", "e30", "W10"):
        answer = ask("GET", "/v1/workflow-trace", params={"scope": "all", "limit": 1, "cursor": damaged})
        assert answer.status_code == 422 and "next_cursor" in answer.text
    whole = ask("GET", "/v1/workflow-trace", params={"scope": "all", "limit": 1, "cursor": cursor}).json()
    assert [row["window_title"] for row in whole["rows"]] == ["Order 13"]


@pytest.mark.parametrize("body", [1, [], None, "start"])
def test_a_connection_request_that_is_not_an_object_only_reads_the_status(ask, body):
    assert ask("POST", "/v1/mcp-http", json=body).status_code == 200


def test_a_bound_without_a_zone_is_compared_as_utc_on_every_computer(ask, monkeypatch):
    """The records are searched in UTC, so the narrower of two bounds must be chosen in UTC as well."""
    import time

    if not hasattr(time, "tzset"):
        pytest.skip("this system cannot change its time zone for one test")
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        db.insert_events([{
            "event_id": f"e{hour}", "session_id": "s", "observed_at": f"2026-12-18T{hour}:00:00+00:00",
            "device_id": "d", "source": "desktop", "app": "Excel", "window_title": f"Order {hour}",
            "event_type": "app_focus", "duration_seconds": 5, "metadata": {}} for hour in (11, 13)])
        page = {"scope": "all", "limit": 1, "since": "2026-12-18T10:00:00Z"}
        first = ask("GET", "/v1/workflow-trace", params={**page, "until": "2026-12-18T14:00:00Z"}).json()
        rest = ask("GET", "/v1/workflow-trace",
                   params={**page, "until": "2026-12-18T12:00:00", "cursor": first["next_cursor"]}).json()
        assert [row["window_title"] for row in first["rows"]] == ["Order 11"]
        assert rest["rows"] == []
    finally:
        monkeypatch.undo()
        time.tzset()


@pytest.mark.parametrize("arguments, reason", [
    ({"after": "%"}, "Invalid discovery cursor"),
    ({"query": "invoice", "include_changes": True}, "exact workflow read"),
])
def test_an_ai_is_told_why_its_saved_work_request_was_refused(monkeypatch, arguments, reason):
    from mcp.server.mcpserver.exceptions import ToolError

    from mcp_server import secure_runtime
    from mcp_server.compact_stdio import mcp

    monkeypatch.setattr(secure_runtime, "authorize_tool", lambda *_args, **_kwargs: None)
    with pytest.raises(ToolError, match=reason):
        asyncio.run(mcp.call_tool("get_workflow_knowledge", arguments))
