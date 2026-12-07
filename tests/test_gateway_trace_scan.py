"""Regression coverage for production Gateway trace pagination.

Use an ordered, actor-scoped in-memory trace adapter so the tests can
measure database calls without requiring a hosted service. The real
query, cursor codec, retention boundary call and evidence projection
are exercised; separate Gateway integration suites cover SQL storage.
"""
from datetime import datetime, timedelta, timezone

import pytest

from gateway import query
from shared.time_utils import normalize_timestamp


def _timestamp(seconds):
    return normalize_timestamp((datetime(2026, 1, 1, tzinfo=timezone.utc)
                                + timedelta(seconds=seconds)).isoformat())


class TraceDB:
    def __init__(self, total, matches=(), *, same_time=False):
        self.rows = [
            {"event_id": f"event-{i:06}", "organization_id": "org", "actor_id": "actor",
             "device_id": "device", "session_id": "session", "event_type": "focus",
             "observed_at": _timestamp(0 if same_time else i),
             "app": "example", "window_title": "match" if i in matches else "other",
             "metadata_json": "{}"}
            for i in range(total)
        ]
        self.calls = []

    def trace_rows(self, **kwargs):
        self.calls.append(kwargs.copy())
        assert kwargs["organization_id"] == "org"
        assert kwargs["actor_id"] == "actor"
        after = kwargs["after_at"]
        after_id = kwargs["after_event_id"]
        descending = kwargs.get("descending", False)
        ordered = reversed(self.rows) if descending else self.rows
        return [
            row for row in ordered
            if (not kwargs["since"] or row["observed_at"] >= kwargs["since"])
            and row["observed_at"] <= kwargs["until"]
            and (not after or (
                (row["observed_at"], row["event_id"]) < (after, after_id) if descending
                else (row["observed_at"], row["event_id"]) > (after, after_id)))
        ][:kwargs["limit"]]


@pytest.fixture(autouse=True)
def no_retention(monkeypatch):
    monkeypatch.setattr(query, "effective_since", lambda db, org, since: since)


def _trace(db, *, cursor=None, limit=1, matcher=True, since=None, until=None):
    return query.workflow_trace(
        db, organization_id="org", actor_id="actor", cursor=cursor,
        since=since, until=until, limit=limit,
        row_matcher=(lambda row: row["window_title"] == "match") if matcher else None,
    )


def _ids(page):
    return [row["event_id"] for row in page["rows"]]


def test_sparse_scan_cap_advances_past_all_examined_rows():
    db = TraceDB(4201, {1, 2001, 4001})
    first = _trace(db, limit=2)
    assert _ids(first) == ["event-000001"]
    assert first["search_coverage"] == {
        "candidate_rows_scanned": 2000, "scan_limit_reached": True,
    }
    assert len(db.calls) <= 17
    state = query._decode_cursor(first["next_cursor"])
    assert state["after_event_id"] == "event-001999"

    db.calls.clear()
    second = _trace(db, cursor=first["next_cursor"], limit=2)
    assert db.calls[0]["after_event_id"] == "event-001999"
    assert _ids(second) == ["event-002001"]
    assert query._decode_cursor(second["next_cursor"])["after_event_id"] == "event-003999"
    assert len(db.calls) <= 17
    third = _trace(db, cursor=second["next_cursor"], limit=2)
    assert _ids(third) == ["event-004001"]
    assert third["has_more"] is False
    assert third["next_cursor"] is None


def test_sparse_scan_preserves_projection_before_filtering():
    db = TraceDB(4201, {1, 2001, 4001})
    cursor = None
    found = []
    while True:
        page = query.workflow_trace(db, organization_id="org", actor_id="actor", query="match",
                                    cursor=cursor, limit=2, protect_excluded=True)
        found.extend(_ids(page))
        assert page["search_coverage"]["candidate_rows_scanned"] <= 2000
        if not page["has_more"]:
            break
        cursor = page["next_cursor"]
    assert found == ["event-000001", "event-002001", "event-004001"]
    assert all(call["query"] is None for call in db.calls)
    assert len(db.calls) <= 40


