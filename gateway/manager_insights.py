"""Privacy-minimized organizational workflow insights from *synced* evidence only.

No endpoint-local read or unsynced history. No personnel ranking, employee IDs,
window titles, free text, raw metadata, file names, sessions, or event references
are returned. Small groups are suppressed to reduce reidentification risk. Only
complete UTC weeks are used and every count is rounded, so two reads cannot be
compared to see what one person did in between.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from itertools import product
import re
from typing import Any

from .human_access import _aggregate_window, _coarse_count, _coarse_duration, _part_disclosable
from .workflow_evidence import load_gateway_evidence

# Trusted categories, not app names taken from untrusted window titles.
_APP_NAMES = {
    "gmail": "Gmail", "google mail": "Gmail", "outlook": "Outlook",
    "microsoft outlook": "Outlook", "excel": "Excel",
    "microsoft excel": "Excel", "fortnox": "Fortnox",
    "github": "GitHub", "jira": "Jira", "linear": "Linear",
    "slack": "Slack", "microsoft teams": "Teams",
    "google sheets": "Sheets", "google docs": "Docs",
    "google drive": "Drive", "salesforce": "Salesforce",
    "notion": "Notion", "figma": "Figma", "cursor": "Cursor",
    "hubspot": "HubSpot", "zendesk": "Zendesk", "servicenow": "ServiceNow", "asana": "Asana",
    "sharepoint": "SharePoint", "onedrive": "OneDrive", "confluence": "Confluence",
    "trello": "Trello", "freshdesk": "Freshdesk", "pipedrive": "Pipedrive",
    "gitlab": "GitLab", "azure devops": "Azure DevOps", "azure_devops": "Azure DevOps",
    "clickup": "ClickUp", "monday": "monday.com", "monday.com": "monday.com",
    "vscode": "VS Code", "visual studio code": "VS Code",
    "chatgpt": "ChatGPT", "claude": "Claude",
    "browser": "Browser", "chrome": "Browser", "google chrome": "Browser",
    "safari": "Browser", "finder": "Finder",
    "zendesk": "Zendesk", "shopify": "Shopify",
    "netsuite": "NetSuite", "oracle netsuite": "NetSuite",
    "stripe": "Stripe", "orderadmin": "OrderAdmin",
}
# Patterns containing fewer than three distinct contributing people never
# appear, including in counters or suppressed-pattern previews.
MIN_CONTRIBUTORS = 3
MAX_SEQUENCE = 12


def _app(value: Any) -> str:
    raw = str(value or "").strip().lower()
    return _APP_NAMES.get(raw, "Other app")


def _day(value: Any) -> str:
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return ""
        return parsed.astimezone(timezone.utc).date().isoformat()
    except (ValueError, TypeError):
        return ""



# Only safe, recognized hostnames become named business applications.
# No window/page title, URL path, hostname from an unknown domain or message
# content may be used as an output label.
_TRUSTED_SITES = (
    ("mail.google.com", "Gmail"),
    ("gmail.com", "Gmail"),
    ("outlook.office.com", "Outlook"),
    ("outlook.office365.com", "Outlook"),
    ("outlook.live.com", "Outlook"),
    ("fortnox.se", "Fortnox"),
    ("hubspot.com", "HubSpot"),
    ("service-now.com", "ServiceNow"),
    ("asana.com", "Asana"),
    ("teams.microsoft.com", "Microsoft Teams"),
    ("teams.cloud.microsoft", "Microsoft Teams"),
    ("sharepoint.com", "SharePoint"),
    ("onedrive.live.com", "OneDrive"),
    ("trello.com", "Trello"),
    ("freshdesk.com", "Freshdesk"),
    ("pipedrive.com", "Pipedrive"),
    ("gitlab.com", "GitLab"),
    ("dev.azure.com", "Azure DevOps"),
    ("app.clickup.com", "ClickUp"),
    ("monday.com", "monday.com"),
    ("github.com", "GitHub"),
    ("atlassian.net", "Jira"),
    ("jira.com", "Jira"),
    ("salesforce.com", "Salesforce"),
    ("force.com", "Salesforce"),
    ("docs.google.com", "Docs"),
    ("sheets.google.com", "Sheets"),
    ("drive.google.com", "Drive"),
    ("slack.com", "Slack"),
    ("app.slack.com", "Slack"),
    ("linear.app", "Linear"),
    ("notion.so", "Notion"),
    ("figma.com", "Figma"),
    ("zendesk.com", "Zendesk"),
    ("shopify.com", "Shopify"),
    ("myshopify.com", "Shopify"),
    ("netsuite.com", "NetSuite"),
    ("stripe.com", "Stripe"),
)
_IGNORED_APPS = {"Browser", "Finder", "Other app", "Excluded", "Unknown"}
MAX_MOTIF_MINUTES = 90


def _surface(
    row: dict[str, Any],
    *, aliases: dict[tuple[str, str], str] | None = None,
) -> str:
    """Keep distinct observed apps/sites without exposing untrusted names.

    In an org report, names outside the vetted provider list get per-report
    anonymous aliases. Never derive public labels from window/page titles or
    return raw unknown hostnames. This is a presentation restriction, not a
    reason to discard already consented structural workflow evidence.
    """
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    if str(row.get("app") or "").strip().casefold() == "excluded" or metadata.get("excluded"):
        return "Other app"
    page = metadata.get("page") if isinstance(metadata.get("page"), dict) else {}
    hostname = str(
        row.get("page_host") or row.get("browser_hostname")
        or page.get("hostname") or ""
    ).strip().lower().rstrip(".")
    if re.fullmatch(r"[a-z0-9.-]{1,253}", hostname):
        pathname = str(page.get("pathname") or row.get("page_path") or "")
        if hostname.endswith(".atlassian.net") and (pathname == "/wiki" or pathname.startswith("/wiki/")):
            return "Confluence"  # same host as Jira; the /wiki route is Confluence
        for domain, name in _TRUSTED_SITES:
            if hostname == domain or hostname.endswith("." + domain):
                return name
        # Unknown sites may be custom internal systems. Correlate them as
        # distinct work surfaces, but do not reveal their hostname/subdomain.
        if aliases is not None:
            key = ("site", hostname)
            if key not in aliases:
                aliases[key] = f"Work site {len(aliases) + 1}"
            return aliases[key]

    name = _app(row.get("app"))
    if name != "Other app" or aliases is None:
        return name
    raw = str(row.get("app") or "").strip().casefold()
    if raw in {"", "unknown", "excluded", "other app"}:
        return "Other app"
    key = ("app", raw)
    if key not in aliases:
        aliases[key] = f"Work app {len(aliases) + 1}"
    return aliases[key]


def _timestamp(value: Any) -> float | None:
    try:
        dt = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return dt.timestamp() if dt.tzinfo is not None else None
    except (ValueError, OverflowError, TypeError):
        return None


def _motifs(events: list[tuple[float, str, float]]):
    """Bounded ordered windows, allowing one incidental event between steps.

    A recording session is not a task. Compare short stable app sequences
    within it, without guessing task completion from one person's full day.
    """
    # Remove same-app duplicates, which are common when the browser and
    # desktop sensors both observe the same page.
    sequence: list[tuple[float, str, float]] = []
    for event in sorted(events):
        if event[1] in _IGNORED_APPS:
            continue
        if (sequence and sequence[-1][1] == event[1]
                and event[0] - sequence[-1][0] <= 300):
            at, name, duration = sequence[-1]
            sequence[-1] = (at, name, min(duration + event[2], 3600.0))
        else:
            sequence.append(event)
    found: dict[tuple[str, ...], float] = {}
    # Favor four-stage workflows; a three-stage workflow is still useful
    # when it is the longest observed span. Different source sessions must
    # never be joined into an invented execution.
    for width in (4, 3):
        # Build a constant-time lookup from four-step motifs so a long work
        # day does not cause quadratic prefix/suffix checks.
        covered_triples = {
            triple for key in found if len(key) == 4
            for triple in (key[:3], key[1:])
        } if width == 3 else set()
        for start in range(len(sequence)):
            for gaps in product((1, 2), repeat=width - 1):
                indices = [start]
                for gap in gaps:
                    indices.append(indices[-1] + gap)
                if indices[-1] >= len(sequence):
                    continue
                selected = [sequence[index] for index in indices]
                if selected[-1][0] - selected[0][0] > MAX_MOTIF_MINUTES * 60:
                    continue
                key = tuple(item[1] for item in selected)
                if len(set(key)) < 3:
                    continue
                # A 4-step motif is more informative than its 3-step slices.
                if width == 3 and key in covered_triples:
                    continue
                duration = sum(item[2] for item in selected)
                found[key] = max(found.get(key, 0), duration)
    # Compact existing full four-stage patterns to avoid duplicate cards.
    return {key: value for key, value in found.items()
            if len(key) == 4 or key not in covered_triples}


def session_motifs(rows: list[Any]):
    """Yield (actor, day, ordered app motif, observed seconds) per source session.

    Actor ids stay server-side; callers must threshold before reporting.
    """
    sessions: dict[
        tuple[str, str, str, str], list[tuple[float, str, float]]
    ] = defaultdict(list)
    # Assign stable labels within this aggregate response only. No raw
    # unrecognized site/app names or unsalted identity hashes leave the server.
    aliases: dict[tuple[str, str], str] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        actor = str(row.get("actor_id") or "").strip()
        device = str(row.get("device_id") or "").strip()
        session = str(row.get("session_id") or "").strip()
        day = _day(row.get("observed_at"))
        at = _timestamp(row.get("observed_at"))
        if not all((actor, device, session, day)) or at is None:
            continue
        name = _surface(row, aliases=aliases)
        try:
            duration = max(0.0, min(float(row.get("duration_seconds") or 0), 3600.0))
        except (TypeError, ValueError, OverflowError):
            duration = 0.0
        sessions[(actor, device, session, day)].append((at, name, duration))

    for (actor, _device, _session, day), events in sessions.items():
        for key, duration in _motifs(events).items():
            yield actor, day, key, duration


def manager_insights(
    db: Any, *,
    organization_id: str,
    event_limit: int = 25000,
    min_contributors: int = MIN_CONTRIBUTORS,
) -> dict[str, Any]:
    threshold = max(MIN_CONTRIBUTORS, int(min_contributors))
    bounded = max(100, min(25000, int(event_limit)))
    since, until = _aggregate_window(db, organization_id, None, None)
    complete_week = not (since and until and since > until)
    rows = load_gateway_evidence(
        db, organization_id=organization_id, actor_id=None,
        since=since, until=until, limit=bounded,
    ) if complete_week else []
    groups: dict[tuple[str, ...], dict[str, Any]] = {}
    window_actors: set[str] = set()
    for actor, day, key, duration in session_motifs(rows):
        window_actors.add(actor)
        summary = groups.setdefault(
            key, {"actors": set(), "sessions": 0, "seconds": 0.0, "days": set()}
        )
        summary["actors"].add(actor)
        summary["sessions"] += 1
        summary["seconds"] += duration
        summary["days"].add(day)

    # Enforce the k>=3 privacy threshold on both the people with and without a
    # pattern, and round, BEFORE sorting, rendering or reporting any count. Never expose raw actor/device/session identifiers.
    results: list[dict[str, Any]] = []
    suppressed = 0
    for apps, value in groups.items():
        contributors = len(value["actors"])
        if not _part_disclosable(contributors, len(window_actors), threshold):
            suppressed += 1
            continue
        observed_runs = int(value["sessions"])
        results.append({
            "apps": list(apps),
            "observed_sessions": _coarse_count(observed_runs, minimum=threshold),
            "contributing_people": _coarse_count(contributors, minimum=threshold),
            "days_observed": _coarse_count(len(value["days"]), minimum=5),
            "observed_duration_hours": _coarse_duration(value["seconds"]) / 3600,
            "automation_candidate": len(set(apps)) >= 3 and observed_runs >= 3,
            "why_review": "Repeated ordered app transitions across distinct reported actors",
            "interpretation": "navigation candidate, not verified task identity or time savings",
        })
    results.sort(key=lambda item: (
        # Returning to the origin app is a structural navigation cue, not proof of completion
        # for document-send workflows and outranks incidental Slack detours.
        -int(item["apps"][0] == item["apps"][-1]),
        -len(set(item["apps"])),
        -len(item["apps"]),
        -int(item["contributing_people"]),
        -int(item["observed_sessions"]),
        -float(item["observed_duration_hours"]),
        tuple(item["apps"]),
    ))
    report = {
        "organization_id": organization_id,
        "source": "gateway_synced_privacy_hardened_structural_evidence_only",
        "aggregate_window": "complete_utc_iso_weeks",
        "effective_since": since,
        "effective_until": until,
        "values_rounded": True,
        "rounding": {"counts_to_nearest": 5, "minimum_reported_count": threshold,
                     "duration_seconds_to_nearest": 900},
        "overview": {
            "visible_patterns": len(results),
            "minimum_contributors": threshold,
            "source_row_limit": bounded,
            "source_limit_may_be_reached": len(rows) >= bounded,
            # Coverage, as rounded counts only: how many patterns were hidden (too few people
            # with or without them), and how many reported actors the window holds.
            "patterns_below_contributor_threshold": _coarse_count(suppressed, minimum=5),
            "contributing_actors": (_coarse_count(len(window_actors), minimum=threshold) if len(window_actors) >= threshold
                                    else f"fewer_than_{threshold}"),
            "no_pattern_does_not_mean_no_repeated_work": True,
        },
        "workflows": results[:20],
        "privacy": {
            "suppresses_groups_below_threshold": True,
            "patterns_shared_by_nearly_everyone_are_hidden": True,
            "contributors_are_distinct_reported_actor_ids_not_necessarily_verified_people": True,
            "no_personnel_or_individual_performance_reporting": True,
            "contains_no_titles_or_transcripts": True,
            "time_is_sum_of_observed_durations_may_overlap": True,
            "never_claim_automation_savings": True,
            "local_or_paused_evidence_is_not_available": True,
        },
    }
    if not complete_week:
        report["suppression_reason"] = "no_complete_utc_week_in_requested_window"
    return report
