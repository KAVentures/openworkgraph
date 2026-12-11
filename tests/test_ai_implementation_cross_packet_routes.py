"""Actual local dashboard route contract for cross-packet planning."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_implementation_batch_routes as batch
from server import ai_implementation_cross_packet_routes as routes
from test_ai_implementation_cross_packet_portfolio import sample, assess, saved

PREFIX = "/v1/ai-opportunity-handoff/cross-packet-"
HEADER = {"Authorization": "OWG-Session owner"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def send(client, op, req):
    r = client.post(PREFIX+op, json=req, headers=HEADER)
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["operation"] == op
    assert result["execution_authorized"] is False
    assert result["external_sharing_authorized"] is False
    assert result["portfolio_written"] is False
    assert result["external_model_invoked"] is False
    assert r.headers["cache-control"] == "no-store"
    return result, json.loads(result["artifact_json"])


def test_cross_packet_inventory_scenario_saved_portfolio_and_exact_selection(client, monkeypatch):
    items = sample()
    req = {"items": items, "confirmed": True}
    _, inv = send(client, "inventory", req)
    base = {**req, "expected_inventory_sha256": inv["inventory_sha256"]}
    _, plan = send(client, "worklist", {**base, "currency": "SEK"})
    assert plan["confirm_human_reviewed_assumptions"] is False
    assert len(plan["candidates"]) == 3
    plan["confirm_human_reviewed_assumptions"] = True
    plan["candidates"][0]["assessment"] = assess()
    plan["candidates"][1]["assessment"] = assess(cases=("10", "20"), risk="medium")
    _, comparison = send(client, "compare", {**base, "worklist_json": json.dumps(plan)})
    assert comparison["comparison_eligible_count"] == 2
    assert comparison["nondominated_candidate_ids"] == ["routine"]
    assert comparison["combined_portfolio_capacity_or_savings"] is None
    monkeypatch.setattr(routes.portfolio, "current_ideas", lambda: [saved(items[0])])
    _, v = send(client, "reconcile", base)
    assert v["matched_count"] == 1
    assert v["candidate_rows"][0]["saved_idea"]["revision"] == 1
    chosen, receipt = send(client, "select", {**base, "candidate_id": "exception"})
    assert json.loads(chosen["checkpoint_json"]) == json.loads(items[1]["checkpoint_json"])
    assert chosen["packet_preview"]["packet_sha256"] == receipt["packet_sha256"]
    assert receipt["ordinary_review_required_again"] is True
    assert receipt["approval_restored"] is False


@pytest.mark.parametrize("op", ["inventory", "worklist", "compare", "reconcile", "select"])
def test_authentication_and_request_shape(client, op):
    assert client.post(PREFIX+op, json={}).status_code == 403
    assert client.post(PREFIX+op, json={}, headers={"Authorization": "OWG-Session wrong"}).status_code == 403
    assert client.post(PREFIX+op, content="{}", headers=HEADER).status_code == 415
    assert client.post(PREFIX+op, json={"execution_authorized": True}, headers=HEADER).status_code == 422


def test_session_revocation_after_structural_replay(client, monkeypatch):
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    original = routes.documents
    def revoked(value, op):
        result = original(value, op)
        state["valid"] = False
        return result
    monkeypatch.setattr(routes, "documents", revoked)
    assert client.post(PREFIX+"inventory", json={"items": sample(), "confirmed": True}, headers=HEADER).status_code == 403


def test_static_exact_script(client):
    r = client.get("/ai-implementation-cross-packet.js")
    assert r.status_code == 200
    assert r.content == routes.SCRIPT.read_bytes()
    assert r.headers["cache-control"] == "no-store"
    assert client.get(PREFIX+"inventory").status_code == 405