def test_known_extra_match_is_not_skipped_when_reading_larger_batch():
    db = TraceDB(350, {0, 100, 101, 102, 300})
    page = _trace(db, limit=2)
    collected = []
    while True:
        collected.extend(_ids(page))
        if not page["has_more"]:
            break
        assert page["next_cursor"]
        page = _trace(db, cursor=page["next_cursor"], limit=2)
    assert collected == [f"event-{i:06}" for i in (0, 100, 101, 102, 300)]


@pytest.mark.parametrize("total", [0, 1, 127, 128, 129, 1999, 2000, 2001, 4000, 4001])
def test_empty_sparse_pages_are_bounded_and_eventually_terminate(total):
    db = TraceDB(total)
    cursor = None
    seen = set()
    for _ in range(total // 2000 + 2):
        page = _trace(db, cursor=cursor)
        assert page["rows"] == []
        assert page["search_coverage"]["candidate_rows_scanned"] <= 2000
        if not page["has_more"]:
            assert page["next_cursor"] is None
            return
        assert page["search_coverage"]["scan_limit_reached"]
        cursor = page["next_cursor"]
        assert cursor not in seen
        seen.add(cursor)
    pytest.fail("Sparse trace did not terminate")


def test_dense_and_query_free_reads_keep_small_one_round_trip():
    db = TraceDB(350, set(range(350)))
    dense = _trace(db, limit=5)
    assert len(db.calls) == 1
    assert db.calls[0]["limit"] == 6
    assert dense["search_coverage"]["candidate_rows_scanned"] == 6
    assert dense["has_more"]
    assert _ids(dense) == [f"event-{i:06}" for i in range(5)]
    db.calls.clear()
    raw = _trace(db, limit=5, matcher=False)
    assert len(db.calls) == 1
    assert db.calls[0]["limit"] == 6
    assert raw["search_coverage"] is None
    assert _ids(raw) == _ids(dense)


def test_same_timestamp_tie_break_and_retention_reapplied(monkeypatch):
    db = TraceDB(4100, {1, 2001, 4001}, same_time=True)
    first = _trace(db, limit=2)
    second = _trace(db, limit=2, cursor=first["next_cursor"])
    assert _ids(first) == ["event-000001"]
    assert _ids(second) == ["event-002001"]
    assert second["snapshot_until"] == first["snapshot_until"]
    monkeypatch.setattr(query, "effective_since", lambda db, org, since: _timestamp(1))
    third = _trace(db, limit=2, cursor=second["next_cursor"])
    assert third["rows"] == []
    assert not third["has_more"]
    assert db.calls[-1]["since"] == _timestamp(1)


def test_explicit_actor_scope_and_time_bounds_preserved_on_each_scan():
    db = TraceDB(400, {1, 100, 180, 300})
    result = _trace(db, since=_timestamp(50), until=_timestamp(200), limit=5)
    assert _ids(result) == ["event-000100", "event-000180"]
    assert all(call["since"] == _timestamp(50) and call["until"] == _timestamp(200)
               and call["actor_id"] == "actor" and call["organization_id"] == "org"
               for call in db.calls)
    assert not result["has_more"]


def test_query_guard_checks_effective_cursor_filter_before_any_database_access(monkeypatch):
    db = TraceDB(10)
    calls = []

    def guard(value):
        calls.append(value)
        if value == "private":
            raise ValueError("private query refused")

    def unexpected_retention(*args):
        pytest.fail("Rejected query must not reach retention or evidence reads")

    monkeypatch.setattr(query, "effective_since", unexpected_retention)
    state = query._encode_cursor({
        "version": 2, "snapshot_until": _timestamp(20), "query": "private",
        "after_at": _timestamp(0), "after_event_id": "event-000000",
    })
    for explicit, cursor in (("private", None), (None, state)):
        with pytest.raises(ValueError, match="private query refused"):
            query.workflow_trace(db, organization_id="org", actor_id="actor",
                                 query=explicit, cursor=cursor, query_guard=guard)
    assert calls == ["private", "private"]
    assert db.calls == []


def test_query_guard_accepts_valid_continuation_and_explicit_empty_override():
    db = TraceDB(10)
    guarded = []
    first = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                 query="safe", limit=2, query_guard=guarded.append)
    second = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                  cursor=first["next_cursor"], limit=2,
                                  query_guard=guarded.append)
    assert guarded == ["safe", "safe"]
    assert db.calls[-1]["query"] == "safe"
    assert _ids(second) == ["event-000002", "event-000003"]
    cleared = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                   query="", cursor=second["next_cursor"], limit=2,
                                   query_guard=guarded.append)
    assert guarded == ["safe", "safe"]
    assert db.calls[-1]["query"] is None
    assert _ids(cleared) == ["event-000004", "event-000005"]


