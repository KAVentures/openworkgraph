"""Attempts to learn about one person from the enterprise aggregates.

Each test plays an authorized administrator or analyst who knows the roster and
compares reports. None of the reports may single out one person.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from gateway import employees as roster
from gateway import human_access
from gateway.human_access import actor_teams, init_human_access_schema, set_actor_teams
from test_gateway_human_access_v56 import _headers, _seed, _settings
from test_gateway_team_task_discovery import ADMIN, INVOICE, TICKET, WINDOW, _app, _assign, _work
from test_process_collaboration import store  # noqa: F401  (SQLite, and PostgreSQL when configured)

INSIGHTS = "/v1/admin/manager-insights/acme"
TEAMS = "/v1/admin/team-insights/acme"
COVERAGE = "/v1/admin/team-coverage/acme"
OCTOBER = {"since": "2026-10-05T00:00:00Z", "until": "2026-10-12T00:00:00Z"}
INVOICE_LABELS = ["Gmail", "Excel", "Fortnox", "Gmail"]
AUGUST = "2026-08-01T00:00:00.000000Z"


def _get(client, path, *, headers=ADMIN, **params):
    response = client.get(path, headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _freeze(monkeypatch, now):
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz) if tz else now.replace(tzinfo=None)
    monkeypatch.setattr(human_access, "datetime", Frozen)


def _team(client, app, name, sharing, others):
    """A team where ``sharing`` people do the invoice routine and ``others`` do another one."""
    for index in range(sharing):
        _assign(client, app, f"{name}-{index}", [name])
        _work(app, f"{name}-{index}", INVOICE)
    for index in range(sharing, sharing + others):
        _assign(client, app, f"{name}-{index}", [name])
        _work(app, f"{name}-{index}", TICKET)


def _backdate(db):
    with db.connect() as conn:
        db._execute(conn, "UPDATE gateway_actor_teams SET updated_at = ?", (AUGUST,))


# --- differencing organization insights -------------------------------------------------------

def test_reading_insights_before_and_after_one_person_works_this_week_shows_no_difference(tmp_path, monkeypatch):
    app = _app(tmp_path)
    _freeze(monkeypatch, datetime(2026, 10, 7, 12, tzinfo=timezone.utc))
    with TestClient(app) as client:
        for index in range(3):
            _work(app, f"person-{index}", INVOICE)
        for index in range(3, 8):
            _work(app, f"person-{index}", TICKET)
        before = _get(client, INSIGHTS)
        assert before["workflows"]
        _work(app, "person-3", INVOICE, day=datetime(2026, 10, 6, tzinfo=timezone.utc))
        assert _get(client, INSIGHTS) == before


def test_insight_counts_and_durations_are_rounded(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        for index in range(7):
            _work(app, f"person-{index}", INVOICE)
        for index in range(7, 11):
            _work(app, f"person-{index}", TICKET)
        report = _get(client, INSIGHTS)
        items = {item["apps"][0]: item for item in report["workflows"]}
        assert items["Gmail"]["contributing_people"] == 5          # seven people
        assert items["Gmail"]["observed_sessions"] == 15           # fourteen sessions
        assert items["Gmail"]["days_observed"] == 5                # one day
        assert items["Gmail"]["observed_duration_hours"] == 1.75   # 1.87 hours, to 15 minutes
        assert items["Zendesk"]["contributing_people"] == 3        # four people read as the minimum
        assert report["overview"]["contributing_actors"] == 10     # eleven people
        assert report["aggregate_window"] == "complete_utc_iso_weeks"


def test_hidden_pattern_count_does_not_reveal_one_more_rare_pattern(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        _work(app, "person-0", INVOICE)
        first = _get(client, INSIGHTS)["overview"]
        _work(app, "person-1", TICKET)
        assert _get(client, INSIGHTS)["overview"] == first
        assert first["patterns_below_contributor_threshold"] == 5


# --- everyone in a known group ------------------------------------------------------------------

def test_complete_and_empty_team_participation_look_the_same(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        for index in range(3):
            _assign(client, app, f"eng-{index}", ["engineering"])
        empty = _get(client, TEAMS, **WINDOW)["teams"]
        for index in range(3):
            _work(app, f"eng-{index}", INVOICE)
        assert _get(client, TEAMS, **WINDOW)["teams"] == empty
        assert empty[0]["members_with_evidence"] == "withheld"


def test_team_evidence_count_is_shown_when_both_sides_are_large_enough(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        _team(client, app, "sales", 3, 2)
        for index in range(5, 10):
            _assign(client, app, f"sales-{index}", ["sales"])
        assert _get(client, TEAMS, **WINDOW)["teams"][0]["members_with_evidence"] == 5


def test_pattern_shared_by_a_whole_team_is_hidden(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        _team(client, app, "everyone", 4, 0)
        _team(client, app, "nearly", 4, 2)
        _team(client, app, "mixed", 4, 3)
        for path, headers in ((TEAMS, ADMIN),
                              ("/v1/human/aggregate/team-patterns", _headers("aggregate-org"))):
            report = _get(client, path, headers=headers, **WINDOW)
            teams = {team["team_id"]: team for team in report["teams"]}
            assert teams["everyone"]["patterns"] == [] and teams["everyone"]["visible_patterns"] == 0
            assert teams["nearly"]["patterns"] == [] and teams["nearly"]["visible_patterns"] == 0
            shown = {item["apps"][0]: item for item in teams["mixed"]["patterns"]}
            assert set(shown) == {"Gmail", "Zendesk"}
            # A hidden team is not hinted at from the visible one either.
            assert shown["Gmail"]["also_in_other_teams"] == 0
            assert report["cross_team_patterns"] == []
            assert report["privacy"]["patterns_shared_by_nearly_everyone_are_hidden"] is True


def test_pattern_shared_by_the_whole_organization_is_hidden_in_manager_insights(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        for index in range(4):
            _work(app, f"person-{index}", INVOICE)
        assert _get(client, INSIGHTS)["workflows"] == []
        for index in range(4, 6):
            _work(app, f"person-{index}", TICKET)
        assert _get(client, INSIGHTS)["workflows"] == []
        _work(app, "person-6", TICKET)
        report = _get(client, INSIGHTS)
        assert INVOICE_LABELS in [item["apps"] for item in report["workflows"]]
        assert report["privacy"]["patterns_shared_by_nearly_everyone_are_hidden"] is True


def test_app_used_by_the_whole_organization_is_hidden_in_human_patterns(tmp_path):
    app = _app(tmp_path)
    path, analyst = "/v1/human/aggregate/patterns", _headers("aggregate-org")
    with TestClient(app) as client:
        _seed(app, ["alice", "bob", "carol"])
        assert _get(client, path, headers=analyst, **WINDOW)["patterns"] == []
        for index in range(3):
            _work(app, f"other-{index}", ("Slack",))
        report = _get(client, path, headers=analyst, **WINDOW)
        assert {row["app"] for row in report["patterns"]} == {"Docs", "Slack"}
        assert report["patterns_shared_by_nearly_everyone_are_hidden"] is True


# --- changing the roster -----------------------------------------------------------------------

def test_saving_an_unchanged_roster_keeps_past_reports(tmp_path):
    app = _app(tmp_path)
    db = app.state.db
    with TestClient(app) as client:
        for index in range(7):
            roster.upsert_employee(db, "acme", email=f"p{index}@acme.test", teams=["sales"])
            _work(app, f"p{index}@acme.test", INVOICE if index < 4 else TICKET)
        _backdate(db)
        before = _get(client, TEAMS, **WINDOW), _get(client, COVERAGE, **WINDOW)
        assert before[0]["teams"][0]["patterns"]
        for index in range(7):
            roster.upsert_employee(db, "acme", email=f"p{index}@acme.test", teams=["sales"])
        assert (_get(client, TEAMS, **WINDOW), _get(client, COVERAGE, **WINDOW)) == before


def test_removing_moving_or_offboarding_one_person_keeps_past_reports(tmp_path):
    app = _app(tmp_path)
    db = app.state.db
    with TestClient(app) as client:
        people = [roster.upsert_employee(db, "acme", email=f"p{index}@acme.test", teams=["sales"])[0]
                  for index in range(6)]
        for index in range(6):
            _work(app, f"p{index}@acme.test", INVOICE if index < 3 else TICKET)
        _backdate(db)
        before = _get(client, TEAMS, **WINDOW), _get(client, COVERAGE, **WINDOW)
        assert len(before[0]["teams"][0]["patterns"]) == 2
        changes = (
            lambda: set_actor_teams(db, "acme", "p0@acme.test", []),
            lambda: set_actor_teams(db, "acme", "p1@acme.test", ["support"]),
            lambda: roster.offboard_employee(db, "acme", people[2]["employee_id"]),
            lambda: set_actor_teams(db, "acme", "p0@acme.test", ["sales"]),   # rejoining
        )
        for change in changes:
            change()
            after = _get(client, TEAMS, **WINDOW), _get(client, COVERAGE, **WINDOW)
            assert after[0]["teams"] == before[0]["teams"]
            assert after[1]["teams"] == before[1]["teams"]
        # Current access follows the current roster, not the history.
        assert actor_teams(db, "acme", "p0@acme.test") == {"sales"}
        assert actor_teams(db, "acme", "p1@acme.test") == {"support"}
        assert actor_teams(db, "acme", "p2@acme.test") == set()


def test_only_work_inside_a_membership_counts(tmp_path):
    app = _app(tmp_path)
    db = app.state.db
    with TestClient(app) as client:
        for index in range(6):
            _assign(client, app, f"eng-{index}", ["engineering"])
        for index in range(3):
            set_actor_teams(db, "acme", f"eng-{index}", [])
        with db.connect() as conn:
            db._execute(conn, "UPDATE gateway_actor_team_history SET removed_at = ?",
                        ("2026-10-07T12:00:00.000000Z",))
        for index in range(3):
            _work(app, f"eng-{index}", INVOICE, day=datetime(2026, 10, 8, tzinfo=timezone.utc))
        after_leaving = _get(client, COVERAGE, **OCTOBER)["teams"][0]
        assert after_leaving["coverage"] == "suppressed" and after_leaving["assigned_members"] == 5
        for index in range(3):
            _work(app, f"eng-{index}", INVOICE, day=datetime(2026, 10, 6, tzinfo=timezone.utc))
        assert _get(client, COVERAGE, **OCTOBER)["teams"][0]["contributing_members"] == 3
        # A later window holds only the people still on the team.
        later = _get(client, COVERAGE, since="2026-10-12T00:00:00Z", until="2026-10-19T00:00:00Z")
        assert later["teams"][0]["assigned_members"] == 3


def test_counts_for_team_uses_whole_days_inside_each_period():
    from gateway.team_task_discovery import counts_for_team
    periods = [("2026-09-01", "2026-09-10"), ("2026-09-20", None)]
    expected = {"2026-09-01": False, "2026-09-02": True, "2026-09-09": True, "2026-09-10": False,
                "2026-09-15": False, "2026-09-20": False, "2026-09-21": True}
    assert {day: counts_for_team(periods, day) for day in expected} == expected


# --- existing databases ------------------------------------------------------------------------

def test_existing_database_gains_history_without_losing_assignments(store):  # noqa: F811
    db = store.db
    init_human_access_schema(db)
    with db.connect() as conn:
        db._execute(conn, "DROP TABLE gateway_actor_team_history")   # a database from before this table
        for actor in ("ana", "bo"):
            db._execute(conn, "INSERT INTO gateway_actor_teams(organization_id, actor_id, team_id, updated_at) "
                              "VALUES (?, ?, ?, ?)", ("acme", actor, "sales", AUGUST))
    init_human_access_schema(db)
    init_human_access_schema(db)

    def rows(table, columns):
        with db.connect() as conn:
            return [tuple(row) for row in db._execute(
                conn, f"SELECT {columns} FROM {table} ORDER BY actor_id, team_id").fetchall()]
    assert rows("gateway_actor_teams", "actor_id, team_id, updated_at") == [
        ("ana", "sales", AUGUST), ("bo", "sales", AUGUST)]
    set_actor_teams(db, "acme", "ana", ["support", "sales"])
    assert rows("gateway_actor_teams", "actor_id, team_id, updated_at")[0] == ("ana", "sales", AUGUST)
    assert rows("gateway_actor_team_history", "actor_id") == []
    set_actor_teams(db, "acme", "ana", [])
    history = rows("gateway_actor_team_history", "actor_id, team_id, assigned_at, removed_at")
    assert [row[:2] for row in history] == [("ana", "sales"), ("ana", "support")]
    assert history[0][2] == AUGUST and history[0][3] > AUGUST
    assert rows("gateway_actor_teams", "actor_id") == [("bo",)]


def test_gateway_without_human_access_can_offboard_on_an_existing_database(tmp_path):
    from gateway.db import GatewayDB
    from gateway.enterprise_app import create_enterprise_app
    from gateway.hardening import HardeningSettings
    settings = _settings(tmp_path)
    old = GatewayDB(settings.database_url)
    old.init()
    init_human_access_schema(old)
    with old.connect() as conn:
        conn.execute("DROP TABLE IF EXISTS gateway_actor_team_history")
    app = create_enterprise_app(settings=settings, hardening=HardeningSettings())
    with TestClient(app):
        person, _ = roster.upsert_employee(app.state.db, "acme", email="p@acme.test", teams=["sales"])
        assert roster.offboard_employee(app.state.db, "acme", person["employee_id"])["status"] == "offboarded"


# --- the floor itself --------------------------------------------------------------------------

def test_admin_cannot_set_a_floor_below_three(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        for value in (0, 1, 2, -5, 1001, "3", None):
            response = client.put("/v1/admin/policy/acme", headers=ADMIN,
                                  json={"policy": {"aggregate_min_contributors": value}})
            assert response.status_code == 422, (value, response.text)
        assert _get(client, INSIGHTS)["overview"]["minimum_contributors"] == 3
