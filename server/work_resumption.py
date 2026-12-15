"""Cross-session and cross-day work resumption candidates (roadmap #326 A3).

Answers "was the work I am doing now started in an earlier session?" from
already observed opaque pointers only, inside the same AI saved-history grant as
the continuity reference tail. Sessions are activity windows split by idle gaps;
they are not user-declared sessions and not tasks.

Confidence comes from shared stable pointers alone. How long ago an earlier
session happened is reported but never raises or lowers confidence, and a
session that shares no pointer with the current one is never a candidate,
however close in time it is. No titles, URLs, paths or contents are read.
"""
from __future__ import annotations

from bisect import bisect_right
from collections.abc import Collection
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any

from .recent_resource_references import POINTER_FILTER, _exact_utc, lease_window, sanitized_pointers
from .resumption_index import (
    CandidateRank, index_pair_history, project_group_evidence, select_candidate_ranks, select_pointer_evidence,
)

_UNIX_EPOCH_JULIAN_DAY = 2440587.5
MIN_GAP_MINUTES = 5
MAX_GAP_MINUTES = 12 * 60
MAX_ACTIVITY_ROWS = 200_000
MAX_POINTER_ROWS = 50_000
# Resource-specific silence can be hidden by unrelated activity in a global session.
IDENTITY_INTERRUPTION_MINUTES = 5
# The reconstruction review envelope accepts exact labels up to this limit.
MAX_REVIEW_EVENT_ID = 120
MAX_OBSERVED_GROUPS = 24
MAX_GROUP_RESOURCES = 24


def _review_event_id(value: Any) -> str:
    """Never manufacture a citation by coercing or truncating an external ID."""
    if not isinstance(value, str) or not 0 < len(value) <= MAX_REVIEW_EVENT_ID:
        return ""
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        return ""
    return value


def _when(julian_day: float) -> datetime:
    # julianday() floats carry ~10µs of error; round so 10:00:00 never prints as 09:59:59.
    return datetime.fromtimestamp(round((julian_day - _UNIX_EPOCH_JULIAN_DAY) * 86400, 3), tz=timezone.utc)


def _iso(julian_day: float) -> str:
    # Preserve the precision SQLite actually supplies, without inventing
    # sub-millisecond timing precision or dropping fractional observations.
    return _when(julian_day).isoformat()


def _gap_exceeds(later: float, earlier: float, threshold_days: float) -> bool:
    # Julian-day arithmetic can introduce tens of microseconds of error.
    # SQLite's date functions have millisecond resolution; compare at that
    # resolution so an inclusive idle threshold stays inclusive.
    return round((later - earlier) * 86400, 3) > round(threshold_days * 86400, 3)


def _sessions(instants: list[float], gap_days: float) -> list[tuple[float, float]]:
    """Split ascending instants into (start, end) windows at idle gaps."""
    sessions: list[tuple[float, float]] = []
    for instant in instants:
        if sessions and not _gap_exceeds(instant, sessions[-1][1], gap_days):
            sessions[-1] = (sessions[-1][0], instant)
        else:
            sessions.append((instant, instant))
    return sessions


