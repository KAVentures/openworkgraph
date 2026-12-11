"""Gateway proposal review rebuilds evidence server-side from an actor-scoped selection."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import sqlite3

import pytest
from fastapi.testclient import TestClient

from gateway.app import create_app
from gateway.db import GatewayDB
from gateway.settings import GatewaySettings
from gateway.auth import Principal
from gateway.lifecycle import count_evidence, delete_evidence, evidence_deletion_generation, set_retention_policy
from gateway.workflow_evidence import proposal_pin_bundle, workflow_evidence
from shared.external_ai_proposal import FORMAT, SECTIONS, digest
from shared.time_utils import normalize_timestamp


def _event(event_id, at, app, session):
    return {"event_id": event_id, "observed_at": at, "schema_version": "1.0", "sensor_id": "desktop:test",
            "source": "desktop", "session_id": session, "app": app, "window_title": app,
            "event_type": "focus_span", "duration_seconds": 60,
            "metadata": {"privacy": {"typed_values": False, "clipboard_contents": False, "key_identities": False}}}


_END = "2026-10-04T00:00:00+00:00"


@pytest.mark.parametrize("selector_kind, selection", [
    ("explicit", {}),
    ("explicit", {"until": _END}),
    ("explicit", {"since": "2026-10-01T00:00:00+00:00", "until": _END}),
    ("explicit", {"until": _END, "source_event_limit": 10}),
    ("explicit", {"until": _END, "max_runs": 1}),
    ("explicit", {"until": _END, "source_event_limit": 10, "max_runs": 1}),
    ("explicit", {"until": _END, "max_events_per_run": 1}),
    ("family", {"until": _END}),
    ("family", {"until": _END, "source_event_limit": 10, "max_runs": 1}),
], ids=["implicit-end", "explicit-end", "explicit-window", "source-limit", "run-limit", "both-limits",
        "event-limit", "family", "bounded-family"])
def test_gateway_proposal_review_uses_rebuilt_evidence(tmp_path, monkeypatch, selector_kind, selection):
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
        selector = {"execution_ids": ids}
        if selector_kind == "family":
            seed = client.get("/v1/workflow-evidence", params={"execution_ids": ids, "until": _END}, headers=h)
            assert seed.status_code == 200, seed.text
            selector = {"family_key": seed.json()["selector"]["family_keys_present"][0]}
        got = client.get("/v1/workflow-evidence", params={**selector, "include_proposal_request": True, **selection}, headers=h)
        assert got.status_code == 200, got.text
        bundle = got.json()
        request = bundle.pop("proposal_request")
        # Preparation returns exactly the normalized pin bundle. Implicit
        # transport clocks are absent; explicit snapshot bounds remain pinned.
        assert digest(bundle) == request["evidence_sha256"]
        assert ("snapshot_until" in bundle["provenance"]["gateway_source_coverage"]) == (selection.get("until") is not None)
        assert request["proposal_shape"]["evidence_sha256"] == request["evidence_sha256"]
        coverage = bundle["provenance"]["gateway_source_coverage"]
        assert coverage["source_read_consistency"] == "single_database_statement"
        assert len(coverage["considered_source_sha256"]) == 64
        replay = request["review_parameters"]
        assert replay["actor_id"] == "alice"
        assert replay["execution_ids"] == selector.get("execution_ids", "")
        assert replay["family_key"] == selector.get("family_key", "")
        assert replay["source_event_limit"] == selection.get("source_event_limit", 25_000)
        assert replay["max_runs"] == selection.get("max_runs", 12)
        assert replay["max_events_per_run"] == selection.get("max_events_per_run", 100)
        assert replay["since"] == selection.get("since")
        assert replay["until"] == selection.get("until")
        run = bundle["canonical_evidence"][0]
        sections = {k: [{"kind": "unknown", "text": "Unresolved", "citations": []}] for k in SECTIONS}
        sections["goal"] = [{"kind": "observed", "text": "Mail then CRM",
                             "citations": [{"execution_id": run["execution_id"], "event_ref": run["events"][0]["event_ref"]}]}]
        proposal = {"format": FORMAT, "evidence_sha256": request["evidence_sha256"], "sections": sections}
        body = {**replay, "evidence_sha256": request["evidence_sha256"], "proposal": proposal}
        url = "/v1/workflow-evidence/proposal-review"
        ok = client.post(url, json=body, headers=h)
        assert ok.status_code == 200, ok.text
        assert ok.json()["distinct_cited_event_occurrences"] == 1 and ok.json()["execution_authorized"] is False
        if "source_event_limit" in selection:
            assert bundle["provenance"]["source_event_limit"] == selection["source_event_limit"]
            assert client.post(url, json={**body, "source_event_limit": 25_000}, headers=h).status_code == 422
        if "max_runs" in selection:
            assert len(bundle["canonical_evidence"]) == selection["max_runs"]
            if selector_kind == "explicit":
                assert client.post(url, json={**body, "max_runs": 25}, headers=h).status_code == 422
        if "max_events_per_run" in selection:
            assert run["events_truncated"] is True
            assert client.post(url, json={**body, "max_events_per_run": 100}, headers=h).status_code == 422
        if selector_kind == "family":
            assert bundle["selector"]["selection_mode"] == "derived_family_candidate"
            # Identical rows do not turn a family selection into an explicit selection.
            explicit = ",".join(bundle["provenance"]["selected_execution_ids"])
            assert client.post(url, json={**body, "family_key": "", "execution_ids": explicit}, headers=h).status_code == 422
        if selector_kind == "explicit" and not selection:
            legacy_body = {"execution_ids": ids, "evidence_sha256": request["evidence_sha256"], "proposal": proposal}
            assert client.post(url, json=legacy_body, headers=h).status_code == 200
        for invalid in ({"source_event_limit": 0}, {"source_event_limit": 100_001},
                        {"max_runs": 0}, {"max_runs": 26},
                        {"execution_ids": " , ", "family_key": "  "},
                        {"max_events_per_run": 0}, {"max_events_per_run": 161}):
            assert client.post(url, json={**body, **invalid}, headers=h).status_code == 422
        assert client.post(url, json=body).status_code == 401
        forged = deepcopy(body)
        forged["proposal"]["sections"]["goal"][0]["citations"][0]["event_ref"] = "event:" + "f" * 16
        assert client.post(url, json=forged, headers=h).status_code == 422
        assert client.post(url, json={**body, "evidence_sha256": "0" * 64}, headers=h).status_code == 422
        assert client.post(url, json={**body, "extra": 1}, headers=h).status_code == 422
        bob_h = {"Authorization": f"Bearer {token('bob')}"}
        assert client.post(url, json=body, headers=bob_h).status_code == 403
        assert client.post(url, json={**body, "actor_id": "bob"}, headers=h).status_code == 403
        for oversized in ({"execution_ids": "x" * 5_001}, {"family_key": "x" * 5_001}):
            assert client.get("/v1/workflow-evidence",
                              params={**selector, "include_proposal_request": True, **oversized},
                              headers=h).status_code == 422
            assert client.post(url, json={**body, **oversized}, headers=h).status_code == 422
        if selector_kind == "explicit" and selection == {"until": _END}:
            # Malformed requests should not start a potentially expensive
            # evidence scan or derivation at all.
            def unexpected_read(*args, **kwargs):
                pytest.fail("invalid proposal request reached evidence storage")

            with monkeypatch.context() as patch:
                patch.setattr("gateway.app.workflow_evidence", unexpected_read)
                for invalid_body in (
                    b'{"proposal":{},"proposal":{}}',
                    b'{"proposal":{"invalid":NaN}}',
                    b'{"proposal":{"invalid":1e999}}',
                    b'{"proposal":{"invalid":"\\ud800"}}',
                    b'{"proposal":' + b'[' * 40 + b'0' + b']' * 40 + b'}',
                    b'{"proposal":' + b'[0,' * 1 + b'0,' * 50000 + b'0]}',
                    b'[]',
                ):
                    refused = client.post(url, content=invalid_body,
                                          headers={**h, "Content-Type": "application/json"})
                    assert refused.status_code == 422, refused.text
                    assert refused.json() == {"detail": "invalid proposal review payload"}
                refused = client.post(url, content=b"x" * 1_000_001,
                                      headers={**h, "Content-Type": "application/json"})
                assert refused.status_code == 413, refused.text
                assert client.post(url, content=b"x" * 1_000_001).status_code == 401

                for invalid_window in (
                    {"since": "not-a-date"},
                    {"until": "2026-10-04T00:00:00"},
                    {"since": _END, "until": _END},
                    {"since": "2026-10-05T00:00:00Z", "until": _END},
                    {"until": "x" * 129},
                ):
                    refused = client.get("/v1/workflow-evidence",
                                         params={**selector, "include_proposal_request": True, **selection, **invalid_window},
                                         headers=h)
                    assert refused.status_code == 422, refused.text
                    assert client.post(url, json={**body, **invalid_window}, headers=h).status_code == 422
                for invalid_pin in ("g" * 64, "0" * 64, "A" * 64, "0" * 63):
                    assert client.post(url, json={**body, "evidence_sha256": invalid_pin}, headers=h).status_code == 422
                for malformed_proposal in (
                    {"evidence_sha256": body["evidence_sha256"]},
                    {**proposal, "sections": {}},
                    {**proposal, "sections": {**sections, "goal": []}},
                    {**proposal, "sections": {**sections, "goal": sections["goal"] * 21}},
                ):
                    refused = client.post(url, json={**body, "proposal": malformed_proposal}, headers=h)
                    assert refused.status_code == 422, refused.text

            # Blank optional bounds are absent, not a second representation
            # of the implicit snapshot clock.
            blank = client.get("/v1/workflow-evidence",
                               params={**selector, "include_proposal_request": True, "since": " ", "until": " "},
                               headers=h)
            assert blank.status_code == 200, blank.text
            assert blank.json()["proposal_request"]["review_parameters"]["since"] is None
            assert blank.json()["proposal_request"]["review_parameters"]["until"] is None

            # Inject the policy change after the real evidence rebuild, not
            # before the request. Both routes must discard the result.
            def change_retention_after_read(*args, **kwargs):
                result = workflow_evidence(*args, **kwargs)
                set_retention_policy(db, "acme", 36_500)
                return result

            with monkeypatch.context() as patch:
                patch.setattr("gateway.app.workflow_evidence", change_retention_after_read)
                refused = client.get("/v1/workflow-evidence",
                                     params={**selector, "include_proposal_request": True, **selection},
                                     headers=h)
                assert refused.status_code == 409, refused.text
                assert "canonical_evidence" not in refused.json()
            set_retention_policy(db, "acme", None)

            with monkeypatch.context() as patch:
                patch.setattr("gateway.app.workflow_evidence", change_retention_after_read)
                refused = client.post(url, json=body, headers=h)
                assert refused.status_code == 409, refused.text
                assert "schema_and_citation_membership_validated" not in refused.json()
            set_retention_policy(db, "acme", None)
            assert client.post(url, json=body, headers=h).status_code == 200

            # Revoke the very credential used by an in-flight call after
            # authentication and evidence retrieval. An independently issued
            # same-actor credential must remain usable.
            for operation in ("prepare", "review"):
                temporary_token = token("alice")
                temporary_headers = {"Authorization": f"Bearer {temporary_token}"}
                credential = db.authenticate(temporary_token)
                assert credential is not None

                def revoke_after_read(*args, **kwargs):
                    result = workflow_evidence(*args, **kwargs)
                    assert db.revoke_token(credential.token_id)
                    return result

                with monkeypatch.context() as patch:
                    patch.setattr("gateway.app.workflow_evidence", revoke_after_read)
                    if operation == "prepare":
                        refused = client.get("/v1/workflow-evidence",
                                             params={**selector, "include_proposal_request": True, **selection},
                                             headers=temporary_headers)
                    else:
                        refused = client.post(url, json=body, headers=temporary_headers)
                    assert refused.status_code == 401, refused.text
                    assert "canonical_evidence" not in refused.json()
                    assert "schema_and_citation_membership_validated" not in refused.json()
                assert client.post(url, json=body, headers=temporary_headers).status_code == 401
                assert client.post(url, json=body, headers=h).status_code == 200

            # Exercise actual retention logic with a deterministic clock,
            # without changing the trace clock or the evidence store.
            class RetentionClock(datetime):
                instant = datetime(2026, 10, 10, tzinfo=timezone.utc)

                @classmethod
                def now(cls, tz=None):
                    return cls.instant.astimezone(tz) if tz else cls.instant.replace(tzinfo=None)

            # The trace snapshot is independently controlled for the omitted
            # end-bound path. No retention is enabled for this first case.
            with monkeypatch.context() as patch:
                patch.setattr("gateway.query.datetime", RetentionClock)
                snapshot = client.get("/v1/workflow-evidence",
                                      params={**selector, "include_proposal_request": True,
                                              "freeze_replay_window": True}, headers=h)
                assert snapshot.status_code == 200, snapshot.text
                snapshot_bundle = snapshot.json()
                snapshot_request = snapshot_bundle.pop("proposal_request")
                snapshot_parameters = snapshot_request["review_parameters"]
                assert snapshot_parameters["since"] is None
                assert snapshot_parameters["until"] == normalize_timestamp("2026-10-10T00:00:00Z")
                assert snapshot_request["fixed_window"]["later_events_outside_fixed_window_excluded"] is True
                assert digest(snapshot_bundle) == snapshot_request["evidence_sha256"]
                snapshot_body = {**snapshot_parameters, "evidence_sha256": snapshot_request["evidence_sha256"],
                                 "proposal": {**proposal, "evidence_sha256": snapshot_request["evidence_sha256"]}}
                RetentionClock.instant = datetime(2026, 10, 11, tzinfo=timezone.utc)
                assert client.post(url, json=snapshot_body, headers=h).status_code == 200
            RetentionClock.instant = datetime(2026, 10, 10, tzinfo=timezone.utc)

            with monkeypatch.context() as patch:
                patch.setattr("gateway.lifecycle.datetime", RetentionClock)
                set_retention_policy(db, "acme", 20)
                assert client.get("/v1/workflow-evidence",
                                  params={**selector, "until": _END, "freeze_replay_window": True},
                                  headers=h).status_code == 422
                fixed = client.get("/v1/workflow-evidence",
                                   params={**selector, "until": _END, "include_proposal_request": True,
                                           "freeze_replay_window": True}, headers=h)
                assert fixed.status_code == 200, fixed.text
                frozen = fixed.json()
                frozen_request = frozen.pop("proposal_request")
                assert digest(frozen) == frozen_request["evidence_sha256"]
                fixed_parameters = frozen_request["review_parameters"]
                assert fixed_parameters["since"] == normalize_timestamp("2026-10-01T09:00:00Z")
                assert fixed_parameters["until"] == _END
                assert frozen_request["fixed_window"]["original_requested_window"] == {"since": None, "until": _END}
                assert frozen_request["fixed_window"]["lower_bound_may_exclude_later_backfill"] is True
                assert frozen_request["fixed_window"]["database_snapshot_or_authorization_lock"] is False
                frozen_proposal = {**proposal, "evidence_sha256": frozen_request["evidence_sha256"]}
                frozen_body = {**fixed_parameters, "evidence_sha256": frozen_request["evidence_sha256"],
                               "proposal": frozen_proposal}
                assert client.post(url, json=frozen_body, headers=h).status_code == 200
                RetentionClock.instant = datetime(2026, 10, 11, tzinfo=timezone.utc)
                assert client.post(url, json=frozen_body, headers=h).status_code == 200

                # A later arrival outside the explicit upper bound does not
                # change the window. An earlier arrival excluded by the newly
                # disclosed lower bound likewise cannot masquerade as included.
                outside = [
                    _event("after-fixed", "2026-10-05T09:00:00Z", "Gmail", "outside"),
                    _event("before-fixed", "2026-09-30T09:00:00Z", "Gmail", "outside"),
                ]
                assert client.post("/v1/evidence/batch", headers={"Authorization": f"Bearer {alice['token']}"},
                                   json={"events": outside}).status_code == 200
                assert client.post(url, json=frozen_body, headers=h).status_code == 200
                inside = _event("inside-fixed", "2026-10-02T11:00:00Z", "Gmail", "late-inside")
                assert client.post("/v1/evidence/batch", headers={"Authorization": f"Bearer {alice['token']}"},
                                   json={"events": [inside]}).status_code == 200
                assert client.post(url, json=frozen_body, headers=h).status_code in (400, 422)

                # Reprepare the same explicit window; the new pin must
                # work before expiration and fail after the cutoff passes it.
                fresh = client.get("/v1/workflow-evidence",
                                   params={**selector, "since": fixed_parameters["since"], "until": _END,
                                           "include_proposal_request": True, "freeze_replay_window": True}, headers=h)
                assert fresh.status_code == 200, fresh.text
                fresh_request = fresh.json()["proposal_request"]
                assert fresh_request["evidence_sha256"] != frozen_request["evidence_sha256"]
                fresh_body = {**fresh_request["review_parameters"], "evidence_sha256": fresh_request["evidence_sha256"],
                              "proposal": {**proposal, "evidence_sha256": fresh_request["evidence_sha256"]}}
                assert client.post(url, json=fresh_body, headers=h).status_code == 200
                RetentionClock.instant = datetime(2026, 10, 24, tzinfo=timezone.utc)
                assert client.post(url, json=fresh_body, headers=h).status_code in (400, 409, 422)
                set_retention_policy(db, "acme", None)

            # Reprepare the ordinary unbounded-lower selection after the
            # deliberate backfill above, rather than reusing a stale pin.
            refreshed = client.get("/v1/workflow-evidence",
                                   params={**selector, "include_proposal_request": True, **selection}, headers=h)
            assert refreshed.status_code == 200, refreshed.text
            refreshed_request = refreshed.json()["proposal_request"]
            proposal = {**proposal, "evidence_sha256": refreshed_request["evidence_sha256"]}
            body = {**refreshed_request["review_parameters"], "proposal": proposal,
                    "evidence_sha256": refreshed_request["evidence_sha256"]}
            assert client.post(url, json=body, headers=h).status_code == 200

            # Evidence from another actor must not affect Alice's selected scope.
            later = _event("new-bob", "2026-10-03T11:00:00+00:00", "Gmail", "extra")
            assert client.post("/v1/evidence/batch", headers={"Authorization": f"Bearer {bob['token']}"},
                               json={"events": [later]}).status_code == 200
            assert client.post(url, json=body, headers=h).status_code == 200
            # A change in the selected source window must invalidate the old pin,
            # even if the added event does not become a cited canonical excerpt.
            later = {**later, "event_id": "new-alice"}
            assert client.post("/v1/evidence/batch", headers={"Authorization": f"Bearer {alice['token']}"},
                               json={"events": [later]}).status_code == 200
            assert client.post(url, json=body, headers=h).status_code in (400, 422)

            # Rebuild a fresh pin before testing in-flight physical deletion.
            # Remove distinct rows outside the selected actor first to test
            # the deliberately conservative organization-wide fence.
            refreshed = client.get("/v1/workflow-evidence",
                                   params={**selector, "include_proposal_request": True, **selection}, headers=h)
            assert refreshed.status_code == 200, refreshed.text
            refreshed_request = refreshed.json()["proposal_request"]
            proposal = {**proposal, "evidence_sha256": refreshed_request["evidence_sha256"]}
            body = {**refreshed_request["review_parameters"], "proposal": proposal,
                    "evidence_sha256": refreshed_request["evidence_sha256"]}

            def delete_no_match(*args, **kwargs):
                result = workflow_evidence(*args, **kwargs)
                assert delete_evidence(db, "acme", actor_id="not-present") == 0
                return result

            with monkeypatch.context() as patch:
                patch.setattr("gateway.app.workflow_evidence", delete_no_match)
                assert client.post(url, json=body, headers=h).status_code == 200

            def delete_bob_after_read(*args, **kwargs):
                result = workflow_evidence(*args, **kwargs)
                assert delete_evidence(db, "acme", actor_id="bob") == 1
                return result

            with monkeypatch.context() as patch:
                patch.setattr("gateway.app.workflow_evidence", delete_bob_after_read)
                refused = client.get("/v1/workflow-evidence",
                                     params={**selector, "include_proposal_request": True, **selection}, headers=h)
                assert refused.status_code == 409, refused.text
                assert "canonical_evidence" not in refused.json()
            # A fresh call can proceed because Bob's removed rows were not
            # part of Alice's pinned selection.
            assert client.post(url, json=body, headers=h).status_code == 200

            def delete_alice_after_read(*args, **kwargs):
                result = workflow_evidence(*args, **kwargs)
                assert delete_evidence(db, "acme", actor_id="alice", session_id="extra") == 1
                return result

            with monkeypatch.context() as patch:
                patch.setattr("gateway.app.workflow_evidence", delete_alice_after_read)
                refused = client.post(url, json=body, headers=h)
                assert refused.status_code == 409, refused.text
                assert "schema_and_citation_membership_validated" not in refused.json()
            assert client.post(url, json=body, headers=h).status_code in (400, 422)
        body.pop("actor_id")
        assert client.post(url, json=body, headers=bob_h).status_code in (400, 422)


def test_lifecycle_deletion_generation_is_transactional_and_organization_scoped(tmp_path):
    db = GatewayDB(f"sqlite:///{tmp_path / 'generation.db'}")
    db.init()

    def insert(org, session):
        principal = Principal("device-token", "device", org, "actor", "device", frozenset({"evidence:write"}))
        inserted, _ = db.insert_events(principal, [
            _event(session, "2026-10-01T09:00:00Z", "Gmail", session)
        ])
        assert inserted == 1

    # Initialize and upgrade an existing evidence database without purging it.
    for org, session in (("acme", "one"), ("acme", "two"), ("other", "one")):
        insert(org, session)
    assert evidence_deletion_generation(db, "acme") == 0
    assert evidence_deletion_generation(db, "other") == 0
    assert count_evidence(db, "acme") == 2

    # The generation write fails after the DELETE statement. The database
    # context must roll both changes back, not leave a silent deletion.
    with db.connect() as conn:
        conn.execute("""CREATE TRIGGER reject_generation BEFORE INSERT
                        ON organization_evidence_deletion
                        BEGIN SELECT RAISE(ABORT, 'generation rejected'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="generation rejected"):
        delete_evidence(db, "acme", session_id="one")
    assert count_evidence(db, "acme") == 2
    assert evidence_deletion_generation(db, "acme") == 0
    with db.connect() as conn:
        conn.execute("DROP TRIGGER reject_generation")

    # Independent connections may delete concurrently; neither increment
    # may be lost, and unrelated organizations are not advanced.
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(delete_evidence, db, "acme", session_id=session)
                   for session in ("one", "two")]
        assert [future.result() for future in futures] == [1, 1]
    assert count_evidence(db, "acme") == 0
    assert evidence_deletion_generation(db, "acme") == 2
    assert evidence_deletion_generation(db, "other") == 0
    assert count_evidence(db, "other") == 1
    assert delete_evidence(db, "acme", session_id="absent") == 0
    assert evidence_deletion_generation(db, "acme") == 2

    # Revision persists across new GatewayDB instances, not process memory.
    reopened = GatewayDB(db.database_url)
    assert evidence_deletion_generation(reopened, "acme") == 2
    assert delete_evidence(reopened, "other") == 1
    assert evidence_deletion_generation(reopened, "other") == 1
    assert evidence_deletion_generation(reopened, "acme") == 2


