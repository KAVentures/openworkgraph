"""Coherent proposal reads use a bounded, single database statement."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import pytest

from gateway.auth import Principal
from gateway.db import GatewayDB, ProposalSourceBudgetExceeded
from gateway.lifecycle import delete_evidence, evidence_deletion_generation, set_retention_policy
from gateway.record_links import init_record_links
from gateway.workflow_evidence import load_gateway_evidence_window, load_proposal_source_window


START = datetime(2026, 10, 1, tzinfo=timezone.utc)
END = (START + timedelta(days=1)).isoformat()


def _insert(db, org, actor, indices):
    principal = Principal("device-token", "device", org, actor, "device", frozenset({"evidence:write"}))
    rows = [
        {"event_id": f"{actor}-{i:06}", "observed_at": (START + timedelta(seconds=i)).isoformat(),
         "app": "Gmail", "event_type": "focus_span", "duration_seconds": 1,
         "metadata": {"fixture": i}, "session_id": "session"}
        for i in indices
    ]
    assert db.insert_events(principal, rows)[0] == len(rows)


def _read(db, limit=100, **kwargs):
    return load_proposal_source_window(db, organization_id="acme", actor_id="alice",
                                       since=START.isoformat(), until=END, limit=limit, **kwargs)


@pytest.fixture(params=["sqlite"] + (["postgres"] if os.getenv("OWG_PROCESS_TEST_DATABASE_URL") else []))
def db(tmp_path, request):
    # Match the existing enterprise CI fixture isolation: never touch the
    # default schema or connect this destructive test to an external database.
    schema = None
    if request.param == "postgres":
        import psycopg
        from psycopg import sql

        target = os.environ["OWG_PROCESS_TEST_DATABASE_URL"]
        parts = urlsplit(target)
        assert parts.hostname in ("localhost", "127.0.0.1", "postgres")
        schema = "owg_proposal_test_" + uuid4().hex
        with psycopg.connect(target) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        query = dict(parse_qsl(parts.query))
        query["options"] = "-csearch_path=" + schema
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    else:
        url = f"sqlite:///{tmp_path / 'source.db'}"
    try:
        value = GatewayDB(url)
        value.init()
        # The real Gateway initializes this before lifecycle purges; avoid
        # concurrently creating the same PostgreSQL catalog objects in tests.
        init_record_links(value)
        yield value
    finally:
        if schema:
            with psycopg.connect(target) as conn:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_single_statement_matches_paginated_scope_and_order(db, monkeypatch):
    # More than the regular SQL limit as well as many trace pages.
    _insert(db, "acme", "alice", range(5101))
    _insert(db, "acme", "bob", range(3))
    _insert(db, "other", "alice", range(3))
    kwargs = dict(organization_id="acme", actor_id="alice", since=START.isoformat(),
                  until=END, limit=5100)
    expected, old_coverage = load_gateway_evidence_window(db, **kwargs)
    calls = []
    original = db.trace_rows

    def trace(**params):
        calls.append(params)
        return original(**params)

    monkeypatch.setattr(db, "trace_rows", trace)
    rows, coverage = load_proposal_source_window(db, **kwargs)
    assert rows == expected
    assert len(rows) == 5100
    assert len(calls) == 1
    assert calls[0]["limit"] == 5101
    assert calls[0]["single_statement_source"] is True
    assert calls[0]["organization_id"] == "acme"
    assert calls[0]["actor_id"] == "alice"
    assert {k: coverage[k] for k in old_coverage} == old_coverage
    assert coverage["source_read_consistency"] == "single_database_statement"
    assert len(coverage["considered_source_sha256"]) == 64
    assert coverage["source_limit_reached"] is True

    # Regular callers keep their original row cap.
    assert len(original(organization_id="acme", actor_id="alice", limit=5101)) == 5001
    with pytest.raises(ValueError, match="cannot use a cursor"):
        original(organization_id="acme", actor_id="alice", after_at=START.isoformat(),
                 after_event_id="alice-000000", single_statement_source=True)


def test_fingerprint_changes_for_same_count_edit_and_not_unconsidered_rows(db):
    _insert(db, "acme", "alice", range(5))
    rows, first = _read(db, limit=3)
    assert len(rows) == 3 and first["source_limit_reached"]
    assert _read(db, limit=3)[1] == first
    with db.connect() as conn:
        db._execute(conn, "UPDATE evidence_events SET window_title=? WHERE organization_id=? AND event_id=?",
                    ("outside budget", "acme", "alice-000004"))
    assert _read(db, limit=3)[1] == first
    _insert(db, "acme", "bob", range(3))
    _insert(db, "other", "alice", range(3))
    assert _read(db, limit=3)[1] == first
    with db.connect() as conn:
        db._execute(conn, "UPDATE evidence_events SET window_title=? WHERE organization_id=? AND event_id=?",
                    ("same count edit", "acme", "alice-000001"))
    _, changed = _read(db, limit=3)
    assert changed["source_event_rows_considered"] == first["source_event_rows_considered"]
    assert changed["considered_source_sha256"] != first["considered_source_sha256"]


def test_ingestion_after_select_does_not_mix_returned_snapshot(db, monkeypatch):
    _insert(db, "acme", "alice", [0, 2, 4])
    original = db.trace_rows
    calls = 0

    def trace_then_ingest(**params):
        nonlocal calls
        calls += 1
        snapshot = original(**params)
        _insert(db, "acme", "alice", [1, 3])
        return snapshot

    with monkeypatch.context() as patch:
        patch.setattr(db, "trace_rows", trace_then_ingest)
        before, coverage = _read(db)
    after, current = _read(db)
    assert calls == 1
    assert [row["event_id"] for row in before] == ["alice-000000", "alice-000002", "alice-000004"]
    assert len(after) == 5
    assert current["considered_source_sha256"] != coverage["considered_source_sha256"]


def test_empty_source_and_retention_are_honest(db, monkeypatch):
    rows, coverage = _read(db)
    assert rows == []
    assert coverage["first_considered_at"] is None
    assert coverage["last_considered_at"] is None
    assert coverage["source_limit_reached"] is False
    _insert(db, "acme", "alice", [0, 2, 4])

    class RetentionClock(datetime):
        @classmethod
        def now(cls, tz=None):
            instant = START + timedelta(days=1, seconds=2)
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    monkeypatch.setattr("gateway.lifecycle.datetime", RetentionClock)
    set_retention_policy(db, "acme", 1)
    rows, coverage = _read(db)
    assert [row["event_id"] for row in rows] == ["alice-000002", "alice-000004"]
    assert coverage["source_event_rows_considered"] == 2
    assert coverage["first_considered_at"] == (START + timedelta(seconds=2)).isoformat()
    assert coverage["considered_source_sha256"] != _read(db, limit=1)[1]["considered_source_sha256"]


def test_ingestion_commits_while_source_cursor_is_open(db, monkeypatch):
    _insert(db, "acme", "alice", [0, 2, 4, 6])
    original = db._row
    injected = False

    def project_row(row, columns=None):
        nonlocal injected
        result = original(row, columns)
        if "event_id" in result and not injected:
            injected = True
            # The reader is still consuming its SELECT. Use an independent
            # connection via the normal ingestion path, including PostgreSQL.
            _insert(db, "acme", "alice", [1, 3, 5])
        return result

    with monkeypatch.context() as patch:
        patch.setattr(db, "_row", project_row)
        before, coverage = _read(db)
    after, current = _read(db)
    assert injected
    assert [row["event_id"] for row in before] == [
        "alice-000000", "alice-000002", "alice-000004", "alice-000006"
    ]
    assert [row["event_id"] for row in after] == [f"alice-{i:06}" for i in range(7)]
    assert coverage["considered_source_sha256"] != current["considered_source_sha256"]


def test_concurrent_lifecycle_purges_advance_durable_generation(db):
    _insert(db, "acme", "alice", [0, 1])
    _insert(db, "acme", "bob", [0, 1])
    _insert(db, "other", "alice", [0, 1])
    assert evidence_deletion_generation(db, "acme") == 0
    assert evidence_deletion_generation(db, "other") == 0

    # Exercise the actual DELETE + revision upsert on independent connections.
    def purge(actor):
        return delete_evidence(GatewayDB(db.database_url), "acme", actor_id=actor)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(purge, ("alice", "bob"))) == [2, 2]
    assert evidence_deletion_generation(GatewayDB(db.database_url), "acme") == 2
    assert evidence_deletion_generation(db, "other") == 0
    assert delete_evidence(db, "acme", actor_id="alice") == 0
    assert evidence_deletion_generation(db, "acme") == 2
    assert _read(db)[0] == []
    assert len(load_proposal_source_window(db, organization_id="other", actor_id="alice",
                                          since=START.isoformat(), until=END, limit=10)[0]) == 2


def test_raw_source_budget_refuses_large_rows_and_leaves_ordinary_trace_unchanged(db, monkeypatch):
    from gateway import db as db_module
    from gateway.workflow_evidence import WorkflowEvidenceError

    principal = Principal("device-token", "device", "acme", "alice", "device", frozenset({"evidence:write"}))
    assert db.insert_events(principal, [
        {"event_id": "large", "observed_at": START.isoformat(), "event_type": "focus_span",
         "metadata": {"fixture": "x" * 4096}},
    ])[0] == 1
    monkeypatch.setattr(db_module, "PROPOSAL_SOURCE_BYTE_LIMIT", 1024)
    with pytest.raises(ProposalSourceBudgetExceeded, match="source byte budget"):
        db.trace_rows(organization_id="acme", actor_id="alice", limit=2, single_statement_source=True)
    with pytest.raises(WorkflowEvidenceError, match="source byte budget"):
        _read(db)
    # No partial evidence response, persistent mutation or ordinary-trace cap.
    assert len(db.trace_rows(organization_id="acme", actor_id="alice")) == 1
    monkeypatch.setattr(db_module, "PROPOSAL_SOURCE_BYTE_LIMIT", 32 * 1024 * 1024)
    assert len(_read(db)[0]) == 1


def test_projected_source_budget_refuses_expansion(db, monkeypatch):
    from gateway import workflow_evidence as source_module
    from gateway.workflow_evidence import WorkflowEvidenceError

    _insert(db, "acme", "alice", [0, 1])
    # Isolate the post-projection cap: raw rows still fit the database budget.
    monkeypatch.setattr(source_module, "PROPOSAL_SOURCE_BYTE_LIMIT", 10)
    with pytest.raises(WorkflowEvidenceError, match="projection byte budget"):
        _read(db)
    monkeypatch.setattr(source_module, "PROPOSAL_SOURCE_BYTE_LIMIT", 32 * 1024 * 1024)
    assert len(_read(db)[0]) == 2


def test_source_budget_counts_utf8_and_the_overflow_probe(db, monkeypatch):
    from gateway import db as db_module
    from gateway.workflow_evidence import WorkflowEvidenceError

    principal = Principal("device-token", "device", "acme", "alice", "device", frozenset({"evidence:write"}))
    assert db.insert_events(principal, [
        {"event_id": "first", "observed_at": START.isoformat(), "event_type": "focus_span"},
        {"event_id": "overflow", "observed_at": (START + timedelta(seconds=1)).isoformat(),
         "event_type": "focus_span", "metadata": {"fixture": "é" * 2048}},
    ])[0] == 2
    # The overflow sentinel is fetched, so it must also fit the raw budget;
    # never silently omit it or report false source completeness.
    monkeypatch.setattr(db_module, "PROPOSAL_SOURCE_BYTE_LIMIT", 4000)
    with pytest.raises(WorkflowEvidenceError, match="source byte budget"):
        _read(db, limit=1)
    monkeypatch.setattr(db_module, "PROPOSAL_SOURCE_BYTE_LIMIT", 32 * 1024 * 1024)
    rows, coverage = _read(db, limit=1)
    assert [row["event_id"] for row in rows] == ["first"]
    assert coverage["source_limit_reached"] is True


def test_legacy_browser_source_is_hardened_before_migration_and_fenced(db):
    import json
    from gateway.lifecycle import proposal_visibility_conflict, proposal_visibility_state

    title = "acme.atlassian.net/wiki/spaces/OPS/pages/123456789/Private+Fixture?focusedCommentId=9"
    metadata = {
        "page": {"hostname": "acme.atlassian.net",
                 "pathname": "/wiki/spaces/OPS/pages/123456789/Private+Fixture",
                 "title": title},
        "resource_reference": {"provider": "confluence", "token": "owg:r:abc"},
    }
    for org in ("acme", "other"):
        principal = Principal("fixture", "device", org, "alice", "device", frozenset({"evidence:write"}))
        assert db.insert_events(principal, [
            {"event_id": "legacy", "observed_at": START.isoformat(), "app": "Chrome",
             "source": "browser", "event_type": "browser_navigation_started",
             "window_title": title, "metadata": metadata}
        ])[0] == 1
    # Simulate one legacy row that predates the current ingest-time masking.
    with db.connect() as conn:
        db._execute(conn, "UPDATE evidence_events SET window_title = ?, metadata_json = ?"
                    " WHERE organization_id = ? AND event_id = ?",
                    (title, json.dumps(metadata), "acme", "legacy"))
    initial = proposal_visibility_state(db, "acme")
    other_initial = proposal_visibility_state(db, "other")
    rows, coverage = _read(db)
    blob = json.dumps(rows)
    for leak in ("Private+Fixture", "123456789", "focusedCommentId", "/OPS/"):
        assert leak not in blob
    assert rows[0]["metadata"]["resource_reference"] == metadata["resource_reference"]
    assert db.trace_rows(organization_id="acme", actor_id="alice")[0]["window_title"] == title
    assert db.reharden_stored_browser_rows() == 1
    assert db.evidence_rehardening_generation("acme") == initial.rehardening_generation + 1
    assert db.evidence_rehardening_generation("other") == other_initial.rehardening_generation
    bundle = {"provenance": {"gateway_source_coverage": coverage}}
    assert "privacy projection changed" in proposal_visibility_conflict(db, "acme", initial, bundle)
    assert proposal_visibility_conflict(db, "other", other_initial, bundle) is None
    after_rows, after_coverage = _read(db)
    assert after_rows == rows
    assert after_coverage["considered_source_sha256"] == coverage["considered_source_sha256"]
    assert db.reharden_stored_browser_rows() == 0
    assert db.evidence_rehardening_generation("acme") == initial.rehardening_generation + 1


def test_rehardening_generation_rolls_back_with_rewrite(db):
    import json

    title = "acme.atlassian.net/wiki/spaces/OPS/pages/123456789/Private+Fixture?focusedCommentId=9"
    metadata = {"page": {"hostname": "acme.atlassian.net", "pathname": "/wiki/spaces/OPS/pages/123456789/Private+Fixture",
                         "title": title}}
    principal = Principal("fixture", "device", "acme", "alice", "device", frozenset({"evidence:write"}))
    assert db.insert_events(principal, [
        {"event_id": "legacy", "observed_at": START.isoformat(), "app": "Chrome",
         "source": "browser", "event_type": "browser_navigation_started"}
    ])[0] == 1
    raw = json.dumps(metadata)
    with db.connect() as conn:
        db._execute(conn, "UPDATE evidence_events SET window_title = ?, metadata_json = ?"
                    " WHERE organization_id = ? AND event_id = ?", (title, raw, "acme", "legacy"))
    generation = db.evidence_rehardening_generation("acme")
    with pytest.raises(RuntimeError, match="abort fixture"):
        with db.connect() as conn:
            row = ("acme", "legacy", title, raw, "Chrome", "browser_navigation_started", "browser")
            assert db._reharden_rows(conn, [row]) == 1
            raise RuntimeError("abort fixture")
    assert db.evidence_rehardening_generation("acme") == generation
    assert db.trace_rows(organization_id="acme", actor_id="alice")[0]["window_title"] == title
