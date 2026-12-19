"""Per-team capture coverage: representative vs thin synced evidence, with the team-discovery privacy floor."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from test_gateway_team_task_discovery import ADMIN, INVOICE, WINDOW, _app, _assign, _work
from test_gateway_human_access_v56 import _headers
from fastapi.testclient import TestClient

PATH = "/v1/admin/team-coverage/acme"


def _seeded(tmp_path):
    app = _app(tmp_path)
    client = TestClient(app)
    client.__enter__()
    for index in range(10):                      # 6 sync, 4 do not
        _assign(client, app, f"eng-{index}", ["engineering"])
        if index < 6:
            _work(app, f"eng-{index}", INVOICE)
    for index in range(7):                       # 7 in finance, 3 sync evidence
        _assign(client, app, f"fin-{index}", ["finance"])
        if index < 3:
            _work(app, f"fin-{index}", INVOICE)
    for index in range(2):                       # below the floor
        _assign(client, app, f"ops-{index}", ["ops"])
        _work(app, f"ops-{index}", INVOICE)
    for index in range(3):                       # three engineers work on 10 of 15 weekdays
        day = datetime(2026, 9, 7, tzinfo=timezone.utc)
        while day < datetime(2026, 9, 28, tzinfo=timezone.utc):
            if day.weekday() < 3:
                _work(app, f"eng-{index}", INVOICE, day=day)
            day += timedelta(days=1)
    return app, client


def test_representative_and_thin_teams_without_identifying_people(tmp_path):
    app, client = _seeded(tmp_path)
    report = client.get(PATH, headers=ADMIN, params=WINDOW).json()
    teams = {t["team_id"]: t for t in report["teams"]}
    assert set(teams) == {"engineering", "finance"} and report["suppressed_teams"] == ["ops"]
    eng, fin = teams["engineering"], teams["finance"]
    assert eng["coverage"] == "representative" and eng["contributing_share"] == 0.6
    assert eng["contributing_members"] == 5 and eng["assigned_members"] == 10
    assert eng["regular_contributors"] == 3                                     # floor value, never fewer
    assert fin["coverage"] == "thin" and fin["contributing_share"] == 0.4
    assert fin["regular_contributors"] is None
    text = str(report)
    assert "eng-0" not in text and "Gmail" not in text and "PRIVATE" not in text
    with app.state.db.connect() as conn:
        actions = [r[0] for r in app.state.db._execute(conn, "SELECT action FROM audit_log").fetchall()]
    assert "manager.team_coverage.read" in actions
    client.__exit__(None, None, None)


def test_work_before_assignment_does_not_count_as_coverage(tmp_path):
    app, client = _seeded(tmp_path)
    for index in range(7):
        _assign(client, app, f"fin-{index}", ["finance"], at="2026-09-20T00:00:00.000000Z")
    teams = {t["team_id"]: t for t in client.get(PATH, headers=ADMIN, params=WINDOW).json()["teams"]}
    assert teams["finance"]["coverage"] == "suppressed" and teams["finance"]["contributing_members"] is None
    client.__exit__(None, None, None)


def test_partial_weeks_and_human_scopes(tmp_path):
    app, client = _seeded(tmp_path)
    partial = client.get(PATH, headers=ADMIN, params={"since": "2026-09-15T00:00:00Z",
                                                      "until": "2026-09-16T23:00:00Z"}).json()
    assert partial["teams"] == [] and partial["suppression_reason"] == "no_complete_utc_week_in_requested_window"
    human = "/v1/human/aggregate/team-coverage"
    assert client.get(human, headers=_headers("manager"), params=WINDOW).status_code == 403
    assert client.get(human, headers=_headers("aggregate"), params=WINDOW).status_code == 403
    lead = client.get(human, headers=_headers("aggregate-manager"), params=WINDOW).json()
    assert [t["team_id"] for t in lead["teams"]] == ["engineering"]
    client.__exit__(None, None, None)


def test_team_patterns_carry_their_coverage(tmp_path):
    app, client = _seeded(tmp_path)
    report = client.get("/v1/admin/team-insights/acme", headers=ADMIN, params=WINDOW).json()
    teams = {t["team_id"]: t for t in report["teams"]}
    assert teams["engineering"]["capture_coverage"] == {"coverage": "representative", "contributing_share": 0.6}
    assert teams["finance"]["capture_coverage"]["coverage"] == "thin"
    client.__exit__(None, None, None)


def test_small_and_complementary_cells_are_indistinguishable_across_routes(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        for index in range(10):
            _assign(client, app, f"member-{index}", ["engineering"])
        app.state.db.set_policy("acme", {"aggregate_min_contributors": 4})

        def coverage():
            reports = []
            for prefix, headers, patterns in (
                ("/v1/admin/", ADMIN, False),
                ("/v1/human/aggregate/", _headers("aggregate-manager"), False),
                ("/v1/admin/", ADMIN, True),
                ("/v1/human/aggregate/", _headers("aggregate-manager"), True),
            ):
                admin = headers == ADMIN
                route = ("team-insights" if admin else "team-patterns") if patterns else "team-coverage"
                response = client.get(prefix + route + ("/acme" if admin else ""), headers=headers, params=WINDOW)
                assert response.status_code == 200, response.text
                report = response.json()
                assert report["minimum_contributors"] == 4
                team, = report["teams"]
                reports.append(team["capture_coverage"] if patterns else team)
            assert reports[0] == reports[1]
            assert reports[2] == reports[3] == {key: reports[0][key] for key in ("coverage", "contributing_share")}
            return reports[0]

        hidden = coverage()
        assert hidden["coverage"] == "suppressed"
        for key in ("contributing_members", "contributing_below_minimum", "contributing_share", "regular_contributors"):
            assert hidden[key] is None
        for index in range(10):
            _work(app, f"member-{index}", INVOICE)
            if index + 1 in (1, 3, 7, 9, 10):
                assert coverage() == hidden
            elif index + 1 in (4, 6):
                visible = coverage()
                assert visible["contributing_share"] == (index + 1) / 10
                assert visible["coverage"] == ("thin" if index == 3 else "representative")


def test_regular_count_hidden_when_only_one_contributor_is_occasional(tmp_path):
    app, client = _seeded(tmp_path)
    try:
        # Six contributors in ten. Make five regular, leaving only one occasional.
        for index in (3, 4):
            for day in (7, 8, 9, 10, 11, 14, 16, 17):
                _work(app, f"eng-{index}", INVOICE, day=datetime(2026, 9, day, tzinfo=timezone.utc))
        report = client.get(PATH, headers=ADMIN, params={**WINDOW, "team": "engineering"}).json()
        team, = report["teams"]
        assert team["contributing_share"] == 0.6
        assert team["regular_contributors"] is None
    finally:
        client.__exit__(None, None, None)
