"""Local authenticated workspace and external advice endpoints."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_implementation_batch_routes as batch
from server import ai_implementation_cross_packet_workspace_routes as routes
from test_ai_implementation_cross_packet_workspace import inputs
from test_ai_implementation_cross_packet_advice import fixture, returned

PREFIX = "/v1/ai-opportunity-handoff/cross-packet-"
HEADER = {"Authorization": "OWG-Session owner"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def call(client, operation, payload):
    r = client.post(PREFIX+operation, json=payload, headers=HEADER)
    assert r.status_code == 200, r.text
    result = r.json()
    assert r.headers["cache-control"] == "no-store"
    assert result["operation"] == operation
    for flag in ("execution_authorized", "portfolio_written", "external_model_invoked", "external_sharing_authorized"):
        assert result[flag] is False
    return result


@pytest.mark.parametrize("compared", [False, True])
def test_private_workspace_roundtrip(client, compared):
    x = inputs(compared)
    created = call(client, "workspace-create", {"inputs": x, "confirmed": True})
    assert "inventory_json" not in created
    restored = call(client, "workspace-restore", {"workspace_json": created["workspace_json"],
        "expected_workspace_sha256": created["workspace_sha256"], "confirmed": True})
    assert restored["workspace_json"] == created["workspace_json"]
    assert json.loads(restored["inventory_json"])["inventory_sha256"] == x["inventory_sha256"]
    assert (restored["comparison_json"] is not None) is compared
    if compared:
        assert json.loads(restored["comparison_json"])["comparison_sha256"] == x["comparison_sha256"]
    assert restored["current_portfolio_snapshot_restored"] is False
    assert restored["editor_selection_restored"] is False
    assert restored["final_confirmation_restored"] is False


def test_prepare_returned_advice_and_unconfirmed_draft(client):
    items, inv, scope, handoff = fixture()
    base = {"items": items, "expected_inventory_sha256": inv["inventory_sha256"], "scope": scope, "confirmed": True}
    h = call(client, "advice-prepare", base)
    assert json.loads(h["artifact_json"]) == handoff
    q = call(client, "advice-review", {**base, "expected_handoff_sha256": h["artifact_sha256"],
                                      "advice_json": json.dumps(returned(handoff))})
    report = json.loads(q["artifact_json"])
    assert report["draft_worklist"]["confirm_human_reviewed_assumptions"] is False
    assert report["human_reviewed_assumptions"] is False
    assert report["ordinary_comparison_performed"] is False


@pytest.mark.parametrize("operation", ["workspace-create", "workspace-restore", "advice-prepare", "advice-review"])
def test_dashboard_auth_and_exact_fields(client, operation):
    assert client.post(PREFIX+operation, json={}).status_code == 403
    assert client.post(PREFIX+operation, json={}, headers={"Authorization": "OWG-Session invalid"}).status_code == 403
    assert client.post(PREFIX+operation, content="{}", headers=HEADER).status_code == 415
    assert client.post(PREFIX+operation, json={"execution_authorized": True}, headers=HEADER).status_code == 422


def test_session_revocation_after_replay(client, monkeypatch):
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    original = routes.documents
    def revoked(value, op):
        result = original(value, op)
        state["valid"] = False
        return result
    monkeypatch.setattr(routes, "documents", revoked)
    assert client.post(PREFIX+"workspace-create", json={"inputs": inputs(), "confirmed": True}, headers=HEADER).status_code == 403


@pytest.mark.parametrize("name", ["workspace", "advice"])
def test_exact_static_script(client, name):
    r = client.get("/ai-implementation-cross-packet-"+name+".js")
    assert r.status_code == 200
    assert r.content == (routes.DASHBOARD / ("ai_implementation_cross_packet_"+name+".js")).read_bytes()
    assert r.headers["cache-control"] == "no-store"
