from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from evals.repeated_passages import day_events, run
from server.repeated_passages import repeated_passages

START = datetime(2026, 11, 2, 8, tzinfo=UTC)


def _day(day, apps, *, seconds=200, person="p"):
    return [{"event_id": f"{person}{day}-{n}", "observed_at": (START + timedelta(days=day, seconds=n * seconds)).isoformat(),
             "session_id": f"{person}{day}", "actor_id": person, "app": app, "window_title": "secret title",
             "event_type": "focus_span", "source": "desktop", "duration_seconds": seconds} for n, app in enumerate(apps)]


JOB = ["Outlook", "Excel", "Fortnox"]
FILL = [["Word", "Slack"], ["Teams", "Word"], ["Jira", "Notion"], ["Slack", "Zendesk"]]


def test_a_job_inside_busy_days_is_found_with_times_and_no_titles():
    [found] = repeated_passages([row for day, fill in enumerate(FILL) for row in _day(day, fill + JOB + fill[::-1])])
    assert found["steps"] == ["Outlook", "Microsoft Excel", "Fortnox"]
    assert found["times_seen"] == found["days_seen"] == 4 and found["median_minutes"] == 10
    assert found["latest_examples"][0] == {"since": "2026-11-05T08:06:40Z", "until": "2026-11-05T08:16:40Z"}
    assert "secret" not in repr(found)


def test_twice_is_not_enough_and_breaks_people_and_agents_do_not_join_up():
    assert repeated_passages([row for day in range(2) for row in _day(day, FILL[day] + JOB)]) == []
    assert repeated_passages([]) == []
    halves = []
    for day in range(4):
        rows = _day(day, JOB)
        rows[2]["observed_at"] = (START + timedelta(days=day, hours=3)).isoformat()
        halves += rows
    assert repeated_passages(halves) == []
    two_people = [row for day in range(4) for row in _day(day, JOB[:2]) + _day(day, JOB[2:], person="q")]
    assert repeated_passages(two_people) == []
    assert repeated_passages([{**row, "source": "agent"} for day in range(4) for row in _day(day, JOB)]) == []


def test_glancing_at_chat_while_writing_is_not_a_job():
    rows = []
    for day in range(5):
        for n, row in enumerate(_day(day, ["Word", "Slack", "Word", "Outlook", "Word", "Teams", "Word"])):
            rows.append({**row, "duration_seconds": 200 if n % 2 == 0 else 60})
    assert repeated_passages(rows) == []


def test_a_job_done_in_browser_tabs_is_read_by_site_not_as_browser():
    """The desktop recorder names the open site on the window row; clicks around it carry only the browser."""
    sites = {"Outlook": "mail.google.com", "Excel": "app.oneflow.com", "Fortnox": "github.com"}
    rows = []
    for day, fill in enumerate(FILL * 2):
        for row in _day(day, fill + JOB + fill[::-1]):
            if site := sites.get(row["app"]):
                click = {**row, "event_id": row["event_id"] + "c", "event_type": "screen_click", "duration_seconds": 0,
                         "app": "Google Chrome", "metadata": {}}
                row = {**row, "app": "Google Chrome", "metadata": {"page": {"hostname": site}}}
                rows += [{**click, "observed_at": row["observed_at"]}, row]
            else:
                rows.append(row)
    assert repeated_passages(rows)[0]["steps"] == ["Gmail", "app.oneflow.com", "GitHub"]


def test_luck_and_private_apps_are_not_jobs():
    assert run(range(1, 11))["random_long_days"]["other_sequences_reported_per_history"] <= 1  # 8 without the luck test
    private = [row for day, fill in enumerate(FILL) for row in _day(day, [*fill, "Outlook", "Excluded", "Excel", *fill[::-1]])]
    assert not any("Excluded" in row["steps"] for row in repeated_passages(private))


def test_unreadable_rows_are_skipped():
    rows = [row for day, fill in enumerate(FILL * 2) for row in _day(day, fill + JOB)]
    rows += [{"event_type": "focus_span", "observed_at": None, "app": "Word"},
             {**rows[0], "event_id": "x", "duration_seconds": "?"}]
    assert repeated_passages(rows)[0]["times_seen"] == 8


def test_measured_floor_on_synthetic_busy_days():
    result = run(range(1, 6))
    assert result["same_every_time"]["jobs_found_exactly"] == "20 of 20"
    assert int(result["three_in_ten_done_differently"]["jobs_found_exactly"].split()[0]) >= 18
    assert max(row["other_sequences_reported_per_history"] for row in result.values()) <= 1.5


def test_the_ai_discovery_view_carries_them_and_other_views_do_not():
    from server.workflow_evidence import list_workflow_evidence_candidates as candidates
    events = day_events(1)
    assert len(candidates(_raw_events=events, rank_by_navigation=True, navigation_summary_only=True)["repeated_passages"]) >= 4
    assert "repeated_passages" not in candidates(_raw_events=events)


@pytest.mark.parametrize("seed", [7, 11])
def test_run_comparison_survives_clicks_and_two_minute_rows(seed):
    from evals.repeated_workflow_discovery import SCENARIOS, WORKFLOWS, _events, score
    from server.procedural_memory import derive_executions
    from server.workflow_evidence import list_workflow_evidence_candidates as candidates
    spec = SCENARIOS["recorder_rows_noise_and_variants"]
    events, truth = _events(seed, **spec)
    sessions = {run["execution_id"]: run["_session_ids"] for run in derive_executions(events)}
    result = score(candidates(_raw_events=events, min_runs=2, limit=20)["candidate_clusters"], sessions, truth, spec["runs"])
    assert result["recall"] == 1.0 and len(result["recovered"]) == len(WORKFLOWS)