@pytest.mark.parametrize("limit", [1, 2, 5, 25, 127, 500])
@pytest.mark.parametrize("density", [0.001, 0.02, 0.5, 1.0])
def test_seeded_match_density_preserves_all_ordered_results(limit, density):
    import random
    rng = random.Random(1663 + limit)
    total = 4300 if density < 0.5 else 600
    matches = {i for i in range(total) if rng.random() < density}
    db = TraceDB(total, matches, same_time=True)
    cursor = None
    cursors = set()
    observed = []
    for _ in range(total + 5):
        page = _trace(db, cursor=cursor, limit=limit)
        observed.extend(_ids(page))
        assert page["returned"] <= limit
        assert page["search_coverage"]["candidate_rows_scanned"] <= 2000
        if not page["has_more"]:
            assert page["next_cursor"] is None
            break
        cursor = page["next_cursor"]
        assert cursor not in cursors
        cursors.add(cursor)
    else:
        pytest.fail("Pagination did not terminate")
    assert observed == [f"event-{i:06}" for i in sorted(matches)]


def test_sqlite_gateway_sparse_pagination_preserves_actor_and_organization_scope(tmp_path, monkeypatch):
    from gateway.auth import Principal
    from gateway.db import GatewayDB

    db = GatewayDB(f"sqlite:///{tmp_path / 'trace.db'}")
    db.init()
    own = Principal("token", "device", "org", "actor", "device", frozenset())
    other_actor = Principal("other", "device", "org", "other-actor", "other-device", frozenset())
    other_org = Principal("other-org", "device", "other-org", "actor", "device", frozenset())
    spellings = ("2026-01-01T00:00:00Z", "2025-12-31T19:00:00-05:00",
                 "2026-01-01T00:00:00.000000+00:00")
    events = [
        {"event_id": f"event-{i:06}", "observed_at": spellings[i % len(spellings)],
         "source": "browser", "event_type": "browser_click", "app": "Chrome",
         "window_title": "match" if i in (1, 2001, 4001) else "other"}
        for i in range(4201)
    ]
    db.insert_events(own, events)
    db.insert_events(other_actor, [{"event_id": "foreign-actor", "observed_at": _timestamp(0),
                                    "window_title": "match", "event_type": "focus"}])
    db.insert_events(other_org, [{"event_id": "foreign-org", "observed_at": _timestamp(0),
                                  "window_title": "match", "event_type": "focus"}])
    calls = []
    actual = db.trace_rows

    def counted(**kwargs):
        calls.append(kwargs.copy())
        return actual(**kwargs)

    monkeypatch.setattr(db, "trace_rows", counted)
    first = _trace(db, limit=2)
    assert _ids(first) == ["event-000001"]
    assert len(calls) <= 17
    assert first["search_coverage"]["candidate_rows_scanned"] == 2000
    second = _trace(db, cursor=first["next_cursor"], limit=2)
    third = _trace(db, cursor=second["next_cursor"], limit=2)
    assert _ids(second) == ["event-002001"]
    assert _ids(third) == ["event-004001"]
    assert not third["has_more"]
    assert all(call["organization_id"] == "org" and call["actor_id"] == "actor"
               for call in calls)
    assert sum(page["search_coverage"]["candidate_rows_scanned"]
               for page in (first, second, third)) == len(events)


