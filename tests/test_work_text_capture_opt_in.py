from __future__ import annotations

import json
import os
import stat

import pytest

from server import work_text_capture as wt


@pytest.fixture()
def isolated(monkeypatch, tmp_path):
    from server import ai_access, capture_exclusions
    from shared import capture_control
    monkeypatch.setattr(wt, "_POLICY", tmp_path / "policy.json")
    monkeypatch.setattr(wt, "_DB", tmp_path / "work_text.db")
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    monkeypatch.setattr(capture_control, "read_state", lambda: {"state": "recording"})
    monkeypatch.setattr(capture_exclusions, "current", lambda: {
        "hosts": ["blocked.example"], "title_words": ["private"],
        "apps": [], "defaults": {},
    })
    return wt


def example(**overrides):
    return {
        "hostname": "docs.example.org",
        "pathname": "/project",
        "title": "Project rollout",
        "kind": "page",
        "text": "Project rollout needs tests and a QA review.",
        **overrides,
    }


def test_capture_and_local_ai_read_have_separate_opt_in(isolated):
    assert isolated.get_policy()["capture_enabled"] is False
    assert isolated.get_policy()["ai_read_enabled"] is False
    with pytest.raises(PermissionError):
        isolated.ingest(example())
    assert isolated.set_policy({"capture_enabled": True})["ai_read_enabled"] is False
    assert isolated.ingest(example())["status"] == "recorded_locally"
    assert isolated.ingest(example())["status"] == "duplicate_suppressed"
    with pytest.raises(PermissionError):
        isolated.recent_for_ai()
    assert isolated.set_policy({"ai_read_enabled": True})["ai_read_enabled"] is True
    rows = isolated.recent_for_ai()["items"]
    assert len(rows) == 1 and "Project rollout" in rows[0]["redacted_text"]
    assert not any(k in rows[0] for k in ("pathname", "query", "url"))
    assert isolated.get_policy()["retention_days"] == 7
    assert not (isolated._DB.parent / "workflow_observer.db").exists()


def test_never_record_and_sensitive_sites_are_enforced_again(isolated):
    isolated.set_policy({"capture_enabled": True})
    for args in (
        {"hostname": "blocked.example"},
        {"hostname": "sub.blocked.example"},
        {"hostname": "accounts.google.com"},
        {"hostname": "1177.se"},
        {"pathname": "/oauth/callback"},
        {"pathname": "/payments/checkout"},
        {"title": "private case"},
        {"text": "api_key = secretvalue12345"},
        {"text": "sk-abcdef123456789012345678"},
    ):
        with pytest.raises(PermissionError):
            isolated.ingest(example(**args))
    assert not isolated._DB.exists()


def test_stopping_capture_also_stops_text_ingest(isolated, monkeypatch):
    from shared import capture_control
    isolated.set_policy({"capture_enabled": True, "ai_read_enabled": True})
    monkeypatch.setattr(capture_control, "read_state", lambda: {"state": "paused"})
    with pytest.raises(PermissionError):
        isolated.ingest(example())
    monkeypatch.setattr(capture_control, "read_state", lambda: {"state": "stopped"})
    with pytest.raises(PermissionError):
        isolated.ingest(example())
    assert not isolated._DB.exists()


def test_revocation_deletes_work_text_and_ai_read_is_blocked(isolated):
    isolated.set_policy({"capture_enabled": True, "ai_read_enabled": True})
    isolated.ingest(example())
    assert isolated._DB.exists()
    isolated.set_policy({"capture_enabled": False})
    assert isolated.get_policy()["ai_read_enabled"] is False
    with pytest.raises(PermissionError):
        isolated.recent_for_ai()
    with isolated._conn() as db:
        assert db.execute("SELECT COUNT(*) FROM work_text").fetchone()[0] == 0


def test_local_text_db_uses_owner_only_permissions(isolated):
    isolated.set_policy({"capture_enabled": True})
    isolated.ingest(example())
    if os.name != "nt":
        assert stat.S_IMODE(isolated._DB.stat().st_mode) == 0o600
        assert stat.S_IMODE(isolated._POLICY.stat().st_mode) == 0o600


def test_no_gateway_sync_or_event_queue_in_work_text_route_source():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "server" / "browser_signal_routes.py").read_text(encoding="utf-8")
    assert "from gateway" not in src and "import gateway" not in src
    assert "event_queue" not in src and "sync_upload" not in src


