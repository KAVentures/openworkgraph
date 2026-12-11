"""Read-only authenticated fresh-revision checkpoint endpoints."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_implementation_batch_routes as batch
from server import ai_implementation_evidence_refresh_checkpoint_routes as routes
from test_ai_implementation_evidence_refresh_checkpoint import inputs

HEADER = {"Authorization": "OWG-Session owner"}
CREATE = "/v1/ai-opportunity-handoff/evidence-refresh-checkpoint"
RESTORE = "/v1/ai-opportunity-handoff/evidence-refresh-restore"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


@pytest.mark.parametrize("stage", ["comparison", "authoring", "reviewed_revision"])
def test_exact_create_and_restore_response(client, stage):
    x = inputs(stage)
    result = client.post(CREATE, json={"inputs": x, "confirmed": True}, headers=HEADER)
    assert result.status_code == 200, result.text
    value = result.json()
    assert value["retained_stage"] == stage
    assert value["approval_restored"] is False
    assert "original_packet_preview" not in value
    raw, pin = value["checkpoint_json"], value["checkpoint_sha256"]
    restored = client.post(RESTORE, json={"checkpoint_json": raw, "expected_checkpoint_sha256": pin, "confirmed": True}, headers=HEADER)
    assert restored.status_code == 200, restored.text
    data = restored.json()
    assert data["checkpoint_json"] == raw and data["checkpoint_sha256"] == pin
    assert data["original_packet_preview"]["packet_sha256"] == x["original_packet_sha256"]
    assert data["original_structural_preview"]["preview_sha256"] == x["original_preview_sha256"]
    assert data["fresh_packet_preview"]["packet_sha256"] == x["fresh_packet_sha256"]
    assert json.loads(data["comparison_json"])["comparison_sha256"] == x["comparison_sha256"]
    if stage == "comparison":
        assert data["authoring_json"] is None
    else:
        assert json.loads(data["authoring_json"])["authoring_sha256"] == x["authoring"]["authoring_sha256"]
    if stage == "reviewed_revision":
        assert json.loads(data["revision_json"])["revision_sha256"] == x["revision"]["revision_sha256"]
        assert data["fresh_structural_preview"]["preview_sha256"] == x["revision"]["fresh_structural_preview_sha256"]
    else:
        assert data["revision_json"] is None and data["fresh_structural_preview"] is None
    assert data["approval_restored"] is False
    assert data["execution_authorized"] is False
    assert restored.headers["cache-control"] == "no-store"


def test_reject_unauthorized_wrong_pin_and_wrong_envelope(client):
    req = {"inputs": inputs("comparison"), "confirmed": True}
    assert client.post(CREATE, json=req).status_code == 403
    assert client.post(RESTORE, json={}).status_code == 403
    assert client.post(CREATE, json={**req, "approval": True}, headers=HEADER).status_code == 422
    assert client.post(CREATE, json={**req, "confirmed": False}, headers=HEADER).status_code == 422
    data = client.post(CREATE, json=req, headers=HEADER).json()
    restore = {"checkpoint_json": data["checkpoint_json"], "expected_checkpoint_sha256": data["checkpoint_sha256"], "confirmed": True}
    assert client.post(RESTORE, json={**restore, "expected_checkpoint_sha256": "0"*64}, headers=HEADER).status_code == 422
    assert client.post(RESTORE, json={**restore, "confirmed": False}, headers=HEADER).status_code == 422
    assert client.post(RESTORE, json={**restore, "execute": True}, headers=HEADER).status_code == 422


def test_recheck_revocation_after_replay(client, monkeypatch):
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    original = routes.documents
    def revoked(payload, restoring):
        result = original(payload, restoring)
        state["valid"] = False
        return result
    monkeypatch.setattr(routes, "documents", revoked)
    assert client.post(CREATE, json={"inputs": inputs("comparison"), "confirmed": True}, headers=HEADER).status_code == 403