def test_sparse_overflow_resumes_before_first_unreturned_match():
    db = TraceDB(800, {0, 500, 501, 799})
    checked = []
    def matcher(row):
        checked.append(row["event_id"])
        return row["window_title"] == "match"
    def page(cursor=None):
        return query.workflow_trace(db, organization_id="org", actor_id="actor",
                                    cursor=cursor, limit=1, row_matcher=matcher)
    first = page()
    assert _ids(first) == ["event-000000"]
    assert checked == [f"event-{i:06}" for i in range(501)]
    assert first["search_coverage"]["candidate_rows_scanned"] == 501
    assert query._decode_cursor(first["next_cursor"])["after_event_id"] == "event-000499"
    checked.clear()
    second = page(first["next_cursor"])
    assert _ids(second) == ["event-000500"]
    assert checked == ["event-000500", "event-000501"]
    checked.clear()
    third = page(second["next_cursor"])
    assert _ids(third) == ["event-000501"]
    assert checked == [f"event-{i:06}" for i in range(501, 800)]
    fourth = page(third["next_cursor"])
    assert _ids(fourth) == ["event-000799"]
    assert not fourth["has_more"]


def test_matcher_scope_rejects_changed_continuation_before_database_read(monkeypatch):
    db = TraceDB(10, set(range(10)))
    first = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                 query="", limit=1, cursor_scope="opaque-scope-1",
                                 row_matcher=lambda row: True)
    decoded = query._decode_cursor(first["next_cursor"])
    assert decoded["query"] == ""
    assert decoded["matcher_scope"] == "opaque-scope-1"
    assert decoded["actor_id"] == ""
    before = len(db.calls)
    with pytest.raises(ValueError, match="explicit actor"):
        query.workflow_trace(db, organization_id="org", cursor_scope="opaque-scope-1",
                             cursor=first["next_cursor"], row_matcher=lambda row: True)
    with pytest.raises(ValueError, match="restart without a cursor"):
        query.workflow_trace(db, organization_id="org", actor_id="actor",
                             cursor=first["next_cursor"])
    assert len(db.calls) == before
    with pytest.raises(ValueError, match="restart without a cursor"):
        query.workflow_trace(db, organization_id="org", actor_id="actor",
                             cursor=first["next_cursor"], query="", cursor_scope="opaque-scope-2",
                             row_matcher=lambda row: True)
    assert len(db.calls) == before
    following = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                     cursor=first["next_cursor"], query="", limit=1,
                                     cursor_scope="opaque-scope-1", row_matcher=lambda row: True)
    assert _ids(following) == ["event-000001"]
    # Existing unscoped cursors are backward compatible and acquire a scope
    # at their next successful continuation.
    decoded.pop("matcher_scope")
    legacy = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                  cursor=query._encode_cursor(decoded), query="", limit=1,
                                  cursor_scope="opaque-scope-1", row_matcher=lambda row: True)
    assert _ids(legacy) == ["event-000001"]
    assert query._decode_cursor(legacy["next_cursor"])["matcher_scope"] == "opaque-scope-1"


def test_overflow_at_final_scan_budget_does_not_skip_match():
    db = TraceDB(2001, {0, 1999, 2000})
    first = _trace(db, limit=1)
    assert first["search_coverage"] == {
        "candidate_rows_scanned": 2000, "scan_limit_reached": False,
    }
    assert query._decode_cursor(first["next_cursor"])["after_event_id"] == "event-001998"
    second = _trace(db, limit=1, cursor=first["next_cursor"])
    assert _ids(second) == ["event-001999"]
    third = _trace(db, limit=1, cursor=second["next_cursor"])
    assert _ids(third) == ["event-002000"]
    assert not third["has_more"]


@pytest.mark.parametrize("same_time", [False, True])
@pytest.mark.parametrize("limit", [1, 25, 500])
def test_descending_trace_pages_keep_every_event_once(same_time, limit):
    db = TraceDB(1021, same_time=same_time)
    cursor = None
    ids = []
    for _ in range(1022):
        page = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                    descending=True, cursor=cursor, limit=limit)
        ids.extend(_ids(page))
        if not page["has_more"]:
            assert page["next_cursor"] is None
            break
        cursor = page["next_cursor"]
        assert query._decode_cursor(cursor)["descending"] is True
    else:
        pytest.fail("Descending pagination did not terminate")
    assert ids == [f"event-{i:06}" for i in reversed(range(1021))]
    assert all(call.get("descending") is True for call in db.calls)


