"""Per-team capture coverage: is synced evidence representative enough to discover a team's work?

Discovery from synced evidence is only as good as who contributes it. A team whose patterns come from two of
twelve members can look like "the team's process" while describing two people. This view reports, per team, how
many assigned members contributed any synced evidence in the window and how many did so on most working days, so
an administrator or an external AI can say "coverage too thin" instead of over-generalizing.

Privacy follows the team discovery rules: complete UTC ISO weeks only; a person counts for a team only between the
day they joined and the day they left; teams below the contributor floor are suppressed without counts; counts are
rounded; no actor identifiers, titles or apps are returned. Evidence that stayed local or paused is invisible here,
so low coverage can mean "not synced", not "not working".
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from .human_access import _coarse_count, _part_disclosable
from .manager_insights import MIN_CONTRIBUTORS
from .team_task_discovery import DEFAULT_WEEKS, MAX_TEAMS, _window, counts_for_team, team_members

REPRESENTATIVE_SHARE = 0.6
REGULAR_DAY_SHARE = 0.5


def _weekdays(start: date, end: date) -> list[str]:
    days, day = [], start
    while day < end:
        if day.weekday() < 5:
            days.append(day.isoformat())
        day += timedelta(days=1)
    return days


def _active_days(db: Any, organization_id: str, actors: set[str], first: str, last: str) -> dict[str, set[str]]:
    """Actor -> set of UTC dates with any synced evidence, for the given actors only."""
    out: dict[str, set[str]] = defaultdict(set)
    if not actors:
        return out
    with db.connect() as conn:
        rows = db._execute(
            conn,
            "SELECT actor_id, substr(observed_at, 1, 10) AS day FROM evidence_events "
            "WHERE organization_id = ? AND observed_at >= ? AND observed_at < ? GROUP BY actor_id, day",
            # A day either side absorbs differing timestamp spellings; dates are filtered exactly below.
            (organization_id, (date.fromisoformat(first) - timedelta(days=1)).isoformat(),
             (date.fromisoformat(last) + timedelta(days=2)).isoformat()),
        ).fetchall()
    for actor, day in rows:
        actor, day = str(actor), str(day)
        if actor in actors and first <= day <= last:
            out[actor].add(day)
    return out


def team_capture_coverage(
    db: Any, *,
    organization_id: str,
    since: str | None = None,
    until: str | None = None,
    teams: set[str] | None = None,
    min_contributors: int = MIN_CONTRIBUTORS,
    weeks: int = DEFAULT_WEEKS,
) -> dict[str, Any]:
    k = max(MIN_CONTRIBUTORS, int(min_contributors))
    weeks = max(1, min(26, int(weeks)))
    window_since, window_until = _window(db, organization_id, since, until, weeks)
    report: dict[str, Any] = {
        "format": "openworkgraph.team-capture-coverage.v1",
        "organization_id": organization_id,
        "minimum_contributors": k,
        "aggregate_window": "complete_utc_iso_weeks",
        "effective_since": window_since,
        "effective_until": window_until,
        "teams": [],
        "suppressed_teams": [],
        "thresholds": {"representative_when_contributing_share_at_least": REPRESENTATIVE_SHARE,
                       "regular_contributor_when_active_on_share_of_weekdays": REGULAR_DAY_SHARE},
        "values_rounded": True,
        "privacy": {
            "actor_identifiers_returned": False,
            "teams_below_minimum_are_suppressed_without_counts": True,
            "coverage_requires_minimum_on_both_sides": True,
            "work_counts_only_after_team_assignment": True,
            "no_individual_performance_reporting": True,
        },
        "interpretation": ("who contributes synced evidence, not who works: local-only, paused or unsynced capture "
                           "is invisible. Thin coverage means team-level patterns may describe a few people."),
        "derived": True,
        "authoritative": False,
    }
    if not window_since or not window_until or window_since > window_until:
        report["suppression_reason"] = "no_complete_utc_week_in_requested_window"
        return report
    first_day = window_since[:10]
    end_day = date.fromisoformat(window_until[:10])
    # effective_until is the exclusive start of the next week when it falls on midnight.
    last_day = (end_day - timedelta(days=1)).isoformat() if window_until[11:19] in ("", "00:00:00") else end_day.isoformat()

    membership = team_members(db, organization_id, since=window_since, until=window_until)
    if teams is not None:
        membership = {team: actors for team, actors in membership.items() if team in teams}
    eligible = {team: actors for team, actors in sorted(membership.items())[:MAX_TEAMS] if len(actors) >= k}
    report["suppressed_teams"] = sorted({team for team in (teams if teams is not None else membership)} - set(eligible))
    if not eligible:
        report["notice"] = "No permitted team has enough members assigned before the end of the window."
        return report

    everyone = {actor for actors in eligible.values() for actor in actors}
    active = _active_days(db, organization_id, everyone, first_day, last_day)
    window_weekdays = _weekdays(date.fromisoformat(first_day), date.fromisoformat(last_day) + timedelta(days=1))
    for team, actors in sorted(eligible.items()):
        contributing = regular = 0
        for actor, periods in actors.items():
            countable = [d for d in window_weekdays if counts_for_team(periods, d)]
            days = {d for d in active.get(actor, set()) if counts_for_team(periods, d)}
            if days:
                contributing += 1
            if countable and len(days & set(countable)) >= REGULAR_DAY_SHARE * len(countable):
                regular += 1
        members = len(actors)
        # A rounded share and a known roster can reconstruct suppressed
        # counts. Give zero, small and near-unanimous cells the same shape.
        disclose = _part_disclosable(contributing, members, k)
        disclose_regular = disclose and _part_disclosable(regular, contributing, k)
        share = contributing / members
        report["teams"].append({
            "team_id": team,
            "assigned_members": _coarse_count(members, minimum=k),
            "contributing_members": _coarse_count(contributing, minimum=k) if disclose else None,
            "contributing_below_minimum": False if disclose else None,
            "regular_contributors": _coarse_count(regular, minimum=k) if disclose_regular else None,
            "contributing_share": round(share, 1) if disclose else None,
            "coverage": ("suppressed" if not disclose else
                         "representative" if share >= REPRESENTATIVE_SHARE else "thin"),
        })
    return report


__all__ = ["team_capture_coverage", "REPRESENTATIVE_SHARE"]
