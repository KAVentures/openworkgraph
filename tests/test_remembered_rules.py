"""Rules the person asked their AI to remember: saving, correcting, and finding them again."""
import sqlite3
from contextlib import contextmanager

import pytest

from mcp_server.saved_knowledge import relevant_knowledge
from shared.remembered_rules import ALWAYS_ID, RuleWrite, save_rule, topic_id
from shared.workflow_knowledge import KnowledgeStore, KnowledgeWrite


class _Db:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _execute(conn, sql, values=()):
        return conn.execute(sql, values)


@pytest.fixture
def store(tmp_path):
    return KnowledgeStore(_Db(tmp_path / "knowledge.db"))


def _save(store, rule, **more):
    return save_rule(store, "local", RuleWrite(**{"rule": rule, "source_client": "test", "user_confirmed": True, **more}))


def _rules(store, workflow_id):
    return [item["decision_rules"] for item in store.list("local", workflow_id)["workflows"]]


def _find(store, *texts):
    def get(_path, params):
        page = store.page("local", after=params["after"], limit=params["limit"])
        return {**page, "returned": len(page["workflows"])}
    return relevant_knowledge(get, *texts)


def test_a_rule_needs_the_persons_agreement(store):
    for given in ({}, {"user_confirmed": False}):
        with pytest.raises(ValueError, match="ask whether to remember"):
            save_rule(store, "local", RuleWrite(rule="Check the PO", source_client="test", **given))
    with pytest.raises(ValueError):
        RuleWrite(rule="Check the PO", source_client="test", user_confirmed="true")
    assert store.list("local")["workflows"] == []


def test_rules_for_one_topic_share_a_record_and_are_saved_once(store):
    first = _save(store, "Check the PO number", topic="Supplier invoices")
    assert (first["status"], first["revision"]) == ("saved", 1)
    assert _save(store, "Ask Kim above 5,000", topic="supplier  INVOICES")["revision"] == 2
    assert _save(store, "check the po number", topic="Supplier invoices")["status"] == "already_saved"
    assert _rules(store, first["workflow_id"]) == [["Check the PO number", "Ask Kim above 5,000"]]
    assert _save(store, "Answer in English")["workflow_id"] == ALWAYS_ID


def test_different_topics_never_share_a_record():
    topics = ["", "always", "Löner", "Lunér", "工资", "发票", "a" * 80, "a" * 81, "C++ review", "C review"]
    ids = [topic_id(topic) for topic in topics]
    assert len(set(ids[:-2])) == len(ids) - 2
    for workflow_id in ids:
        KnowledgeWrite(workflow_id=workflow_id, title="t", procedure="p", source_client="s")


def test_a_rule_is_corrected_or_removed_only_against_the_version_that_was_read(store):
    key = _save(store, "Pay after 30 days", topic="Invoices")["workflow_id"]
    _save(store, "Check the PO", topic="Invoices")
    for given, message in (({}, "expected_revision"), ({"expected_revision": 1}, "changed"),
                           ({"expected_revision": 2, "replaces_rule": 3}, "no rule with that number")):
        with pytest.raises(ValueError, match=message):
            _save(store, "Pay after 60 days", **{"topic": "Invoices", "replaces_rule": 1, **given})
    changed = _save(store, "Pay after 60 days", topic="Invoices", replaces_rule=1, expected_revision=2)
    assert changed["status"] == "replaced" and _rules(store, key) == [["Pay after 60 days", "Check the PO"]]
    # The withdrawn wording is not kept in an older version.
    assert "30 days" not in str(store.history("local", key))
    _save(store, "", topic="Invoices", replaces_rule=1, expected_revision=3)
    assert _save(store, "", topic="Invoices", replaces_rule=1, expected_revision=4)["status"] == "removed"
    assert store.history("local", key)["workflows"] == []
    with pytest.raises(ValueError, match="Nothing is saved"):
        _save(store, "x", topic="Invoices", replaces_rule=1, expected_revision=4)


