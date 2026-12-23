"""Contract guard for find_repeated_workflows (#247): additions are deliberate, removals are breaks."""
from unittest import mock

from evals.repeated_workflow_discovery import SCENARIOS, _events
from mcp_server import compact
from server.workflow_evidence import list_workflow_evidence_candidates

TOP_LEVEL = {
    "candidate_clusters", "candidate_total", "offset", "next_offset", "canonical_evidence_overrides_derived_indexes", "canonical_evidence_tool",
    "coarse_families_kept_for_compatibility", "families", "legacy_detail_included",
    "low_scoring_candidates_are_not_hidden", "navigation_ranking_applied", "needs_human_review", "next_step",
    "preferred_candidate_basis", "quality_filter_applied", "returned", "search_semantics",
    "source_event_rows_considered", "source_limit_reached", "task_family", "window_contributors", "unfiltered_candidates_accessible",
    "variation_meaning",
}
CLUSTER = {
    "authoritative", "candidate_cluster_id", "cluster_is_business_workflow_ground_truth", "coarse_family_keys",
    "core_steps", "derived", "exact_variant_count", "execution_ids", "first_observed_at", "last_observed_at",
    "median_duration_seconds", "navigation_rank_evidence", "navigation_rank_is_task_confidence",
    "navigation_rank_score", "possible_complement_of", "possible_fragment_of", "possibly_interleaved_execution_ids",
    "possibly_interleaved_of", "run_count", "runs_off_most_common_variant", "distinct_contributors", "total_observed_duration_seconds",
    "variations",
}
STRUCTURAL_HINTS = {"possibly_interleaved_execution_ids", "possibly_interleaved_of", "possible_fragment_of",
                    "possible_complement_of"}


def _call(**kwargs):
    events, _ = _events(7, **SCENARIOS["breaks"])
    with mock.patch.object(compact.secure_runtime, "secure_get",
                           lambda path, params: list_workflow_evidence_candidates(_raw_events=events, **params)), \
            mock.patch.object(compact.core, "_begin", lambda _name: None), \
            mock.patch.object(compact.core, "_finish", lambda _name, value: value):
        return compact.find_repeated_workflows(**kwargs)


def test_local_compact_contract_is_stable():
    result = _call()
    # Present only when something recurs inside longer work.
    assert set(result) - {"repeated_passages", "repeated_passages_meaning"} == TOP_LEVEL
    for row in result["repeated_passages"]:
        assert set(row) == {"steps", "times_seen", "days_seen", "expected_by_chance", "median_minutes",
                            "total_minutes", "latest_examples"}
    assert result["candidate_clusters"]
    for row in result["candidate_clusters"]:
        assert set(row) == CLUSTER
        assert row["derived"] is True and row["authoritative"] is False
        assert row["cluster_is_business_workflow_ground_truth"] is False
        for key in STRUCTURAL_HINTS:
            assert isinstance(row[key], list)


def test_hosted_allowlist_carries_the_structural_hints():
    import inspect
    from gateway import public_plugin_mcp
    source = inspect.getsource(public_plugin_mcp)
    for key in STRUCTURAL_HINTS:
        assert f'"{key}"' in source, key


def test_volume_and_variation_burden_are_consistent():
    for row in _call()["candidate_clusters"]:
        assert 0 <= row["runs_off_most_common_variant"] < row["run_count"]
        assert row["total_observed_duration_seconds"] >= row["median_duration_seconds"]
        assert row["distinct_contributors"] is None or 1 <= row["distinct_contributors"] <= row["run_count"]
        if row["exact_variant_count"] == 1:
            assert row["runs_off_most_common_variant"] == 0
    import inspect
    from gateway import public_plugin_mcp
    source = inspect.getsource(public_plugin_mcp)
    assert '"runs_off_most_common_variant"' in source and '"total_observed_duration_seconds"' in source
    assert '"distinct_contributors"' in source


def test_offset_pages_through_candidates():
    first = _call(limit=1)
    assert first["offset"] == 0 and first["returned"] == 1 and first["candidate_total"] > 1
    assert first["next_offset"] == 1
    ids = [first["candidate_clusters"][0]["candidate_cluster_id"]]
    offset = first["next_offset"]
    while offset is not None:
        page = _call(limit=1, offset=offset)
        ids += [row["candidate_cluster_id"] for row in page["candidate_clusters"]]
        offset = page["next_offset"]
    assert len(ids) == len(set(ids)) == first["candidate_total"]
    assert "repeated_passages" in first and "repeated_passages" not in _call(limit=1, offset=1)
    assert _call(offset=10_000)["candidate_clusters"] == []
