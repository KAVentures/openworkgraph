"""Gateway proposal review rebuilds evidence server-side from an actor-scoped selection."""
from __future__ import annotations

from copy import deepcopy

from fastapi.testclient import TestClient

from gateway.app import create_app
from gateway.db import GatewayDB
from gateway.settings import GatewaySettings
from shared.external_ai_proposal import FORMAT, SECTIONS


def _event(event_id, at, app, session):
    return {"event_id": event_id, "observed_at": at, "schema_version": "1.0", "sensor_id": "desktop:test",
            "source": "desktop", "session_id": session, "app": app, "window_title": app,
            "event_type": "focus_span", "duration_seconds": 60,
            "metadata": {"privacy": {"typed_values": False, "clipboard_contents": False, "key_identities": False}}}


def test_gateway_proposal_review_uses_rebuilt_evidence(tmp_path):
    db = GatewayDB(f"sqlite:///{tmp_path / 'gateway.db'}")
    app = create_app(settings=GatewaySettings(database_url=db.database_url, admin_token="admin-secret",
                                              enrollment_token="enroll-secret", max_batch=100), db=db)
    with TestClient(app) as client:
        enroll = lambda actor: client.post("/v1/devices/enroll", headers={"Authorization": "Bearer enroll-secret"},
                                          json={"organization_id": "acme", "actor_id": actor, "device_id": actor + "-mac"}).json()
        alice, bob = enroll("alice"), enroll("bob")
        events = []
        for day in (1, 2, 3):
            for i, name in enumerate(("Gmail", "Salesforce", "Google Sheets")):
                events.append(_event(f"a{day}{i}", f"2026-10-0{day}T09:0{i}:00+00:00", name, f"s{day}"))
        assert client.post("/v1/evidence/batch", headers={"Authorization": f"Bearer {alice['token']}"},
                           json={"events": events}).status_code == 200
        token = lambda actor: client.post("/v1/admin/integration-tokens", headers={"Authorization": "Bearer admin-secret"},
                                          json={"organization_id": "acme", "actor_id": actor, "scopes": ["evidence:read"],
                                                "label": actor}).json()["token"]
        h = {"Authorization": f"Bearer {token('alice')}"}
        families = client.get("/v1/workflow-evidence/families", params={"min_runs": 2}, headers=h).json()
        ids = ",".join(families["candidate_clusters"][0]["execution_ids"][:2])
        got = client.get("/v1/workflow-evidence", params={"execution_ids": ids, "include_proposal_request": True}, headers=h)
        assert got.status_code == 200, got.text
        bundle = got.json()
        request = bundle["proposal_request"]
        run = bundle["canonical_evidence"][0]
        sections = {k: [{"kind": "unknown", "text": "Unresolved", "citations": []}] for k in SECTIONS}
        sections["goal"] = [{"kind": "observed", "text": "Mail then CRM",
                             "citations": [{"execution_id": run["execution_id"], "event_ref": run["events"][0]["event_ref"]}]}]
        proposal = {"format": FORMAT, "evidence_sha256": request["evidence_sha256"], "sections": sections}
        body = {"execution_ids": ids, "evidence_sha256": request["evidence_sha256"], "proposal": proposal}
        url = "/v1/workflow-evidence/proposal-review"
        ok = client.post(url, json=body, headers=h)
        assert ok.status_code == 200, ok.text
        assert ok.json()["distinct_cited_event_occurrences"] == 1 and ok.json()["execution_authorized"] is False
        assert client.post(url, json=body).status_code == 401
        forged = deepcopy(body)
        forged["proposal"]["sections"]["goal"][0]["citations"][0]["event_ref"] = "event:" + "f" * 16
        assert client.post(url, json=forged, headers=h).status_code == 422
        assert client.post(url, json={**body, "evidence_sha256": "0" * 64}, headers=h).status_code == 422
        assert client.post(url, json={**body, "extra": 1}, headers=h).status_code == 422
        bob_h = {"Authorization": f"Bearer {token('bob')}"}
        assert client.post(url, json=body, headers=bob_h).status_code in (400, 422)


def test_proposal_pin_preserves_material_coverage_but_not_implicit_read_clock():
    from gateway.workflow_evidence import proposal_pin_bundle
    from shared.external_ai_proposal import digest

    bundle = {"provenance": {"requested_window": {"since": None, "until": None},
                            "gateway_source_coverage": {"snapshot_until": "2026-12-07T10:00:00Z",
                                                        "effective_since": None, "source_limit_reached": False}},
              "canonical_evidence": [{"events": [{"event_ref": "event:1111111111111111"}]}]}
    later = deepcopy(bundle)
    later["provenance"]["gateway_source_coverage"]["snapshot_until"] = "2026-12-07T10:00:01Z"
    pin = digest(proposal_pin_bundle(bundle))
    assert digest(proposal_pin_bundle(later)) == pin
    assert "snapshot_until" in bundle["provenance"]["gateway_source_coverage"]
    later["provenance"]["gateway_source_coverage"]["effective_since"] = "2026-11-01T00:00:00Z"
    assert digest(proposal_pin_bundle(later)) != pin
    later = deepcopy(bundle)
    later["canonical_evidence"][0]["events"][0]["event_ref"] = "event:2222222222222222"
    assert digest(proposal_pin_bundle(later)) != pin
    explicit = deepcopy(bundle)
    explicit["provenance"]["requested_window"]["until"] = "2026-12-07T10:00:00Z"
    assert proposal_pin_bundle(explicit) == explicit
    changed = deepcopy(explicit)
    changed['provenance']['gateway_source_coverage']['snapshot_until'] = '2026-12-07T10:00:01Z'
    assert digest(proposal_pin_bundle(changed)) != digest(proposal_pin_bundle(explicit))
