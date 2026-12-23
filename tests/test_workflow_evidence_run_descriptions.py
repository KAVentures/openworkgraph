"""The dashboard evidence picker can tell runs apart, and also offers work seen only once (#1663)."""
from datetime import datetime, timedelta, timezone

from server import workflow_evidence


def events():
    rows, start = [], datetime(2026, 3, 2, 9, 0, tzinfo=timezone.utc)
    runs = [[("Zendesk", "Ticket 1 refund - Zendesk", 120), ("Microsoft Excel", "Refund log.xlsx", 60)],
            [("Zendesk", "Ticket 2 refund - Zendesk", 120), ("Microsoft Excel", "Refund log.xlsx", 60)],
            # Done once, with an extra approval step: a real exception worth showing to the AI.
            [("Zendesk", "Ticket 3 refund - Zendesk", 90), ("Slack", "#approvals - Slack", 200),
             ("Microsoft Excel", "Refund log.xlsx", 60)]]
    for day, steps in enumerate(runs):
        when = start + timedelta(days=day)
        for index, (app, title, seconds) in enumerate(steps):
            rows.append({"event_id": f"{day}-{index}", "observed_at": when.isoformat(), "device_id": "d1",
                         "session_id": f"s{day}", "app": app, "window_title": title, "event_type": "focus_span",
                         "duration_seconds": seconds, "metadata": {}})
            when += timedelta(seconds=seconds)
    return rows


def listed(**options):
    result = workflow_evidence.list_workflow_evidence_candidates(_raw_events=events(), min_runs=1, **options)
    return result, [run for family in result["families"] for run in family["executions"]]


def test_described_runs_name_their_apps_and_titles_and_include_one_off_work():
    result, runs = listed(describe_executions=True)
    assert result["minimum_runs"] == 1
    seen = [run["observed"] for run in runs]
    assert any("Ticket 1 refund - Zendesk" in row["titles"] for row in seen)
    exception, = [row for row in seen if "Slack" in row["apps"]]
    assert exception["apps"] == ["Zendesk", "Slack", "Microsoft Excel"]
    assert exception["titles"][0] == "#approvals - Slack"  # the longest shown comes first
    assert exception["duration_seconds"] > 0


def test_other_callers_keep_undescribed_runs_and_the_two_run_floor():
    result, runs = listed()
    assert result["minimum_runs"] == 2 and all("observed" not in run for run in runs)
    assert all(family["execution_count"] >= 2 for family in result["families"])
    summary = workflow_evidence.list_workflow_evidence_candidates(
        _raw_events=events(), min_runs=1, describe_executions=True, navigation_summary_only=True)
    assert "refund - Zendesk" not in str(summary["families"])


def test_only_a_dashboard_session_can_ask_for_descriptions():
    from fastapi.testclient import TestClient
    from server import local_auth
    from server.secure_app import app
    with TestClient(app) as client:
        url = "/v1/workflow-evidence/families"
        bearer = {"Authorization": "Bearer " + local_auth.ensure_api_token()}
        owner = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
        assert client.get(url, headers=bearer).status_code == 200
        assert client.get(url, params={"describe_executions": "true"}, headers=bearer).status_code == 403
        assert client.get(url, params={"describe_executions": "true"}, headers=owner).status_code == 200
