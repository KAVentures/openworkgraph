"""Revision diffs for reviewed workflow knowledge: no rule change is silent."""
from __future__ import annotations

import pytest

from shared.workflow_knowledge import KnowledgeStore, KnowledgeWrite
from shared.workflow_knowledge_changes import change_history, revision_diff


class _DB:
    def __init__(self, path):
        import sqlite3
        from contextlib import contextmanager
        self._path = path

        @contextmanager
        def connect():
            conn = sqlite3.connect(self._path)
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()
        self.connect = connect

    def _execute(self, conn, sql, params=()):
        return conn.execute(sql, params)


def _write(revision, **fields):
    base = dict(workflow_id="refunds", title="Refunds", procedure="Check order, refund.", source_client="test",
                user_confirmed=True, expected_revision=revision)
    return KnowledgeWrite(**{**base, **fields})


def test_store_reports_policy_relevant_rule_changes_newest_first(tmp_path):
    store = KnowledgeStore(_DB(str(tmp_path / "k.db")))
    store.save("me", _write(0, decision_rules=["Refund under 100 without approval"]))
    store.save("me", _write(1, decision_rules=["Refund under 100 without approval"], title="Refunds v2"))
    store.save("me", _write(2, decision_rules=["Refund under 50 without approval"],
                            unresolved_questions=["Who approves above 50?"]))
    out = store.changes("me", "refunds")
    diffs = out["revision_changes"]
    assert [(d["from_revision"], d["to_revision"]) for d in diffs] == [(2, 3), (1, 2)]
    newest, older = diffs
    assert newest["policy_relevant"] is True
    assert newest["changes"]["decision_rules"] == {"removed": ["Refund under 100 without approval"],
                                                   "added": ["Refund under 50 without approval"]}
    assert newest["changes"]["unresolved_questions"]["added"] == ["Who approves above 50?"]
    assert older["policy_relevant"] is False and set(older["changes"]) == {"title"}
    assert out["policy_relevant_changes"] == 1 and out["earlier_revisions_not_compared"] is False
    assert store.changes("me", "refunds", limit=1)["earlier_revisions_not_compared"] is True
    assert store.changes("someone-else", "refunds")["revision_changes"] == []


def test_process_model_rule_and_transition_changes_are_policy_relevant():
    old = {"revision": 1, "process_model": {
        "goal": "Pay invoices", "baseline_path": ["Receive", "Pay"],
        "activities": [{"id": "a1", "label": "Receive"}, {"id": "a2", "label": "Pay"}],
        "business_rules": [{"id": "r1", "text": "Pay within 30 days"}],
        "transitions": [{"source": "a1", "target": "a2"}]}}
    new = {"revision": 2, "process_model": {
        "goal": "Pay invoices", "baseline_path": ["Receive", "Pay"],
        "activities": [{"id": "a1", "label": "Receive"}, {"id": "a2", "label": "Pay supplier"},
                       {"id": "a3", "label": "Approve"}],
        "business_rules": [{"id": "r1", "text": "Pay within 14 days"}],
        "transitions": [{"source": "a1", "target": "a3", "rule_id": "r1"}, {"source": "a3", "target": "a2"}]}}
    diff = revision_diff(old, new)["changes"]["process_model"]
    assert diff["activities"]["added"] == ["a3"]
    assert diff["activities"]["changed"] == [{"id": "a2", "label": {"from": "Pay", "to": "Pay supplier"}}]
    assert diff["business_rules"]["changed"][0]["text"] == {"from": "Pay within 30 days", "to": "Pay within 14 days"}
    assert diff["transitions"] == {"removed": ["a1->a2"], "added": ["a1->a3 [r1]", "a3->a2"]}
    assert revision_diff(old, new)["policy_relevant"] is True


@pytest.mark.parametrize("records", [[], [{"revision": 1}]])
def test_no_diff_without_two_revisions(records):
    assert change_history(records) == []


def test_identical_revisions_are_unchanged():
    payload = {"title": "x", "procedure": "p", "decision_rules": ["a"]}
    out = revision_diff({**payload, "revision": 1}, {**payload, "revision": 2})
    assert out["unchanged"] is True and out["policy_relevant"] is False


def test_freshness_counts_only_readable_rows_after_review():
    from shared.knowledge_freshness import assess
    record = {"workflow_id": "w", "revision": 2, "saved_at": "2026-11-01T10:00:00+00:00", "evidence_refs": ["e1"]}
    cited = [("Excel", "s0", "2026-10-30T09:00:00+00:00")]
    after = [("Excel", "s1", "2026-11-01T09:00:00+00:00"),          # before the review time
             ("Excel", "s2", "2026-11-02T09:00:00+00:00"), ("Fortnox", "s2", "2026-11-02T09:05:00+00:00"),
             ("Excel", "s3", "2026-11-05T09:00:00+00:00"), ("Teams", "s3", "2026-11-05T09:01:00+00:00")]
    full = assess(record, cited=cited, after=after)
    assert full["status"] == "review_suggested" and full["events_in_cited_apps_since_review"] == 2
    assert {a["app"] for a in full["new_apps_in_those_sessions"]} == {"Fortnox", "Teams"}
    floored = assess(record, cited=cited, after=after, readable_since="2026-11-04T00:00:00+00:00")
    assert floored["status"] == "unknown_cited_evidence_unavailable"     # cited evidence is older than the floor
    late = assess(record, cited=[("Excel", "s0", "2026-11-04T01:00:00+00:00")], after=after,
                  readable_since="2026-11-04T00:00:00+00:00")
    assert [a["app"] for a in late["new_apps_in_those_sessions"]] == ["Teams"]
    assert assess({**record, "evidence_refs": []}, cited=cited, after=after)["status"] == "unknown_no_cited_evidence"


def test_local_freshness_respects_ai_history_access(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import contextmanager
    from datetime import datetime, timedelta, timezone
    import server.workflow_evidence_routes as routes
    import server.db as local_db
    import shared.history_policy as policy
    path = tmp_path / "events.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE events (event_id TEXT, observed_at TEXT, app TEXT, session_id TEXT)")
    now = datetime.now(timezone.utc)
    rows = [("e1", (now - timedelta(days=3)).isoformat(), "Excel", "s0"),
            ("n1", (now - timedelta(days=2)).isoformat(), "Excel", "s1"),
            ("n2", (now - timedelta(days=2)).isoformat(), "Fortnox", "s1")]
    conn.executemany("INSERT INTO events VALUES (?,?,?,?)", rows)
    conn.commit()
    conn.close()

    @contextmanager
    def connect():
        c = sqlite3.connect(path)
        try:
            yield c
        finally:
            c.close()
    monkeypatch.setattr(local_db, "connect", connect)
    record = {"workflow_id": "w", "saved_at": (now - timedelta(days=2, hours=1)).isoformat(), "evidence_refs": ["e1"]}
    monkeypatch.setattr(policy, "active_ai_history_access", lambda: {"mode": "all_saved"})
    assert routes._local_freshness(record)["status"] == "review_suggested"
    monkeypatch.setattr(policy, "active_ai_history_access", lambda: {"mode": "off"})
    today_only = routes._local_freshness(record)
    assert today_only["status"] == "unknown_cited_evidence_unavailable" and today_only["ai_history_access_mode"] == "off"
