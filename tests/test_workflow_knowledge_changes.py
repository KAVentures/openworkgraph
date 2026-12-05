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