def _pointer(sanitized: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    resource = sanitized.get("resource_reference")
    if isinstance(resource, dict):
        out.append({key: resource[key] for key in ("resource_ref", "provider", "resource_kind")
                    if resource.get(key)})
    file_ref = sanitized.get("file_reference")
    if isinstance(file_ref, dict):
        out.append({"resource_ref": file_ref["file_ref"], "provider": "local_file", "resource_kind": "file"})
    return out


def _identity(pointer: dict[str, Any]) -> tuple[str, str, str]:
    """Scope opaque pointer matching by provider and resource kind."""
    return (str(pointer.get("provider") or "").lower(),
            str(pointer.get("resource_kind") or "").lower(),
            str(pointer["resource_ref"]))


def _assess(specific: Collection[tuple[str, str, str]], overlap: float) -> tuple[str, float]:
    """Status and confidence from pointer evidence only (never from time)."""
    if len(specific) >= 2 and overlap >= 0.34:
        return "likely_resumed", 0.8
    if len(specific) >= 2:
        return "possible", 0.65
    if specific:
        return "possible", 0.5
    # Only pointers that recur in most sessions (an always-open inbox or
    # dashboard) are shared: that says little about the same piece of work.
    return "ambiguous", 0.3


def _identity_bursts(observations: list[tuple[float, str]], threshold_days: float) -> list[dict[str, Any]]:
    """Partition a resource's observed events; gaps are uncertainty, not task boundaries.

    A global idle-gap session can remain active while work on this identity stops.
    This returns bounded observed bursts, never interpolated activity or inferred work.
    """
    bursts: list[dict[str, Any]] = []
    for instant, event_id in sorted(observations):
        if not bursts or _gap_exceeds(instant, bursts[-1]["last"], threshold_days):
            bursts.append({"first": instant, "last": instant, "event_ids": [], "observed_count": 0})
        burst = bursts[-1]
        burst["last"] = instant
        burst["observed_count"] += 1
        if len(burst["event_ids"]) < 6:
            burst["event_ids"].append(event_id)
    return bursts


def _visible_bursts(track: dict[str, Any], threshold_days: float) -> dict[str, Any]:
    bursts = _identity_bursts(track["observations"], threshold_days)
    selected = bursts[-8:]
    return {
        "segments": [{
            "first_observed_at": _iso(burst["first"]),
            "last_observed_at": _iso(burst["last"]),
            "evidence_event_ids": burst["event_ids"][:8],
            "evidence_truncated": burst["observed_count"] > len(burst["event_ids"]),
            "gap_from_previous_seconds": (
                max(0, round((burst["first"] - bursts[len(bursts) - len(selected) + i - 1]["last"]) * 86400))
                if len(bursts) - len(selected) + i > 0 else None
            ),
        } for i, burst in enumerate(selected)],
        "segments_truncated": len(bursts) > len(selected),
        "segments_are_observation_bursts_not_tasks": True,
    }


def _observed_case_groups(bucket: dict[str, Any]) -> list[dict[str, Any]]:
    """Partition observed resource identities by same-event co-reference only.

    Connected components are evidence-navigation groups, not confirmed cases:
    transitive co-reference does not prove a shared business task.
    """
    identities = sorted(bucket["refs"])
    adjacency = {identity: set() for identity in identities}
    for left, right in bucket["coobserved"]:
        if left in adjacency and right in adjacency:
            adjacency[left].add(right)
            adjacency[right].add(left)
    visited: set[tuple[str, str, str]] = set()
    groups: list[dict[str, Any]] = []
    for identity in identities:
        if identity in visited:
            continue
        pending = [identity]
        component: list[tuple[str, str, str]] = []
        visited.add(identity)
        while pending:
            node = pending.pop()
            component.append(node)
            for neighbor in sorted(adjacency[node]):
                if neighbor not in visited:
                    visited.add(neighbor)
                    pending.append(neighbor)
        component.sort()
        # For multi-resource groups, show only row-exact pair evidence.
        # A single-resource event on a member is NOT evidence that the
        # whole connected component was co-observed (especially for A-B-C
        # transitive chains). Keep singleton events for independent groups.
        observed_pair_count = 0
        if len(component) > 1:
            # Traverse adjacency, not every possible pair or every edge in
            # every component. Count the undirected pair exactly once.
            event_ids: set[str] = set()
            for left in component:
                for right in adjacency[left]:
                    if left >= right:
                        continue
                    pair_ids = (bucket["pair_events"].get((left, right))
                                or bucket["pair_events"].get((right, left)) or ())
                    if pair_ids:
                        observed_pair_count += 1
                        event_ids.update(event_id for event_id in pair_ids if event_id)
            events = sorted(event_ids)
        else:
            events = sorted({event_id for _instant, event_id in
                             bucket["tracks"][component[0]]["observations"] if event_id})
        groups.append({
            "group_id": f"observed_group_{len(groups) + 1:02d}",
            "resource_pointers": [bucket["refs"][node] for node in component],
            "resource_count": len(component),
            "evidence_event_ids": events[:12],
            "evidence_truncated": len(events) > 12,
            "observed_co_reference": len(component) > 1,
            # Explicitly expose the missing edges in transitive A-B-C groups.
            # A connected component is only navigation; A-C is not evidence
            # unless one actual event directly co-observed A and C.
            "unobserved_transitive_pair_count": len(component) * (len(component) - 1) // 2 - observed_pair_count,
            "proves_same_case": False,
            "assignment_status": "observed_co_reference" if len(component) > 1 else "independent_resource",
        })
    return groups


def resumption_candidates(
    connection: Any, *,
    lease: dict[str, Any],
    run_started_at: str | None = None,
    gap_minutes: int = 30,
    limit: int = 6,
    activity_budget: int = MAX_ACTIVITY_ROWS,
    snapshot_at: str | None = None,
) -> dict[str, Any]:
    """Return earlier sessions that share stable pointers with the latest one.

    An optional inclusive observation-time cutoff restricts all three scans
    before their budgets. It does not freeze the store across separate API
    calls. Existing unbounded live-review calls retain their original scope.
    """
    gap_minutes = max(MIN_GAP_MINUTES, min(MAX_GAP_MINUTES, int(gap_minutes)))
    limit = max(1, min(20, int(limit)))
    activity_budget = max(100, min(MAX_ACTIVITY_ROWS, int(activity_budget)))
    snapshot = _exact_utc(snapshot_at)
    if snapshot_at is not None and snapshot is None:
        raise ValueError("Invalid timezone-aware resumption snapshot")
    mode, where, args = lease_window(lease, run_started_at, connection=connection)
    if snapshot is not None and where is not None:
        connection.create_function("owg_history_utc", 1, _exact_utc, deterministic=True)
        where = f"({where}) AND owg_history_utc(observed_at) <= ?"
        args.append(snapshot)
    result: dict[str, Any] = {
        "current_session": None,
        "candidates": [],
        "identity_timelines": [],
        "identity_timelines_truncated": False,
        "observed_case_groups": [],
        "observed_case_groups_truncated": False,
        "observed_group_continuity": [],
        "observed_group_continuity_truncated": False,
        "observed_pair_event_assignments": [],
        "observed_pair_event_assignments_truncated": False,
        "saved_history_access": mode,
        "history_access_limited": mode != "all_saved",
        "session_gap_minutes": gap_minutes,
        "coverage": {"activity_rows_scanned": 0, "pointer_rows_scanned": 0, "sessions_considered": 0,
                     "scan_truncated": False, "pointer_scan_truncated": False,
                     "pointer_rows_without_usable_metadata": 0,
                     "no_candidate_proves_new_work": False},
        "association_contract": {
            "sessions_are_idle_gap_windows_not_tasks": True,
            "session_timing_resolution": "sqlite_millisecond_rounded",
            "basis": "shared_stable_pointers",
            "time_alone_never_creates_a_candidate": True,
            "gap_affects_confidence": False,
            "same_task_identity_is_observed": False,
            "task_names_are_not_generated": True,
            "unfinished_state_is_inferred": False,
            "ask_when_ambiguous": True,
            "identity_segments_are_observation_bursts_not_tasks": True,
            "resource_local_assignment_requires_correlated_observations": True,
            "observed_case_groups_are_not_confirmed_tasks": True,
            "group_continuity_requires_shared_observed_pair": True,
            "pair_event_assignments_require_same_event": True,
        },
        "derived": True,
        "authoritative": False,
    }
    if snapshot is not None:
        # The review fingerprint includes coverage, so annotations cannot be
        # replayed against a different cutoff even if pair rows are identical.
        result["coverage"]["observation_snapshot_at"] = snapshot
        result["coverage"]["observation_snapshot_is_transactional"] = False
        result["snapshot_review_notice"] = (
            "This is a cutoff-scoped navigation response. Live review must "
            "rebuild its authorized evidence before accepting annotations."
        )
    if where is None:
        result["notice"] = "Saved-history AI access does not cover any session to compare."
        return result

    # Freeze the ingestion watermark and exact row boundary of the bounded
    # activity scan. Pointer evidence must belong to that same scan, even
    # when thousands of events share one rounded observation instant.
    # Production events.id is INTEGER PRIMARY KEY (a rowid alias). Legacy
    # rowid tables without that explicit column share the same ordering.
    snapshot_max_id = int(connection.execute("SELECT COALESCE(MAX(rowid), 0) FROM events").fetchone()[0])
    activity_rows = connection.execute(
        "SELECT julianday(observed_at) AS instant, rowid FROM events "
        f"WHERE rowid <= ? AND julianday(observed_at) IS NOT NULL AND ({where}) "
        "ORDER BY instant DESC, rowid DESC LIMIT ?", tuple([snapshot_max_id] + args + [activity_budget + 1])).fetchall()
    truncated = len(activity_rows) > activity_budget
    activity_rows = activity_rows[:activity_budget]
    instants = sorted(float(row[0]) for row in activity_rows)
    result["coverage"]["activity_rows_scanned"] = len(instants)
    result["coverage"]["scan_truncated"] = truncated
    if not instants:
        # Only authorized empty windows receive an explicit empty review queue.
        from .reconstruction_review_cli import REVIEWABLE_ACCESS, build_review_queue
        if result.get("saved_history_access") in REVIEWABLE_ACCESS:
            result["event_assignment_review"] = build_review_queue(result)
        return result
    sessions = _sessions(instants, gap_minutes / 1440)
    starts = [start for start, _end in sessions]
    result["coverage"]["sessions_considered"] = len(sessions)

    oldest_id = int(activity_rows[-1][1])
    pointer_rows = connection.execute(
        "SELECT event_id, julianday(observed_at) AS instant, metadata_json FROM events "
        f"WHERE {POINTER_FILTER} AND rowid <= ? "
        "AND julianday(observed_at) BETWEEN ? AND ? "
        "AND (julianday(observed_at) > ? OR rowid >= ?) "
        f"AND ({where}) ORDER BY instant DESC, rowid DESC LIMIT ?",
        tuple([snapshot_max_id, instants[0], instants[-1], instants[0], oldest_id]
              + args + [MAX_POINTER_ROWS + 1]),
    ).fetchall()
    pointer_truncated = len(pointer_rows) > MAX_POINTER_ROWS
    pointer_rows = pointer_rows[:MAX_POINTER_ROWS]
    result["coverage"]["pointer_rows_scanned"] = len(pointer_rows)
    result["coverage"]["pointer_scan_truncated"] = pointer_truncated
    if pointer_truncated:
        result["coverage"]["scan_truncated"] = True
    # Event IDs are external labels, not unique row identities. Exclude ALL
    # observations bearing a colliding label before building any identity,
    # co-reference or candidate evidence; stripping pair edges afterward leaves
    # contaminated singleton tracks and session overlap behind.
    event_id_counts: dict[str, int] = {}
    for row in pointer_rows:
        event_id = _review_event_id(row["event_id"])
        if event_id:
            event_id_counts[event_id] = event_id_counts.get(event_id, 0) + 1
    colliding_event_ids = {eid for eid, count in event_id_counts.items() if count > 1}
    # A pointer-bearing row can share its external event label with an ordinary
    # activity row. The pointer-only query cannot see that collision.
    # Check all authorized activity within the scanned window before using
    # event IDs as case-assignment evidence.
    duplicate_labels = connection.execute(
        "SELECT event_id AS evidence_id FROM events "
        "WHERE rowid <= ? AND julianday(observed_at) BETWEEN ? AND ? AND (" + where + ") "
        "AND event_id IS NOT NULL AND event_id != '' "
        "AND length(event_id) <= ? "
        "GROUP BY event_id HAVING COUNT(*) > 1",
        tuple([snapshot_max_id, instants[0], instants[-1]] + args + [MAX_REVIEW_EVENT_ID]),
    ).fetchall()
    colliding_event_ids.update(event_id for row in duplicate_labels if (event_id := _review_event_id(row[0])))
    unlabeled_pointer_rows = sum(1 for row in pointer_rows if not _review_event_id(row["event_id"]))
    if unlabeled_pointer_rows:
        result["coverage"]["excluded_unlabeled_pointer_rows"] = unlabeled_pointer_rows
        result["coverage"]["excluded_invalid_event_id_pointer_rows"] = sum(
            1 for row in pointer_rows if row["event_id"] and not _review_event_id(row["event_id"])
        )
        result["coverage"]["scan_truncated"] = True
    if colliding_event_ids:
        result["coverage"]["ambiguous_event_id_collisions"] = len(colliding_event_ids)
        result["coverage"]["excluded_colliding_pointer_rows"] = sum(
            1 for row in pointer_rows if _review_event_id(row["event_id"]) in colliding_event_ids
        )
        result["coverage"]["scan_truncated"] = True
    by_session: list[dict[str, Any]] = [{"refs": {}, "events": [], "tracks": {}, "coobserved": set(), "pair_events": {}} for _ in sessions]
    for row in pointer_rows:
        # Ambiguous external labels cannot safely contribute even singleton
        # identity tracks, candidate overlap, or case-review evidence.
        if not _review_event_id(row["event_id"]) or _review_event_id(row["event_id"]) in colliding_event_ids:
            continue
        data = dict(row)
        instant = data.get("instant")
        if instant is None:
            continue
        index = bisect_right(starts, float(instant)) - 1
        if index < 0:
            continue
        pointers = _pointer(sanitized_pointers(data.get("metadata_json")))
        if not pointers:
            # The SQL filter finds candidate metadata, not necessarily valid
            # pointer observations. Do not silently interpret an unusable
            # candidate as proof that no resource was observed.
            result["coverage"]["pointer_rows_without_usable_metadata"] += 1
            result["coverage"]["scan_truncated"] = True
            continue
        bucket = by_session[index]
        identities_in_event = sorted({_identity(pointer) for pointer in pointers})
        for left_pos, left in enumerate(identities_in_event):
            for right in identities_in_event[left_pos + 1:]:
                bucket["coobserved"].add((left, right))
                event_id = _review_event_id(data.get("event_id"))
                if event_id:
                    bucket["pair_events"].setdefault((left, right), set()).add(event_id)
        for pointer in pointers:
            identity = _identity(pointer)
            bucket["refs"].setdefault(identity, pointer)
            track = bucket["tracks"].setdefault(identity, {"first": float(instant),
                                                           "last": float(instant), "event_ids": [], "observations": [], "observed_count": 0})
            track["first"] = min(track["first"], float(instant))
            track["last"] = max(track["last"], float(instant))
            track["observed_count"] += 1
            track["observations"].append((float(instant), _review_event_id(data.get("event_id"))))
            if len(track["event_ids"]) < 6:
                track["event_ids"].append(_review_event_id(data.get("event_id")))
        if pointers and len(bucket["events"]) < 6:
            bucket["events"].append(_review_event_id(data.get("event_id")))

    sessions_seen: dict[tuple[str, str, str], int] = {}
    for bucket in by_session:
        for ref in bucket["refs"]:
            sessions_seen[ref] = sessions_seen.get(ref, 0) + 1
    # A pointer present in most sessions is routine context, not a sign that one
    # piece of work continued.
    routine_threshold = max(3, (len(sessions) + 1) // 2)

    current_index = len(sessions) - 1
    current = by_session[current_index]
    current_start, current_end = sessions[current_index]
    current_resource_refs = sorted({identity[2] for identity in current["refs"]})
    result["current_session"] = {
        "started_at": _iso(current_start),
        "last_observed_at": _iso(current_end),
        "pointer_count": len(current["refs"]),
        "resource_refs": current_resource_refs[:24],
        "resource_refs_omitted_by_limit": max(0, len(current_resource_refs) - 24),
    }
    observed_groups = _observed_case_groups(current)
    visible_groups = observed_groups[:MAX_OBSERVED_GROUPS]
    result["observed_case_groups_truncated"] = (
        len(observed_groups) > len(visible_groups)
        or any(group["resource_count"] > MAX_GROUP_RESOURCES for group in visible_groups)
    )
    # Corroborate current co-reference groups across sessions without treating
    # session-wide A/B overlap as a joint case. Only literal same-event pairs
    # observed in both windows qualify; no transitive group inference.
    visible_membership = {
        _identity(pointer): group["group_id"]
        for group in visible_groups if group["resource_count"] > 1
        for pointer in group["resource_pointers"]
    }
    pair_history, group_history = index_pair_history(
        current["coobserved"],
        [bucket["coobserved"] for bucket in by_session[:current_index]],
        visible_membership,
    )
    # Index current exact event witnesses by full component once. Project
    # visible components before materializing historical links, so every
    # displayed citation and match refers to returned member pointers.
    component_events = {}
    for pair, event_ids in current["pair_events"].items():
        group_id = visible_membership.get(pair[0])
        if group_id is not None and visible_membership.get(pair[1]) == group_id:
            component_events.setdefault(group_id, {})[pair] = event_ids
    projected_members = {}
    for group in visible_groups:
        group_id = group["group_id"]
        members = {_identity(pointer) for pointer in group["resource_pointers"]}
        if len(members) > 1:
            projection = project_group_evidence(
                members, component_events.get(group_id, {}), pair_history.keys(),
                MAX_GROUP_RESOURCES, 12,
            )
            selected = projection.members
            evidence_ids = projection.event_ids
            visible_pair_count = len(projection.visible_pairs)
            omitted_pairs = projection.observed_pair_count - visible_pair_count
            evidence_truncated = projection.evidence_truncated
        else:
            selected = sorted(members)
            evidence_ids = group["evidence_event_ids"]
            visible_pair_count = omitted_pairs = 0
            evidence_truncated = group["evidence_truncated"]
        projected_members[group_id] = set(selected)
        result["observed_case_groups"].append({
            **group,
            "resource_pointers": [current["refs"][ref] for ref in selected],
            "resource_pointers_omitted_by_limit": group["resource_count"] - len(selected),
            "evidence_event_ids": evidence_ids,
            "evidence_truncated": evidence_truncated,
            "visible_observed_pair_count": visible_pair_count,
            "observed_pairs_omitted_by_pointer_limit": omitted_pairs,
        })
    group_matches: list[dict[str, Any]] = []
    group_match_count = 0
    group_matches_omitted_by_pointer_limit = 0
    for group in visible_groups:
        if group["resource_count"] < 2:
            continue
        matches = group_history.get(group["group_id"], {})
        group_match_count += len(matches)
        members = projected_members[group["group_id"]]
        for earlier_index, pairs in matches.items():
            visible = {pair for pair in pairs if pair[0] in members and pair[1] in members}
            if not visible:
                group_matches_omitted_by_pointer_limit += 1
                continue
            if len(group_matches) >= 24:
                continue
            matched = {identity for pair in visible for identity in pair}
            selected, shown_pairs = select_pointer_evidence(matched, matched, visible, 12)
            earlier_start, earlier_end = sessions[earlier_index]
            group_matches.append({
                "current_group_id": group["group_id"],
                "earlier_session_started_at": _iso(earlier_start),
                "earlier_session_last_observed_at": _iso(earlier_end),
                "corroborated_pair_count": len(pairs),
                "matched_resource_pointers": [current["refs"][identity] for identity in selected],
                "matched_resources_truncated": len(shown_pairs) < len(pairs),
                "visible_corroborated_pair_count": len(shown_pairs),
                "corroborated_pairs_omitted_by_pointer_limit": len(pairs) - len(shown_pairs),
                "assignment_status": "observed_pair_continuity_candidate",
                "proves_same_case": False,
                "requires_review": True,
            })
    # Exact event-to-pair assignments are narrower than transitive component
    # membership. A resource event without BOTH identities remains unassigned.
    # This is an observed co-reference, never a task or case assertion.
    pair_assignments: list[dict[str, Any]] = []
    for pair in sorted(pair_history):
        current_events = sorted(current["pair_events"].get(pair, ()))
        if not current_events:
            # A colliding external event label cannot safely identify the row.
            continue
        if len(pair_assignments) >= 24:
            break
        earlier_matches: list[dict[str, Any]] = []
        earlier_indices = pair_history[pair]
        for earlier_index in earlier_indices[:8]:
            earlier = by_session[earlier_index]
            earlier_events = sorted(earlier["pair_events"].get(pair, ()))
            earlier_matches.append({
                "session_started_at": _iso(sessions[earlier_index][0]),
                "evidence_event_ids": earlier_events[:8],
                "evidence_truncated": len(earlier_events) > 8,
            })
        if not earlier_matches:
            # Without an earlier authorised session that saw the same pair there is
            # nothing to corroborate; history that is off or out of scope stays silent.
            continue
        pair_assignments.append({
            "resource_pointers": [current["refs"][node] for node in pair],
            "current_evidence_event_ids": current_events[:8],
            "current_evidence_truncated": len(current_events) > 8,
            "earlier_corroborations": earlier_matches[:8],
            "earlier_sessions_truncated": len(earlier_indices) > 8,
            "assignment_status": "observed_same_event_pair",
            "proves_same_case": False,
        })
    result["observed_pair_event_assignments"] = pair_assignments
    result["observed_pair_event_assignments_truncated"] = len(pair_history) > len(pair_assignments)
    result["observed_group_continuity"] = group_matches
    result["observed_group_continuity_truncated"] = (
        group_match_count > len(group_matches)
        or len(observed_groups) > len(visible_groups)
        or any(match["matched_resources_truncated"] for match in group_matches)
    )
    result["coverage"]["corroborated_pairs_in_scan"] = len(pair_history)
    result["coverage"]["visible_group_session_matches_in_scan"] = group_match_count
    result["coverage"]["group_session_matches_omitted_by_pointer_limit"] = group_matches_omitted_by_pointer_limit
    result["coverage"]["group_session_matches_omitted_by_record_limit"] = (
        group_match_count - group_matches_omitted_by_pointer_limit - len(group_matches)
    )
    if not current["refs"]:
        result["notice"] = ("The latest session has no observed stable pointer, so resumption "
                            "cannot be assessed; this does not mean the work is new.")
        # Even an empty current session has a reviewable evidence projection.
        # Keep the queue available, but bind its digest to the final notice.
        from .reconstruction_review_cli import REVIEWABLE_ACCESS, build_review_queue
        if result.get("saved_history_access") in REVIEWABLE_ACCESS:
            result["event_assignment_review"] = build_review_queue(result)
        return result

    # Each identity gets a separate chronological evidence trail, even when
    # idle-gap sessions multiplex unrelated cases. No time-only association.
    timelines: list[dict[str, Any]] = []
    recurring_identities = sorted(identity for identity in current["refs"] if sessions_seen[identity] > 1)
    result["coverage"]["recurring_current_identities"] = len(recurring_identities)
    result["coverage"]["identity_timelines_omitted_by_limit"] = max(0, len(recurring_identities) - 12)
    result["identity_timelines_truncated"] = len(recurring_identities) > 12
    for identity in recurring_identities[:12]:
        occurrences = [(i, bucket["tracks"][identity]) for i, bucket in enumerate(by_session)
                       if identity in bucket["tracks"]]
        if len(occurrences) < 2:
            continue
        selected = occurrences[-8:]
        episodes: list[dict[str, Any]] = []
        for position, (index, track) in enumerate(selected):
            previous_end = selected[position - 1][1]["last"] if position else None
            episodes.append({
                "first_observed_at": _iso(track["first"]),
                "last_observed_at": _iso(track["last"]),
                "idle_gap_session_started_at": _iso(sessions[index][0]),
                "evidence_event_ids": list(reversed(track["event_ids"][-8:])),
                "evidence_truncated": track["observed_count"] > len(track["event_ids"]),
                **_visible_bursts(track, IDENTITY_INTERRUPTION_MINUTES / 1440),
                "gap_from_previous_seconds": (
                    max(0, round((track["first"] - previous_end) * 86400))
                    if previous_end is not None else None
                ),
            })
        timelines.append({
            "pointer": current["refs"][identity],
            "routine_context": sessions_seen[identity] >= routine_threshold,
            "episodes": episodes,
            "episodes_truncated": len(occurrences) > len(selected),
            "proves_same_task": False,
        })
    result["identity_timelines"] = timelines

    current_refs = set(current["refs"])

    def iter_ranks():
        for index in range(current_index - 1, -1, -1):
            earlier = by_session[index]
            shared = current_refs & earlier["refs"].keys()
            if not shared:
                continue
            specific = {ref for ref in shared if sessions_seen[ref] < routine_threshold}
            overlap = len(shared) / (len(current_refs) + len(earlier["refs"]) - len(shared))
            # Session-wide overlap may combine unrelated cases A and B.
            # Only simultaneous observations in BOTH sessions corroborate a pair.
            correlated_specific_count = sum(
                1 for pair in current["coobserved"] & earlier["coobserved"]
                if pair[0] in specific and pair[1] in specific
            )
            if correlated_specific_count:
                assignment_status = "corroborated_candidate"
                # A pair observed together in both sessions is stronger than a
                # union of unrelated resource pointers. It is still not a task.
                status, confidence = _assess(specific, overlap)
            elif specific:
                assignment_status = "unresolved_independent_resources"
                # Independent A/B resources can make session-wide Jaccard 1.0.
                # Do not rank that as a likely resumed *case* without observed
                # resource-local corroboration. A single stable resource remains
                # a possible continuation, never a proven task.
                status, confidence = "possible", (0.5 if len(specific) == 1 else 0.55)
            else:
                assignment_status = "ambiguous_routine_context"
                status, confidence = "ambiguous", 0.3
            gap_seconds = max(0.0, (current_start - sessions[index][1]) * 86400)
            yield CandidateRank(index, confidence, len(shared), round(gap_seconds),
                                status, assignment_status, correlated_specific_count)

    ranks, candidates_total = select_candidate_ranks(iter_ranks(), limit)
    candidates: list[dict[str, Any]] = []
    current_bursts: dict[tuple[str, str, str], dict[str, Any]] = {}

    def current_burst_summary(ref):
        if ref not in current_bursts:
            current_bursts[ref] = _visible_bursts(current["tracks"][ref], IDENTITY_INTERRUPTION_MINUTES / 1440)
        return current_bursts[ref]

    for rank in ranks:
        index = rank.session_index
        earlier = by_session[index]
        shared = current_refs & earlier["refs"].keys()
        specific = {ref for ref in shared if sessions_seen[ref] < routine_threshold}
        overlap = len(shared) / (len(current_refs) + len(earlier["refs"]) - len(shared))
        correlated = current["coobserved"] & earlier["coobserved"]
        selected_refs, visible_pairs = select_pointer_evidence(shared, specific, correlated, 12)
        witnesses = []
        for pair in visible_pairs[:6]:
            earlier_ids = sorted(earlier["pair_events"].get(pair, ()))
            current_ids = sorted(current["pair_events"].get(pair, ()))
            # Only exact co-reference events support the pair, never the
            # independent singleton evidence tracks of its endpoints.
            if not earlier_ids or not current_ids:
                continue
            witnesses.append({
                "resource_pointers": [current["refs"][ref] for ref in pair],
                "earlier_evidence_event_ids": earlier_ids[:8],
                "current_evidence_event_ids": current_ids[:8],
                "earlier_evidence_truncated": len(earlier_ids) > 8,
                "current_evidence_truncated": len(current_ids) > 8,
                "proves_same_case": False,
            })
        start, end = sessions[index]
        candidates.append({
            "earlier_session": {
                "started_at": _iso(start),
                "last_observed_at": _iso(end),
                "pointer_count": len(earlier["refs"]),
                "evidence_event_ids": earlier["events"],
            },
            "shared_pointers": [{**current["refs"][ref], "sessions_seen": sessions_seen[ref],
                                 "routine_context": ref not in specific} for ref in selected_refs],
            # A session may multiplex unrelated cases. Evidence tracks keep
            # each matched identity independent instead of presenting the
            # whole idle-gap window as evidence for every resumed case.
            "pointer_tracks": [
                {
                    "pointer": current["refs"][ref],
                    "earlier": {
                        "first_observed_at": _iso(earlier["tracks"][ref]["first"]),
                        "last_observed_at": _iso(earlier["tracks"][ref]["last"]),
                        "evidence_event_ids": earlier["tracks"][ref]["event_ids"],
                        "evidence_truncated": earlier["tracks"][ref]["observed_count"] > len(earlier["tracks"][ref]["event_ids"]),
                        **_visible_bursts(earlier["tracks"][ref], IDENTITY_INTERRUPTION_MINUTES / 1440),
                    },
                    "current": {
                        "first_observed_at": _iso(current["tracks"][ref]["first"]),
                        "last_observed_at": _iso(current["tracks"][ref]["last"]),
                        "evidence_event_ids": current["tracks"][ref]["event_ids"],
                        "evidence_truncated": current["tracks"][ref]["observed_count"] > len(current["tracks"][ref]["event_ids"]),
                        **current_burst_summary(ref),
                    },
                }
                for ref in selected_refs
            ],
            "shared_pointer_count": len(shared),
            "specific_shared_pointer_count": len(specific),
            "specific_shared_pointers_omitted_by_limit": len(specific - set(selected_refs)),
            "corroborated_pair_witnesses": witnesses,
            "corroborated_pair_witnesses_omitted_by_limit": rank.correlated_pair_count - len(witnesses),
            "shared_pointers_omitted_by_limit": max(0, len(shared) - 12),
            "pointer_overlap": round(overlap, 2),
            "gap_seconds": rank.gap_seconds,
            "crosses_calendar_day": _when(end).date() != _when(current_start).date(),
            "association_status": rank.status,
            "case_assignment_status": rank.assignment_status,
            "case_assignment_proven": False,
            "correlated_resource_pair_count": rank.correlated_pair_count,
            "confidence": rank.confidence,
            "proves_same_work": False,
            "task_label": None,
            "trace_window": {"since": _iso(start),
                             "until": (_when(end) + timedelta(seconds=1)).isoformat()},
        })
    # Strongest pointer evidence first; among equals the most recent earlier
    # session first. Order is navigation, not confidence.
    for number, candidate in enumerate(candidates, start=1):
        candidate["candidate_id"] = f"resumption_candidate_{number:02d}"
    result["candidates"] = candidates
    result["candidates_total"] = candidates_total
    result["coverage"]["candidates_omitted_by_limit"] = candidates_total - len(candidates)
    if truncated:
        result["notice"] = ("Only the newest activity inside the grant was scanned; "
                            "older sessions may also share these pointers.")
    elif pointer_truncated:
        result["notice"] = ("The pointer scan reached its limit; earlier or omitted "
                            "resource observations may also support resumption.")
    # Bind the reviewer queue only after all evidence and coverage metadata
    # have been populated. A digest of a partial projection is not sufficient.
    from .reconstruction_review_cli import REVIEWABLE_ACCESS, build_review_queue
    if result.get("saved_history_access") in REVIEWABLE_ACCESS:
        result["event_assignment_review"] = build_review_queue(result)
    return result


def score_authorized_reconstruction_review(
    response: dict[str, Any],
    annotation_envelope: dict[str, Any],
    *,
    authorize_review: Any,
) -> dict[str, Any]:
    """Fail-closed adapter for scoring a freshly authorized reconstruction review.

    The host must supply a live authorization decision bound to the same tenant,
    reviewer, history scope and grant as the response. An exported response or
    digest is not an authorization credential. This adapter neither stores
    reviewer decisions nor certifies independent ground truth.
    """
    if not callable(authorize_review):
        raise PermissionError("live reconstruction review authorization required")
    # Authorization precedes parsing or scoring sensitive event evidence.
    # Explicit True avoids accepting truthy metadata or expired grant objects.
    if authorize_review() is not True:
        raise PermissionError("reconstruction review authorization denied")
    from .reconstruction_review_cli import score_bound_review_annotations
    score = score_bound_review_annotations(response, annotation_envelope)
    if authorize_review() is not True:
        raise PermissionError("reconstruction review authorization revoked during scoring")
    return score



def build_live_reconstruction_review_queue(
    connection: Any,
    *,
    lease: dict[str, Any],
    authorize_review: Any,
    run_started_at: str | None = None,
) -> dict[str, Any]:
    """Build a bounded reviewer queue from live grant-scoped history.

    This service adapter is for authenticated hosts, not an HTTP endpoint.
    The host must supply a trusted lease and a fresh authorization callback;
    neither may be accepted from client-provided JSON. The returned event
    identifiers remain sensitive and must not be cached beyond the grant.
    """
    if not callable(authorize_review) or authorize_review() is not True:
        raise PermissionError("live reconstruction review authorization denied")
    if not isinstance(lease, dict):
        raise PermissionError("trusted saved-history lease required")
    lease_snapshot = deepcopy(lease)
    from .recent_resource_references import lease_window
    from .reconstruction_review_cli import REVIEWABLE_ACCESS, build_review_queue
    access_mode, scope_where, _ = lease_window(lease_snapshot, run_started_at)
    if access_mode not in REVIEWABLE_ACCESS or scope_where is None:
        raise PermissionError("reviewable saved-history grant required")
    response = resumption_candidates(
        connection, lease=lease_snapshot, run_started_at=run_started_at
    )
    queue = build_review_queue(response)
    if authorize_review() is not True:
        raise PermissionError("reconstruction review authorization revoked during queue build")
    if lease != lease_snapshot:
        raise PermissionError("reconstruction review lease changed during queue build")
    return queue


def score_live_reconstruction_review(
    connection: Any,
    annotation_envelope: dict[str, Any],
    *,
    lease: dict[str, Any],
    authorize_review: Any,
    run_started_at: str | None = None,
) -> dict[str, Any]:
    """Score against a freshly reconstructed, grant-scoped response, not client JSON.

    The authenticated host supplies the database connection, active lease and
    a live reviewer authorization callback. Never accept those from request
    payloads. Revocation must be checked on each call; a fingerprint alone
    cannot authorize saved-history access. This is a service entrypoint, not
    an HTTP route or durable reviewer-decision store.
    """
    if not callable(authorize_review) or authorize_review() is not True:
        raise PermissionError("live reconstruction review authorization denied")
    # Freeze the host-owned lease used for the scan. A concurrent grant-scope
    # change must not allow a result built under the old scope to escape.
    if not isinstance(lease, dict):
        raise PermissionError("trusted saved-history lease required")
    lease_snapshot = deepcopy(lease)
    # A reviewer permission is not itself a saved-history grant. Reject
    # disabled, unknown and malformed scopes before touching the event store.
    from .recent_resource_references import lease_window
    from .reconstruction_review_cli import REVIEWABLE_ACCESS
    access_mode, scope_where, _scope_args = lease_window(lease_snapshot, run_started_at)
    if access_mode not in REVIEWABLE_ACCESS or scope_where is None:
        raise PermissionError("reviewable saved-history grant required")
    response = resumption_candidates(
        connection, lease=lease_snapshot, run_started_at=run_started_at
    )
    from .reconstruction_review_cli import score_bound_review_annotations
    score = score_bound_review_annotations(response, annotation_envelope)
    # The grant can be revoked while a large history scan or scoring is running.
    # Never return derived evidence after a failed final live authorization check.
    if authorize_review() is not True:
        raise PermissionError("reconstruction review authorization revoked during scoring")
    if lease != lease_snapshot:
        raise PermissionError("reconstruction review lease changed during scoring")
    return score


__all__ = ["resumption_candidates", "score_authorized_reconstruction_review", "score_live_reconstruction_review", "build_live_reconstruction_review_queue"]
