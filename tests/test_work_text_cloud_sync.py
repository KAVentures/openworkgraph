from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from gateway.app import create_app
from gateway.auth import DEVICE_SCOPES
from gateway.db import GatewayDB
from gateway.settings import GatewaySettings
from gateway import work_text_cloud as cloud


@pytest.fixture
def setup_cloud(monkeypatch, tmp_path):
    monkeypatch.setenv("OWG_CLOUD_WORK_TEXT_ENABLED", "1")
    db = GatewayDB("sqlite:///" + str(tmp_path / "gateway.db"))
    db.init()
    cloud.init_schema(db)
    one, two = "oauth-sub:alice", "oauth-sub:bob"
    # The desktop bearer never confers cloud-content permission on its own.
    # These fixture approvals stand in for an independent signed-in OAuth
    # account action, not a device-supplied timestamp.
    cloud.reauthorize_account(db, organization_id=one, actor_id=one,
                              consent_version=cloud.CONSENT_VERSION)
    cloud.reauthorize_account(db, organization_id=two, actor_id=two,
                              consent_version=cloud.CONSENT_VERSION)
    for token, actor in (("alice-device", one), ("bob-device", two)):
        db.put_token(
            token_id=token, token=token, token_type="device",
            organization_id=actor, actor_id=actor,
            device_id="desk-"+actor, scopes=set(DEVICE_SCOPES),
        )
        cloud.approve_device(db, organization_id=actor, actor_id=actor,
                             device_id="desk-"+actor,
                             consent_version=cloud.CONSENT_VERSION)
    app = create_app(
        settings=GatewaySettings(database_url=db.database_url, admin_token="admin",
                                 enrollment_token="enroll"), db=db
    )
    return db, app, one, two


def _time(minutes=0):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def _entry(text="Synthetic planning notes for the quarterly review."):
    return {
        "ref": "owg:wt:10",
        "observed_at": _time(),
        "hostname": "docs.example.org",
        "page_title": "Quarterly review",
        "kind": "page",
        "redacted_text": text,
    }


def _payload(items=None, refs=None):
    return {
        "items": items if items is not None else [],
        "active_refs": refs if refs is not None else ["owg:wt:10"],
        "consent_version": cloud.CONSENT_VERSION,
        "granted_at": _time(-1),
    }


def test_cloud_sync_search_revoke_and_actor_isolation(setup_cloud):
    db, app, actor, other = setup_cloud
    token = {"Authorization": "Bearer alice-device"}
    wrong = {"Authorization": "Bearer bob-device"}
    with TestClient(app) as client:
        assert client.post("/v1/device/work-text-sync", json=_payload()).status_code == 401
        empty = client.post("/v1/device/work-text-sync", json=_payload(), headers=token)
        assert empty.status_code == 200, empty.text
        assert empty.json()["missing_refs"] == ["owg:wt:10"]
        content = client.post("/v1/device/work-text-sync",
                              json=_payload(items=[_entry()]), headers=token)
        assert content.status_code == 200, content.text
        assert content.json()["missing_refs"] == []
        result = cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")
        assert result["status"] == "ready" and len(result["results"]) == 1
        ref = result["results"][0]["reference"]
        # Search intentionally includes a bounded preview. It must not
        # expose the raw storage field or the device/local SQLite identity.
        assert "redacted_text" not in result["results"][0]
        assert "Synthetic" in result["results"][0]["preview"]
        assert "owg:wt:" not in result["results"][0]["reference"]
        full = cloud.excerpt(
            db, organization_id=actor, actor_id=actor, reference=ref
        )["excerpt"]
        assert "Synthetic planning" in full["redacted_text"]
        assert "item_ref" not in full  # Never reveal local SQLite row identifiers.
        assert cloud.search(db, organization_id=other, actor_id=other,
                            query="quarterly")["results"] == []
        assert cloud.excerpt(db, organization_id=other, actor_id=other,
                             reference=ref)["status"] == "not_enabled"
        # Other device cannot purge another actor's content.
        assert client.post("/v1/device/work-text-revoke", headers=wrong).status_code == 200
        assert cloud.search(db, organization_id=actor, actor_id=actor,
                            query="quarterly")["results"]
        assert client.post("/v1/device/work-text-revoke", headers=token).status_code == 200
        assert cloud.search(db, organization_id=actor, actor_id=actor,
                            query="quarterly")["status"] == "not_enabled"