def test_trace_direction_cannot_be_inherited_from_cursor():
    db = TraceDB(3)
    descending = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                      descending=True, limit=1)
    before = len(db.calls)
    with pytest.raises(ValueError, match="direction changed"):
        _trace(db, cursor=descending["next_cursor"], matcher=False)
    assert len(db.calls) == before
    ascending = _trace(db, matcher=False)
    with pytest.raises(ValueError, match="direction changed"):
        query.workflow_trace(db, organization_id="org", actor_id="actor",
                             descending=True, cursor=ascending["next_cursor"])
    assert len(db.calls) == before + 1


@pytest.mark.parametrize("recent_first", [False, True])
@pytest.mark.parametrize("total,limit,omitted", [(0, 7, False), (7, 7, False), (8, 7, True), (1200, 1000, True)])
def test_bounded_workflow_loader_returns_chronological_rows_and_exact_coverage(recent_first, total, limit, omitted):
    from gateway.workflow_evidence import load_gateway_evidence_window
    db = TraceDB(total, same_time=True)
    rows, coverage = load_gateway_evidence_window(
        db, organization_id="org", actor_id="actor", since=None, until=None,
        limit=limit, recent_first=recent_first,
    )
    start = max(0, total-limit) if recent_first else 0
    assert [row["event_id"] for row in rows] == [f"event-{i:06}" for i in range(start, min(total, start+limit))]
    assert coverage["source_event_rows_considered"] == len(rows)
    assert coverage["source_limit_reached"] is omitted
    assert coverage["earlier_events_omitted_by_limit"] is (omitted and recent_first)
    assert coverage["later_events_omitted_by_limit"] is (omitted and not recent_first)
    assert coverage["complete_work_history"] is False
    assert coverage["run_boundaries_may_be_incomplete"] is omitted


def test_reverse_window_respects_retention_and_requested_dates(monkeypatch):
    from gateway.workflow_evidence import load_gateway_evidence_window
    db = TraceDB(30)
    monkeypatch.setattr(query, "effective_since", lambda db, org, since: max(since or "", _timestamp(10)))
    rows, coverage = load_gateway_evidence_window(
        db, organization_id="org", actor_id="actor", since=_timestamp(5),
        until=_timestamp(20), limit=50, recent_first=True,
    )
    assert [row["event_id"] for row in rows] == [f"event-{i:06}" for i in range(10,21)]
    assert not coverage["source_limit_reached"]
    assert coverage["run_boundaries_may_be_incomplete"]
    assert coverage["first_considered_at"] == _timestamp(10)
    assert coverage["last_considered_at"] == _timestamp(20)


def test_workflow_loader_refuses_nonadvancing_continuation(monkeypatch):
    from gateway import workflow_evidence as workflow
    monkeypatch.setattr(workflow, "workflow_trace", lambda *args, **kwargs: {
        "rows": [], "has_more": True, "next_cursor": "same", "snapshot_until": _timestamp(20),
    })
    with pytest.raises(RuntimeError, match="did not advance"):
        workflow.load_gateway_evidence_window(object(), organization_id="org", actor_id="actor",
                                              since=None, until=None, limit=3)


