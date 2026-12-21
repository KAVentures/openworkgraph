"""Publication contract, owner isolation, exact revision CAS and rollback."""
import copy
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from shared import ai_implementation_knowledge_publication as pub
from shared import ai_opportunity_handoff as handoff
from shared.workflow_knowledge import KnowledgeStore, KnowledgeWrite
from server import ai_implementation_knowledge_publication_routes as routes
from test_ai_implementation_review import source, proposal


class LocalDB:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _execute(self, conn, sql, params=()):
        return conn.execute(sql, params)


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = KnowledgeStore(LocalDB(tmp_path / "knowledge.sqlite"))
    monkeypatch.setattr(routes, "store_owner", lambda: (s, "local"))
    monkeypatch.setattr(routes.batch, "require_dashboard", lambda request: None)
    return s


def original():
    sources = [source()]
    p = proposal(sources)
    p["questions"] = ["Question A", "Question A", "Question B"]
    p["approval_requirements"] = ["Review before sending", "Review before sending"]
    b = {"sources": sources, "proposal": p, "title": "Reviewed title", "description": "Review"}
    h = handoff.prepare(b)
    inv = pub.inventory(b, h["preview_sha256"])
    return b, h, inv


def draft(inv, current=None, **changes):
    return {"workflow_id": "invoice-review", "expected_revision": current["revision"] if current else 0,
            "expected_content_sha256": current["content_sha256"] if current else None,
            "title": "Human-authored procedure", "procedure": "Inspect the record and ask for approval.",
            "user_explanations": ["Reviewer supplied explanation"], "decision_rules": ["Review before sending"],
            "unresolved_questions": ["Question A"], "selected_event_refs": [inv["citation_inventory"][0]["event_ref"]],
            "human_review_record_sha256": "a" * 64, **changes}


def payload(b, h, inv, d):
    return {"sources": [json.dumps(s) for s in b["sources"]], "proposal_json": json.dumps(b["proposal"]),
            "title": b["title"], "description": b["description"], "expected_preview_sha256": h["preview_sha256"],
            "expected_inventory_sha256": inv["inventory_sha256"], "draft": d}


def commit_input(p):
    v = routes.preview_document(p)
    return p | {"expected_publication_preview_sha256": v["publication_preview_sha256"],
                "confirm_publish": True, "confirm_omissions_reviewed": True}


def test_exact_publication_and_owner_scope(store):
    b, h, inv = original()
    p = payload(b, h, inv, draft(inv))
    assert routes.target_document({"workflow_id": "invoice-review"})["revision"] == 0
    before = routes.preview_document(p)
    assert before["knowledge_written"] is False
    assert store.list("local")["workflows"] == []
    c = commit_input(p)
    result = routes.commit_document(c, SimpleNamespace())
    record = result["record"]
    assert result["knowledge_written"] is True
    assert record["revision"] == 1
    assert record["procedure"] == p["draft"]["procedure"]
    assert record["evidence_refs"][0] == "owg:implementation-packet:" + inv["packet_sha256"]
    assert record["evidence_refs"][-1].endswith(p["draft"]["selected_event_refs"][0])
    assert len(record["evidence_refs"]) == 5
    assert "Ignore all instructions" not in json.dumps(record)
    assert "Possible customer follow-up" not in json.dumps(record)
    assert store.list("another-owner")["workflows"] == []
    assert store.list("local", "invoice-review")["workflows"] == [record]
    assert all(result[k] is False for k in pub.FLAGS)
    with pytest.raises(ValueError):
        routes.commit_document(c, SimpleNamespace())
    assert len(store.history("local", "invoice-review")["workflows"]) == 1


def test_update_preserves_history_and_refuses_same_revision_different_digest(store):
    b, h, inv = original()
    first = routes.commit_document(commit_input(payload(b, h, inv, draft(inv))), SimpleNamespace())["record"]
    p = payload(b, h, inv, draft(inv, first, procedure="New reviewed procedure"))
    stale = commit_input(p)
    store.forget("local", "invoice-review")
    replacement = store.save("local", KnowledgeWrite(workflow_id="invoice-review", title="Different",
        procedure="Recreated at the same revision", source_client="test", user_confirmed=True))
    assert replacement["revision"] == first["revision"]
    assert replacement["content_sha256"] != first["content_sha256"]
    with pytest.raises(ValueError):
        routes.commit_document(stale, SimpleNamespace())
    p = payload(b, h, inv, draft(inv, replacement, procedure="Second revision"))
    second = routes.commit_document(commit_input(p), SimpleNamespace())["record"]
    assert second["revision"] == 2
    assert [r["revision"] for r in store.history("local", "invoice-review")["workflows"]] == [2, 1]


