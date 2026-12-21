"""Actual local SQLite atomic save and failure injection regressions."""
import json
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import automation_pipeline as pipe
from server import ai_implementation_batch_routes as batch_auth
from server import ai_implementation_cross_packet_batch_planning_routes as routes
from shared import ai_implementation_cross_packet_portfolio as c
from test_ai_implementation_cross_packet_planning_persistence import setup, request
from test_ai_implementation_cross_packet_batch_planning import selections

PREFIX = "/v1/ai-opportunity-handoff/cross-packet-batch-planning-"
HEADER = {"Authorization": "OWG-Session owner"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(pipe, "DATA_DIR", tmp_path)
    monkeypatch.setattr(batch_auth, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def req(items, inv, plan):
    old = request(items, inv, plan)
    return {k: v for k, v in old.items() if k not in {"candidate_id", "budget_estimate"}} | {"selected_updates": selections()}


def snapshot():
    return {i["idea_id"]: i for i in pipe.pipeline()["ideas"]}


def preview(client, value):
    r = client.post(PREFIX+"preview", json=value, headers=HEADER)
    assert r.status_code == 200, r.text
    return r.json()


def confirm(value, preview):
    return {**value, "expected_batch_planning_preview_sha256": preview["batch_planning_preview_sha256"],
            "confirm_save_all_selected": True}


def test_atomic_success_exact_revisions_history_and_unselected_rows(client):
    items, inv, plan, target, dep, transitive, external = setup()
    before = snapshot()
    value = req(items, inv, plan)
    p = preview(client, value)
    assert snapshot() == before
    assert p["selected_count"] == 2
    r = client.post(PREFIX+"confirm", json=confirm(value, p), headers=HEADER)
    assert r.status_code == 200, r.text
    receipt = r.json()
    after = snapshot()
    assert receipt["saved_count"] == 2 and receipt["atomic_save"] is True
    assert receipt["unselected_candidates_updated"] is False
    assert receipt["saved_dependency_graph_sha256"] == p["proposed_dependency_graph_sha256"]
    assert set(after) == set(before)
    assert after[transitive["idea_id"]] == before[transitive["idea_id"]]
    assert after[external["idea_id"]] == before[external["idea_id"]]
    a, b = after[target["idea_id"]], after[dep["idea_id"]]
    for old, new in [(target, a), (dep, b)]:
        assert new["revision"] == old["revision"]+1
        assert new["state"] == old["state"]
        assert new["assessment"] == old["assessment"]
        assert new["execution_authorized"] is False
        assert new["history"][-1]["action"] == "planning_saved"
    assert a["planning"]["owner"] == "Owner" and a["planning"]["team"] == "Team"
    assert a["planning"]["target_quarter"] == "2027-Q1"
    assert a["planning"]["budget"] == {"amount": 150.25, "currency": "SEK", "basis": "estimate"}
    assert set(a["planning"]["depends_on"]) == {dep["idea_id"], external["idea_id"]}
    assert b["planning"]["depends_on"] == [transitive["idea_id"]]
    assert b["planning"]["budget"] is None
    assert client.post(PREFIX+"confirm", json=confirm(value, p), headers=HEADER).status_code == 422
    assert snapshot() == after


@pytest.mark.parametrize("failure", ["ordinary_refusal", "sqlite", "result_mismatch", "unselected_mutation", "revoked"])
def test_any_later_failure_rolls_back_first_update(client, monkeypatch, failure):
    items, inv, plan, target, dep, transitive, external = setup()
    before = snapshot()
    value = req(items, inv, plan)
    p = preview(client, value)
    original = pipe._save_planning
    calls = []
    state = {"valid": True}
    monkeypatch.setattr(batch_auth, "dashboard_session_valid", lambda token: token == "owner" and state["valid"])

    def fail(conn, key, planning):
        calls.append(key)
        if len(calls) == 2:
            if failure == "ordinary_refusal":
                raise pipe.PipelineError("synthetic second row refusal")
            if failure == "sqlite":
                raise sqlite3.OperationalError("synthetic second row failure")
        updated = original(conn, key, planning)
        if len(calls) == 2 and failure == "result_mismatch":
            updated["revision"] += 1
        if len(calls) == 2 and failure == "unselected_mutation":
            conn.execute("UPDATE ideas SET revision = revision + 1 WHERE idea_id = ?", [external["idea_id"]])
        if len(calls) == 1 and failure == "revoked":
            state["valid"] = False
        return updated

    monkeypatch.setattr(pipe, "_save_planning", fail)
    r = client.post(PREFIX+"confirm", json=confirm(value, p), headers=HEADER)
    assert r.status_code == (403 if failure == "revoked" else 422), r.text
    assert calls[0] == target["idea_id"]
    assert len(calls) == (1 if failure == "revoked" else 2)
    assert snapshot() == before


def test_changed_reconciliation_or_outside_graph_refused_before_any_write(client, monkeypatch):
    items, inv, plan, target, dep, transitive, external = setup()
    outside = pipe.create({"title": "Another outside idea"})
    value = req(items, inv, plan)
    p = preview(client, value)
    pipe.plan(outside["idea_id"], {"depends_on": [external["idea_id"]], "expected_revision": outside["revision"]})
    before = snapshot()
    def no_write(*_):
        raise AssertionError("stale preview should not write")
    monkeypatch.setattr(pipe, "_save_planning", no_write)
    assert client.post(PREFIX+"confirm", json=confirm(value, p), headers=HEADER).status_code == 422
    assert snapshot() == before


def test_auth_confirmation_shape_and_static_script(client):
    items, inv, plan, *_ = setup()
    value = req(items, inv, plan)
    p = preview(client, value)
    payload = confirm(value, p)
    assert client.post(PREFIX+"preview", json=value).status_code == 403
    assert client.post(PREFIX+"confirm", json=payload).status_code == 403
    assert client.post(PREFIX+"confirm", json={**payload, "confirm_save_all_selected": False}, headers=HEADER).status_code == 422
    assert client.post(PREFIX+"confirm", json={**payload, "approval": True}, headers=HEADER).status_code == 422
    assert client.get(PREFIX+"preview").status_code == 405
    script = client.get("/ai-implementation-cross-packet-batch-planning.js")
    assert script.status_code == 200 and script.headers["cache-control"] == "no-store"
    assert script.content == routes.SCRIPT.read_bytes()
