"""Authenticated, exact read-only claim review routes."""
import copy
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_implementation_batch_routes as batch
from server import ai_implementation_claim_review_routes as routes
from test_ai_implementation_claim_review import original, declare

PREFIX = "/v1/ai-opportunity-handoff/claim-review-"
HEADER = {"Authorization": "OWG-Session owner"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def payload():
    b, pp, inv = original()
    return {"sources": [json.dumps(s) for s in b["sources"]], "proposal_json": json.dumps(b["proposal"]),
            "title": b["title"], "description": b["description"], "expected_preview_sha256": pp}, b


def send(client, op, req):
    result = client.post(PREFIX + op, json=req, headers=HEADER)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["operation"] == op
    assert data["execution_authorized"] is False
    assert data["external_sharing_authorized"] is False
    assert data["portfolio_written"] is False
    assert data["knowledge_written"] is False
    assert result.headers["cache-control"] == "no-store"
    return data, json.loads(data["artifact_json"])


def test_exact_full_review_feedback_and_candidate(client):
    req, b = payload()
    response, inv = send(client, "inventory", req)
    inv_req = {**req, "expected_inventory_sha256": response["artifact_sha256"]}
    spec = {"reviewer_id": "reviewer_a", "review_policy_sha256": "a"*64,
            "declared_review_scope": "Selected exact work only", "required_reviewer_count": 2}
    frozen, plan = send(client, "freeze", {**inv_req, "plan_spec": spec, "confirmed": True})
    plan_req = {**inv_req, "plan_json": frozen["artifact_json"], "expected_plan_sha256": frozen["artifact_sha256"]}
    reviews = [declare(inv, plan), declare(inv, plan, "reviewer_b", "7")]
    reviews[1]["row_dispositions"][0]["disposition"] = "requires_revision"
    result, review = send(client, "review", {**plan_req, "reviewer_specs": reviews, "confirmed": True})
    assert review["different_disposition_count"] == 1
    review_req = {**plan_req, "review_json": result["artifact_json"], "expected_review_sha256": result["artifact_sha256"]}
    restored, restored_review = send(client, "revalidate", {**review_req, "confirmed": True})
    assert restored_review == review
    assert restored["artifact_json"] == result["artifact_json"]
    f, feedback = send(client, "feedback", {**review_req, "include_original_evidence": False, "confirmed": True})
    assert feedback["original_evidence_json"] is None
    candidate = copy.deepcopy(b["proposal"])
    candidate["steps"][0]["text"] = "Explicit independently reviewed revision"
    _, v = send(client, "candidate", {**review_req, "include_original_evidence": False,
        "expected_feedback_sha256": f["artifact_sha256"], "candidate_proposal_json": json.dumps(candidate), "confirmed": True})
    assert v["candidate_ordinary_review_required"] is True
    assert v["candidate_human_review_required"] is True


@pytest.mark.parametrize("op", ["inventory", "freeze", "review", "revalidate", "feedback", "candidate"])
def test_reject_unauthorized_before_parse(client, op):
    assert client.post(PREFIX+op, json={}).status_code == 403
    assert client.post(PREFIX+op, json={}, headers={"Authorization": "OWG-Session wrong"}).status_code == 403
    assert client.post(PREFIX+op, content="{}", headers=HEADER).status_code == 415


@pytest.mark.parametrize("change", ["wrong_pin", "extra_field", "duplicate_json", "nonfinite", "wrong_sources"])
def test_exact_original_inputs_required(client, change):
    req, _ = payload()
    if change == "wrong_pin":
        req["expected_preview_sha256"] = "0"*64
    elif change == "extra_field":
        req["execution_authorized"] = True
    elif change == "duplicate_json":
        req["proposal_json"] = '{"format":"a","format":"b"}'
    elif change == "nonfinite":
        req["sources"] = ['{"x": NaN}']
    else:
        req["sources"] = [{}]
    assert client.post(PREFIX+"inventory", json=req, headers=HEADER).status_code == 422


def test_no_store_script_and_revocation(client, monkeypatch):
    script = client.get("/ai-implementation-claim-review.js")
    assert script.status_code == 200
    assert script.content == routes.SCRIPT.read_bytes()
    assert script.headers["cache-control"] == "no-store"
    assert client.post("/ai-implementation-claim-review.js", json={}).status_code == 405
    req, _ = payload()
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: state["valid"])
    original = routes.documents

    def revoked(value, op):
        result = original(value, op)
        state["valid"] = False
        return result

    monkeypatch.setattr(routes, "documents", revoked)
    assert client.post(PREFIX+"inventory", json=req, headers=HEADER).status_code == 403