def test_sqlite_descending_trace_keeps_same_instant_order_and_actor_scope(tmp_path):
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    from gateway.workflow_evidence import load_gateway_evidence_window
    db = GatewayDB(f"sqlite:///{tmp_path / 'reverse.db'}")
    db.init()
    own = Principal("token", "device", "org", "actor", "device", frozenset())
    other = Principal("other", "device", "org", "other", "other", frozenset())
    foreign = Principal("foreign", "device", "foreign", "actor", "device", frozenset())
    spellings = ("2026-01-01T00:00:00Z", "2025-12-31T19:00:00-05:00",
                 "2026-01-01T00:00:00.000000+00:00")
    events = [{"event_id":f"event-{i:06}", "observed_at":spellings[i%3],
               "event_type":"focus", "app":"Editor"} for i in range(1200)]
    db.insert_events(own, events)
    db.insert_events(other, [{"event_id":"other","observed_at":spellings[0]}])
    db.insert_events(foreign, [{"event_id":"foreign","observed_at":spellings[0]}])
    rows, coverage = load_gateway_evidence_window(
        db, organization_id="org", actor_id="actor", since=None, until=None,
        limit=1001, recent_first=True,
    )
    assert [row["event_id"] for row in rows] == [f"event-{i:06}" for i in range(199,1200)]
    assert coverage["earlier_events_omitted_by_limit"]


def test_sqlite_instant_indexes_upgrade_legacy_rows_and_support_both_scan_directions(tmp_path):
    from gateway.auth import Principal
    from gateway.db import GatewayDB, SQLITE_OBSERVED_INSTANT
    db = GatewayDB(f"sqlite:///{tmp_path / 'index.db'}")
    db.init()
    own = Principal("token", "device", "org", "actor", "device", frozenset())
    other = Principal("other", "device", "org", "other", "other", frozenset())
    spellings = ("2026-01-01T00:00:00Z", "2025-12-31T19:00:00-05:00",
                 "2026-01-01T00:00:00.000000+00:00")
    # Emulate an existing unindexed installation, including values that
    # SQLite's date functions would otherwise interpret dynamically.
    with db.connect() as conn:
        conn.execute("DROP INDEX idx_gateway_org_instant")
        conn.execute("DROP INDEX idx_gateway_org_actor_instant")
        conn.execute("DROP INDEX idx_gateway_org_actor_agent_instant")
    events = [{"event_id":f"event-{i:06}", "observed_at":spellings[i%3],
               "event_type":"focus", "app":"Editor"} for i in range(600)]
    db.insert_events(own, events)
    db.insert_events(other, [{"event_id":"other","observed_at":spellings[0]}])
    db.insert_events(own, [{"event_id":"legacy-now","observed_at":"now"},
                           {"event_id":"legacy-invalid","observed_at":"invalid"}])
    db.init()
    db.init()  # idempotent on an already upgraded installation
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0] == 603
        # Both chronological orders use the same expression index.
        for actor in (None, "actor"):
            for direction in ("ASC", "DESC"):
                sql = "SELECT event_id FROM evidence_events WHERE organization_id=?"
                params = ["org"]
                if actor:
                    sql += " AND actor_id=?"
                    params.append(actor)
                sql += f" AND {SQLITE_OBSERVED_INSTANT} <= julianday(?) ORDER BY {SQLITE_OBSERVED_INSTANT} {direction}, event_id {direction} LIMIT 20"
                params.append(spellings[0])
                plan = " ".join(str(row[3]) for row in conn.execute("EXPLAIN QUERY PLAN "+sql, params))
                expected = "idx_gateway_org_actor_instant" if actor else "idx_gateway_org_instant"
                assert expected in plan
                assert "TEMP B-TREE" not in plan
    for descending in (False, True):
        rows = db.trace_rows(organization_id="org",actor_id="actor",
                             until=spellings[0],limit=20,descending=descending)
        expected = list(range(580,600))[::-1] if descending else list(range(20))
        assert [row["event_id"] for row in rows] == [f"event-{i:06}" for i in expected]
    # New malformed direct-storage rows do not break deterministic indexes.
    db.insert_events(own, [{"event_id":"legacy-now-2","observed_at":"now"}])
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0] == 604


def test_workflow_loader_drops_prefix_expired_by_tightening_retention(monkeypatch):
    from gateway.workflow_evidence import load_gateway_evidence_window
    db = TraceDB(1000)
    floors = iter([_timestamp(0), _timestamp(600)])
    monkeypatch.setattr(query, "effective_since", lambda db, org, since: next(floors))
    rows, coverage = load_gateway_evidence_window(
        db, organization_id="org", actor_id="actor", since=None, until=None, limit=1000,
    )
    assert [row["event_id"] for row in rows] == [f"event-{i:06}" for i in range(600,1000)]
    assert coverage["effective_since"] == _timestamp(600)
    assert coverage["rows_omitted_after_retention_floor_change"] == 500
    assert coverage["run_boundaries_may_be_incomplete"]
    assert coverage["complete_work_history"] is False


