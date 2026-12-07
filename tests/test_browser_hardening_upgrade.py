"""Rows stored before an upgrade are re-hardened with the new rules once.

Existing installs had already recorded the old ``browser_privacy_v39:<digest>``
migration key, so changed hardening rules never reached their stored rows.
"""
import json

LEGACY_TITLE = "acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan?focusedCommentId=1"


def _legacy_event() -> dict:
    return {
        "event_id": "legacy-url-title",
        "observed_at": "2026-11-01T09:00:00+00:00",
        "schema_version": "1.0",
        "organization_id": "local", "actor_id": "local", "device_id": "device",
        "sensor_id": "browser", "source": "browser_extension", "session_id": "s",
        "app": "Google Chrome",
        "window_title": LEGACY_TITLE,
        "event_type": "browser_navigation_started",
        "duration_seconds": 0.0,
        "screenshot_path": None,
        "metadata": {"source": "browser_extension", "action": "navigation_started", "page": {
            "origin": "https://acme.atlassian.net/", "hostname": "acme.atlassian.net",
            "pathname": "/wiki/spaces/HR/pages/123456789/Layoff+Plan", "title": LEGACY_TITLE}},
    }


def test_upgrade_rehardens_rows_already_covered_by_the_old_migration_key(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    db.insert_events([_legacy_event()])
    config = {"excluded_apps": [], "excluded_title_patterns": [], "excluded_browser_host_patterns": []}
    # Simulate an existing install that already ran the pre-upgrade migration.
    old_key = "browser_privacy_v39:" + db._browser_privacy_migration_key(config).rsplit(":", 1)[1]
    with db.connect() as conn:
        conn.execute("INSERT INTO privacy_migrations(migration_key) VALUES (?)", (old_key,))
    stored = json.dumps(db.rows("SELECT * FROM events WHERE event_id = 'legacy-url-title'"))
    assert "Layoff" in stored

    assert db.harden_existing_browser_events(config) == 1
    assert db.harden_existing_browser_events(config) == 0  # once per revision

    for table, reader in (("events", db.rows), ("context_events", db.context_rows)):
        rows = reader(f"SELECT * FROM {table} WHERE event_id = 'legacy-url-title'")
        blob = json.dumps(rows)
        for leak in ("Layoff", "123456789", "focusedCommentId", "/HR/"):
            assert leak not in blob, (table, leak)
    after = db.rows("SELECT * FROM events WHERE event_id = 'legacy-url-title'")[0]
    assert after["window_title"] == "acme.atlassian.net/wiki/spaces/:space/pages/:id/:title"


def test_migration_key_carries_the_hardening_revision():
    from server import db
    from shared.core.browser_privacy import BROWSER_HARDENING_REVISION

    assert BROWSER_HARDENING_REVISION in db._browser_privacy_migration_key({})