@pytest.mark.parametrize("field, replacement", [
    ("effective_since", "2026-09-01T00:00:00Z"),
    ("considered_source_sha256", "b" * 64),
    ("source_limit_reached", True),
    ("source_event_rows_considered", 3),
])
def test_proposal_pin_preserves_material_coverage_but_not_implicit_read_clock(field, replacement):
    bundle = {
        "provenance": {
            "requested_window": {"since": None, "until": None},
            "gateway_source_coverage": {
                "snapshot_until": "2026-12-07T10:00:00Z",
                "effective_since": None,
                "considered_source_sha256": "a" * 64,
                "source_limit_reached": False,
                "source_event_rows_considered": 2,
            },
        },
        "canonical_evidence": [{"events": [{"event_ref": "event:1111111111111111"}]}],
    }
    later = deepcopy(bundle)
    later["provenance"]["gateway_source_coverage"]["snapshot_until"] = "2026-12-07T10:00:01Z"
    assert digest(proposal_pin_bundle(later)) == digest(proposal_pin_bundle(bundle))
    assert "snapshot_until" in bundle["provenance"]["gateway_source_coverage"]
    later["provenance"]["gateway_source_coverage"][field] = replacement
    assert digest(proposal_pin_bundle(later)) != digest(proposal_pin_bundle(bundle))
    changed = deepcopy(bundle)
    changed["canonical_evidence"][0]["events"][0]["event_ref"] = "event:2222222222222222"
    assert digest(proposal_pin_bundle(changed)) != digest(proposal_pin_bundle(bundle))
    explicit = deepcopy(bundle)
    explicit["provenance"]["requested_window"]["until"] = "2026-12-07T10:00:00Z"
    assert proposal_pin_bundle(explicit) == explicit
    changed = deepcopy(explicit)
    changed["provenance"]["gateway_source_coverage"]["snapshot_until"] = "2026-12-07T10:00:01Z"
    assert digest(proposal_pin_bundle(changed)) != digest(proposal_pin_bundle(explicit))