def test_workflow_loader_handles_legacy_timestamps_when_retention_tightens(monkeypatch):
    from gateway import workflow_evidence
    pages = iter([
        {"rows": [{"event_id": "expired", "observed_at": "2026-01-01T00:00:00"},
                  {"event_id": "retained", "observed_at": "2026-01-01T00:15:00"},
                  {"event_id": "invalid", "observed_at": "not-a-date"}],
         "effective_since": _timestamp(0), "has_more": True, "next_cursor": "next"},
        {"rows": [{"event_id": "new", "observed_at": _timestamp(1000)}],
         "effective_since": _timestamp(600), "has_more": False},
    ])
    monkeypatch.setattr(workflow_evidence, "workflow_trace", lambda *args, **kwargs: next(pages))
    rows, coverage = workflow_evidence.load_gateway_evidence_window(
        object(), organization_id="org", actor_id="actor", since=None, until=None, limit=4)
    assert [row["event_id"] for row in rows] == ["retained", "new"]
    assert coverage["rows_omitted_after_retention_floor_change"] == 2


def test_workflow_loader_does_not_widen_retention_on_later_pages(monkeypatch):
    from gateway.workflow_evidence import load_gateway_evidence_window
    db = TraceDB(1500)
    cutoff = _timestamp(400)
    calls = []
    def floor(db, org, since):
        calls.append(since)
        return max(since or "", cutoff) if len(calls) == 1 else since
    monkeypatch.setattr(query, "effective_since", floor)
    rows, coverage = load_gateway_evidence_window(
        db, organization_id="org", actor_id="actor", since=None, until=None,
        limit=1500, recent_first=True,
    )
    assert [row["event_id"] for row in rows] == [f"event-{i:06}" for i in range(400,1500)]
    assert calls == [None, cutoff, cutoff]
    assert coverage["effective_since"] == cutoff
    assert coverage["run_boundaries_may_be_incomplete"]
    assert not coverage["source_limit_reached"]


def test_agent_selection_mode_cannot_be_inherited_from_cursor():
    db = TraceDB(3)
    targeted = query.workflow_trace(db, organization_id="org", actor_id="actor",
                                    agent_only=True, limit=1)
    assert query._decode_cursor(targeted["next_cursor"])["agent_only"] is True
    before = len(db.calls)
    with pytest.raises(ValueError, match="selection changed"):
        _trace(db, cursor=targeted["next_cursor"], matcher=False)
    assert len(db.calls) == before