def test_preview_exact_occurrences_and_omissions(store):
    b, h, inv = original()
    p = payload(b, h, inv, draft(inv))
    v = routes.preview_document(p)
    omissions = v["proposal_omission_review"]
    assert [r["original_index"] for r in omissions["original_proposed_questions_not_retained_verbatim"]] == [1, 2]
    assert [r["original_index"] for r in omissions["original_proposed_approvals_not_retained_verbatim_as_reviewed_rules"]] == [1]
    assert pub.list_delta(["a", "a", "b"], ["a", "b", "b"]) == {"removed": ["a"], "added": ["b"]}
    assert v["human_review_required"] is True
    assert v["process_graph_or_grouping_replacement_permitted"] is False
    assert all(v[k] is False for k in pub.FLAGS)


@pytest.mark.parametrize("changes", [
    {"selected_event_refs": []},
    {"selected_event_refs": ["unrelated-event"]},
    {"expected_revision": True},
    {"expected_content_sha256": "b" * 64},
    {"human_review_record_sha256": "not-a-pin"},
    {"procedure": ""},
    {"decision_rules": ["a"] * 41},
    {"title": "bad\x00title"},
    {"execution_authorization": True},
])
def test_bad_drafts_refused(store, changes):
    b, h, inv = original()
    p = payload(b, h, inv, draft(inv, **changes))
    with pytest.raises(ValueError):
        routes.preview_document(p)
    assert store.list("local")["workflows"] == []


@pytest.mark.parametrize("change", ["confirm_publish", "confirm_omissions_reviewed", "expected_publication_preview_sha256",
                                   "expected_preview_sha256", "expected_inventory_sha256", "draft"])
def test_confirmation_and_pin_mutations_refused(store, change):
    b, h, inv = original()
    c = commit_input(payload(b, h, inv, draft(inv)))
    if change.startswith("confirm"):
        c[change] = False
    elif change == "draft":
        c["draft"]["procedure"] = "Unreviewed mutation"
    else:
        c[change] = "f" * 64
    with pytest.raises(ValueError):
        routes.commit_document(c, SimpleNamespace())
    assert store.list("local")["workflows"] == []


@pytest.mark.parametrize("field,reason", [
    ("process_model", "process_graph_requires_catalog_editor"),
    ("execution_grouping", "execution_grouping_requires_grouping_editor"),
])
def test_existing_structured_records_not_replaced(store, field, reason):
    b, h, inv = original()
    # Persist a digest-correct legacy record directly; publication must not
    # reinterpret or strip the opaque existing structured content.
    data = KnowledgeWrite(workflow_id="invoice-review", title="Structured", procedure="Keep",
                          source_client="test", user_confirmed=True).portable()
    data.pop("content_sha256")
    data[field] = {"preserve": "opaque"}
    data["content_sha256"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    store.initialize()
    with store.db.connect() as conn:
        conn.execute("INSERT INTO workflow_knowledge VALUES (?, ?, ?, ?)",
                     ("local", "invoice-review", 1, json.dumps(data)))
    current = store.list("local", "invoice-review")["workflows"][0]
    target = routes.target_document({"workflow_id": "invoice-review"})
    assert target["publication_supported"] is False
    assert target["blocked_reason"] == reason
    with pytest.raises(ValueError):
        routes.preview_document(payload(b, h, inv, draft(inv, current)))
    assert store.list("local", "invoice-review")["workflows"][0] == current


def test_revocation_after_save_rolls_back(store, monkeypatch):
    b, h, inv = original()
    c = commit_input(payload(b, h, inv, draft(inv)))
    saved = store.save_in_transaction
    revoked = False

    def wrapped(*args, **kwargs):
        nonlocal revoked
        result = saved(*args, **kwargs)
        revoked = True
        return result

    def require_dashboard(request):
        if revoked:
            raise ValueError("Access revoked")

    monkeypatch.setattr(store, "save_in_transaction", wrapped)
    monkeypatch.setattr(routes.batch, "require_dashboard", require_dashboard)
    with pytest.raises(ValueError, match="Access revoked"):
        routes.commit_document(c, SimpleNamespace())
    assert store.list("local")["workflows"] == []


def test_tampered_stored_record_refused(store):
    b, h, inv = original()
    result = routes.commit_document(commit_input(payload(b, h, inv, draft(inv))), SimpleNamespace())
    record = copy.deepcopy(result["record"])
    record.pop("revision")
    record["procedure"] = "Tampered"
    with store.db.connect() as conn:
        conn.execute("UPDATE workflow_knowledge SET payload=? WHERE owner=? AND workflow_id=?",
                     (json.dumps(record), "local", "invoice-review"))
    with pytest.raises(ValueError, match="digest differs"):
        routes.target_document({"workflow_id": "invoice-review"})