def test_sensitive_routes_and_ip_hosts_are_denied_without_blocking_author_docs(isolated):
    isolated.set_policy({"capture_enabled": True})
    blocked = (
        {"pathname": "/patients/12"},
        {"pathname": "/patient-portal/view"},
        {"pathname": "/medical-records/abc"},
        {"pathname": "/Login.aspx"},
        {"hostname": "10.1.2.3"},
        {"hostname": "8.8.8.8"},
        {"hostname": "192.168.1.10"},
    )
    for variation in blocked:
        with pytest.raises(PermissionError):
            isolated.ingest(example(**variation))
    assert not isolated._DB.exists()
    assert isolated.ingest(example(pathname="/author-guidelines"))["status"] == "recorded_locally"


def test_delete_recorded_activity_range_also_erases_text(isolated):
    from datetime import datetime, timedelta, timezone
    isolated.set_policy({"capture_enabled": True, "ai_read_enabled": True})
    isolated.ingest(example())
    now = datetime.now(timezone.utc)
    deleted = isolated.delete_range(
        (now - timedelta(minutes=1)).isoformat(),
        (now + timedelta(minutes=1)).isoformat(),
    )
    assert deleted == 1
    assert isolated.recent_for_ai()["items"] == []
    assert isolated.ingest(example())["status"] == "recorded_locally"


def test_cloud_upload_requires_explicit_versioned_ack_and_exports_only_new_rows(isolated):
    assert isolated.get_policy()["cloud_read_enabled"] is False
    isolated.set_policy({"capture_enabled": True, "ai_read_enabled": True})
    isolated.ingest(example(text="Old private local note."))
    with pytest.raises(PermissionError, match="acknowledged"):
        isolated.set_policy({"cloud_read_enabled": True})
    assert isolated.get_policy()["cloud_read_enabled"] is False
    with pytest.raises(PermissionError):
        isolated.cloud_sync_snapshot()

    granted = isolated.set_policy({
        "cloud_read_enabled": True, "cloud_ack_version": isolated.CLOUD_ACK_VERSION,
    })
    assert granted["cloud_read_enabled"] is True
    assert granted["cloud_granted_at"]
    assert isolated.cloud_sync_snapshot()["items"] == []  # No retroactive upload.

    isolated.ingest(example(text="New project document after explicit cloud consent."))
    items = isolated.cloud_sync_snapshot()["items"]
    assert len(items) == 1
    assert items[0]["ref"].startswith("owg:wt:")
    assert "after explicit" in items[0]["redacted_text"]
    assert "Old private" not in str(items)
    assert "pathname" not in items[0]

    isolated.set_policy({"ai_read_enabled": False})
    assert isolated.get_policy()["cloud_read_enabled"] is False
    with pytest.raises(PermissionError):
        isolated.cloud_sync_snapshot()
    with pytest.raises(PermissionError, match="acknowledged"):
        isolated.set_policy({"ai_read_enabled": True, "cloud_read_enabled": True})


def test_cloud_snapshot_respects_never_record_after_initial_capture(isolated, monkeypatch):
    from server import capture_exclusions
    isolated.set_policy({"capture_enabled": True, "ai_read_enabled": True})
    isolated.set_policy({"cloud_read_enabled": True, "cloud_ack_version": isolated.CLOUD_ACK_VERSION})
    isolated.ingest(example(text="Allowed content after consent."))
    assert len(isolated.cloud_sync_snapshot()["items"]) == 1
    monkeypatch.setattr(capture_exclusions, "current", lambda: {
        "hosts": ["docs.example.org"], "title_words": [], "apps": [], "defaults": {},
    })
    assert isolated.cloud_sync_snapshot()["items"] == []


def test_cloud_seven_day_cap_does_not_prune_longer_local_retention(isolated):
    from datetime import datetime, timedelta, timezone
    isolated.set_policy({"capture_enabled": True, "ai_read_enabled": True, "retention_days": 30})
    isolated.set_policy({
        "cloud_read_enabled": True, "cloud_ack_version": isolated.CLOUD_ACK_VERSION,
    })
    old = datetime.now(timezone.utc) - timedelta(days=10)
    with isolated._conn() as db:
        db.execute("""INSERT INTO work_text
            (observed_at,expires_at,hostname,page_title,kind,redacted_text,digest)
            VALUES (?,?,?,?,?,?,?)""",
            (old.isoformat(), (old+timedelta(days=30)).isoformat(),
             "docs.example.org", "Old local note", "page", "Keep this local note", "digest"))
    assert isolated.cloud_sync_snapshot()["items"] == []
    with isolated._conn() as db:
        assert db.execute("SELECT COUNT(*) FROM work_text").fetchone()[0] == 1


