"""Evidence rewrites must invalidate cached analytics, even without appends."""
import pytest


@pytest.fixture
def local_db(monkeypatch, tmp_path):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    return db


def _seed(db, table):
    with db.connect() as conn:
        conn.executemany(
            f"INSERT INTO {table}(event_id, observed_at, device_id, session_id, "
            "event_type, app, window_title) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(f"{table}-{i}", "2026-11-01T09:00:00+00:00", "d", "s",
              "focus_span", "Browser", title)
             for i, title in enumerate(("private", "later"))],
        )


def _revisions(db):
    return db.table_revision(), db.table_revision(operational=True)


@pytest.mark.parametrize("table", ["events", "normalized_events"])
@pytest.mark.parametrize("operation", ["update", "delete"])
def test_non_tail_mutation_invalidates_both_revisions(local_db, table, operation):
    db = local_db
    _seed(db, table)
    before = _revisions(db)
    with db.connect() as conn:
        if operation == "update":
            conn.execute(f"UPDATE {table} SET window_title = '' WHERE event_id = ?",
                         (f"{table}-0",))
        else:
            conn.execute(f"DELETE FROM {table} WHERE event_id = ?", (f"{table}-0",))
    after = _revisions(db)
    for old, new in zip(before, after):
        assert new == (old[0], old[1] + 1)


@pytest.mark.parametrize("table", ["events", "normalized_events"])
def test_rollback_does_not_invalidate_revision(local_db, table):
    db = local_db
    _seed(db, table)
    before = _revisions(db)
    with pytest.raises(RuntimeError, match="rollback"):
        with db.connect() as conn:
            conn.execute(f"UPDATE {table} SET window_title = '' WHERE event_id = ?",
                         (f"{table}-0",))
            # The reader uses a separate connection and sees committed state.
            assert _revisions(db) == before
            raise RuntimeError("rollback")
    assert _revisions(db) == before
    with db.connect() as conn:
        assert conn.execute(f"SELECT window_title FROM {table} WHERE event_id = ?",
                            (f"{table}-0",)).fetchone()[0] == "private"


@pytest.mark.parametrize("operational", [False, True])
def test_appends_still_advance_revision(local_db, operational):
    db = local_db
    table = "normalized_events" if operational else "events"
    old = db.table_revision(operational=operational)
    _seed(db, table)
    new = db.table_revision(operational=operational)
    assert new[0] > old[0]
    assert new[1] == old[1]


def test_schema_reinitialization_keeps_generation(local_db):
    db = local_db
    _seed(db, "events")
    with db.connect() as conn:
        conn.execute("UPDATE events SET window_title = ''")
    generation = db.table_revision()[1]
    assert generation > 0
    with db.connect() as conn:
        conn.executescript(db.SCHEMA)
    assert db.table_revision()[1] == generation


@pytest.mark.parametrize("operational", [False, True])
def test_cached_summary_is_recomputed_after_in_place_rewrite(local_db, monkeypatch, operational):
    from server import analytics, browser_context_policy

    db = local_db
    table = "normalized_events" if operational else "events"
    _seed(db, table)
    calls = []

    def calculate(limit, since=None, *, operational=False):
        calls.append(operational)
        with db.connect() as conn:
            titles = [r[0] for r in conn.execute(
                f"SELECT window_title FROM {table} ORDER BY id")]
        return {"titles": titles}

    monkeypatch.setattr(analytics, "_summary_uncached", calculate)
    monkeypatch.setattr(browser_context_policy, "enrich_summary",
                        lambda result, *args, **kwargs: result)
    analytics.clear_summary_cache()
    try:
        assert analytics.summary(operational=operational)["titles"] == ["private", "later"]
        analytics.summary(operational=operational)
        assert calls == [operational]
        with db.connect() as conn:
            conn.execute(f"UPDATE {table} SET window_title = '' WHERE event_id = ?",
                         (f"{table}-0",))
        assert analytics.summary(operational=operational)["titles"] == ["", "later"]
        assert calls == [operational, operational]
    finally:
        analytics.clear_summary_cache()


def test_missing_generation_disables_cache(local_db):
    db = local_db
    with db.connect() as conn:
        conn.execute("DELETE FROM evidence_cache_revision")
    assert _revisions(db) == ((-1, 0), (-1, 0))


def test_old_calculation_cannot_overwrite_new_revision(local_db, monkeypatch):
    from server import analytics, browser_context_policy

    db = local_db
    _seed(db, "events")
    calls = []

    def calculate(limit, since=None, *, operational=False):
        calls.append(1)
        if len(calls) == 1:
            # Simulate another request calculating a newer result while the
            # original request is still in flight.
            with db.connect() as conn:
                conn.execute("UPDATE events SET window_title = '' WHERE event_id = 'events-0'")
            assert analytics.summary()["titles"] == ["", "later"]
            return {"titles": ["private", "later"]}
        return {"titles": ["", "later"]}

    monkeypatch.setattr(analytics, "_summary_uncached", calculate)
    monkeypatch.setattr(browser_context_policy, "enrich_summary",
                        lambda result, *args, **kwargs: result)
    analytics.clear_summary_cache()
    try:
        # Already in-flight reads are not revoked; future requests must use
        # the newer committed revision.
        analytics.summary()
        assert analytics.summary()["titles"] == ["", "later"]
        assert len(calls) == 2
    finally:
        analytics.clear_summary_cache()
