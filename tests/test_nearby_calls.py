"""An AI is told when a transcribed call was near the work it looks up, never what was said."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from mcp_server import compact, nearby_calls
from mcp_server.plain_recording import PlainRecording

ROOT = Path(__file__).resolve().parents[1]
START = datetime.fromisoformat("2026-12-17T09:00:00+00:00")


def _at(minute):
    return START + timedelta(minutes=minute)


def _row(minute, title, **extra):
    return {"event_id": f"e{minute}", "observed_at": _at(minute).isoformat(), "app": "Chrome", "window_title": title,
            "event_type": "focus_span", "duration_seconds": 60, "source": "desktop", "session_id": "s", "metadata": {}, **extra}


@pytest.fixture
def server(monkeypatch):
    """A service with work at 0, 20 and 60 minutes, and the calls a test asks for."""
    state = {"rows": [_row(0, "Order 1"), _row(20, "Order 2"), _row(60, "Order 3")], "calls": [], "asked": []}

    def get(path, params=None):
        params = params or {}
        if path == "/v1/captured-content/ai":
            if params.get("count_only"):
                return {"counts": {}}
            state["asked"].append(params)
            if isinstance(state["calls"], Exception):
                raise state["calls"]
            return state["calls"] if isinstance(state["calls"], dict) else {"calls": [
                {"started_at": _at(a).isoformat(), "ended_at": _at(b).isoformat()} for a, b in state["calls"]]}
        if path != "/v1/workflow-trace":
            return {}
        rows = [row for row in state["rows"] if str(params.get("query") or "") in row["window_title"]]
        rows = rows if params.get("order") == "oldest" else rows[::-1]
        return {"rows": rows, "returned": len(rows), "has_more": False, "next_cursor": None, "scope": "all"}

    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    # Once the whole server is loaded, compact reaches the same runtime through a wrapper of its own.
    monkeypatch.setattr(nearby_calls.secure_runtime, "secure_get", get)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda name, result: result)
    return state


def test_search_points_to_the_call_just_before_the_work_and_to_no_other(server):
    server["calls"] = [(15, 18), (40, 45)]
    reply = compact.search_work(query="Order 2")
    [call] = reply["calls_near_this_work"]["calls"]
    assert call["work"] == ["Order 2: 2 min after it"]
    assert call["read_with"]["tool"] == "get_captured_content"
    where = call["read_with"]["arguments"]
    assert where["kind"] == "transcript"
    assert datetime.fromisoformat(where["since"]) <= _at(15) and datetime.fromisoformat(where["until"]) >= _at(18)
    assert "not always the reason" in reply["calls_near_this_work"]["means"]


@pytest.mark.parametrize("call, said", [
    ((10, 20.5), "during it"), ((21.5, 25), "just before it"), ((5, 10.1), "10 min after it"), ((1, 9), None), ((23, 25), None)])
def test_how_near_a_call_must_be(server, call, said):
    server["calls"] = [call]
    reply = compact.search_work(query="Order 2")
    assert reply.get("calls_near_this_work", {}).get("calls", [{}])[0].get("work") == ([f"Order 2: {said}"] if said else None)


def test_the_trace_points_to_it_too_but_goal_search_does_not(server):
    server["calls"] = [(15, 18)]
    assert compact.get_workflow_trace(scope="all")["calls_near_this_work"]["calls"][0]["work"] == ["Order 2: 2 min after it"]
    assert "calls_near_this_work" in compact.get_workflow_trace(scope="all", detail="rich")
    # Its examples can be other work than the question is about.
    assert "calls_near_this_work" not in compact.get_goal_context("Why did I change Order 2", scope="all")


def test_one_browser_page_is_named_once(server):
    server["rows"] = [_row(20, "Order 2"), _row(21, "Order 2 - Google Chrome", app="Google Chrome")]
    server["calls"] = [(15, 22)]
    assert compact.search_work(query="Order 2")["calls_near_this_work"]["calls"][0]["work"] == ["Order 2: during it"]


@pytest.mark.parametrize("answer", [RuntimeError("refused"), {"items": [{"quoted_content": {"text": "zebracorn"}}]},
                                    {"calls": [{"started_at": "soon"}]}, {"calls": None}])
def test_nothing_is_said_when_reading_is_off_or_the_service_is_older(server, answer):
    server["calls"] = answer
    for reply in (compact.search_work(query="Order"), compact.get_workflow_trace(scope="all", detail="plain")):
        text = json.dumps(reply)
        assert "calls_near_this_work" not in reply and "transcribed" not in text and "zebracorn" not in text


def test_a_busy_day_names_a_few_calls_and_counts_the_rest(server):
    server["rows"] = [_row(n * 30, f"Order {n}") for n in range(12)]
    server["calls"] = [(n * 30 - 5, n * 30 - 2) for n in range(12)]
    near = compact.search_work(query="Order")["calls_near_this_work"]
    assert len(near["calls"]) == nearby_calls.MOST_CALLS and near["more_calls"] == 12 - nearby_calls.MOST_CALLS
    assert near["calls"][0]["work"] == ["Order 11: 2 min after it"]  # in the order of the rows
    assert len(server["asked"]) == 1


def test_the_plain_recording_shows_the_call_in_its_place(server):
    server["calls"] = [(-6, -2), (15, 18), (61, 200)]
    reply = compact.get_workflow_trace(scope="all", detail="plain")
    assert [line[6:] for line in reply["recording"][1:]] == [
        line.replace("@", ":") for line in ("(call transcribed, 08@54 to 08@58)", "Chrome | Order 1",
                                            "(call transcribed, 09@15 to 09@18)", "Chrome | Order 2", "Chrome | Order 3",
                                            "(call transcribed, 10@01 to 12@20)")]
    assert "get_captured_content" in reply["about_calls"]


def test_a_search_of_the_plain_recording_shows_only_the_lines_that_match(server):
    server["calls"] = [(-6, -2), (15, 18)]
    reply = compact.get_workflow_trace(scope="all", detail="plain", query="Order")
    assert not [line for line in reply["recording"] if "call transcribed" in line] and "about_calls" not in reply


def test_a_later_page_does_not_repeat_the_call_before_it(server):
    server["calls"] = [(-6, -2)]
    first, last = _at(0), _at(60)
    assert nearby_calls.calls_between(first, last, first_page=True)
    assert nearby_calls.calls_between(first, last, first_page=False) == []


def test_an_evening_call_stays_on_its_own_day():
    recording = PlainRecording()
    recording.add([_row(0, "Monday work"), _row(24 * 60, "Next day")])
    recording.add_calls([(_at(300), _at(310))])
    lines = recording.lines()
    assert lines.index(next(line for line in lines if "transcribed" in line)) == 2 and len(lines) == 5


def test_the_service_gives_only_times_and_only_when_transcripts_may_be_read(tmp_path):
    code = '''
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from server.secure_app import app
from server.local_auth import create_dashboard_session, ensure_api_token
now = datetime.now(timezone.utc)
url, policy = "/v1/captured-content", "/v1/captured-content/policy"
with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50000)) as c:
    token = {"Authorization": f"Bearer {ensure_api_token()}"}
    owner = {"Authorization": f"OWG-Session {create_dashboard_session()}"}
    ai = {**token, "X-OpenWorkGraph-Context": "ai"}
    times = url + "/ai?times_only=true"
    grant = lambda **change: c.post(policy, json={"transcript": change}, headers=owner)
    assert grant(enabled=True, acknowledged=True).status_code == 200
    def piece(start, end):
        body = {"kind": "transcript", "text": "zebracorn", "source_app": "Teams", "source_title": "Call with Zoe",
                "started_at": (now - timedelta(seconds=start)).isoformat(), "ended_at": (now - timedelta(seconds=end)).isoformat()}
        assert c.post(url, json=body, headers=token).status_code == 201
    for start, end in ((900, 880), (870, 850), (840, 800), (300, 280)):
        piece(start, end)
    c.post("/v1/ai-access", json={"enabled": True}, headers=owner)
    assert c.get(times, headers=ai).status_code == 403  # saving is on, AI reading is not
    assert grant(ai_read_enabled=True).status_code == 200
    assert c.get(times, headers=token).status_code == 403
    found = c.get(times, headers=ai)
    assert found.status_code == 200, found.text
    calls = found.json()["calls"]
    assert list(found.json()) == ["calls"] and "zebracorn" not in found.text and "Zoe" not in found.text
    lengths = [(datetime.fromisoformat(x["ended_at"]) - datetime.fromisoformat(x["started_at"])).total_seconds() for x in calls]
    assert lengths == [20, 100] and all(set(x) == {"started_at", "ended_at"} for x in calls), calls
    c.post("/v1/ai-access", json={"enabled": False}, headers=owner)
    assert c.get(times, headers=ai).status_code == 403
print("OK")
'''
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"), "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth")}
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and "OK" in done.stdout, done.stdout + done.stderr
