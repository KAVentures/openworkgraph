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


def test_large_history_is_rehardened_in_budgeted_batches_then_in_background(monkeypatch, tmp_path):
    """Startup must not exceed the launcher's health deadline on large histories."""
    import time
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    meta = json.dumps(_legacy_event()["metadata"])
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO events(event_id, observed_at, device_id, session_id, app, window_title, event_type,"
            " duration_seconds, metadata_json) VALUES (?, ?, 'd', 's', 'Google Chrome', ?, 'browser_navigation_started', 0, ?)",
            [(f"e{i}", f"2026-11-01T09:{i // 60:02d}:{i % 60:02d}+00:00", LEGACY_TITLE, meta) for i in range(250)],
        )
    config = {"excluded_apps": [], "excluded_title_patterns": [], "excluded_browser_host_patterns": []}
    key = db._browser_privacy_migration_key(config)
    # A zero budget processes one checkpointed batch, then hands off to the background.
    first = db.harden_existing_browser_events(config, time_budget_seconds=0, batch_size=100)
    assert first == 100
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        with db.connect() as conn:
            if conn.execute("SELECT 1 FROM privacy_migrations WHERE migration_key = ?", (key,)).fetchone():
                break
        time.sleep(0.05)
    with db.connect() as conn:
        assert conn.execute("SELECT 1 FROM privacy_migrations WHERE migration_key = ?", (key,)).fetchone()
        assert not conn.execute("SELECT 1 FROM privacy_migration_progress WHERE migration_key = ?", (key,)).fetchone()
        blob = json.dumps([dict(r) for r in conn.execute("SELECT window_title, metadata_json FROM events").fetchall()])
    for leak in ("Layoff", "123456789", "focusedCommentId", "/HR/"):
        assert leak not in blob, leak
    assert db.harden_existing_browser_events(config) == 0


def test_concurrent_browser_and_title_migrations_keep_both_changes(monkeypatch, tmp_path):
    """Neither migration may overwrite rows the other one already rewrote."""
    import threading
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    event = _legacy_event()
    event["metadata"]["page"]["title"] = "Offer letter for Anna Svensson"
    event["window_title"] = "Offer letter for Anna Svensson"
    meta = json.dumps(event["metadata"])
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO events(event_id, observed_at, device_id, session_id, app, window_title, event_type,"
            " duration_seconds, metadata_json) VALUES (?, ?, 'd', 's', 'Google Chrome', ?, 'browser_navigation_started', 0, ?)",
            [(f"e{i}", f"2026-11-01T09:{i // 60:02d}:{i % 60:02d}+00:00", event["window_title"], meta) for i in range(400)],
        )
    config = {"excluded_apps": [], "excluded_title_patterns": [], "excluded_browser_host_patterns": []}
    errors = []

    def run(fn):
        try:
            fn()
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(lambda: db.harden_existing_browser_events(config, time_budget_seconds=None, batch_size=7),)),
               threading.Thread(target=run, args=(lambda: db.protect_existing_titles(batch_size=5),))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    assert not errors, errors
    with db.connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT window_title, metadata_json FROM events").fetchall()]
    blob = json.dumps(rows)
    for leak in ("Anna", "Svensson", "/HR/", "123456789", "Layoff"):
        assert leak not in blob, leak


def test_full_context_waits_for_pending_browser_rehardening(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    monkeypatch.setattr(db, "title_protection_complete", lambda: True)
    assert db.evidence_protection_complete()
    with db.connect() as conn:
        conn.execute("INSERT INTO privacy_migration_progress(migration_key, last_id) VALUES ('browser_privacy_v39:r:d', 5)")
    assert not db.evidence_protection_complete()
    with db.connect() as conn:
        conn.execute("DELETE FROM privacy_migration_progress")
    assert db.evidence_protection_complete()


def test_hardening_revision_label_carries_no_words():
    # The revision is stored in migration keys; a descriptive label can contain
    # words the privacy smoke check treats as seeded sensitive content.
    import re
    from shared.core.browser_privacy import BROWSER_HARDENING_REVISION
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}-r\d+", BROWSER_HARDENING_REVISION), BROWSER_HARDENING_REVISION