def test_sqlite_agent_recall_keeps_exact_lifecycle_and_reference_candidates(tmp_path):
    from gateway.auth import Principal
    from gateway.db import GatewayDB, SQLITE_OBSERVED_INSTANT, AGENT_RECALL_PREDICATE
    from gateway.workflow_evidence import load_gateway_evidence_window
    db = GatewayDB(f"sqlite:///{tmp_path / 'agent.db'}")
    db.init()
    own = Principal("token", "device", "org", "actor", "device", frozenset())
    other = Principal("other", "device", "org", "other", "other", frozenset())
    foreign = Principal("foreign", "device", "foreign", "actor", "device", frozenset())
    kinds = [
        ("agent", "custom_native_event"),
        ("desktop", "agent_tool_call"),
        ("browser_extension", "browser_agent_run_started"),
        ("browser_extension", "browser_resource_reference_observed"),
        ("desktop", "browser_agent_run_started"),
        ("desktop", "agentXtool_call"),
        ("browser_extension", "browser_agentXrun_started"),
        ("browser_extension", "browser_click"),
    ]
    events = [{"event_id":f"event-{i:06}", "observed_at":_timestamp(i),
               "source":source, "event_type":kind, "app":"Editor"}
              for i,(source,kind) in enumerate(kinds)]
    db.insert_events(own, events)
    db.insert_events(other, [dict(events[0], event_id="other")])
    db.insert_events(foreign, [dict(events[0], event_id="foreign")])
    db.insert_events(own, [{"event_id":f"ordinary-{i:06}", "observed_at":_timestamp(i+100),
                           "source":"desktop","event_type":"focus_span"} for i in range(1200)])
    rows, coverage = load_gateway_evidence_window(
        db, organization_id="org", actor_id="actor", since=None, until=None,
        limit=10, recent_first=True, agent_only=True,
    )
    assert [row["event_id"] for row in rows] == [f"event-{i:06}" for i in range(4)]
    assert not coverage["source_limit_reached"]
    assert coverage["ordinary_work_events_intentionally_excluded"] is True
    assert coverage["evidence_selection"] == "agent_lifecycle_and_browser_references"
    # The all-evidence query is unchanged and does not inherit agent selection.
    all_rows = db.trace_rows(organization_id="org",actor_id="actor",limit=10,descending=True)
    assert all(row["event_id"].startswith("ordinary-") for row in all_rows)
    with db.connect() as conn:
        sql = f"""SELECT event_id FROM evidence_events
            WHERE organization_id=? AND actor_id=? AND {AGENT_RECALL_PREDICATE}
            AND {SQLITE_OBSERVED_INSTANT} <= julianday(?)
            ORDER BY {SQLITE_OBSERVED_INSTANT} DESC, event_id DESC LIMIT 10"""
        plan = " ".join(str(row[3]) for row in conn.execute(
            "EXPLAIN QUERY PLAN "+sql, ("org","actor",_timestamp(2000))))
        assert "idx_gateway_org_actor_agent_instant" in plan
        assert "TEMP B-TREE" not in plan


def test_agent_recall_window_preserves_browser_reference_link_and_private_exclusion(tmp_path):
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    from gateway.browser_ai_run_recall import browser_ai_agent_runs
    from gateway.workflow_evidence import load_gateway_evidence_window
    db = GatewayDB(f"sqlite:///{tmp_path / 'agent-links.db'}")
    db.init()
    own = Principal("token", "device", "org", "actor", "device", frozenset())
    common = {"source":"browser_extension","session_id":"session","app":"Chrome"}
    meta = {"agent_run_id":"web-visible-001","agent_provider":"chatgpt",
            "tab_id":"1","browser_session_id":"browser-instance"}
    ref = "owg:r:" + "a"*32
    events = [
        dict(common,event_id="start",observed_at=_timestamp(1),
             event_type="browser_agent_run_started",metadata=meta),
        dict(common,event_id="reference",observed_at=_timestamp(2),
             event_type="browser_resource_reference_observed",
             metadata={"tab_id":"1","browser_session_id":"browser-instance",
                       "resource_reference":{"provider":"chatgpt","resource_ref":ref}}),
        dict(common,event_id="finish",observed_at=_timestamp(3),
             event_type="browser_agent_run_finished",metadata=meta),
        dict(common,event_id="private-start",observed_at=_timestamp(4),
             event_type="browser_agent_run_started",window_title="Private chat (Incognito)",
             metadata=dict(meta,agent_run_id="web-private-001")),
    ]
    events.extend({"event_id":f"noise-{i}", "observed_at":_timestamp(i+10),
                   "source":"desktop","event_type":"focus_span"} for i in range(600))
    db.insert_events(own, events)
    kwargs = dict(organization_id="org",actor_id="actor",since=None,until=None,
                  limit=100,recent_first=True)
    broad, _ = load_gateway_evidence_window(db, **kwargs)
    assert browser_ai_agent_runs(broad) == []
    selected, coverage = load_gateway_evidence_window(db, **kwargs, agent_only=True)
    runs = browser_ai_agent_runs(selected)
    assert len(runs) == 1
    assert runs[0]["resource_refs"] == [ref]
    assert runs[0]["outcome_status"] == "unknown"
    assert runs[0]["authoritative"] is False
    assert coverage["source_event_rows_considered"] == 4
    assert not coverage["source_limit_reached"]
