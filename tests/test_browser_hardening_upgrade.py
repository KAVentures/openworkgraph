"""Rows stored before an upgrade are re-hardened with the new rules once.

Existing installs had already recorded the old ``browser_privacy_v39:<digest>``
migration key, so changed hardening rules never reached their stored rows.
"""
import json

import pytest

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


def test_preupgrade_derived_reads_follow_exact_canonical_exclusions(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    private = dict(_legacy_event(), event_id="hidden", app="msedge.exe",
                   window_title="SECRET (InPrivate)", metadata={})
    public = dict(private, event_id="work", app="Chrome", window_title="Work ticket")
    with db.connect() as conn:
        for event in (private, public):
            db._insert_event(conn, "events", event)
            # Old derivatives may have lost every private-window marker.
            db._insert_event(conn, "normalized_events", dict(
                event, app="Browser", window_title="same-title",
                metadata={"target": {"label": "SYNTHETIC_TEXT"}}))
            db._insert_context(conn, dict(
                event, surface="Browser", resource_title="same-title",
                action="click", context_text="SYNTHETIC_TEXT",
                target_label="SYNTHETIC_TEXT", resource_locator="example.org/SYNTHETIC_TEXT",
                metadata={"event_type": "browser_click", "duration_seconds": 4,
                          "arbitrary": "SYNTHETIC_TEXT"}))
        # A previous version's completion cannot bypass this upgrade guard.
        conn.execute("INSERT INTO privacy_migrations(migration_key) VALUES (?)",
                     ("browser_privacy_v39:old:digest",))
    for table, reader in (("normalized_events", db.normalized_rows),
                          ("context_events", db.context_rows),
                          ("context_events", db.rows)):
        result = reader(f"SELECT * FROM {table} ORDER BY id")
        assert [row["event_id"] for row in result] == ["hidden", "work"]
        assert all(type(row["id"]) is int for row in result)
        hidden, work = result
        assert hidden["app"] == "Excluded"
        assert hidden["metadata"]["excluded_by"] == "private_browser_window"
        assert "SYNTHETIC_TEXT" not in json.dumps(hidden)
        assert "SYNTHETIC_TEXT" in json.dumps(work)
        if table == "context_events":
            assert hidden["surface"] == "Excluded"
            assert hidden["context_text"] == hidden["resource_locator"] == ""
            assert hidden["metadata"]["duration_seconds"] == 4
            assert hidden["metadata"]["event_type"] == "browser_click"
    assert db.normalized_rows("SELECT COUNT(*) AS n FROM normalized_events") == [{"n": 2}]
    with db.connect() as conn:
        # Guarded reads are projections, not writes.
        assert conn.execute("SELECT context_text FROM context_events WHERE event_id = 'hidden'").fetchone()[0] == "SYNTHETIC_TEXT"
    assert db.harden_existing_browser_events({}, time_budget_seconds=None) >= 1
    with db.connect() as conn:
        assert db._canonical_exclusion_reasons(conn, [{"event_id": "hidden"}]) == {}
    assert db.context_rows("SELECT * FROM context_events WHERE event_id = 'hidden'")[0]["metadata"]["excluded"]


def test_preupgrade_derived_lookup_has_consistent_read_snapshot(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    raw = dict(_legacy_event(), event_id="hidden", app="Signal.exe",
               window_title="PRIVATE_SOURCE", metadata={})
    with db.connect() as conn:
        db._insert_event(conn, "events", raw)
        db._insert_context(conn, dict(raw, surface="Browser", context_text="PRIVATE_DERIVATIVE"))
    original = db._canonical_exclusion_reasons

    def delete_after_fetch(conn, values):
        # A second WAL connection removes the source after the derivative
        # was selected but before the privacy lookup.
        with db.connect() as writer:
            writer.execute("DELETE FROM events WHERE event_id = 'hidden'")
            writer.execute("DELETE FROM context_events WHERE event_id = 'hidden'")
        return original(conn, values)

    monkeypatch.setattr(db, "_canonical_exclusion_reasons", delete_after_fetch)
    result = db.context_rows("SELECT * FROM context_events")
    assert result[0]["event_id"] == "hidden"
    assert result[0]["surface"] == "Excluded"
    assert "PRIVATE_DERIVATIVE" not in json.dumps(result)
    assert db.context_rows("SELECT * FROM context_events") == []


def test_preupgrade_source_lookup_chunks_and_deduplicates_event_ids(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    raw = dict(_legacy_event(), app="Signal.exe", window_title="Private conversation", metadata={})
    with db.connect() as conn:
        for index in range(1001):
            db._insert_event(conn, "events", dict(raw, event_id=f"chat-{index}"))
        values = [{"event_id": f"chat-{index}"} for index in range(1001)]
        values += [{"event_id": "chat-0"}, {"event_id": "missing"}, {"event_id": None}, {}]
        result = db._canonical_exclusion_reasons(conn, values)
    assert len(result) == 1001
    assert set(result.values()) == {"personal_chat_default"}


def test_stripped_browser_exclusion_guards_derivatives_before_and_after_migration(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    hidden = dict(_legacy_event(), event_id="hidden", app="Excluded",
                  window_title="SYNTHETIC_SECRET", event_type="browser_click",
                  metadata={}, screenshot_path="/SYNTHETIC_SECRET")
    ordinary = dict(hidden, event_id="work", app="Editor", source="desktop",
                    event_type="focus_span", window_title="Work", screenshot_path=None)
    with db.connect() as conn:
        for event in (hidden, ordinary):
            db._insert_event(conn, "events", event)
            db._insert_event(conn, "normalized_events", dict(
                event, app="Browser", window_title="SYNTHETIC_SECRET",
                metadata={"target": {"label": "SYNTHETIC_SECRET"}}))
            db._insert_context(conn, dict(
                event, surface="Browser", resource_title="SYNTHETIC_SECRET",
                context_text="SYNTHETIC_SECRET", target_label="SYNTHETIC_SECRET",
                metadata={"event_type": event["event_type"], "duration_seconds": 4}))
        conn.execute("INSERT INTO privacy_migrations(migration_key) VALUES (?)",
                     ("browser_privacy_v39:2026-12-09-r38:prior",))
    for table, reader in (("events", db.rows), ("normalized_events", db.normalized_rows),
                          ("context_events", db.context_rows)):
        result = reader(f"SELECT * FROM {table} ORDER BY id")
        assert len(result) == 2
        assert result[0]["metadata"]["excluded_by"] == "previously_excluded"
        assert "SYNTHETIC_SECRET" not in repr(result[0])
        assert not result[1]["metadata"].get("excluded")
    assert db.harden_existing_browser_events({}, time_budget_seconds=None) == 1
    for table in ("events", "normalized_events", "context_events"):
        with db.connect() as conn:
            row = dict(conn.execute(f"SELECT * FROM {table} WHERE event_id = 'hidden'").fetchone())
        assert "SYNTHETIC_SECRET" not in repr(row)
        assert json.loads(row["metadata_json"])["excluded"] is True
    assert db.harden_existing_browser_events({}, time_budget_seconds=None) == 0


def test_stripped_browser_exclusion_direct_insert_has_no_private_derivatives(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    raw = dict(_legacy_event(), event_id="hidden", app="Excluded",
               window_title="SYNTHETIC_SECRET", event_type="browser_click",
               metadata={"target": {"label": "SYNTHETIC_SECRET"}})
    assert db.insert_events([raw]) == 1
    for table in ("events", "normalized_events", "context_events"):
        with db.connect() as conn:
            row = dict(conn.execute(f"SELECT * FROM {table} WHERE event_id = 'hidden'").fetchone())
        assert "SYNTHETIC_SECRET" not in repr(row)
        assert json.loads(row["metadata_json"])["excluded_by"] == "previously_excluded"


def test_completed_scan_retires_only_superseded_checkpoints(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    config = {}
    key = db._browser_privacy_migration_key(config)
    digest = key.rsplit(":", 1)[1]
    legacy = f"browser_privacy_v39:{digest}"
    old = f"browser_privacy_v39:2026-12-09-r38:{digest}"
    other = db._browser_privacy_migration_key({"excluded_apps": ["Editor"]})
    future = f"browser_privacy_v39:2099-01-01-r1:{digest}"
    unknown = "browser_privacy_v39:unknown"
    unrelated = db.TITLE_PROTECTION_MIGRATION
    with db.connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS privacy_migration_progress "
                     "(migration_key TEXT PRIMARY KEY, last_id INTEGER NOT NULL)")
        conn.executemany("INSERT INTO privacy_migration_progress VALUES (?, 0)",
                         [(x,) for x in (key, legacy, old, other, future, unknown, unrelated)])
    assert db.harden_existing_browser_events(config, time_budget_seconds=None) == 0
    with db.connect() as conn:
        remaining = {row[0] for row in conn.execute(
            "SELECT migration_key FROM privacy_migration_progress")}
        assert remaining == {other, future, unknown, unrelated}
        assert conn.execute("SELECT 1 FROM privacy_migrations WHERE migration_key = ?", (key,)).fetchone()
        # Simulate a stale progress record arriving after completion.
        conn.execute("INSERT INTO privacy_migration_progress VALUES (?, 10)", (old,))
    assert db.harden_existing_browser_events(config, time_budget_seconds=None) == 0
    with db.connect() as conn:
        assert not conn.execute("SELECT 1 FROM privacy_migration_progress WHERE migration_key = ?", (old,)).fetchone()
        conn.executemany("DELETE FROM privacy_migration_progress WHERE migration_key = ?",
                         [(x,) for x in (other, future, unknown)])
    assert not db.browser_hardening_pending()


def test_superseded_checkpoint_survives_incomplete_scan(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    monkeypatch.setattr(db, "_continue_browser_hardening_in_background", lambda config: None)
    db.init_db()
    key = db._browser_privacy_migration_key({})
    old = "browser_privacy_v39:2026-12-09-r38:" + key.rsplit(":", 1)[1]
    raw = dict(_legacy_event(), event_id="hidden", app="Signal.exe",
               event_type="focus_span", source="desktop", window_title="SYNTHETIC_SECRET",
               metadata={})
    with db.connect() as conn:
        db._insert_event(conn, "events", raw)
        conn.execute("CREATE TABLE IF NOT EXISTS privacy_migration_progress "
                     "(migration_key TEXT PRIMARY KEY, last_id INTEGER NOT NULL)")
        conn.execute("INSERT INTO privacy_migration_progress VALUES (?, 500)", (old,))
    assert db.harden_existing_browser_events({}, time_budget_seconds=0, batch_size=1) == 1
    with db.connect() as conn:
        assert {row[0] for row in conn.execute(
            "SELECT migration_key FROM privacy_migration_progress")} == {key, old}
        assert not conn.execute("SELECT 1 FROM privacy_migrations WHERE migration_key = ?", (key,)).fetchone()
    assert db.browser_hardening_pending()
    assert db.harden_existing_browser_events({}, time_budget_seconds=None) == 0
    assert not db.browser_hardening_pending()


def test_concurrent_same_config_workers_do_not_restart_completed_migration(monkeypatch, tmp_path):
    import threading
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    raw = dict(_legacy_event(), app="Signal.exe", window_title="SYNTHETIC_SECRET",
               event_type="focus_span", source="desktop", metadata={})
    with db.connect() as conn:
        for i in range(50):
            db._insert_event(conn, "events", dict(raw, event_id=f"hidden-{i}"))
    counts = []
    errors = []

    def run():
        try:
            counts.append(db.harden_existing_browser_events({}, time_budget_seconds=None, batch_size=3))
        except Exception as exc:
            errors.append(exc)

    workers = [threading.Thread(target=run) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=20)
    assert not any(worker.is_alive() for worker in workers)
    assert not errors
    assert sum(counts) == 50
    assert not db.browser_hardening_pending()
    with db.connect() as conn:
        for table in ("events", "normalized_events", "context_events"):
            records = [dict(row) for row in conn.execute(f"SELECT * FROM {table}")]
            assert len(records) == 50
            assert "SYNTHETIC_SECRET" not in repr(records)
            assert all(json.loads(row["metadata_json"])["excluded"] for row in records)


def test_checkpoint_retirement_rolls_back_with_completion_marker(monkeypatch, tmp_path):
    import pytest
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    key = db._browser_privacy_migration_key({})
    old = "browser_privacy_v39:2026-12-09-r38:" + key.rsplit(":", 1)[1]
    with db.connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS privacy_migration_progress "
                     "(migration_key TEXT PRIMARY KEY, last_id INTEGER NOT NULL)")
        conn.execute("INSERT INTO privacy_migration_progress VALUES (?, 9)", (old,))
    with pytest.raises(RuntimeError, match="simulated failure"):
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO privacy_migrations(migration_key) VALUES (?)", (key,))
            db._clear_completed_browser_checkpoints(conn, key)
            raise RuntimeError("simulated failure")
    with db.connect() as conn:
        assert conn.execute("SELECT last_id FROM privacy_migration_progress WHERE migration_key = ?",
                            (old,)).fetchone()[0] == 9
        assert not conn.execute("SELECT 1 FROM privacy_migrations WHERE migration_key = ?", (key,)).fetchone()
    assert db.browser_hardening_pending()


@pytest.mark.parametrize("migration", ["identifiers", "titles", "browser"])
def test_migrations_exclude_actual_stored_row_before_transforming(monkeypatch, tmp_path, migration):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    hidden = dict(_legacy_event(), event_id="hidden", app="msedge.exe",
                  event_type="browser_click", window_title="SYNTHETIC_SECRET (InPrivate)",
                  screenshot_path="/SYNTHETIC_SECRET", metadata={"target": {"label": "SYNTHETIC_SECRET"}})
    ordinary = dict(hidden, event_id="work", app="Editor", source="desktop",
                    event_type="focus_span", window_title="Work ticket",
                    screenshot_path=None, metadata={})
    with db.connect() as conn:
        for event in (hidden, ordinary):
            db._insert_event(conn, "events", event)
            db._insert_event(conn, "normalized_events", dict(event, app="Browser"))
            db._insert_context(conn, dict(event, surface="Browser", context_text="old context"))
        conn.execute("INSERT INTO pointer_trajectory_points VALUES (?, ?)", ("hidden", "[[0,1,2]]"))
        conn.execute("DELETE FROM privacy_migrations WHERE migration_key IN (?, ?)",
                     (db.SENSITIVE_IDENTIFIERS_MIGRATION_KEY, db.TITLE_PROTECTION_MIGRATION))
        before = dict(conn.execute("SELECT * FROM events WHERE event_id = 'work'").fetchone())

    calls = []

    def transform(event, **kwargs):
        assert event["event_id"] == "work"
        calls.append(event["event_id"])
        return event

    monkeypatch.setattr(db, "sanitize_event_identifiers", transform)
    monkeypatch.setattr(db, "protect_titles_at_rest", transform)
    if migration == "identifiers":
        assert db.harden_existing_sensitive_identifiers() == 1
    elif migration == "titles":
        assert db.protect_existing_titles() == 1
    else:
        assert db.harden_existing_browser_events({}, time_budget_seconds=None) == 1
    assert calls == ([] if migration == "browser" else ["work"])
    with db.connect() as conn:
        for table in ("events", "normalized_events", "context_events"):
            row = dict(conn.execute(f"SELECT * FROM {table} WHERE event_id = 'hidden'").fetchone())
            assert "SYNTHETIC_SECRET" not in repr(row)
            assert json.loads(row["metadata_json"])["excluded"] is True
        assert conn.execute("SELECT app, screenshot_path FROM events WHERE event_id = 'hidden'").fetchone()[:] == ("Excluded", None)
        assert not conn.execute("SELECT 1 FROM pointer_trajectory_points WHERE event_id = 'hidden'").fetchone()
        assert dict(conn.execute("SELECT * FROM events WHERE event_id = 'work'").fetchone()) == before


def test_exclusion_rewrite_rolls_back_canonical_and_derived_rows_together(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    raw = dict(_legacy_event(), event_id="hidden", app="Signal.exe",
               event_type="focus_span", source="desktop", window_title="SYNTHETIC_SECRET",
               screenshot_path="/SYNTHETIC_SECRET", metadata={})
    with db.connect() as conn:
        db._insert_event(conn, "events", raw)
        db._insert_event(conn, "normalized_events", raw)
        db._insert_context(conn, dict(raw, context_text="old context"))
        conn.execute("INSERT INTO pointer_trajectory_points VALUES (?, ?)", ("hidden", "[[0,1,2]]"))
    tables = ("events", "normalized_events", "context_events", "pointer_trajectory_points")

    def snapshot():
        with db.connect() as conn:
            return {table: [tuple(row) for row in conn.execute(f"SELECT * FROM {table}")] for table in tables}

    before = snapshot()

    def fail(*args, **kwargs):
        raise RuntimeError("simulated derived rebuild failure")

    monkeypatch.setattr(db, "_insert_context", fail)
    with pytest.raises(RuntimeError, match="simulated derived rebuild failure"):
        db.harden_existing_browser_events({}, time_budget_seconds=None)
    assert snapshot() == before
    with db.connect() as conn:
        assert not conn.execute("SELECT 1 FROM privacy_migrations WHERE migration_key = ?",
                                (db._browser_privacy_migration_key({}),)).fetchone()


@pytest.mark.parametrize("identity", [
    {"app": "msedge.exe", "window_title": "SYNTHETIC_SECRET (InPrivate)"},
    {"app": "Signal.exe", "window_title": "SYNTHETIC_SECRET"},
    {"app": "Excluded", "window_title": ""},
    {"app": "Chrome", "window_title": "Work", "excluded": True},
])
def test_legacy_excluded_interactions_are_not_available_in_local_review(monkeypatch, tmp_path, identity):
    from datetime import datetime, timezone
    from server import db, capture_depth

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    points = [[0, 0.1, 0.1], [250, 0.2, 0.2]]
    meta = {"page": {"hostname": "example.org", "pathname": "/work"}}
    hidden_meta = dict(meta)
    if identity.get("excluded"):
        hidden_meta["excluded"] = True
    base = dict(_legacy_event(), observed_at=datetime.now(timezone.utc).isoformat(),
                event_type="browser_pointer_trajectory", app="Chrome", window_title="Work",
                metadata=meta)
    hidden = dict(base, event_id="hidden", app=identity["app"],
                  window_title=identity["window_title"], metadata=hidden_meta)
    ordinary = dict(base, event_id="work")
    with db.connect() as conn:
        for event in (hidden, ordinary):
            db._insert_event(conn, "events", event)
            conn.execute("INSERT INTO pointer_trajectory_points VALUES (?, ?)",
                         (event["event_id"], json.dumps(points)))
        db._insert_event(conn, "events", dict(hidden, event_id="hidden-click", event_type="browser_click"))
        db._insert_event(conn, "events", dict(ordinary, event_id="work-click", event_type="browser_click"))
        conn.execute("INSERT INTO pointer_trajectory_points VALUES (?, ?)", ("orphan", json.dumps(points)))
    assert db.pointer_trajectory_points("hidden") is None
    assert db.pointer_trajectory_points("orphan") is None
    assert db.pointer_trajectory_points("work") == points
    heatmap = capture_depth.pointer_heatmap(hostname="example.org", pathname="/work")
    assert heatmap["samples"] == 2 and heatmap["batches"] == 1
    assert heatmap["pages"] == [{"page": "example.org/work", "samples": 2}]
    playback = capture_depth.interaction_playback(hostname="example.org", pathname="/work")
    assert playback["path_points_recorded"] == 2
    assert len(playback["items"]) == 1
    assert playback["items"][0]["kind"] == "click"
    # This is read protection: no claim that the historical bytes were erased.
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM pointer_trajectory_points").fetchone()[0] == 3


@pytest.mark.parametrize("metadata", ["not-json", "null", "[]", "42"])
def test_local_interaction_review_fails_closed_for_invalid_metadata(monkeypatch, tmp_path, metadata):
    from datetime import datetime, timezone
    from server import db, capture_depth

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    with db.connect() as conn:
        db._insert_event(conn, "events", dict(_legacy_event(), event_id="broken",
            observed_at=datetime.now(timezone.utc).isoformat(), event_type="browser_pointer_trajectory"))
        conn.execute("UPDATE events SET metadata_json = ? WHERE event_id = 'broken'", (metadata,))
        conn.execute("INSERT INTO pointer_trajectory_points VALUES ('broken', '[[0,0.5,0.5]]')")
    assert db.pointer_trajectory_points("broken") is None
    assert capture_depth.pointer_heatmap()["pages"] == []
    assert capture_depth.interaction_playback(hostname="")["path"] == []


@pytest.mark.parametrize("bad", [
    "not-json", "null", "[]", "{}", '[[0,"x",0]]', "[[0,true,0]]",
    "[[0,NaN,0]]", "[[Infinity,0,0]]", "[[-1,0,0]]", "[[120001,0,0]]",
    "[[0,1.1,0]]", "[[0,0,-0.1]]", "[[0,0]]",
    json.dumps([[0, 0, 0]] * 201), '[[0,0,0], [1,"bad",0]]',
])
def test_local_review_rejects_malformed_pointer_batch_without_inline_fallback(monkeypatch, tmp_path, bad):
    from datetime import datetime, timezone
    from server import db, capture_depth

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    meta = {"page": {"hostname": "example.org", "pathname": "/work"},
            "points": [[0, 0.7, 0.7]]}
    base = dict(_legacy_event(), observed_at=datetime.now(timezone.utc).isoformat(),
                event_type="browser_pointer_trajectory", app="Chrome", window_title="Work",
                metadata=meta)
    with db.connect() as conn:
        for event_id, payload in (("bad", bad), ("good", "[[0,0.1,0.1],[250,0.2,0.2]]")):
            db._insert_event(conn, "events", dict(base, event_id=event_id))
            conn.execute("INSERT INTO pointer_trajectory_points VALUES (?, ?)", (event_id, payload))
    heatmap = capture_depth.pointer_heatmap(hostname="example.org", pathname="/work")
    assert heatmap["samples"] == 2 and heatmap["batches"] == 1
    assert heatmap["pages"] == [{"page": "example.org/work", "samples": 2}]
    playback = capture_depth.interaction_playback(hostname="example.org", pathname="/work")
    assert playback["path_points_recorded"] == 2
    assert playback["visits"][0]["items"] == 1


@pytest.mark.parametrize("points", [
    [[0, 0, 0], [120000, 1, 1]],
    [[250, 0.1, 0.2], [0, 0.3, 0.4]],
])
def test_local_review_preserves_valid_boundary_and_unordered_points(monkeypatch, tmp_path, points):
    from datetime import datetime, timezone
    from server import db, capture_depth

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    with db.connect() as conn:
        db._insert_event(conn, "events", dict(_legacy_event(), event_id="good",
            observed_at=datetime.now(timezone.utc).isoformat(), app="Chrome",
            window_title="Work", event_type="browser_pointer_trajectory",
            metadata={"page": {"hostname": "example.org", "pathname": "/work"}}))
        conn.execute("INSERT INTO pointer_trajectory_points VALUES (?, ?)", ("good", json.dumps(points)))
    assert capture_depth.bound_metadata("pointer_trajectory", {"points": points}) is not None
    assert capture_depth.pointer_heatmap(hostname="example.org", pathname="/work")["samples"] == 2
    playback = capture_depth.interaction_playback(hostname="example.org", pathname="/work")
    assert playback["path_points_recorded"] == 2
    assert playback["path"][0][0] == 0
    assert abs(playback["path"][-1][0] - max(p[0] for p in points)) <= 1


@pytest.mark.parametrize("points,valid", [
    ([[0, 0.1, 0.2], [250, 0.3, 0.4]], True),
    ([[0, "SYNTHETIC_SECRET", 0.5]], False),
])
def test_local_playback_legacy_inline_points_require_same_bounds(monkeypatch, tmp_path, points, valid):
    from datetime import datetime, timezone
    from server import db, capture_depth

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    with db.connect() as conn:
        db._insert_event(conn, "events", dict(_legacy_event(), event_id="legacy",
            observed_at=datetime.now(timezone.utc).isoformat(), app="Chrome",
            window_title="Work", event_type="browser_pointer_trajectory",
            metadata={"page": {"hostname": "example.org", "pathname": "/work"}, "points": points}))
    playback = capture_depth.interaction_playback(hostname="example.org", pathname="/work")
    if valid:
        assert playback["path_points_recorded"] == 2
    else:
        assert playback["visits"] == [] and playback["path"] == []


@pytest.mark.parametrize("migration", ["browser", "titles"])
@pytest.mark.parametrize("batch_size", [0, -1, True, 1.5, "2", None])
def test_local_migrations_reject_invalid_batch_size_without_marking_complete(monkeypatch, tmp_path, migration, batch_size):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    key = db._browser_privacy_migration_key({}) if migration == "browser" else db.TITLE_PROTECTION_MIGRATION
    with db.connect() as conn:
        db._insert_event(conn, "events", dict(_legacy_event(), event_id="hidden",
            app="Signal.exe", source="desktop", event_type="focus_span", window_title="SYNTHETIC_SECRET", metadata={}))
        conn.execute("DELETE FROM privacy_migrations WHERE migration_key = ?", (key,))
    run = (lambda size: db.harden_existing_browser_events({}, batch_size=size, time_budget_seconds=None)) if migration == "browser" else (
        lambda size: db.protect_existing_titles(batch_size=size))
    with pytest.raises(ValueError, match="positive integer"):
        run(batch_size)
    with db.connect() as conn:
        assert not conn.execute("SELECT 1 FROM privacy_migrations WHERE migration_key = ?", (key,)).fetchone()
        assert conn.execute("SELECT window_title FROM events WHERE event_id = 'hidden'").fetchone()[0] == "SYNTHETIC_SECRET"
    assert run(1) == 1
    assert run(1) == 0


@pytest.mark.parametrize("sizes", [(1, 3, 5, 7), (2, 2, 2, 2)])
def test_concurrent_title_workers_do_not_repeat_transforms(monkeypatch, tmp_path, sizes):
    import threading
    import time
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    with db.connect() as conn:
        conn.execute("DELETE FROM privacy_migrations WHERE migration_key = ?", (db.TITLE_PROTECTION_MIGRATION,))
        for i in range(40):
            db._insert_event(conn, "events", dict(_legacy_event(), event_id=f"e{i:03d}",
                app="Editor", source="desktop", event_type="focus_span", window_title="Work ticket", metadata={}))
    seen = Counter()
    seen_lock = threading.Lock()
    ready = threading.Barrier(4)

    def protect(event, **kwargs):
        with seen_lock:
            seen[event["event_id"]] += 1
        time.sleep(0.002)
        return dict(event, window_title="Protected ticket")

    monkeypatch.setattr(db, "protect_titles_at_rest", protect)

    def run(size):
        ready.wait(timeout=10)
        return db.protect_existing_titles(batch_size=size, pause_seconds=0.005)

    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = list(pool.map(run, sizes))
    assert sum(counts) == 40
    assert seen == Counter({f"e{i:03d}": 1 for i in range(40)})
    assert db.protect_existing_titles(batch_size=1) == 0
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM events WHERE window_title = 'Protected ticket'").fetchone()[0] == 40
        assert conn.execute("SELECT COUNT(*) FROM normalized_events").fetchone()[0] == 40
        assert conn.execute("SELECT COUNT(*) FROM context_events").fetchone()[0] == 40
        assert not conn.execute("SELECT 1 FROM privacy_migration_progress WHERE migration_key = ?",
                                (db.TITLE_PROTECTION_MIGRATION,)).fetchone()
