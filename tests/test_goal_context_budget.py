"""Goal context reports how much smaller it is than the raw evidence, and which exceptions it left out."""
from __future__ import annotations

from gateway.goal_context import CHARS_PER_TOKEN_ESTIMATE, build_goal_context, context_budget
from tests.test_goal_context import event


def _rows():
    rows = [event("quote", "Customer quotation preparation", minute=1),
            event("crm", "Salesforce record", minute=2),
            event("rejected", "Quotation rejected by approver", minute=40, session_id="s2"),
            event("failed", "Upload failed - Drive", minute=45, session_id="s3")]
    rows += [event(f"noise{i}", f"Sports weather {i}", minute=10 + i, session_id="s9") for i in range(20)]
    return rows


def test_budget_measures_sizes_citations_and_omitted_exceptions():
    rows = _rows()
    result = build_goal_context("Prepare a customer quotation", rows, max_examples=1)
    budget = result["context_budget"]
    assert budget["raw_rows"] == 24
    assert budget["raw_minimal_bytes"] > 0 and budget["answer_bytes"] > 0
    assert budget["answer_to_raw_ratio"] == round(budget["answer_bytes"] / budget["raw_minimal_bytes"], 4)
    assert budget["raw_estimated_tokens"] == -(-budget["raw_minimal_bytes"] // CHARS_PER_TOKEN_ESTIMATE)
    cited = {e["event_id"] for ex in result["examples"] for e in ex["events"]}
    assert budget["raw_rows_cited"] == len(cited)
    assert budget["raw_rows_cited_share"] == round(len(cited) / 24, 4)
    assert budget["exception_like_rows"] == 2
    omitted = {row["event_id"] for row in budget["omitted_exception_like_rows"]}
    assert omitted == {"rejected", "failed"} - cited
    assert budget["exception_like_rows_cited"] == 2 - len(omitted)
    # Newest omitted exception first.
    if len(omitted) == 2:
        assert [r["event_id"] for r in budget["omitted_exception_like_rows"]] == ["failed", "rejected"]


def test_budget_is_safe_on_empty_evidence_and_truncates():
    empty = build_goal_context("Prepare a customer quotation", [])
    assert empty["context_budget"]["raw_rows"] == 0
    assert empty["context_budget"]["raw_minimal_bytes"] == 2  # "[]"
    assert empty["context_budget"]["raw_rows_cited_share"] is None
    many = [event(f"e{i}", f"Payment failed {i}", minute=i, session_id=f"s{i}") for i in range(15)]
    budget = context_budget({"examples": []}, many, max_omitted_exceptions=10)
    assert len(budget["omitted_exception_like_rows"]) == 10 and budget["omitted_exception_like_rows_truncated"]


def test_budget_does_not_echo_raw_titles():
    result = build_goal_context("Prepare a customer quotation", _rows())
    text = repr(result["context_budget"])
    assert "Quotation rejected by approver" not in text and "Upload failed" not in text