def test_same_content_on_different_pages_is_not_deduplicated(isolated):
    isolated.set_policy({"capture_enabled": True, "ai_read_enabled": True})
    assert isolated.ingest(example(page_identity="a"*64))["status"] == "recorded_locally"
    assert isolated.ingest(example(page_identity="b"*64))["status"] == "recorded_locally"
    rows = isolated.recent_for_ai()["items"]
    assert rows[0]["context"]["page_ref"] != rows[1]["context"]["page_ref"]
    assert "a"*64 not in str(rows) and "/project" not in str(rows)


def test_text_context_is_bounded_and_resource_consent_is_rechecked(isolated, monkeypatch):
    from server import browser_signal_settings
    from shared.core.resource_references import normalize_resource_reference
    reference = {"provider": "github", "resource_kind": "pull_request", "host": "github.com",
                 "resolver_locator": "KAVentures/openworkgraph/pull/183"}
    # Use the production URL parser; malformed locators must never be fixtures.
    from shared.core.resource_references import resource_reference_from_url
    reference = resource_reference_from_url("https://github.com/KAVentures/openworkgraph/pull/183", include_locator=True)
    # The parser returns persisted format; browser payloads use locator without a persisted ref.
    reference.pop("resource_ref")
    expected = normalize_resource_reference(reference, include_locator=False)
    assert expected is not None
    isolated.set_policy({"capture_enabled": True, "ai_read_enabled": True})
    monkeypatch.setattr(browser_signal_settings, "load_settings", lambda: {"business_object_references": False})
    context={"resource_ref": "owg:r:"+"a"*32, "capture_truncated": True,
             "selection":"viewport_then_page", "raw_url":"secret", "inspected_characters":9000}
    isolated.ingest(example(text="First page", resource_reference=reference, context=context))
    assert "resource_ref" not in isolated.recent_for_ai()["items"][0]["context"]
    monkeypatch.setattr(browser_signal_settings, "load_settings", lambda: {"business_object_references": True})
    isolated.ingest(example(text="Second page", resource_reference=reference, context=context))
    observed=isolated.recent_for_ai()["items"][0]["context"]
    assert observed["resource_ref"] == expected["resource_ref"]
    assert observed["capture_truncated"] is True and "raw_url" not in observed
    assert "resolver_locator" not in str(isolated.recent_for_ai())


def test_local_context_migration_preserves_legacy_snapshots(isolated):
    isolated.set_policy({'capture_enabled':True,'ai_read_enabled':True})
    isolated.ingest(example())
    with isolated._conn() as db:
        db.execute('ALTER TABLE work_text DROP COLUMN context_json')
    assert isolated.recent_for_ai()['items'][0]['context']=={}
    assert len(isolated.recent_for_ai()['items'])==1


def test_url_shaped_page_title_keeps_only_host_and_masked_path(isolated):
    import sqlite3
    isolated.set_policy({"capture_enabled": True})
    page = "/wiki/spaces/HR/pages/123456789/Layoff+Plan"
    isolated.ingest(example(hostname="acme.atlassian.net", pathname=page,
                            title="acme.atlassian.net" + page + "?focusedCommentId=9"))
    with sqlite3.connect(isolated._DB) as conn:
        [title] = conn.execute("SELECT page_title FROM work_text").fetchone()
    assert title == "acme.atlassian.net/wiki/spaces/:space/pages/:id/:title"


def test_urls_in_captured_text_lose_queries_and_secret_path_segments(isolated):
    import sqlite3
    isolated.set_policy({"capture_enabled": True})
    text = ("Webhook https://hooks.sla" "ck.com/services/T00000000/B00000000/XXXXXXXXXXXXXXXXXXXXXXXX "
            "reset https://app.example.com/reset?token=8f3k2LmQ9xZ7vB1n invite https://example.com/invite/AbC123xYz789QwE456 "
            "docs https://docs.python.org/3/library/re.html")
    assert isolated.ingest(example(text=text))["status"] == "recorded_locally"
    with sqlite3.connect(isolated._DB) as db:
        stored = db.execute("SELECT redacted_text FROM work_text").fetchone()[0]
    for secret in ("XXXXXXXXXXXX", "8f3k2LmQ", "AbC123xYz", "?token"):
        assert secret not in stored, stored
    assert "https://docs.python.org/3/library/re.html" in stored
