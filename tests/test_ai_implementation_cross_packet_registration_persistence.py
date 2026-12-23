"""Actual local SQLite registration transaction and ordinary idea compatibility."""
from concurrent.futures import ThreadPoolExecutor
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import automation_pipeline as pipe
from server import ai_implementation_batch_routes as batch
from server import ai_implementation_cross_packet_registration_routes as routes
from shared import ai_implementation_cross_packet_portfolio as cross
from shared import ai_implementation_review as contract
from test_ai_implementation_cross_packet_portfolio import sample

PREFIX = "/v1/ai-opportunity-handoff/cross-packet-registration-"
HEADER = {"Authorization": "OWG-Session owner"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(pipe, "DATA_DIR", tmp_path)
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def request(items=None):
    items = sample() if items is None else items
    inv = cross.inventory(items, True)
    recon = cross.reconcile(items, inv["inventory_sha256"], pipe.pipeline()["ideas"], True)
    selected = [{"candidate_id": r["candidate_id"], "ordinary_preview_sha256": r["ordinary_preview_sha256"]}
                for r in inv["candidate_rows"][:2]]
    return {"items": items, "expected_inventory_sha256": inv["inventory_sha256"],
            "expected_reconciliation_sha256": recon["reconciliation_sha256"], "selected_candidates": selected,
            "confirmed": True}


def preview(client, req):
    r = client.post(PREFIX+"preview", json=req, headers=HEADER)
    assert r.status_code == 200, r.text
    return r.json()


def confirmation(req, value):
    return {**req, "expected_registration_preview_sha256": value["registration_preview_sha256"],
            "confirm_create_unassessed_ideas": True}


def test_atomic_success_exact_lineage_no_private_payloads_or_assumptions(client):
    existing = pipe.create({"title": "Existing ordinary idea"})
    req = request()
    before = pipe.pipeline()["ideas"]
    v = preview(client, req)
    assert pipe.pipeline()["ideas"] == before
    assert v["portfolio_written"] is False
    confirm = confirmation(req, v)
    r = client.post(PREFIX+"confirm", json=confirm, headers=HEADER)
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["created_count"] == 2
    assert result["atomic_registration"] is True
    assert result["approval_changed"] is False and result["planning_changed"] is False
    assert result["assessment_changed"] is False and result["execution_authorized"] is False
    assert len(pipe.pipeline()["ideas"]) == 3
    assert pipe.get(existing["idea_id"]) == existing
    for row in result["created_rows"]:
        stored = pipe.get(row["idea_id"])
        assert stored["state"] == "idea" and stored["revision"] == 1
        assert stored["assessment"] is None and stored.get("planning") is None
        assert stored["ai_proposal_handoff"]["packet_sha256"] == row["packet_sha256"]
        assert stored["ai_proposal_handoff"]["proposal_sha256"] == row["proposal_sha256"]
        assert stored["ai_proposal_handoff"]["preview_sha256"] == row["ordinary_preview_sha256"]
        assert "checkpoint_json" not in json.dumps(stored)
        assert "Original private observed example" not in json.dumps(stored)
    assert client.post(PREFIX+"confirm", json=confirm, headers=HEADER).status_code == 422
    assert len(pipe.pipeline()["ideas"]) == 3


def test_injected_second_insert_failure_rolls_back_first(client, monkeypatch):
    req = request()
    v = preview(client, req)
    original = pipe._insert_idea
    calls = []
    def fail_second(conn, *args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise pipe.PipelineError("synthetic insertion failure")
        return original(conn, *args, **kwargs)
    monkeypatch.setattr(pipe, "_insert_idea", fail_second)
    response = client.post(PREFIX+"confirm", json=confirmation(req, v), headers=HEADER)
    assert response.status_code == 422
    assert len(calls) == 2
    assert pipe.pipeline()["ideas"] == []


def test_result_projection_failure_also_rolls_back_all_rows(client, monkeypatch):
    req = request()
    v = preview(client, req)
    def invalid_result(*args):
        raise ValueError("synthetic receipt projection refusal")
    monkeypatch.setattr(routes.registration, "result", invalid_result)
    assert client.post(PREFIX+"confirm", json=confirmation(req, v), headers=HEADER).status_code == 422
    assert pipe.pipeline()["ideas"] == []


def test_auth_revocation_during_atomic_insertion_rolls_back(client, monkeypatch):
    req = request()
    v = preview(client, req)
    original = pipe._insert_idea
    state = {"valid": True, "inserted": 0}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    def revoke(conn, *args, **kwargs):
        result = original(conn, *args, **kwargs)
        state["inserted"] += 1
        state["valid"] = False
        return result
    monkeypatch.setattr(pipe, "_insert_idea", revoke)
    assert client.post(PREFIX+"confirm", json=confirmation(req, v), headers=HEADER).status_code == 403
    assert state["inserted"] == 1
    assert pipe.pipeline()["ideas"] == []


def test_capacity_or_new_ordinary_idea_invalidates_exact_preview(client, monkeypatch):
    monkeypatch.setattr(pipe, "MAX_IDEAS", 2)
    req = request()
    v = preview(client, req)
    existing = pipe.create({"title": "Competing ordinary idea"})
    assert client.post(PREFIX+"confirm", json=confirmation(req, v), headers=HEADER).status_code == 422
    assert pipe.pipeline()["ideas"] == [existing]
    assert client.post(PREFIX+"preview", json=request(), headers=HEADER).status_code == 422


def test_existing_single_review_creation_refuses_batch_duplicate(client):
    req = request()
    v = preview(client, req)
    cp, _, ordinary, proposal = cross.candidate_checkpoint(req["items"][0]["checkpoint_json"])
    from shared import ai_opportunity_handoff as handoff
    draft = {"sources": [json.loads(s) for s in cp["sources"]], "proposal": proposal,
             "title": cp["draft"]["title"], "description": cp["draft"]["description"]}
    idea, lineage = handoff.confirm({"draft": draft, "expected_preview_sha256": ordinary["preview_sha256"], "confirm_create_idea": True})
    made = pipe.create_from_ai_review(idea, lineage)
    assert client.post(PREFIX+"confirm", json=confirmation(req, v), headers=HEADER).status_code == 422
    assert pipe.pipeline()["ideas"] == [made]
    with pytest.raises(pipe.PipelineError, match="already recorded"):
        pipe.create_from_ai_review(idea, lineage)


def test_concurrent_confirmations_register_exactly_one_complete_batch(client):
    req = request()
    v = preview(client, req)
    confirm = confirmation(req, v)
    def send():
        return client.post(PREFIX+"confirm", json=confirm, headers=HEADER).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(lambda _: send(), range(2)))
    assert statuses == [200, 422]
    assert len(pipe.pipeline()["ideas"]) == 2


def test_auth_exact_confirmation_and_static_route(client):
    req = request()
    v = preview(client, req)
    confirm = confirmation(req, v)
    assert client.post(PREFIX+"confirm", json=confirm).status_code == 403
    assert client.post(PREFIX+"confirm", json={**confirm, "confirm_create_unassessed_ideas": False}, headers=HEADER).status_code == 422
    assert client.post(PREFIX+"confirm", json={**confirm, "expected_registration_preview_sha256": "0"*64}, headers=HEADER).status_code == 422
    assert client.post(PREFIX+"preview", json={**req, "approval": True}, headers=HEADER).status_code == 422
    assert pipe.pipeline()["ideas"] == []
    r = client.get("/ai-implementation-cross-packet-registration.js")
    assert r.status_code == 200
    assert r.content == routes.SCRIPT.read_bytes()
    assert r.headers["cache-control"] == "no-store"
