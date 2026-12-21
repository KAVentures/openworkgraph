"""The scorecard page scores an uploaded packet locally and returns only aggregates."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from evals.human_agent_scorecard import MAX_INPUT_BYTES, scorecard
from server import human_agent_scorecard_routes as routes
from server.module_registry import MANIFESTS, ModuleRegistry
from test_human_agent_scorecard import fixture

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "/v1/evaluations/human-agent-scorecard"
STATIC = ("/human-agent-scorecard", "/scorecard-packet.js", "/human-agent-scorecard.js")


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(routes, "dashboard_session_valid", lambda token: token == "owner")
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as test_client:
        yield test_client


OWNER = {"Authorization": "OWG-Session owner"}


def test_routes_are_owned_by_the_scorecard_module_and_linked_from_the_dashboard():
    paths = {(route.path, method) for route in routes.router.routes for method in route.methods}
    assert paths == {(ENDPOINT, "POST"), *((path, "GET") for path in STATIC)}
    registry = ModuleRegistry()
    registry.claim("human-agent-scorecard", "server.human_agent_scorecard_routes", routes.router)
    assert registry.owner("POST", ENDPOINT) == "human-agent-scorecard"
    manifest = next(item for item in MANIFESTS if item.key == "human-agent-scorecard")
    assert manifest.auxiliary_static_routes == STATIC[:2]
    assert all((ROOT / path).is_file() for path in (*manifest.dashboard_assets, *manifest.docs, *manifest.tests))
    assert "scorer.href = '/human-agent-scorecard'" in (ROOT / "dashboard" / "human_agent_scorecard.js").read_text(encoding="utf-8")


def test_static_page_is_locked_down(client):
    for path in STATIC:
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"
    csp = client.get(STATIC[0]).headers["content-security-policy"]
    assert "default-src 'none'" in csp and "connect-src 'self'" in csp and "frame-ancestors 'none'" in csp


def test_scoring_needs_a_dashboard_session(client):
    for headers in ({}, {"Authorization": "OWG-Session wrong"}, {"Authorization": "Bearer owner"}):
        assert client.post(ENDPOINT, json=fixture(), headers=headers).status_code == 403


def test_valid_packet_returns_the_same_aggregate_report_as_the_offline_scorer(client):
    packet = fixture()
    response = client.post(ENDPOINT, json=packet, headers=OWNER)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == json.loads(json.dumps(scorecard(packet)))
    text = response.text
    for row in packet["reviewed_runs"]:
        for key in ("case_ref", "run_ref", "reviewer_ref", "executor_ref", "review_evidence_sha256"):
            assert row[key] not in text


def test_refusals_name_the_rule_without_echoing_the_packet(client):
    packet = fixture()
    marker = "PRIVATE-MARKER-" + "f" * 20
    packet["reviewed_runs"][0]["reviewer_ref"] = packet["reviewed_runs"][0]["executor_ref"]
    response = client.post(ENDPOINT, json=packet, headers=OWNER)
    assert response.status_code == 422
    assert response.json()["detail"] == "No report produced: reviewer must be distinct from declared executor"
    broken = deepcopy(fixture())
    broken["enrolled_cases"][0]["case_ref"] = marker
    response = client.post(ENDPOINT, json=broken, headers=OWNER)
    assert response.status_code == 422 and marker not in response.text


def test_body_must_be_bounded_strict_json(client):
    raw = json.dumps(fixture())
    duplicate = raw[:-1] + ', "format": "owg.human-agent-baseline.v1"}'
    assert client.post(ENDPOINT, content=duplicate, headers={**OWNER, "Content-Type": "application/json"}).status_code == 422
    assert client.post(ENDPOINT, content='{"x": NaN}', headers={**OWNER, "Content-Type": "application/json"}).status_code == 422
    assert client.post(ENDPOINT, content=raw, headers={**OWNER, "Content-Type": "text/plain"}).status_code == 415
    oversized = b'{"pad": "' + b"x" * MAX_INPUT_BYTES + b'"}'
    assert client.post(ENDPOINT, content=oversized, headers={**OWNER, "Content-Type": "application/json"}).status_code == 413


def test_secure_app_serves_the_page_and_requires_a_session(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    from server import local_auth
    from server.secure_app import app

    with TestClient(app) as test_client:
        assert test_client.get(STATIC[0]).status_code == 200
        assert test_client.post(ENDPOINT, json=fixture()).status_code in (401, 403)
        session = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
        response = test_client.post(ENDPOINT, json=fixture(), headers=session)
        assert response.status_code == 200 and response.json()["complete_pairs"] == 2


def test_packaged_route_loads_without_development_evals():
    import subprocess
    import sys

    subprocess.run([sys.executable, "-c", """
import sys
sys.modules['evals'] = None
from server.human_agent_scorecard_routes import scorecard
assert scorecard.__module__ == 'shared.human_agent_scorecard'
"""], cwd=ROOT, check=True, timeout=60)
