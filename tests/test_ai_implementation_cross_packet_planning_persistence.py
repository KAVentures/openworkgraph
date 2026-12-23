"""Actual local pipeline mutation, stale snapshots and graph checks."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import automation_pipeline as pipe
from server import ai_implementation_batch_routes as batch
from server import ai_implementation_cross_packet_planning_routes as routes
from shared import ai_implementation_cross_packet_portfolio as c
from shared import ai_opportunity_handoff as handoff
from test_ai_implementation_cross_packet_portfolio import sample, assess, work

PREFIX = "/v1/ai-opportunity-handoff/cross-packet-planning-"
HEADER = {"Authorization": "OWG-Session owner"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(pipe, "DATA_DIR", tmp_path)
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def create(item):
    cp, _, ordinary, proposal = c.candidate_checkpoint(item["checkpoint_json"])
    draft = {"sources": [json.loads(s) for s in cp["sources"]], "proposal": proposal,
             "title": cp["draft"]["title"], "description": cp["draft"]["description"]}
    idea, lineage = handoff.confirm({"draft": draft, "expected_preview_sha256": ordinary["preview_sha256"], "confirm_create_idea": True})
    return pipe.create_from_ai_review(idea, lineage)


def setup():
    items = sample()[:3]
    inv, plan = work(items, {"routine": assess(deps=["exception"], cost=("100", "300")),
                            "exception": assess(deps=["unrelated"]), "unrelated": assess()})
    target, dependency, transitive = [create(i) for i in items]
    external = pipe.create({"title": "Unrelated existing dependency"})
    target = pipe.plan(target["idea_id"], {"owner": "Owner", "team": "Team", "target_quarter": "2027-Q1",
        "budget": None, "depends_on": [external["idea_id"]], "expected_revision": target["revision"]})
    return items, inv, plan, target, dependency, transitive, external


def request(items, inv, plan):
    comparison = c.compare(items, inv["inventory_sha256"], plan, True)
    recon = c.reconcile(items, inv["inventory_sha256"], pipe.pipeline()["ideas"], True)
    return {"items": items, "expected_inventory_sha256": inv["inventory_sha256"], "worklist_json": json.dumps(plan),
            "expected_comparison_sha256": comparison["comparison_sha256"], "expected_reconciliation_sha256": recon["reconciliation_sha256"],
            "candidate_id": "routine", "budget_estimate": "150.25", "confirmed": True}


def test_persist_single_existing_planning_and_refuse_replay(client):
    items, inv, plan, target, dep, transitive, external = setup()
    req = request(items, inv, plan)
    before = pipe.get(target["idea_id"])
    dep_before = pipe.get(dep["idea_id"])
    r = client.post(PREFIX+"preview", json=req, headers=HEADER)
    assert r.status_code == 200, r.text
    preview = r.json()
    assert pipe.get(target["idea_id"]) == before
    assert preview["portfolio_written"] is False
    confirm = {**req, "expected_preview_sha256": preview["preview_sha256"], "confirm_save_planning": True}
    r = client.post(PREFIX+"confirm", json=confirm, headers=HEADER)
    assert r.status_code == 200, r.text
    result = r.json()
    after = pipe.get(target["idea_id"])
    assert result["revision"] == before["revision"]+1 == after["revision"]
    assert result["portfolio_written"] is True
    assert result["approval_changed"] is False and result["assessment_changed"] is False
    assert after["assessment"] == before["assessment"] and after["state"] == before["state"]
    assert after["execution_authorized"] is False
    assert after["planning"]["budget"] == {"amount": 150.25, "currency": "SEK", "basis": "estimate"}
    assert after["planning"]["owner"] == "Owner" and after["planning"]["team"] == "Team"
    assert after["planning"]["target_quarter"] == "2027-Q1"
    assert set(after["planning"]["depends_on"]) == {dep["idea_id"], external["idea_id"]}
    assert transitive["idea_id"] not in after["planning"]["depends_on"]
    assert pipe.get(dep["idea_id"]) == dep_before
    assert after["history"][-1]["action"] == "planning_saved"
    assert client.post(PREFIX+"confirm", json=confirm, headers=HEADER).status_code == 422
    assert pipe.get(target["idea_id"]) == after


def test_refuse_new_dependency_cycle_and_stale_saved_portfolio(client):
    items, inv, plan, target, dep, transitive, external = setup()
    before = pipe.get(target["idea_id"])
    req = request(items, inv, plan)
    preview = client.post(PREFIX+"preview", json=req, headers=HEADER).json()
    pipe.plan(dep["idea_id"], {"depends_on": [target["idea_id"]], "expected_revision": dep["revision"]})
    r = client.post(PREFIX+"confirm", json={**req, "expected_preview_sha256": preview["preview_sha256"],
                                          "confirm_save_planning": True}, headers=HEADER)
    assert r.status_code == 422
    assert pipe.get(target["idea_id"]) == before
    r = client.post(PREFIX+"preview", json=request(items, inv, plan), headers=HEADER)
    assert r.status_code == 422
    assert pipe.get(target["idea_id"]) == before


def test_authentication_and_revocation_before_write(client, monkeypatch):
    items, inv, plan, target, dep, transitive, external = setup()
    req = request(items, inv, plan)
    preview = client.post(PREFIX+"preview", json=req, headers=HEADER).json()
    before = pipe.get(target["idea_id"])
    confirm = {**req, "expected_preview_sha256": preview["preview_sha256"], "confirm_save_planning": True}
    assert client.post(PREFIX+"confirm", json=confirm).status_code == 403
    assert client.post(PREFIX+"confirm", json={**confirm, "confirm_save_planning": False}, headers=HEADER).status_code == 422
    original = routes.planning.preview
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    def revoked(*a, **k):
        value = original(*a, **k)
        state["valid"] = False
        return value
    monkeypatch.setattr(routes.planning, "preview", revoked)
    assert client.post(PREFIX+"confirm", json=confirm, headers=HEADER).status_code == 403
    assert pipe.get(target["idea_id"]) == before


def test_single_preview_and_write_share_cross_process_sqlite_boundary(client, monkeypatch):
    import sqlite3
    from contextlib import closing
    items, inv, plan, target, dep, transitive, external = setup()
    req = request(items, inv, plan)
    preview = client.post(PREFIX+"preview", json=req, headers=HEADER).json()
    original = routes.planning.preview
    blocked = []
    def competing_writer(*a, **k):
        value = original(*a, **k)
        # Separate SQLite connection represents a competing local process.
        # The writer lock must already be held when current preview returns.
        with closing(sqlite3.connect(str(pipe.DATA_DIR/"automation_pipeline.sqlite3"), timeout=0)) as conn:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                conn.execute("BEGIN IMMEDIATE")
            blocked.append(True)
        return value
    monkeypatch.setattr(routes.planning, "preview", competing_writer)
    r = client.post(PREFIX+"confirm", json={**req, "expected_preview_sha256": preview["preview_sha256"],
                                         "confirm_save_planning": True}, headers=HEADER)
    assert r.status_code == 200, r.text
    assert blocked == [True]
    assert pipe.get(dep["idea_id"])["revision"] == dep["revision"]


def test_single_revocation_after_update_rolls_back(client, monkeypatch):
    items, inv, plan, target, dep, transitive, external = setup()
    req = request(items, inv, plan)
    preview = client.post(PREFIX+"preview", json=req, headers=HEADER).json()
    before = pipe.get(target["idea_id"])
    original = pipe._save_planning
    state = {"valid": True}
    monkeypatch.setattr(batch, "dashboard_session_valid", lambda _: state["valid"])
    def revoked(*a, **k):
        result = original(*a, **k)
        state["valid"] = False
        return result
    monkeypatch.setattr(pipe, "_save_planning", revoked)
    r = client.post(PREFIX+"confirm", json={**req, "expected_preview_sha256": preview["preview_sha256"],
                                         "confirm_save_planning": True}, headers=HEADER)
    assert r.status_code == 403
    assert pipe.get(target["idea_id"]) == before
