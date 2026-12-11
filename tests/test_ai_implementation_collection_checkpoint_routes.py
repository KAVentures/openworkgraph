"""Authenticated private collection checkpoint route replay and revocation."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_implementation_batch_routes as batch
from server import ai_implementation_collection_checkpoint_routes as routes
from test_ai_implementation_collection_checkpoint import inputs

HEADER = {"Authorization": "OWG-Session owner"}
CREATE = "/v1/ai-opportunity-handoff/evidence-collection-checkpoint"
RESTORE = "/v1/ai-opportunity-handoff/evidence-collection-restore"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


@pytest.mark.parametrize("stage", ["collection", "inspected", "selected_packet"])
def test_checkpoint_create_restore_exact_retained_stages(client, stage):
    x = inputs(stage)
    response = client.post(CREATE, json={"inputs": x, "confirmed": True}, headers=HEADER)
    assert response.status_code == 200, response.text
    value = response.json()
    assert value["retained_stage"] == stage
    assert "plan_json" not in value
    assert value["approval_restored"] is False
    assert value["final_editor_selection_restored"] is False
    assert value["external_sharing_authorized"] is False
    request = {"checkpoint_json": value["checkpoint_json"], "expected_checkpoint_sha256": value["checkpoint_sha256"], "confirmed": True}
    response = client.post(RESTORE, json=request, headers=HEADER)
    assert response.status_code == 200, response.text
    restored = response.json()
    assert restored["checkpoint_json"] == value["checkpoint_json"]
    assert restored["checkpoint_sha256"] == value["checkpoint_sha256"]
    assert json.loads(restored["plan_json"])["plan_sha256"] == x["plan_sha256"]
    assert (restored["report_json"] is not None) == (stage != "collection")
    assert (restored["receipt_json"] is not None) == (stage == "selected_packet")
    assert (restored["packet_preview"] is not None) == (stage == "selected_packet")
    assert restored["final_editor_selection_restored"] is False
    assert restored["approval_restored"] is False
    assert response.headers["cache-control"] == "no-store"


def test_reject_unauthorized_wrong_envelope_and_wrong_pin(client):
    request = {"inputs": inputs("collection"), "confirmed": True}
    assert client.post(CREATE, json=request).status_code == 403
    assert client.post(RESTORE, json={}).status_code == 403
    assert client.post(CREATE, content="{}", headers=HEADER).status_code == 415
    assert client.post(CREATE, json={**request, "approval": True}, headers=HEADER).status_code == 422
    assert client.post(CREATE, json={**request, "confirmed": False}, headers=HEADER).status_code == 422
    v = client.post(CREATE, json=request, headers=HEADER).json()
    restore = {"checkpoint_json": v["checkpoint_json"], "expected_checkpoint_sha256": v["checkpoint_sha256"], "confirmed": True}
    assert client.post(RESTORE, json={**restore, "expected_checkpoint_sha256": "0"*64}, headers=HEADER).status_code == 422
    assert client.post(RESTORE, json={**restore, "confirmed": False}, headers=HEADER).status_code == 422


def test_recheck_session_after_checkpoint_replay(client, monkeypatch):
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    original = routes.documents
    def revoked(value, restoring):
        result = original(value, restoring)
        state["valid"] = False
        return result
    monkeypatch.setattr(routes, "documents", revoked)
    assert client.post(CREATE, json={"inputs": inputs("collection"), "confirmed": True}, headers=HEADER).status_code == 403
