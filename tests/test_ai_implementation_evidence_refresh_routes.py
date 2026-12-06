"""Local authenticated evidence-refresh routes, exact bytes and no authority."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_implementation_batch_routes as batch
from server import ai_implementation_evidence_refresh_routes as routes
from shared import ai_implementation_review as contract
from test_ai_implementation_evidence_refresh import evidence, setup
from test_ai_implementation_review import proposal

HEADER = {"Authorization": "OWG-Session owner"}
PREFIX = "/v1/ai-opportunity-handoff/evidence-refresh-"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def payload():
    a, p, b, opts = setup([evidence(duration=1.0)], [evidence(duration=1, window={"fresh": True})])
    return {"original_sources": [json.dumps(s) for s in a], "original_proposal_json": json.dumps(p),
            "fresh_sources": [json.dumps(s) for s in b], **opts}, b


def send(client, operation, value):
    result = client.post(PREFIX + operation, json=value, headers=HEADER)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["operation"] == operation and data["execution_authorized"] is False
    assert data["external_sharing_authorized"] is False and data["portfolio_written"] is False
    return data, json.loads(data["artifact_json"])


def test_real_local_compare_author_review_with_numeric_payload_and_fresh_preview(client):
    req, b = payload()
    response, comparison = send(client, "compare", req)
    assert response["artifact_sha256"] == comparison["comparison_sha256"]
    assert comparison["event_rows"][0]["unique_payload_field_changes"]["changed_value_fields"] == ["duration_seconds"]
    auth_req = {**req, "expected_comparison_sha256": response["artifact_sha256"], "include_original_evidence": False}
    auth, authoring = send(client, "author", auth_req)
    assert authoring["original_evidence_json"] is None
    assert json.loads(authoring["fresh_evidence_json"])["packet_sha256"] == req["fresh_packet_sha256"]
    revised = proposal(b)
    review_req = {**auth_req, "expected_authoring_sha256": auth["artifact_sha256"], "revised_proposal_json": json.dumps(revised)}
    data, review = send(client, "review", review_req)
    assert review["fresh_proposal_sha256"] == contract._digest(revised)
    assert review["fresh_structural_preview_sha256"] == data["fresh_structural_preview"]["preview_sha256"]
    assert data["fresh_packet_preview"]["packet_sha256"] == req["fresh_packet_sha256"]
    assert data["fresh_structural_preview"]["state_on_create"] == "idea"
    assert data["fresh_structural_preview"]["assessment_on_create"] is None


@pytest.mark.parametrize("operation", ["compare", "author", "review"])
def test_require_dashboard_auth_before_parsing(client, operation):
    req, _ = payload()
    assert client.post(PREFIX + operation, json=req).status_code == 403
    assert client.post(PREFIX + operation, json=req, headers={"Authorization": "OWG-Session wrong"}).status_code == 403
    assert client.post(PREFIX + operation, content="{}", headers=HEADER).status_code == 415


@pytest.mark.parametrize("change", ["extra_field", "no_confirmation", "wrong_packet", "wrong_original_pin", "duplicate_keys", "nonfinite", "wrong_source_type"])
def test_refuse_exact_input_errors(client, change):
    req, _ = payload()
    if change == "extra_field":
        req["execute"] = True
    elif change == "no_confirmation":
        req["confirmed"] = False
    elif change == "wrong_packet":
        req["fresh_packet_sha256"] = "0"*64
    elif change == "wrong_original_pin":
        req["original_proposal_sha256"] = "0"*64
    elif change == "duplicate_keys":
        req["original_proposal_json"] = '{"format":"a","format":"b"}'
    elif change == "nonfinite":
        req["fresh_sources"] = ['{"duration":NaN}']
    elif change == "wrong_source_type":
        req["fresh_sources"] = [123]
    assert client.post(PREFIX+"compare", json=req, headers=HEADER).status_code == 422


def test_budget_and_revocation_after_computation(client, monkeypatch):
    req, _ = payload()
    monkeypatch.setattr(batch, "MAX_REQUEST", 20)
    assert client.post(PREFIX+"compare", json=req, headers=HEADER).status_code == 413
    monkeypatch.setattr(batch, "MAX_REQUEST", 8*1024*1024)
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    original = routes.documents
    def revoked(value, operation):
        result = original(value, operation)
        state["valid"] = False
        return result
    monkeypatch.setattr(routes, "documents", revoked)
    assert client.post(PREFIX+"compare", json=req, headers=HEADER).status_code == 403


def test_static_script_exact_and_read_only(client):
    r = client.get("/ai-implementation-evidence-refresh.js")
    assert r.status_code == 200 and r.content == routes.SCRIPT.read_bytes()
    assert r.headers["cache-control"] == "no-store"
    assert client.post("/ai-implementation-evidence-refresh.js", json={}).status_code == 405
    assert client.get(PREFIX+"compare").status_code == 405
