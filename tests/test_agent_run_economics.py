"""Cost per successful agent run counts every run's tokens and keeps unpriced and usage-less runs explicit."""
from __future__ import annotations

import pytest

from server.agent_run_economics import economics


def _trace(outcome, model="m1", inp=None, out=None, cached=None):
    usage = {k: v for k, v in {"input_tokens": inp, "output_tokens": out, "cached_input_tokens": cached}.items()
             if v is not None}
    return {"outcome_status": outcome, "agent": {"model": model}, "usage_totals": usage}


PRICES = {"m1": {"input_per_million": 3, "output_per_million": 15, "cached_input_per_million": 0.3}}


def test_cost_per_success_includes_failed_runs():
    traces = [_trace("success", inp=1_000_000, out=0), _trace("error", inp=1_000_000, out=0),
              _trace("success", inp=0, out=1_000_000)]
    result = economics(traces, PRICES)
    assert result["estimated_token_cost_total"] == 21.0
    assert result["successful_runs"] == 2 and result["estimated_cost_per_successful_run"] == 10.5
    assert result["allocation"]["totals_are"] == "complete_for_observed_runs"
    assert result["estimate_not_bill"] and "human_review_time" in result["not_observed"]


def test_cached_tokens_use_the_cached_rate():
    result = economics([_trace("success", inp=1_000_000, out=0, cached=1_000_000)], PRICES)
    assert result["estimated_token_cost_total"] == 0.3


def test_missing_usage_and_unpriced_models_are_unallocated_not_zero():
    traces = [_trace("success", inp=1_000_000, out=0), _trace("success"), _trace("error", model="m2", inp=5, out=5)]
    result = economics(traces, PRICES)
    alloc = result["allocation"]
    assert alloc["priced_runs"] == 1 and alloc["unallocated_runs"] == 2 and alloc["unpriced_models"] == ["m2"]
    assert alloc["totals_are"] == "lower_bound"
    assert result["by_outcome"]["success"]["no_usage_runs"] == 1
    assert economics(traces)["estimated_token_cost_total"] is None
    assert economics(traces)["allocation"]["totals_are"] == "unavailable"


def test_prices_are_validated():
    with pytest.raises(ValueError):
        economics([], {"m1": {"input_per_million": -1, "output_per_million": 1}})
    with pytest.raises(ValueError):
        economics([], {"m1": {"input_per_million": 1}})


def test_get_agent_runs_adds_economics_only_with_prices(monkeypatch):
    from mcp_server import agent_tools
    from tests.test_agent_mcp_tools_v083 import _FakeMCP

    fake = _FakeMCP()
    payload = {"executions": [_trace("success", inp=1_000_000, out=0), _trace("error")]}
    monkeypatch.setattr(agent_tools.secure_runtime, "secure_get", lambda _p, _q=None: payload)
    monkeypatch.setattr(agent_tools.secure_runtime.core, "_begin", lambda _n: None)
    monkeypatch.setattr(agent_tools.secure_runtime.core, "_finish", lambda _n, r: r)
    agent_tools.register_agent_tools(fake)
    assert "economics" not in fake.tools["get_agent_runs"]()
    eco = fake.tools["get_agent_runs"](token_prices=PRICES)["economics"]
    assert eco["estimated_cost_per_successful_run"] == 3.0 and eco["allocation"]["unallocated_runs"] == 1
    with pytest.raises(agent_tools.ToolError):
        fake.tools["get_agent_runs"](token_prices={"m1": {}})


def test_costs_are_attributed_to_workspaces_or_left_unattributed():
    a = {**_trace("success", inp=1_000_000, out=0), "workspace_ref": "ws_a"}
    a_fail = {**_trace("error", inp=1_000_000, out=0), "workspace_ref": "ws_a"}
    loose = _trace("success")
    rows = {row["workspace_ref"]: row for row in economics([a, a_fail, loose], PRICES)["by_workspace"]}
    assert rows["ws_a"]["estimated_cost"] == 6.0 and rows["ws_a"]["estimated_cost_per_successful_run"] == 6.0
    assert rows[None]["unallocated_runs"] == 1 and rows[None]["estimated_cost"] is None


def test_by_model_compares_success_and_cost_without_claiming_a_controlled_test():
    traces = [_trace("success", inp=1_000_000, out=0), _trace("error", inp=1_000_000, out=0),
              _trace("success", model="m2", inp=10, out=10)]
    rows = {r["model"]: r for r in economics(traces, PRICES)["by_model"]}
    assert rows["m1"]["observed_success_rate"] == 0.5 and rows["m1"]["estimated_cost_per_successful_run"] == 6.0
    assert rows["m2"]["unallocated_runs"] == 1 and rows["m2"]["estimated_cost_per_successful_run"] is None
    assert "not a controlled substitution test" in economics(traces, PRICES)["by_model_means"]


def test_by_model_reports_retries_and_human_approvals_per_success():
    traces = [{**_trace("success", inp=1, out=1), "approval_request_count": 2}, _trace("error", inp=1, out=1),
              _trace("error", inp=1, out=1)]
    [row] = economics(traces, PRICES)["by_model"]
    assert row["unsuccessful_runs_per_success"] == 2.0 and row["human_approval_requests_per_success"] == 2.0
    [none] = economics([_trace("error")], PRICES)["by_model"]
    assert none["unsuccessful_runs_per_success"] is None


