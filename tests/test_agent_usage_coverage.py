"""Agent runs say how many model calls carried token usage, so missing usage reads as unknown, not zero."""
from __future__ import annotations

from server.agent_execution_traces import agent_execution_traces
from server.agent_observability import enrich_agent_execution_payload
from shared.agent_evidence import agent_event_to_evidence
from shared.claude_otel_adapter import claude_otel_to_agent_events
from tests.test_rich_agent_observability_v090 import _claude_record


def _run(*requests):
    otel, _ = claude_otel_to_agent_events({"records": [_claude_record("claude_code.user_prompt"),
                                                       *[_claude_record("claude_code.api_request", **r)
                                                         for r in requests]]})
    raw = [agent_event_to_evidence(event) for event in otel]
    [run] = enrich_agent_execution_payload(agent_execution_traces(raw), raw)["executions"]
    return run


def test_all_calls_with_usage_are_complete():
    run = _run({"model": "m", "input_tokens": 10, "output_tokens": 5, "request_id": "r1"})
    cov = run["usage_coverage"]
    assert cov["model_calls_observed"] == 1 and cov["model_calls_with_usage"] == 1
    assert cov["usage_totals_are"] == "complete_for_observed_calls" and cov["billed_cost_observed"] is False


def test_calls_without_usage_make_totals_a_lower_bound():
    run = _run({"model": "m", "input_tokens": 10, "output_tokens": 5, "request_id": "r1"},
               {"model": "m", "request_id": "r2"})
    cov = run["usage_coverage"]
    assert cov["model_calls_observed"] == 2 and cov["model_calls_without_usage"] == 1
    assert cov["usage_totals_are"] == "lower_bound"
    assert cov["missing_usage_means"] == "unknown, not zero tokens"