def test_cloud_manifest_deletions_and_new_grant_clear_old_corpus(setup_cloud):
    db, app, actor, _ = setup_cloud
    p = db.authenticate("alice-device")
    epoch = _time(-1)
    first = {**_payload(items=[_entry()], refs=["owg:wt:10"]), "granted_at": epoch}
    cloud.sync(db, p, **first)
    assert cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")["results"]
    cloud.sync(db, p, **{**_payload(items=[], refs=[]), "granted_at": epoch})
    assert cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")["results"] == []
    cloud.sync(db, p, **first)
    # A new explicit consent epoch cannot silently resurrect old cloud content.
    changed = _payload(items=[], refs=[])
    changed["granted_at"] = _time()
    cloud.sync(db, p, **changed)
    assert cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")["results"] == []


def test_cloud_uploads_are_disabled_by_default_and_enterprise_denied(setup_cloud, monkeypatch):
    db, _app, actor, _ = setup_cloud
    monkeypatch.delenv("OWG_CLOUD_WORK_TEXT_ENABLED")
    with pytest.raises(RuntimeError, match="unavailable"):
        cloud.sync(db, db.authenticate("alice-device"), **_payload())
    with pytest.raises(RuntimeError, match="unavailable"):
        cloud.search(db, organization_id=actor, actor_id=actor, query="review")
    monkeypatch.setenv("OWG_CLOUD_WORK_TEXT_ENABLED", "1")
    db.put_token(token_id="corp", token="corp", token_type="device",
                 organization_id="corp", actor_id="employee",
                 device_id="desk", scopes=set(DEVICE_SCOPES))
    with pytest.raises(PermissionError):
        cloud.sync(db, db.authenticate("corp"), **_payload())


def test_cloud_rejects_secrets_bad_hosts_and_preconsent_items(setup_cloud):
    db, _app, _, _ = setup_cloud
    p = db.authenticate("alice-device")
    for bad in (
        _entry("api_key = secretabc12345"),
        {**_entry(), "page_title": "API_KEY=secretvalue123456"},
        {**_entry(), "hostname": "accounts.google.com"},
        {**_entry(), "hostname": "192.168.1.1"},
        {**_entry(), "observed_at": _time(-30)},
    ):
        with pytest.raises(ValueError):
            cloud.sync(db, p, **_payload(items=[bad]))
    assert cloud.sync(db, p, **_payload(items=[_entry()]))["uploaded"] == 1


def test_server_rejects_unacknowledged_legacy_consent(setup_cloud):
    db, _app, _, _ = setup_cloud
    p = db.authenticate("alice-device")
    with pytest.raises(PermissionError, match="acknowledgement"):
        cloud.sync(db, p, **{**_payload(), "consent_version": "older-version"})