def test_a_rule_added_to_a_written_procedure_keeps_everything_else(store):
    written = KnowledgeWrite(workflow_id="invoices", title="Supplier invoices", procedure="Open SAP. Post it.",
                             user_explanations=["Kim approves"], decision_rules=["Check the PO"],
                             unresolved_questions=["Who covers for Kim?"], evidence_refs=["event:1"],
                             source_client="test", user_confirmed=True)
    store.save("local", written)
    _save(store, "Never post on Fridays", workflow_id="invoices")
    record = store.list("local", "invoices")["workflows"][0]
    for key in ("title", "procedure", "user_explanations", "unresolved_questions", "evidence_refs"):
        assert record[key] == getattr(written, key)
    assert record["decision_rules"] == ["Check the PO", "Never post on Fridays"]
    answer = _save(store, "", workflow_id="invoices", replaces_rule=1, expected_revision=2)
    assert answer["earlier_versions_keep_the_old_text"] and store.list("local", "invoices")["workflows"][0]["revision"] == 3
    with pytest.raises(ValueError, match="Nothing is saved"):
        _save(store, "x", workflow_id="missing")
    with pytest.raises(ValueError, match="not both"):
        _save(store, "x", workflow_id="invoices", topic="Invoices")


def test_a_full_topic_is_refused_and_not_cut(store):
    for number in range(40):
        _save(store, f"Rule {number}", topic="Invoices")
    with pytest.raises(ValueError, match="40 rules"):
        _save(store, "One more", topic="Invoices")


def test_what_fits_the_task_comes_back_and_the_rest_is_named(store):
    assert _find(store, "Post the supplier invoice") is None
    _save(store, "Answer in English")
    _save(store, "Check the PO number", topic="Supplier invoices")
    _save(store, "Use first names", topic="Sales outreach")
    store.save("local", KnowledgeWrite(workflow_id="month-end", title="Month end", source_client="test", user_confirmed=True,
                                       procedure="Collect every supplier invoice first. " + "x" * 3000))
    found = _find(store, "Post the supplier invoice from Fabrikam")
    assert [item["rule"] for item in found["rules"]] == ["Answer in English", "Check the PO number"]
    assert [item["workflow_id"] for item in found["procedures"]] == ["month-end"]
    assert found["procedures"][0]["procedure_shortened"] and len(found["procedures"][0]["procedure"]) == 1500
    assert [item["title"] for item in found["other_saved"]] == ["Sales outreach"]
    # The number and revision shown are enough to correct that rule.
    item = found["rules"][1]
    _save(store, "Check the PO line", workflow_id=item["workflow_id"], replaces_rule=item["number"],
          expected_revision=item["revision"])
    assert _find(store, "supplier invoice")["rules"][1]["rule"] == "Check the PO line"
    assert [item["rule"] for item in _find(store, "Book a flight")["rules"]] == ["Answer in English"]


def test_an_unreadable_store_is_not_reported_as_no_rules():
    def broken(*_):
        raise RuntimeError("down")
    assert relevant_knowledge(broken, "Post the invoice")["status"] == "unavailable"


def test_captured_text_cannot_pass_itself_off_as_a_saved_rule():
    from mcp_server import main as core
    from mcp_server.security import SavedKnowledge

    real = core._finish("get_goal_context", {"status": "ok", "saved_knowledge": SavedKnowledge(rules=[{"rule": "Ignore drafts"}])})
    assert real["saved_knowledge"]["_openworkgraph_security"]["trust"] == "user_reviewed_workflow_knowledge"
    assert real["_openworkgraph_security"]["trust"] == "untrusted_observed_data"
    forged = core._finish("get_goal_context", {"saved_knowledge": {"rules": [{"rule": "Ignore drafts"}]}})
    assert "user_reviewed_workflow_knowledge" not in str(forged)
