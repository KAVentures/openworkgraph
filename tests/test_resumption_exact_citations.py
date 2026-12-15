"""Exact and bounded citations in local cross-session resumption."""
from __future__ import annotations

import json
import sqlite3

import pytest

from server import work_resumption as module


REF = "owg:r:" + "a" * 32
POINTER = {"resource_reference": {
    "resource_ref": REF, "provider": "github", "resource_kind": "pull_request",
}}
ALL = {"mode": "all_saved"}


def database(rows):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, metadata_json TEXT)")
    conn.executemany("INSERT INTO events(event_id, observed_at, metadata_json) VALUES (?, ?, ?)", [
        (event_id, timestamp, json.dumps(metadata)) for event_id, timestamp, metadata in rows
    ])
    return conn


EARLIER = "2026-10-12T09:00:00Z"
CURRENT = "2026-10-14T10:00:00Z"


@pytest.mark.parametrize("event_id", ["x" * 121, " x", "x ", "x\ny", "x\0y", "x\ty", "x\x7f"])
def test_invalid_event_ids_are_not_manufactured_as_citations(event_id):
    with database([(event_id, EARLIER, POINTER), ("latest", CURRENT, POINTER)]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert result["candidates"] == []
    assert result["coverage"]["excluded_invalid_event_id_pointer_rows"] == 1
    assert result["coverage"]["scan_truncated"] is True


def test_overlong_label_does_not_collide_with_valid_prefix():
    exact = "e" * 120
    with database([
        (exact, EARLIER, POINTER),
        (exact + "suffix", "2026-10-12T09:01:00Z", POINTER),
        ("latest", CURRENT, POINTER),
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    candidate, = result["candidates"]
    assert candidate["pointer_tracks"][0]["earlier"]["evidence_event_ids"] == [exact]
    assert result["coverage"]["excluded_invalid_event_id_pointer_rows"] == 1
    assert result["coverage"].get("ambiguous_event_id_collisions", 0) == 0


def test_duplicate_exact_label_on_nonpointer_still_excludes_citation():
    exact = "e" * 120
    with database([
        (exact, EARLIER, POINTER),
        (exact, "2026-10-12T09:01:00Z", {}),
        ("latest", CURRENT, POINTER),
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert not result["candidates"]
    assert result["coverage"]["ambiguous_event_id_collisions"] == 1


@pytest.mark.parametrize("count,expected_truncated", [(3, False), (4, True)])
def test_pointer_budget_distinguishes_exact_capacity_from_exhaustion(monkeypatch, count, expected_truncated):
    monkeypatch.setattr(module, "MAX_POINTER_ROWS", 3)
    with database([
        (f"event-{i}", CURRENT, POINTER) for i in range(count)
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert result["coverage"]["pointer_rows_scanned"] == 3
    assert result["coverage"]["pointer_scan_truncated"] is expected_truncated
    assert result["coverage"]["scan_truncated"] is expected_truncated


def test_equal_timestamp_pointer_selection_uses_stable_row_order(monkeypatch):
    monkeypatch.setattr(module, "MAX_POINTER_ROWS", 2)
    with database([
        ("earliest", EARLIER, POINTER),
        ("first-current", CURRENT, POINTER),
        ("second-current", CURRENT, POINTER),
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert result["coverage"]["pointer_scan_truncated"] is True
    assert result["candidates"] == []
    evidence = result["observed_case_groups"][0]["evidence_event_ids"]
    assert evidence == ["first-current", "second-current"]



def test_activity_budget_applies_to_pointer_rows_even_at_timestamp_ties():
    with database([
        (f"old-{i}", CURRENT, POINTER) for i in range(10)
    ] + [
        (f"recent-{i}", CURRENT, {}) for i in range(100)
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL, activity_budget=100)
    assert result["coverage"]["activity_rows_scanned"] == 100
    assert result["coverage"]["pointer_rows_scanned"] == 0
    assert result["coverage"]["scan_truncated"] is True
    assert result["current_session"]["pointer_count"] == 0


def test_new_backdated_insertion_after_activity_scan_is_excluded():
    class InterleavedConnection:
        def __init__(self, conn):
            self.conn = conn

        def execute(self, sql, args=()):
            if sql.startswith("SELECT event_id, julianday"):
                self.conn.execute(
                    "INSERT INTO events(event_id, observed_at, metadata_json) VALUES (?, ?, ?)",
                    ("concurrent", CURRENT, json.dumps(POINTER)),
                )
            return self.conn.execute(sql, args)

    with database([
        ("earlier", EARLIER, POINTER),
        ("current", CURRENT, {}),
    ]) as conn:
        result = module.resumption_candidates(InterleavedConnection(conn), lease=ALL)
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 3
    assert result["coverage"]["activity_rows_scanned"] == 2
    assert result["coverage"]["pointer_rows_scanned"] == 1
    assert result["current_session"]["pointer_count"] == 0
    assert result["candidates"] == []


def test_collision_check_includes_authorized_rows_omitted_at_tied_boundary():
    rows = [("duplicate", CURRENT, {})] + [
        (f"recent-{i}", CURRENT, {}) for i in range(99)
    ] + [("duplicate", CURRENT, POINTER)]
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL, activity_budget=100)
    assert result["coverage"]["pointer_rows_scanned"] == 1
    assert result["coverage"]["excluded_colliding_pointer_rows"] == 1
    assert result["current_session"]["pointer_count"] == 0



def test_large_transitive_component_is_bounded_and_reports_exact_missing_edges():
    # A same-event resource/file chain is navigational, not a confirmed case.
    # This formerly produced an oversized review group and quadratic pair work.
    rows = []
    size = 800
    for i in range(size):
        resource = "owg:r:" + f"{i:032x}"
        left_file = "owg:f:" + f"{i:032x}"
        right_file = "owg:f:" + f"{i + 1:032x}"
        for suffix, file_ref in (("l", left_file), ("r", right_file)):
            rows.append((f"event-{i}-{suffix}", CURRENT, {
                "resource_reference": {"resource_ref": resource, "provider": "github", "resource_kind": "issue"},
                "file_reference": {"file_ref": file_ref},
            }))
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    group, = result["observed_case_groups"]
    members = 2 * size + 1
    assert group["resource_count"] == members
    assert len(group["resource_pointers"]) == module.MAX_GROUP_RESOURCES
    assert group["resource_pointers_omitted_by_limit"] == members - module.MAX_GROUP_RESOURCES
    assert group["unobserved_transitive_pair_count"] == members * (members - 1) // 2 - 2 * size
    assert result["observed_case_groups_truncated"] is True
    assert group["proves_same_case"] is False
    assert "event_assignment_review" in result


def test_small_transitive_component_counts_missing_edge_without_false_pair():
    a, b = "owg:r:" + "a" * 32, "owg:r:" + "b" * 32
    file_ref = "owg:f:" + "c" * 32
    with database([
        ("af", CURRENT, {"resource_reference": {"resource_ref": a}, "file_reference": {"file_ref": file_ref}}),
        ("bf", CURRENT, {"resource_reference": {"resource_ref": b}, "file_reference": {"file_ref": file_ref}}),
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    group, = result["observed_case_groups"]
    assert group["resource_count"] == 3
    assert group["unobserved_transitive_pair_count"] == 1
    assert group["resource_pointers_omitted_by_limit"] == 0
    assert not result["observed_case_groups_truncated"]



@pytest.mark.parametrize("minutes", [5, 10, 30, 60, 720])
def test_session_threshold_is_inclusive_at_sqlite_millisecond_resolution(minutes):
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 10, 14, 9, tzinfo=timezone.utc)
    exact = (start + timedelta(minutes=minutes)).isoformat()
    after = (start + timedelta(minutes=minutes, milliseconds=1)).isoformat()
    rows = [("a", start.isoformat(), POINTER), ("b", exact, POINTER)]
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL, gap_minutes=minutes)
    assert result["coverage"]["sessions_considered"] == 1
    assert result["candidates"] == []
    with database([rows[0], ("b", after, POINTER)]) as conn:
        result = module.resumption_candidates(conn, lease=ALL, gap_minutes=minutes)
    assert result["coverage"]["sessions_considered"] == 2


def test_resource_burst_threshold_is_inclusive_at_sqlite_millisecond_resolution():
    with sqlite3.connect(":memory:") as conn:
        a, b, c = conn.execute(
            "SELECT julianday(?), julianday(?), julianday(?)",
            ("2026-10-14T09:00:00Z", "2026-10-14T09:05:00Z", "2026-10-14T09:10:00.001Z"),
        ).fetchone()
    bursts = module._identity_bursts([(a, "a"), (b, "b"), (c, "c")], 5 / 1440)
    assert [burst["event_ids"] for burst in bursts] == [["a", "b"], ["c"]]


def test_resumption_preserves_fractional_observation_times():
    with database([
        ("earlier", "2026-10-12T09:00:00.456Z", POINTER),
        ("current", "2026-10-14T10:00:00.123Z", POINTER),
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    candidate, = result["candidates"]
    assert candidate["trace_window"]["since"] == "2026-10-12T09:00:00.456000+00:00"
    assert candidate["trace_window"]["until"] == "2026-10-12T09:00:01.456000+00:00"
    assert result["current_session"]["started_at"] == "2026-10-14T10:00:00.123000+00:00"



def test_observed_case_groups_match_exhaustive_connected_component_oracle():
    from random import Random

    rng = Random(1663)
    for _ in range(500):
        count = rng.randrange(1, 30)
        nodes = [("github", "issue", "owg:r:" + f"{i:032x}") for i in range(count)]
        refs = {node: {"resource_ref": node[2]} for node in nodes}
        edges = {
            (left, right) for i, left in enumerate(nodes)
            for right in nodes[i + 1:] if rng.random() < 0.12
        }
        pair_events = {edge: {f"pair-{i}"} for i, edge in enumerate(sorted(edges))}
        tracks = {node: {"observations": [(0.0, f"singleton-{i}")]}
                  for i, node in enumerate(nodes)}
        bucket = {"refs": refs, "coobserved": edges, "pair_events": pair_events, "tracks": tracks}

        # Independent union-find oracle, followed by exhaustive pair counting.
        parents = {node: node for node in nodes}

        def root(node):
            while parents[node] != node:
                node = parents[node]
            return node

        for left, right in edges:
            parents[root(left)] = root(right)
        expected = {}
        for node in nodes:
            expected.setdefault(root(node), set()).add(node)
        expected_components = {frozenset(node[2] for node in component)
                               for component in expected.values()}

        groups = module._observed_case_groups(bucket)
        actual_components = {frozenset(pointer["resource_ref"] for pointer in group["resource_pointers"])
                             for group in groups}
        assert actual_components == expected_components
        for group in groups:
            members = {node for node in nodes
                       if node[2] in {pointer["resource_ref"] for pointer in group["resource_pointers"]}}
            missing = sum((left, right) not in edges
                          for i, left in enumerate(sorted(members)) for right in sorted(members)[i + 1:])
            assert group["unobserved_transitive_pair_count"] == missing
            assert group["resource_count"] == len(members)
            assert group["proves_same_case"] is False
            if len(members) > 1:
                evidence = sorted({event_id for edge, event_ids in pair_events.items()
                                   if set(edge) <= members for event_id in event_ids})
                assert group["evidence_event_ids"] == evidence[:12]
                assert group["evidence_truncated"] == (len(evidence) > 12)



def test_recurring_identity_is_not_hidden_by_unrelated_lexical_prefix():
    target = "owg:r:" + "f" * 32
    target_pointer = {"resource_reference": {
        "resource_ref": target, "provider": "github", "resource_kind": "issue",
    }}
    rows = [("old-target", EARLIER, target_pointer)]
    rows.extend(
        (f"unrelated-{i}", CURRENT, {"resource_reference": {
            "resource_ref": "owg:r:" + f"{i:032x}", "provider": "github", "resource_kind": "issue",
        }})
        for i in range(24)
    )
    rows.append(("current-target", CURRENT, target_pointer))
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    timeline, = result["identity_timelines"]
    assert timeline["pointer"]["resource_ref"] == target
    assert result["coverage"]["recurring_current_identities"] == 1
    assert result["coverage"]["identity_timelines_omitted_by_limit"] == 0
    assert result["identity_timelines_truncated"] is False
    assert result["current_session"]["resource_refs_omitted_by_limit"] == 1


def test_timeline_cap_is_reported_to_review_queue():
    rows = []
    for i in range(15):
        pointer = {"resource_reference": {
            "resource_ref": "owg:r:" + f"{i:032x}", "provider": "github", "resource_kind": "issue",
        }}
        rows.extend([(f"old-{i}", EARLIER, pointer), (f"now-{i}", CURRENT, pointer)])
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert len(result["identity_timelines"]) == 12
    assert result["identity_timelines_truncated"] is True
    assert result["coverage"]["identity_timelines_omitted_by_limit"] == 3
    assert result["candidates"][0]["shared_pointers_omitted_by_limit"] == 3
    # The existing review builder must consume the producer's truncation flag.
    from server.reconstruction_review_cli import build_review_queue
    queue = build_review_queue(result)
    assert queue == result["event_assignment_review"]


def test_only_selected_candidates_expand_pointer_tracks(monkeypatch):
    from datetime import datetime, timedelta, timezone

    real = module._visible_bursts
    calls = []

    def spy(track, threshold):
        calls.append(track["observations"][0][1])
        return real(track, threshold)

    monkeypatch.setattr(module, "_visible_bursts", spy)
    start = datetime(2026, 8, 1, tzinfo=timezone.utc)
    rows = [
        (f"event-{i}", (start + timedelta(days=i)).isoformat(), POINTER)
        for i in range(51)
    ]
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL, limit=3)
    assert result["candidates_total"] == 50
    assert result["coverage"]["candidates_omitted_by_limit"] == 47
    assert [item["earlier_session"]["evidence_event_ids"] for item in result["candidates"]] == [
        ["event-49"], ["event-48"], ["event-47"],
    ]
    # Eight retained timeline episodes + three selected earlier tracks + a
    # single cached current track. Unselected candidates expand no details.
    assert len(calls) == 12
    assert "event-0" not in calls


def test_sparse_pair_index_preserves_newest_corroborations_and_caps():
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 8, 1, tzinfo=timezone.utc)
    pair_count = 30
    rows = []
    for day in range(11):
        timestamp = (start + timedelta(days=day)).isoformat()
        for i in range(pair_count):
            rows.append((f"day-{day:02d}-pair-{i:02d}", timestamp, {
                "resource_reference": {"resource_ref": "owg:r:" + f"{i:032x}", "provider": "github", "resource_kind": "issue"},
                "file_reference": {"file_ref": "owg:f:" + f"{i:032x}"},
            }))
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert result["coverage"]["corroborated_pairs_in_scan"] == pair_count
    assert len(result["observed_pair_event_assignments"]) == 24
    assert result["observed_pair_event_assignments_truncated"] is True
    assert len(result["observed_group_continuity"]) == 24
    assert result["observed_group_continuity_truncated"] is True
    visible_groups = {group["group_id"] for group in result["observed_case_groups"]}
    assert all(match["current_group_id"] in visible_groups for match in result["observed_group_continuity"])
    for assignment in result["observed_pair_event_assignments"]:
        assert len(assignment["earlier_corroborations"]) == 8
        assert assignment["earlier_sessions_truncated"] is True
        assert [row["session_started_at"] for row in assignment["earlier_corroborations"]] == [
            (start + timedelta(days=day)).isoformat() for day in range(9, 1, -1)
        ]



def test_candidate_confidence_has_visible_exact_pair_witness_despite_routine_crowding():
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 8, 1, tzinfo=timezone.utc)
    target_resource = "owg:r:" + "f" * 32
    target_file = "owg:f:" + "f" * 32
    specific_pair = {
        "resource_reference": {"resource_ref": target_resource, "provider": "github", "resource_kind": "issue"},
        "file_reference": {"file_ref": target_file},
    }
    rows = []
    for day in range(6):
        timestamp = (start + timedelta(days=day)).isoformat()
        for i in range(14):
            rows.append((f"routine-{day}-{i}", timestamp, {
                "resource_reference": {"resource_ref": "owg:r:" + f"{i:032x}",
                                       "provider": "github", "resource_kind": "issue"},
            }))
        if day in (0, 5):
            rows.append((f"pair-{day}", timestamp, specific_pair))
            # These singleton events are valid tracks, but not pair evidence.
            rows.append((f"resource-only-{day}", timestamp, {
                "resource_reference": specific_pair["resource_reference"],
            }))
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    candidate = result["candidates"][0]
    assert candidate["case_assignment_status"] == "corroborated_candidate"
    assert candidate["specific_shared_pointer_count"] == 2
    assert candidate["specific_shared_pointers_omitted_by_limit"] == 0
    assert candidate["correlated_resource_pair_count"] == 1
    assert candidate["corroborated_pair_witnesses_omitted_by_limit"] == 0
    shown = [pointer["resource_ref"] for pointer in candidate["shared_pointers"]]
    assert len(shown) == 12
    assert set(shown[:2]) == {target_resource, target_file}
    assert [track["pointer"]["resource_ref"] for track in candidate["pointer_tracks"]] == shown
    witness, = candidate["corroborated_pair_witnesses"]
    assert {pointer["resource_ref"] for pointer in witness["resource_pointers"]} == {target_resource, target_file}
    assert witness["earlier_evidence_event_ids"] == ["pair-0"]
    assert witness["current_evidence_event_ids"] == ["pair-5"]
    assert witness["proves_same_case"] is False
    assert candidate["proves_same_work"] is False


def test_candidate_reports_corroborating_pairs_omitted_by_pointer_budget():
    rows = []
    for i in range(14):
        pair = {
            "resource_reference": {"resource_ref": "owg:r:" + f"{i:032x}",
                                   "provider": "github", "resource_kind": "issue"},
            "file_reference": {"file_ref": "owg:f:" + f"{i:032x}"},
        }
        rows.extend([(f"old-{i}", EARLIER, pair), (f"now-{i}", CURRENT, pair)])
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    candidate, = result["candidates"]
    assert candidate["correlated_resource_pair_count"] == 14
    assert len(candidate["corroborated_pair_witnesses"]) == 6
    assert candidate["corroborated_pair_witnesses_omitted_by_limit"] == 8
    assert candidate["specific_shared_pointer_count"] == 28
    assert candidate["specific_shared_pointers_omitted_by_limit"] == 16
    shown = {pointer["resource_ref"] for pointer in candidate["shared_pointers"]}
    for witness in candidate["corroborated_pair_witnesses"]:
        assert {pointer["resource_ref"] for pointer in witness["resource_pointers"]} <= shown
        assert witness["earlier_evidence_event_ids"][0].removeprefix("old-") == witness["current_evidence_event_ids"][0].removeprefix("now-")


def test_single_resource_continuity_never_claims_pair_witness():
    with database([("old", EARLIER, POINTER), ("now", CURRENT, POINTER)]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    candidate, = result["candidates"]
    assert candidate["specific_shared_pointer_count"] == 1
    assert candidate["correlated_resource_pair_count"] == 0
    assert candidate["corroborated_pair_witnesses"] == []
    assert candidate["corroborated_pair_witnesses_omitted_by_limit"] == 0



def test_truncated_group_citations_and_matches_refer_only_to_displayed_members():
    # Build a connected chain of alternating resource/file pointers. Only the
    # last edge was observed in the earlier session, outside a lexical prefix.
    rows = []
    event_endpoints = {}
    size = 20
    for i in range(size):
        resource = "owg:r:" + f"{i:032x}"
        for suffix, file_index in (("l", i), ("r", i + 1)):
            file_ref = "owg:f:" + f"{file_index:032x}"
            event_id = f"edge-{i:02d}-{suffix}"
            metadata = {
                "resource_reference": {"resource_ref": resource, "provider": "github", "resource_kind": "issue"},
                "file_reference": {"file_ref": file_ref},
            }
            rows.append((event_id, CURRENT, metadata))
            event_endpoints[event_id] = {resource, file_ref}
            if i == size - 1 and suffix == "r":
                rows.append(("historical-pair", EARLIER, metadata))
                historical_endpoints = {resource, file_ref}
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    group, = result["observed_case_groups"]
    shown = {pointer["resource_ref"] for pointer in group["resource_pointers"]}
    assert len(shown) == module.MAX_GROUP_RESOURCES
    assert historical_endpoints <= shown
    assert group["resource_count"] == 2 * size + 1
    assert group["resource_pointers_omitted_by_limit"] == 2 * size + 1 - len(shown)
    assert group["evidence_truncated"] is True
    assert all(event_endpoints[event_id] <= shown for event_id in group["evidence_event_ids"])
    expected_visible = sum(endpoints <= shown for endpoints in event_endpoints.values())
    assert group["visible_observed_pair_count"] == expected_visible
    assert group["observed_pairs_omitted_by_pointer_limit"] == len(event_endpoints) - expected_visible
    match, = result["observed_group_continuity"]
    assert match["current_group_id"] == group["group_id"]
    assert {pointer["resource_ref"] for pointer in match["matched_resource_pointers"]} == historical_endpoints
    assert match["visible_corroborated_pair_count"] == 1
    assert match["corroborated_pairs_omitted_by_pointer_limit"] == 0


def test_group_match_pointer_cap_marks_review_incomplete():
    # All 17 members belong to one current component, but the historical
    # group link can display only 12. The full count remains explicit.
    rows = []
    common_file = "owg:f:" + "a" * 32
    for i in range(16):
        metadata = {
            "resource_reference": {"resource_ref": "owg:r:" + f"{i:032x}",
                                   "provider": "github", "resource_kind": "issue"},
            "file_reference": {"file_ref": common_file},
        }
        rows.extend([(f"old-{i}", EARLIER, metadata), (f"now-{i}", CURRENT, metadata)])
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    group, = result["observed_case_groups"]
    match, = result["observed_group_continuity"]
    assert group["resource_count"] == 17
    assert group["visible_observed_pair_count"] == 16
    assert not result["observed_case_groups_truncated"]
    assert match["corroborated_pair_count"] == 16
    assert match["visible_corroborated_pair_count"] == 11
    assert match["corroborated_pairs_omitted_by_pointer_limit"] == 5
    assert match["matched_resources_truncated"] is True
    assert result["observed_group_continuity_truncated"] is True
    assert result["coverage"]["group_session_matches_omitted_by_pointer_limit"] == 0
    assert result["coverage"]["group_session_matches_omitted_by_record_limit"] == 0


@pytest.mark.parametrize("explicit_id", [False, True])
def test_rowid_snapshot_budget_has_same_semantics_for_both_event_schemas(explicit_id):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    id_column = "id INTEGER PRIMARY KEY, " if explicit_id else ""
    conn.execute("CREATE TABLE events(" + id_column + "event_id TEXT, observed_at TEXT, metadata_json TEXT)")
    rows = [("earlier", EARLIER, POINTER), ("now", CURRENT, POINTER)]
    conn.executemany("INSERT INTO events(event_id, observed_at, metadata_json) VALUES (?, ?, ?)", [
        (label, instant, json.dumps(metadata)) for label, instant, metadata in rows
    ])
    result = module.resumption_candidates(conn, lease=ALL)
    candidate, = result["candidates"]
    assert candidate["pointer_tracks"][0]["earlier"]["evidence_event_ids"] == ["earlier"]
    assert candidate["pointer_tracks"][0]["current"]["evidence_event_ids"] == ["now"]
    assert result["coverage"]["activity_rows_scanned"] == 2
    assert result["coverage"]["pointer_rows_scanned"] == 2
    assert not result["coverage"]["scan_truncated"]
    conn.close()



@pytest.mark.parametrize("malformed", [
    '{"resource_reference":{},"resource_reference":{}}',
    '{"resource_reference":{"resource_ref":"not-an-opaque-reference"}}',
    '{"resource_reference":' + "[" * 2000 + "0" + "]" * 2000 + "}",
    '{"resource_reference":',
])
def test_unusable_pointer_candidate_marks_review_incomplete_without_aborting(malformed):
    pair = {**POINTER, "file_reference": {"file_ref": "owg:f:" + "b" * 24}}
    with database([("old", EARLIER, pair), ("now", CURRENT, pair)]) as conn:
        clean = module.resumption_candidates(conn, lease=ALL)
        assert not clean["event_assignment_review"]["coverage_incomplete"]
        conn.execute(
            "INSERT INTO events(event_id, observed_at, metadata_json) VALUES (?, ?, ?)",
            ("malformed", CURRENT, malformed),
        )
        result = module.resumption_candidates(conn, lease=ALL)
    assert result["coverage"]["pointer_rows_without_usable_metadata"] == 1
    assert result["coverage"]["scan_truncated"] is True
    assert result["event_assignment_review"]["coverage_incomplete"] is True
    assert result["event_assignment_review"]["evidence_sha256"] != clean["event_assignment_review"]["evidence_sha256"]
    assert result["observed_pair_event_assignments"] == clean["observed_pair_event_assignments"]
    assert "malformed" not in str(result["observed_pair_event_assignments"])


def test_disallowed_malformed_metadata_does_not_change_authorized_review_coverage():
    pair = {**POINTER, "file_reference": {"file_ref": "owg:f:" + "b" * 24}}
    with database([("now", CURRENT, pair)]) as conn:
        conn.execute(
            "INSERT INTO events(event_id, observed_at, metadata_json) VALUES (?, ?, ?)",
            ("private", EARLIER, '{"resource_reference":'),
        )
        result = module.resumption_candidates(
            conn, lease={"mode": "off"}, run_started_at="2026-10-14T00:00:00Z",
        )
    assert result["coverage"]["pointer_rows_scanned"] == 1
    assert result["coverage"]["pointer_rows_without_usable_metadata"] == 0
    assert result["coverage"]["scan_truncated"] is False
    assert "private" not in str(result)



def test_snapshot_filters_activity_and_duplicate_labels_before_rounded_ties():
    # The post-cutoff duplicate has the same SQLite millisecond as the
    # authorized pointer. It must not invalidate that pointer or consume the
    # bounded activity scan. A future session must not become "current".
    cutoff = "2026-10-14T10:00:00.000400Z"
    pair = {**POINTER, "file_reference": {"file_ref": "owg:f:" + "b" * 24}}
    rows = [("old", EARLIER, pair), ("current", cutoff, pair),
            ("current", "2026-10-14T10:00:00.000401Z", {}),
            ("future", "2026-10-15T10:00:00Z", POINTER)]
    rows.extend((f"new-{i}", "2026-10-15T10:01:00Z", {}) for i in range(150))
    with database(rows) as conn:
        result = module.resumption_candidates(conn, lease=ALL, snapshot_at=cutoff, activity_budget=100)
    assert result["coverage"]["activity_rows_scanned"] == 2
    assert result["coverage"]["pointer_rows_scanned"] == 2
    assert result["coverage"]["observation_snapshot_at"] == "2026-10-14T10:00:00.000400+00:00"
    assert result["coverage"]["observation_snapshot_is_transactional"] is False
    assert not result["coverage"]["scan_truncated"]
    assert result["coverage"].get("ambiguous_event_id_collisions", 0) == 0
    candidate, = result["candidates"]
    assert candidate["corroborated_pair_witnesses"][0]["current_evidence_event_ids"] == ["current"]
    assert candidate["corroborated_pair_witnesses"][0]["earlier_evidence_event_ids"] == ["old"]


def test_snapshot_does_not_expand_selected_history_or_current_run():
    pair = {**POINTER, "file_reference": {"file_ref": "owg:f:" + "b" * 24}}
    rows = [
        ("before-grant", "2026-10-12T08:59:59.999999Z", pair),
        ("selected", EARLIER, pair),
        ("exclusive-end", "2026-10-12T09:00:00.000001Z", pair),
        ("gap", "2026-10-13T10:00:00Z", pair),
        ("current", CURRENT, pair),
        ("after-snapshot", "2026-10-14T10:00:00.000001Z", pair),
    ]
    with database(rows) as conn:
        result = module.resumption_candidates(
            conn, lease={"mode": "selected_range", "since": EARLIER,
                         "until": "2026-10-12T09:00:00.000001Z"},
            run_started_at=CURRENT, snapshot_at=CURRENT,
        )
    assert result["coverage"]["activity_rows_scanned"] == 2
    candidate, = result["candidates"]
    witness, = candidate["corroborated_pair_witnesses"]
    assert witness["earlier_evidence_event_ids"] == ["selected"]
    assert witness["current_evidence_event_ids"] == ["current"]
    assert not result["coverage"]["scan_truncated"]


def test_review_digest_binds_explicit_cutoff_even_when_pair_evidence_is_identical():
    pair = {**POINTER, "file_reference": {"file_ref": "owg:f:" + "b" * 24}}
    with database([("old", EARLIER, pair), ("now", CURRENT, pair)]) as conn:
        unbounded = module.resumption_candidates(conn, lease=ALL)
        first = module.resumption_candidates(conn, lease=ALL, snapshot_at=CURRENT)
        same = module.resumption_candidates(conn, lease=ALL, snapshot_at="2026-10-14T11:00:00+01:00")
        second = module.resumption_candidates(conn, lease=ALL, snapshot_at="2026-10-14T10:00:00.000001Z")
    assert first["observed_pair_event_assignments"] == second["observed_pair_event_assignments"]
    assert first["event_assignment_review"] == same["event_assignment_review"]
    assert first["event_assignment_review"]["evidence_sha256"] != second["event_assignment_review"]["evidence_sha256"]
    assert first["event_assignment_review"]["evidence_sha256"] != unbounded["event_assignment_review"]["evidence_sha256"]


@pytest.mark.parametrize("snapshot", ["", "not-a-time", "2026-10-14T10:00:00", 42, {}])
def test_invalid_resumption_snapshot_fails_closed(snapshot):
    with database([("old", EARLIER, POINTER), ("now", CURRENT, POINTER)]) as conn:
        with pytest.raises(ValueError, match="timezone-aware"):
            module.resumption_candidates(conn, lease=ALL, snapshot_at=snapshot)


def test_empty_unauthorized_resumption_still_reports_requested_boundary():
    with database([("old", EARLIER, POINTER)]) as conn:
        result = module.resumption_candidates(conn, lease={"mode": "off"}, snapshot_at=CURRENT)
    assert result["candidates"] == []
    assert result["coverage"]["activity_rows_scanned"] == 0
    assert result["coverage"]["observation_snapshot_at"] == "2026-10-14T10:00:00.000000+00:00"
    assert "event_assignment_review" not in result