def test_assumed_human_review_and_overhead_are_separate_from_token_estimates():
    from server.agent_run_economics import economics
    runs = [
        {"outcome_status": "success", "agent": {"model": "m"}, "approval_request_count": 2,
         "usage_totals": {"input_tokens": 1_000_000, "output_tokens": 0}},
        {"outcome_status": "failed", "agent": {"model": "m"}, "approval_request_count": 1,
         "usage_totals": {"input_tokens": 1_000_000, "output_tokens": 0}},
    ]
    out = economics(runs, {"m": {"input_per_million": 3, "output_per_million": 15}},
                    {"human_review_minutes_per_approval_request": 10, "human_hourly_cost": 60,
                     "tool_and_overhead_cost_per_run": 0.5})
    assumed = out["with_assumptions"]
    assert out["estimated_cost_per_successful_run"] == 6.0
    assert assumed["assumed_human_review_cost"] == 30.0 and assumed["assumed_tool_and_overhead_cost"] == 1.0
    assert assumed["estimated_total_cost_per_successful_run"] == 37.0
    assert assumed["these_are_caller_assumptions_not_measurements"] is True
    assert economics(runs)["with_assumptions"] is None


def test_assumptions_are_validated():
    import pytest
    from server.agent_run_economics import economics
    for bad in ({"human_hourly_cost": 50}, {"other": 1}, {"tool_and_overhead_cost_per_run": -1}):
        with pytest.raises(ValueError):
            economics([], None, bad)


def test_retry_chains_group_failures_followed_by_recovery():
    from server.agent_run_economics import economics

    def run(at, status, family="fix", ws="w"):
        return {"started_at": f"2026-12-01T{at}:00Z", "outcome_status": status, "observed_family_key": family,
                "workspace_ref": ws, "agent": {"model": "m"}, "usage_totals": {"input_tokens": 1_000_000, "output_tokens": 0}}

    runs = [run("09:00", "failed"), run("09:30", "failed"), run("10:00", "success"),
            run("11:00", "success"), run("12:00", "failed"), run("20:00", "failed"),
            run("09:10", "failed", ws="other"), {"outcome_status": "success"}]
    r = economics(runs, {"m": {"input_per_million": 2, "output_per_million": 0}})["retries"]
    assert r["chains"] == 5 and r["chains_with_retries"] == 1 and r["retry_runs"] == 2
    assert r["chains_recovered_after_retry"] == 1 and r["chains_still_unsuccessful"] == 3
    assert r["max_attempts_in_a_chain"] == 3 and r["runs_without_family_or_start"] == 1
    assert r["estimated_cost_of_failed_attempts_before_recovery"] == 4.0 and r["failed_attempt_cost_is"] == "complete"


def test_by_family_cost_per_success_only_when_fully_priced():
    from server.agent_run_economics import economics
    u = {"input_tokens": 1_000_000, "output_tokens": 0}
    runs = [{"observed_family_key": "a", "outcome_status": "success", "agent": {"model": "m"}, "usage_totals": u},
            {"observed_family_key": "a", "outcome_status": "failed", "agent": {"model": "m"}, "usage_totals": u},
            {"observed_family_key": "b", "outcome_status": "success", "agent": {"model": "x"}, "usage_totals": u}]
    fam = {f["observed_family_key"]: f for f in economics(runs, {"m": {"input_per_million": 1, "output_per_million": 0}})["by_family"]}
    assert fam["a"]["estimated_cost_per_successful_run"] == 2.0
    assert fam["b"]["estimated_cost_per_successful_run"] is None and fam["b"]["unallocated_runs"] == 1


def test_model_comparison_only_within_family_and_with_enough_runs():
    from server.agent_run_economics import economics
    u = {"input_tokens": 1_000_000, "output_tokens": 0}
    runs = ([{"observed_family_key": "f", "outcome_status": "success", "agent": {"model": "a"}, "usage_totals": u}] * 5
            + [{"observed_family_key": "f", "outcome_status": s, "agent": {"model": "b"}, "usage_totals": u}
               for s in ("success", "failed", "failed", "success", "failed")]
            + [{"observed_family_key": "f", "outcome_status": "success", "agent": {"model": "c"}, "usage_totals": u}]
            + [{"observed_family_key": "g", "outcome_status": "success", "agent": {"model": "a"}, "usage_totals": u}] * 5)
    out = economics(runs, {"a": {"input_per_million": 1, "output_per_million": 0},
                           "b": {"input_per_million": 1, "output_per_million": 0}})
    comp = out["model_comparison_by_family"]
    assert [c["observed_family_key"] for c in comp] == ["f"]
    rows = {r["model"]: r for r in comp[0]["models"]}
    assert rows["a"]["observed_success_rate"] == 1.0 and rows["a"]["estimated_cost_per_successful_run"] == 1.0
    assert rows["b"]["observed_success_rate"] == 0.4 and rows["b"]["estimated_cost_per_successful_run"] == 2.5
    assert comp[0]["models_with_too_few_runs"] == ["c"] and "not a controlled" in out["model_comparison_means"]


def test_seat_cost_is_allocated_separately():
    import pytest
    from server.agent_run_economics import economics
    runs = [{"outcome_status": "success"}, {"outcome_status": "success"}]
    a = economics(runs, None, {"seat_cost_for_period": 30, "seats": 2})["with_assumptions"]
    assert a["allocated_seat_cost"] == 60.0 and a["estimated_total_cost_per_successful_run"] == 30.0
    assert a["token_cost_missing"] is True
    with pytest.raises(ValueError):
        economics(runs, None, {"seats": 2})
