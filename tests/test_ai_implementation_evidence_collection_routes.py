"""Local authenticated collection routes preserve exact source response bytes."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_implementation_batch_routes as batch
from server import ai_implementation_evidence_collection_routes as routes
from test_ai_implementation_evidence_collection import window, retrieved, failed, selection

PREFIX = "/v1/ai-opportunity-handoff/evidence-collection-"
HEADER = {"Authorization": "OWG-Session owner"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def freeze_spec():
    return {"scope_label": "Selected sample", "selection_note": "Explicit limits",
            "windows": [window(), window("missing", "2026-11-21T10:00:00.000Z", "2026-11-21T12:00:00.000Z",
                                         ids=["execution:"+"c"*16], purpose="exception_examples")]}


def send(client, op, req):
    response = client.post(PREFIX+op, json=req, headers=HEADER)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["operation"] == op
    assert result["execution_authorized"] is False
    assert result["external_sharing_authorized"] is False
    assert result["external_model_invoked"] is False
    assert result["portfolio_written"] is False
    assert response.headers["cache-control"] == "no-store"
    return result, json.loads(result["artifact_json"])


def test_exact_plan_report_and_partial_ordinary_packet(client):
    spec = freeze_spec()
    frozen, plan = send(client, "freeze", {"spec": spec, "confirmed": True})
    a, b = spec["windows"]
    reads = [retrieved(a, duration=1.0), failed(b, "request_refused")]
    req = {"plan_json": frozen["artifact_json"], "expected_plan_sha256": frozen["artifact_sha256"],
           "reads": reads, "confirmed": True}
    inspected, report = send(client, "inspect", req)
    assert report["counts"]["state_counts"]["request_refused"] == 1
    assert report["counts"]["retained_event_occurrence_count"] == 1
    select = selection(plan, ["routine"], omission_note="Explicitly reviewed unavailable exceptions", confirm_omissions_reviewed=True)
    prepared, receipt = send(client, "prepare", {**req, "expected_report_sha256": inspected["artifact_sha256"], "selection": select})
    packet = prepared["packet_preview"]
    assert packet["packet_sha256"] == receipt["packet_sha256"]
    assert packet["event_count"] == 1
    assert '"duration_seconds":1.0' in packet["packet_json"]
    assert receipt["excluded_window_rows"][0]["window_id"] == "missing"
    assert receipt["representative_sample_verified"] is False
    auth, authored = send(client, "author", {**req, "expected_report_sha256": inspected["artifact_sha256"],
        "selection": select, "expected_selection_sha256": prepared["artifact_sha256"],
        "authoring_options": {"representation": "original", "include_declared_notes": False}})
    assert auth["plan_sha256"] == frozen["artifact_sha256"]
    assert authored["packet_json"] == packet["packet_json"]
    assert authored["collection_context"]["omitted_scope_summary"]["omitted_unretained_window_count"] == 1
    assert authored["collection_context"]["declared_notes"] is None
    assert "packet_preview" not in auth



@pytest.mark.parametrize("op", ["freeze", "inspect", "prepare", "author"])
def test_authentication_and_media_type(client, op):
    assert client.post(PREFIX+op, json={}).status_code == 403
    assert client.post(PREFIX+op, json={}, headers={"Authorization": "OWG-Session wrong"}).status_code == 403
    assert client.post(PREFIX+op, content="{}", headers=HEADER).status_code == 415


def test_refuse_exact_wrong_inputs_and_revocation(client, monkeypatch):
    req = {"spec": freeze_spec(), "confirmed": True}
    assert client.post(PREFIX+"freeze", json={**req, "execution_authorized": True}, headers=HEADER).status_code == 422
    assert client.post(PREFIX+"freeze", json={**req, "confirmed": False}, headers=HEADER).status_code == 422
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    original = routes.documents
    def revoked(value, op):
        result = original(value, op)
        state["valid"] = False
        return result
    monkeypatch.setattr(routes, "documents", revoked)
    assert client.post(PREFIX+"freeze", json=req, headers=HEADER).status_code == 403


def test_static_exact_script(client):
    r = client.get("/ai-implementation-evidence-collection.js")
    assert r.status_code == 200 and r.content == routes.SCRIPT.read_bytes()
    assert r.headers["cache-control"] == "no-store"
    assert client.get(PREFIX+"freeze").status_code == 405
