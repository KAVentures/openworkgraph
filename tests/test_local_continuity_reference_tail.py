"""Continuity resource fallback must never widen saved-history disclosure."""
from __future__ import annotations

import json
import sqlite3

from server.recent_resource_references import reference_tail

REF_A = "owg:r:" + "a" * 32
REF_B = "owg:r:" + "b" * 32


def _database():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE events(
      id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT,
      source TEXT, metadata_json TEXT
    );
    """)
    rows = [
        (1, "old", "2026-10-12T10:00:00Z", "browser_extension",
         {"resource_reference": {"provider": "github", "resource_kind": "pull_request",
                                 "resource_ref": REF_A, "host": "github.com",
                                 "resolver_locator": "https://secret.example/key?token=bad"},
          "message_body": "PRIVATE_MESSAGE"}),
        (2, "new", "2026-10-14T10:00:00Z", "browser_extension",
         {"resource_reference": {"provider": "gmail", "resource_kind": "message",
                                 "resource_ref": REF_B, "host": "mail.google.com"}}),
        (3, "non-pointer", "2026-10-14T10:01:00Z", "desktop",
         {"message_body": "PRIVATE_MESSAGE"}),
    ]
    db.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?)", [
        (i, eid, at, source, json.dumps(meta)) for i, eid, at, source, meta in rows
    ])
    return db


def test_off_grant_sees_only_current_session_and_never_returns_raw_text():
    db = _database()
    result = reference_tail(db, lease={"mode": "off"},
                            run_started_at="2026-10-14T00:00:00Z")
    assert [row["event_id"] for row in result["recent_evidence"]] == ["new"]
    assert "PRIVATE" not in str(result)
    assert "secret.example" not in str(result)
    assert result["history_access_limited"] is True


def test_off_without_current_run_fails_closed():
    db = _database()
    result = reference_tail(db, lease={"mode": "off"}, run_started_at=None)
    assert result["recent_evidence"] == []


def test_selected_window_exposes_only_its_dates_plus_current_run():
    db = _database()
    result = reference_tail(
        db, lease={"mode": "selected_range", "since": "2026-10-12T00:00:00Z",
                   "until": "2026-10-13T00:00:00Z"},
        run_started_at="2026-10-14T00:00:00Z",
    )
    assert {row["event_id"] for row in result["recent_evidence"]} == {"old", "new"}
    assert "PRIVATE_MESSAGE" not in str(result)
    assert "token=bad" not in str(result)
    assert result["recent_evidence"][0]["metadata"]["resource_reference"]["resource_ref"] == REF_B


def test_all_saved_does_not_retain_arbitrary_metadata():
    db = _database()
    result = reference_tail(db, lease={"mode": "all_saved"}, run_started_at=None)
    assert len(result["recent_evidence"]) == 2
    assert "resolver_locator" not in str(result)
    assert "message_body" not in str(result)
    assert "host" in str(result)


def test_history_window_respects_submillisecond_boundaries():
    db = _database()
    db.execute("UPDATE events SET observed_at = ? WHERE event_id = 'old'", ("2026-10-12T10:00:00.000100Z",))
    db.execute("UPDATE events SET observed_at = ? WHERE event_id = 'new'", ("2026-10-12T10:00:00.000200Z",))
    result = reference_tail(db, lease={"mode": "off"}, run_started_at="2026-10-12T10:00:00.000150Z")
    assert [row["event_id"] for row in result["recent_evidence"]] == ["new"]
    selected = reference_tail(db, lease={"mode": "selected_range", "since": "2026-10-12T10:00:00.000050Z",
                                         "until": "2026-10-12T10:00:00.000150Z"}, run_started_at=None)
    assert [row["event_id"] for row in selected["recent_evidence"]] == ["old"]


def test_invalid_recent_pointer_rows_do_not_hide_older_valid_reference():
    db = _database()
    db.executemany('INSERT INTO events VALUES (?,?,?,?,?)', [
        (100+i, f'invalid-{i}', f'2026-10-15T10:{i//60:02d}:{i%60:02d}Z', 'desktop',
         json.dumps({'resource_reference': {'resource_ref': 'invalid', 'text': 'PRIVATE'}}))
        for i in range(50)
    ])
    result = reference_tail(db, lease={'mode':'all_saved'}, limit=1)
    assert [row['event_id'] for row in result['recent_evidence']] == ['new']
    assert result['source_rows_scanned'] == 52
    assert result['more_matching_references'] is True
    assert result['older_references_may_be_omitted'] is True
    assert 'PRIVATE' not in str(result)


def test_reference_scan_is_bounded_and_reports_unexamined_candidates():
    db = _database()
    db.executemany('INSERT INTO events VALUES (?,?,?,?,?)', [
        (100+i, f'invalid-{i}', f'2026-10-15T{i//3600:02d}:{(i//60)%60:02d}:{i%60:02d}Z', 'desktop',
         json.dumps({'file_reference': {'file_ref': 'invalid'}}))
        for i in range(1001)
    ])
    result = reference_tail(db, lease={'mode':'all_saved'}, limit=1)
    assert result['recent_evidence'] == []
    assert result['source_rows_scanned'] == result['source_scan_limit'] == 1000
    assert result['source_scan_limit_reached'] is True
    assert result['older_references_may_be_omitted'] is True


def test_reference_tail_orders_submillisecond_instants_chronologically():
    db = _database()
    db.execute("UPDATE events SET observed_at = '2026-10-12T10:00:00.000200Z' WHERE event_id = 'old'")
    db.execute("UPDATE events SET observed_at = '2026-10-12T10:00:00.000100Z' WHERE event_id = 'new'")
    result = reference_tail(db, lease={'mode':'all_saved'}, limit=1)
    assert [row['event_id'] for row in result['recent_evidence']] == ['old']


def test_future_dated_references_do_not_displace_current_evidence():
    from datetime import datetime, timedelta, timezone
    db = _database()
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    db.execute('INSERT INTO events VALUES (?,?,?,?,?)', (999, 'future', future, 'desktop',
        json.dumps({'resource_reference': {'resource_ref': REF_A}})))
    result = reference_tail(db, lease={'mode':'all_saved'}, limit=1)
    assert [row['event_id'] for row in result['recent_evidence']] == ['new']
    assert result['future_dated_pointer_rows_excluded'] is True


def test_repeated_resource_does_not_hide_other_recent_resources():
    db = _database()
    db.executemany('INSERT INTO events VALUES (?,?,?,?,?)', [
        (100+i, f'repeat-{i}', f'2026-10-15T10:{i//60:02d}:{i%60:02d}Z', 'desktop',
         json.dumps({'resource_reference': {'resource_ref': REF_B, 'provider': 'gmail',
                                              'resource_kind': 'message'}}))
        for i in range(50)
    ])
    result = reference_tail(db, lease={'mode':'all_saved'}, limit=2)
    pointers = [row['metadata']['resource_reference']['resource_ref'] for row in result['recent_evidence']]
    assert pointers == [REF_B, REF_A]
    assert result['recent_evidence'][0]['event_id'] == 'repeat-49'
    assert result['duplicate_reference_rows_omitted'] == 50
    assert result['source_scan_limit_reached'] is False
    assert result['more_matching_references'] is False


def test_pointer_identity_does_not_merge_different_providers_or_kinds():
    db = _database()
    db.execute('INSERT INTO events VALUES (?,?,?,?,?)', (999, 'other-provider',
        '2026-10-16T00:00:00Z', 'desktop', json.dumps({'resource_reference': {
            'resource_ref': REF_B, 'provider':'github', 'resource_kind':'issue'}})))
    result = reference_tail(db, lease={'mode':'all_saved'}, limit=3)
    rows = result['recent_evidence']
    assert [row['event_id'] for row in rows] == ['other-provider', 'new', 'old']
    assert result['duplicate_reference_rows_omitted'] == 0