def test_remote_revocation_blocks_delayed_replay_until_new_user_grant(setup_cloud):
    db, _app, actor, _ = setup_cloud
    device = db.authenticate("alice-device")
    prior_epoch = _time(-3)
    old_batch = {**_payload(items=[_entry()], refs=["owg:wt:10"]), "granted_at": prior_epoch}
    cloud.sync(db, device, **old_batch)
    cloud.revoke(db, device)

    # An old queued request is never allowed to recreate deleted content.
    with pytest.raises(PermissionError, match="device-specific"):
        cloud.sync(db, device, **old_batch)
    assert cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")["status"] == "not_enabled"

    # A new explicit consent epoch later than the server-side revoke can start
    # a new, empty corpus. Older snapshot timestamps cannot be retro-uploaded.
    future_grant = _time(1)
    # A fabricated fresh device timestamp is insufficient; explicit OAuth
    # approval of this enrolled device must occur again after revocation.
    with pytest.raises(PermissionError, match="device-specific"):
        cloud.sync(db, device, items=[], active_refs=[],
                   granted_at=future_grant, consent_version=cloud.CONSENT_VERSION)
    cloud.approve_device(db, organization_id=actor, actor_id=actor,
                         device_id=device.device_id,
                         consent_version=cloud.CONSENT_VERSION)
    assert cloud.sync(db, device, **{
        "items": [], "active_refs": [], "granted_at": future_grant,
        "consent_version": cloud.CONSENT_VERSION,
    })["status"] == "synced"
    assert cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")["results"] == []


def test_cloud_storage_performs_second_redaction_without_local_identity_files(setup_cloud, monkeypatch):
    db, _app, actor, _ = setup_cloud
    import sys
    # Gateway must not import/read desktop user's local AI settings at ingest.
    # Simulate that module being unavailable in the hosted environment.
    import types
    old = sys.modules.get("server.ai_context")
    replacement = types.ModuleType("server.ai_context")
    def forbidden(*_args, **_kwargs):
        raise AssertionError("desktop-only AI configuration must not run in Gateway")
    replacement.redact_contextually = forbidden
    monkeypatch.setitem(sys.modules, "server.ai_context", replacement)
    p = db.authenticate("alice-device")
    payload = {**_payload(items=[
        _entry("Email jane.doe@example.org about quarterly planning.")
    ])}
    cloud.sync(db, p, **payload)
    result = cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")
    ref = result["results"][0]["reference"]
    body = cloud.excerpt(db, organization_id=actor, actor_id=actor, reference=ref)["excerpt"]["redacted_text"]
    assert "jane.doe@example.org" not in body
    assert "quarterly" in body.lower()


def test_cloud_endpoint_rejects_oversized_body_before_json_model_parsing(setup_cloud):
    _db, app, _actor, _other = setup_cloud
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer alice-device",
                   "Content-Type": "application/json"}
        response = client.post("/v1/device/work-text-sync", headers=headers,
                               content=b" " * 200_000)
        assert response.status_code == 413
        response = client.post("/v1/device/work-text-sync", headers=headers,
                               content=b"{broken")
        assert response.status_code == 400
        valid = client.post("/v1/device/work-text-sync", headers=headers,
                            json=_payload(items=[_entry()]))
        assert valid.status_code == 200, valid.text


def test_cloud_device_authorization_is_actor_bound(setup_cloud):
    db, _app, actor, other = setup_cloud
    device = db.authenticate("alice-device")
    cloud.revoke(db, device)
    with pytest.raises(PermissionError, match="device"):
        cloud.approve_device(db, organization_id=actor, actor_id=actor,
                             device_id="nonexistent-device",
                             consent_version=cloud.CONSENT_VERSION)
    with pytest.raises(PermissionError, match="device"):
        cloud.approve_device(db, organization_id=other, actor_id=other,
                             device_id=device.device_id,
                             consent_version=cloud.CONSENT_VERSION)
    with pytest.raises(PermissionError, match="device-specific"):
        cloud.sync(db, device, **{**_payload(), "granted_at": _time(1)})