def test_legacy_explicit_exclusions_rebuild_stale_derived_rows_and_remove_pointer_points(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    private = dict(_legacy_event(), event_id="private", app="msedge.exe",
                   window_title="SECRET (InPrivate)", event_type="browser_pointer_trajectory",
                   screenshot_path="/SECRET", metadata={"target": {"label": "SECRET"}})
    personal = dict(_legacy_event(), event_id="personal", app="Signal.exe",
                    window_title="SECRET", event_type="focus_span", source="desktop",
                    metadata={"target": {"label": "SECRET"}})
    ordinary = dict(_legacy_event(), event_id="work", app="Slack", window_title="Work ticket",
                    event_type="focus_span", source="desktop", metadata={"time": 12})
    with db.connect() as conn:
        for event in (private, personal, ordinary):
            assert db._insert_event(conn, "events", event) == 1
        for event in (private, personal):
            # Simulate derivatives built before the exclusion policy was fixed.
            db._insert_event(conn, "normalized_events", dict(event, app="Browser",
                window_title="SECRET-derived", metadata={"target": {"label": "SECRET-derived"}}))
            db._insert_context(conn, dict(event, surface="Browser", action="click",
                resource_title="SECRET-derived", target_label="SECRET-derived",
                context_text="SECRET-derived", resource_locator="example.org/SECRET"))
        conn.execute("INSERT INTO pointer_trajectory_points(event_id, points_json) VALUES (?, ?)",
                     ("private", "[[0,0.1,0.2]]"))
        stored = conn.execute("SELECT * FROM events WHERE event_id = 'private'").fetchone()
        assert db._row_to_event(stored, protect=False)["window_title"] == "SECRET (InPrivate)"
        assert db._row_to_event(stored)["app"] == "Excluded"
        assert db._row_to_event(stored)["window_title"] == ""
        raw_before = dict(conn.execute("SELECT * FROM events WHERE event_id = 'work'").fetchone())
    # Read protection must not break cursor advancement or pretend the storage was rewritten.
    initial = db.rows("SELECT * FROM events ORDER BY id")
    assert len(initial) == 3
    assert all(type(row["id"]) is int for row in initial)
    assert initial[0]["app"] == initial[1]["app"] == "Excluded"
    assert db.harden_existing_browser_events({}, time_budget_seconds=None, batch_size=1) == 2
    with db.connect() as conn:
        for table in ("events", "normalized_events", "context_events"):
            records = [dict(row) for row in conn.execute(
                f"SELECT * FROM {table} WHERE event_id IN ('private','personal')"
            ).fetchall()]
            assert len(records) == 2
            assert "SECRET" not in json.dumps(records)
            assert all(json.loads(row["metadata_json"])["excluded"] for row in records)
        assert not conn.execute("SELECT 1 FROM pointer_trajectory_points WHERE event_id = 'private'").fetchone()
        assert dict(conn.execute("SELECT * FROM events WHERE event_id = 'work'").fetchone()) == raw_before
    assert db.harden_existing_browser_events({}, time_budget_seconds=None) == 0


def test_direct_insert_excludes_before_persisting_derived_evidence(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    raw = dict(_legacy_event(), event_id="chat", app="Signal.exe", window_title="SECRET",
               event_type="focus_span", source="desktop",
               metadata={"target": {"label": "SECRET"}})
    assert db.insert_events([raw]) == 1
    with db.connect() as conn:
        for table in ("events", "normalized_events", "context_events"):
            stored = dict(conn.execute(f"SELECT * FROM {table} WHERE event_id = 'chat'").fetchone())
            assert "SECRET" not in json.dumps(stored)
            assert json.loads(stored["metadata_json"])["excluded"] is True
