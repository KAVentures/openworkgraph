"""Read-only authenticated current saved continuation, actual local idea store."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import automation_pipeline as pipe
from server import ai_implementation_batch_routes as batch
from server import ai_implementation_cross_packet_continue_routes as routes
from shared import ai_implementation_cross_packet_portfolio as c
from test_ai_implementation_cross_packet_planning_persistence import setup

PATH = "/v1/ai-opportunity-handoff/cross-packet-continue"
HEADER = {"Authorization": "OWG-Session owner"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(pipe, "DATA_DIR", tmp_path)
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def request(items, inv, purpose):
    recon = c.reconcile(items, inv["inventory_sha256"], pipe.pipeline()["ideas"], True)
    return {"items": items, "expected_inventory_sha256": inv["inventory_sha256"],
            "expected_reconciliation_sha256": recon["reconciliation_sha256"],
            "candidate_id": "routine", "purpose": purpose, "confirmed": True}


@pytest.mark.parametrize("purpose", ["open_saved_idea", "prepare_shadow_draft"])
def test_current_idea_and_exact_original_inputs_read_only(client, purpose):
    items, inv, _, target, *_ = setup()
    before = pipe.pipeline()["ideas"]
    req = request(items, inv, purpose)
    response = client.post(PATH, json=req, headers=HEADER)
    assert response.status_code == 200, response.text
    result = response.json()
    v = json.loads(result["receipt_json"])
    assert v["saved_idea_id"] == target["idea_id"]
    assert v["saved_idea_revision"] == target["revision"]
    assert result["continuation_sha256"] == v["continuation_sha256"]
    assert result["portfolio_written"] is False
    assert result["execution_authorized"] is False
    if purpose == "open_saved_idea":
        assert result["checkpoint_json"] is None and result["packet_preview"] is None
    else:
        assert json.loads(result["checkpoint_json"]) == json.loads(items[0]["checkpoint_json"])
        assert result["packet_preview"]["packet_sha256"] == v["packet_sha256"]
        assert v["shadow_draft_human_review_required"] is True
    assert pipe.pipeline()["ideas"] == before
    assert response.headers["cache-control"] == "no-store"


def test_stale_current_revision_auth_revocation_and_request_shape(client, monkeypatch):
    items, inv, _, target, *_ = setup()
    req = request(items, inv, "prepare_shadow_draft")
    pipe.plan(target["idea_id"], {"expected_revision": target["revision"], "owner": "Changed"})
    assert client.post(PATH, json=req, headers=HEADER).status_code == 422
    req = request(items, inv, "prepare_shadow_draft")
    assert client.post(PATH, json=req).status_code == 403
    assert client.post(PATH, json={**req, "confirmed": False}, headers=HEADER).status_code == 422
    assert client.post(PATH, json={**req, "purpose": "deploy"}, headers=HEADER).status_code == 422
    assert client.post(PATH, json={**req, "approval": True}, headers=HEADER).status_code == 422
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    original = routes.continuation.prepare
    def revoked(*a, **k):
        value = original(*a, **k)
        state["valid"] = False
        return value
    monkeypatch.setattr(routes.continuation, "prepare", revoked)
    before = pipe.pipeline()["ideas"]
    assert client.post(PATH, json=req, headers=HEADER).status_code == 403
    assert pipe.pipeline()["ideas"] == before
    script = client.get("/ai-implementation-cross-packet-continue.js")
    assert script.status_code == 200 and script.headers["cache-control"] == "no-store"
    assert script.content == routes.SCRIPT.read_bytes()