def test_cloud_account_quota_failure_rolls_back_new_rows(setup_cloud, monkeypatch):
    db, _app, actor, _ = setup_cloud
    device = db.authenticate("alice-device")
    monkeypatch.setattr(cloud, "MAX_ACCOUNT_ROWS", 1)
    first = {**_payload(items=[_entry()], refs=["owg:wt:10"]), "granted_at": _time(-1)}
    cloud.sync(db, device, **first)
    extra = {**_entry(), "ref": "owg:wt:11", "page_title": "Second task"}
    with pytest.raises(ValueError, match="quota"):
        cloud.sync(db, device, **{
            **_payload(items=[extra], refs=["owg:wt:10", "owg:wt:11"]),
            "granted_at": first["granted_at"],
        })
    found = cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")
    assert len(found["results"]) == 1
    assert cloud.search(db, organization_id=actor, actor_id=actor, query="Second")["results"] == []


def test_cloud_account_byte_quota_is_enforced(setup_cloud, monkeypatch):
    db, _app, actor, _ = setup_cloud
    device = db.authenticate("alice-device")
    monkeypatch.setattr(cloud, "MAX_ACCOUNT_STORAGE_BYTES", 16)
    with pytest.raises(ValueError, match="quota"):
        cloud.sync(db, device, **_payload(items=[_entry()]))
    assert cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")["results"] == []


def test_cloud_device_upload_rate_limit_is_isolated_to_text_endpoint(setup_cloud):
    _db, app, _actor, _other = setup_cloud
    headers = {"Authorization": "Bearer alice-device"}
    class DeterministicLimiter:
        def __init__(self):
            self.device_attempts = 0

        def check(self, key, limit):
            if ":device:" in key:
                assert limit == 30
                self.device_attempts += 1
                return self.device_attempts <= limit, 60
            assert ":actor:" in key and limit == 90
            return True, 0

    with TestClient(app) as client:
        limiter = DeterministicLimiter()
        app.state.cloud_text_limiter = limiter
        for _ in range(30):
            response = client.post("/v1/device/work-text-sync",
                                   json=_payload(items=[], refs=[]), headers=headers)
            assert response.status_code == 200, response.text
        throttled = client.post("/v1/device/work-text-sync",
                                json=_payload(items=[], refs=[]), headers=headers)
        assert throttled.status_code == 429
        assert throttled.headers["Retry-After"] == "60"
        assert limiter.device_attempts == 31
        assert client.get("/health").status_code == 200


def test_reenrolled_device_token_cannot_inherit_old_cloud_approval(setup_cloud):
    db, _app, actor, _ = setup_cloud
    # Same actor and visible desktop name, but a newly enrolled credential:
    # an old OAuth approval must never authorize a different device token.
    db.put_token(token_id="rotated-credential", token="rotated-credential",
                 token_type="device", organization_id=actor, actor_id=actor,
                 device_id="desk-"+actor, scopes=set(DEVICE_SCOPES))
    rotated = db.authenticate("rotated-credential")
    with pytest.raises(PermissionError, match="device-specific"):
        cloud.sync(db, rotated, **_payload(items=[]))
    cloud.approve_device(db, organization_id=actor, actor_id=actor,
                         device_id=rotated.device_id,
                         consent_version=cloud.CONSENT_VERSION)
    assert cloud.sync(db, rotated, **_payload(items=[], refs=[]))["status"] == "synced"
    # Reapproval for the new token simultaneously invalidates the older token.
    with pytest.raises(PermissionError, match="device-specific"):
        cloud.sync(db, db.authenticate("alice-device"), **_payload(items=[], refs=[]))


