"""Retained agent outcome enrichment cannot escape the authorized evidence slice."""
from __future__ import annotations

from contextlib import contextmanager
import sqlite3

from server import outcome_tracker


def test_scoped_delivery_outcomes_count_only_exact_registration_times(monkeypatch):
    from server.recent_resource_references import _exact_utc

    conn = sqlite3.connect(":memory:")
    outcome_tracker._ensure(conn)
    rows = [
        ("visible", "run-a", "2026-10-14T09:00:00.123456Z", "merged", "passing"),
        ("visible-offset", "run-a", "2026-10-14T10:00:00.123456+01:00", "open", "pending"),
        ("before", "run-a", "2026-10-14T09:00:00.123455Z", "closed", "failing"),
        ("after", "run-a", "2026-10-14T09:00:00.123457Z", "closed", "failing"),
        ("naive", "run-a", "2026-10-14T09:00:00.123456", "closed", "failing"),
        ("other-run", "run-b", "2026-10-14T09:00:00.123456Z", "closed", "failing"),
    ]
    conn.executemany("INSERT INTO outcome_watch(pr_key,run_key,created_at,state,ci) VALUES (?,?,?,?,?)", rows)

    @contextmanager
    def connect():
        yield conn

    monkeypatch.setattr(outcome_tracker, "connect", connect)
    instant = _exact_utc("2026-10-14T09:00:00.123456Z")
    actual = outcome_tracker.delivery_outcomes_by_key(
        ["run-a", "run-b"], observed_at_by_key={"run-a": {instant}}
    )
    assert actual == {"run-a": {
        "prs": 2, "merged": 1, "closed_unmerged": 0, "open": 1,
        "unknown": 0, "ci": "pending",
    }}
    assert outcome_tracker.delivery_outcomes_by_key(["run-a"], observed_at_by_key={}) == {}
    assert outcome_tracker.delivery_outcomes_by_key(["run-a"])["run-a"]["prs"] == 5
    conn.close()


def test_material_to_key_scope_is_preserved_and_missing_material_is_not_read(monkeypatch):
    from server import run_memory

    conn = sqlite3.connect(":memory:")
    outcome_tracker._ensure(conn)
    conn.execute(
        "INSERT INTO outcome_watch(pr_key,run_key,created_at,state,ci) VALUES (?,?,?,?,?)",
        ("pr", "hash-visible", "2026-10-14T09:00:00Z", "merged", "passing"),
    )

    @contextmanager
    def connect():
        yield conn

    monkeypatch.setattr(outcome_tracker, "connect", connect)
    monkeypatch.setattr(run_memory, "_key", lambda: b"test")
    monkeypatch.setattr(run_memory, "run_key", lambda material, key: "hash-" + material)
    result = outcome_tracker.delivery_outcomes(
        ["visible", "not-authorized"], observed_at_by_material={
            "visible": {"2026-10-14T09:00:00.000000+00:00"},
        }
    )
    assert set(result) == {"visible"}
    assert result["visible"]["merged"] == 1
    assert outcome_tracker.delivery_outcomes(["visible"], observed_at_by_material={}) == {}
    conn.close()


def test_scoped_trace_passes_only_observed_run_instants_to_outcome_tracker(monkeypatch):
    from server import agent_execution_traces as trace, human_agent_join

    groups = [
        [{"observed_at": "2026-10-14T09:00:00.123456Z", "material": "run-a"},
         {"observed_at": "2026-10-14T10:00:01.123456+01:00", "material": "run-a"},
         {"observed_at": "malformed", "material": "run-a"}],
        [{"observed_at": "2026-10-14T09:05:00Z", "material": "run-b"}],
    ]
    monkeypatch.setattr(trace, "_agent_groups", lambda raw: groups)
    monkeypatch.setattr(trace, "_parent_child_links", lambda groups: {})
    monkeypatch.setattr(trace, "_run_material", lambda events: events[0]["material"])
    monkeypatch.setattr(trace, "_one_trace", lambda events, **kwargs: {"execution_id": events[0]["material"]})
    monkeypatch.setattr(human_agent_join, "human_context", lambda groups, raw: {})
    seen = []

    def outcomes(materials, **kwargs):
        seen.append((materials, kwargs))
        return {"run-a": {"prs": 1}}

    monkeypatch.setattr(outcome_tracker, "delivery_outcomes", outcomes)
    result = trace.agent_execution_traces([], scope_delivery_outcomes=True, limit=1)
    assert seen == [(["run-a", "run-b"], {"observed_at_by_material": {
        "run-a": {"2026-10-14T09:00:00.123456+00:00", "2026-10-14T09:00:01.123456+00:00"},
        "run-b": {"2026-10-14T09:05:00.000000+00:00"},
    }})]
    assert result["executions"][0]["delivery_outcome"] == {"prs": 1}
    assert result["agent_execution_count_considered"] == 2
    assert result["agent_executions_omitted_by_limit"] == 1
    assert result["delivery_outcome_scope"]["status_is_latest_retained_not_historical_snapshot"]
    assert not result["delivery_outcome_scope"]["registration_time_is_exact_event_identity"]
    trace.agent_execution_traces([], scope_delivery_outcomes=False)
    assert seen[-1] == (["run-a", "run-b"], {})