def test_prerelease_device_grants_migrate_without_trusting_old_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("OWG_CLOUD_WORK_TEXT_ENABLED", "1")
    db = GatewayDB("sqlite:///" + str(tmp_path / "legacy.db"))
    db.init()
    actor = "oauth-sub:legacy-person"
    device_id = "old-desktop"
    with db.connect() as conn:
        db._execute(conn, """CREATE TABLE cloud_work_text_device_approvals (
            organization_id TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            device_id TEXT NOT NULL,
            consent_version TEXT NOT NULL,
            approved_at TEXT NOT NULL,
            PRIMARY KEY(organization_id,actor_id,device_id)
        )""")
        db._execute(conn, """INSERT INTO cloud_work_text_device_approvals
            (organization_id,actor_id,device_id,consent_version,approved_at)
            VALUES (?,?,?,?,?)""",
            (actor, actor, device_id, cloud.CONSENT_VERSION, _time(-5)))
    cloud.init_schema(db)
    with db.connect() as conn:
        token_id = db._execute(conn, """SELECT token_id FROM cloud_work_text_device_approvals
            WHERE organization_id=?""", (actor,)).fetchone()[0]
    assert token_id == ""  # Historical grants require a new signed-in device approval.
    db.put_token(token_id="new-enrolled-token", token="new-enrolled-token",
                 token_type="device", organization_id=actor, actor_id=actor,
                 device_id=device_id, scopes=set(DEVICE_SCOPES))
    cloud.reauthorize_account(db, organization_id=actor, actor_id=actor,
                              consent_version=cloud.CONSENT_VERSION)
    with pytest.raises(PermissionError, match="device-specific"):
        cloud.sync(db, db.authenticate("new-enrolled-token"), **_payload(items=[], refs=[]))


def test_cloud_context_migration_preserves_legacy_snapshots(setup_cloud):
    db,app,actor,_=setup_cloud
    p=db.authenticate('alice-device')
    cloud.sync(db,p,**_payload(items=[_entry()]))
    with db.connect() as conn:
        db._execute(conn,'ALTER TABLE cloud_work_text DROP COLUMN context_json')
    cloud.init_schema(db)
    found=cloud.search(db,organization_id=actor,actor_id=actor,query='quarterly')['results']
    assert len(found)==1 and found[0]['context']=={}
    cloud.init_schema(db)  # Migration is idempotent.
    assert cloud.excerpt(db,organization_id=actor,actor_id=actor,reference=found[0]['reference'])['status']=='ready'


def test_cloud_context_cannot_carry_arbitrary_content(setup_cloud):
    db,app,actor,_=setup_cloud
    entry=_entry();entry['context']={'page_ref':'owg:wp:'+'a'*32,'resource_ref':'owg:r:'+'b'*32,
        'raw_url':'https://private.example/token','content':'private payload','inspected_characters':10**12,
        'capture_truncated':False,'selection':'viewport_then_page'}
    cloud.sync(db,db.authenticate('alice-device'),**_payload(items=[entry]))
    result=cloud.search(db,organization_id=actor,actor_id=actor,query='owg:r:'+'b'*32)
    context=result['results'][0]['context']
    assert context['capture_truncated'] is False
    assert context['inspected_characters']==1_000_000
    assert 'raw_url' not in context and 'content' not in context


def test_search_preview_is_cleaned_before_it_is_cut(setup_cloud):
    """An identifier straddling the preview cut must not leak as a fragment."""
    from gateway.plugin_redaction import PublicRedactor

    db, app, actor, _other = setup_cloud
    text = "quarterly " + "x " * 80 + "IBAN SE45 5000 0000 0583 9825 7466 and lena.svensson@firma.se"
    with TestClient(app) as client:
        synced = client.post("/v1/device/work-text-sync", json=_payload(items=[_entry(text)]),
                             headers={"Authorization": "Bearer alice-device"})
        assert synced.status_code == 200, synced.text
    # Simulate a row stored by an older gateway whose cleaning missed these.
    with db.connect() as conn:
        db._execute(conn, "UPDATE cloud_work_text SET redacted_text = ?", (text,))
    preview = cloud.search(db, organization_id=actor, actor_id=actor, query="quarterly")["results"][0]["preview"]
    assert "7466" in preview  # the storage layer hands over the whole identifier
    shown = PublicRedactor(secret="k" * 32, principal=f"{actor}|{actor}", owner_names=[]).text(preview, max_chars=180)
    for fragment in ("5000", "0583", "lena", "svens"):
        assert fragment not in shown, shown
