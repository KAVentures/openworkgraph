"""Regression floor for repeated-workflow discovery on planted synthetic workflows."""
from evals.repeated_workflow_discovery import run

# Clicks, two-minute rows, noise and variants at once: hints can be wrong here, see the bounded test below.
NOISY = "recorder_rows_noise_and_variants"


def test_planted_workflows_are_recovered_and_ranked_first():
    report = run(7)
    for name, scenario in report["scenarios"].items():
        if name.startswith("interleaved") or name == NOISY:
            continue  # measured, not a floor: see test below and the eval doc
        for mode in ("default", "navigation_ranked"):
            result = scenario[mode]
            assert result["recall"] == 1.0, (name, mode, result)
            assert result["clean_executions_flagged"] == 0, (name, mode, result)
            assert result["fragment_flags_naming_another_workflow"] == 0, (name, mode, result)
            assert result["precision_at_planted_count"] >= 0.75, (name, mode, result)
    clean = report["scenarios"]["clean"]["default"]
    assert clean["precision"] == 1.0 and clean["clusters_per_recovered_workflow"] == 1.0
    assert report["synthetic_only"] is True


def test_work_as_the_recorder_writes_it_is_recovered_with_few_wrong_hints():
    for seed in (1, 2, 3, 7, 11, 23):
        scenario = run(seed)["scenarios"][NOISY]
        for mode in ("default", "navigation_ranked"):
            result = scenario[mode]
            assert result["recall"] == 1.0, (seed, mode, result)
            assert result["precision_at_planted_count"] >= 0.5, (seed, mode, result)
            assert result["clean_executions_flagged"] <= 2, (seed, mode, result)
            assert result["fragment_flags_naming_another_workflow"] <= 1, (seed, mode, result)
            assert result["complement_flags_naming_another_workflow"] == 0, (seed, mode, result)


def test_interleaved_cases_are_measured_not_hidden():
    scenario = run(7)["scenarios"]["interleaved"]
    assert scenario["interleaved_sessions"] > 0
    for mode in ("default", "navigation_ranked"):
        result = scenario[mode]
        # Absorption and mixed clusters must be reported so a regression in either
        # direction is visible; the current values are recorded in the eval doc.
        assert {"interleaved_clusters", "interleaved_executions_absorbed"} <= set(result)
        assert result["interleaved_executions_absorbed"] <= scenario["interleaved_sessions"]
    for seed in (1, 2, 3, 7, 11):
        scenarios = run(seed)["scenarios"]
        for name in ("interleaved", "interleaved_three"):
            result = scenarios[name]["default"]
            assert result["clean_executions_flagged"] == 0, (seed, name)
            assert result["interleaved_absorbed_and_flagged"] == result["interleaved_executions_absorbed"], (seed, name)
        assert scenarios["interleaved"]["default"]["interleaved_executions_absorbed"] >= 2


def test_cluster_made_of_two_merged_cores_is_flagged_whole():
    from server.workflow_evidence import _flag_possible_interleaving
    a = {"candidate_cluster_id": "a", "core_structural_steps": ["s1", "s2", "s3"], "execution_ids": ["x1"]}
    b = {"candidate_cluster_id": "b", "core_structural_steps": ["t1", "t2", "t3"], "execution_ids": ["x2"]}
    mixed = {"candidate_cluster_id": "m", "core_structural_steps": ["s1", "t1", "s2", "t2", "s3"],
             "execution_ids": ["x3", "x4"]}
    near = {"candidate_cluster_id": "n", "core_structural_steps": ["s1", "s2", "s3", "u1"], "execution_ids": ["x5"]}
    runs = [{"execution_id": e, "structural_steps": c["core_structural_steps"]}
            for c in (a, b, mixed, near) for e in c["execution_ids"]]
    _flag_possible_interleaving([a, b, mixed, near], runs)
    assert mixed["possibly_interleaved_of"] == ["a", "b"]  # the variant "n" of "a" counts once
    assert mixed["possibly_interleaved_execution_ids"] == ["x3", "x4"]
    # A variant adding one step to a single core is not a merge of two workflows.
    for row in (a, b, near):
        assert row["possibly_interleaved_of"] == [] and row["possibly_interleaved_execution_ids"] == []


def test_break_fragments_are_sometimes_flagged_never_misattributed():
    flagged = 0
    for seed in (1, 2, 3, 7):
        report = run(seed)
        for name, scenario in report["scenarios"].items():
            if name == NOISY:
                continue
            result = scenario["default"]
            assert result["fragment_flags_naming_another_workflow"] == 0, (seed, name)
            assert result["complement_flags_naming_another_workflow"] == 0, (seed, name)
        breaks = report["scenarios"]["breaks"]["default"]
        flagged += breaks["fragments_flagged_with_correct_parent"] + breaks["fragments_flagged_with_correct_complement"]
    assert flagged >= 15


def test_disjoint_same_session_halves_point_at_each_other():
    from server.workflow_evidence import _flag_possible_fragments
    first = {"candidate_cluster_id": "first", "core_structural_steps": ["a", "b"], "execution_ids": ["x1", "x2"]}
    second = {"candidate_cluster_id": "second", "core_structural_steps": ["c"], "execution_ids": ["y1", "y2"]}
    other = {"candidate_cluster_id": "other", "core_structural_steps": ["d", "e"], "execution_ids": ["z1", "z2"]}
    runs = [{"execution_id": "x1", "structural_steps": ["a", "b"], "_session_ids": ["s1"]},
            {"execution_id": "y1", "structural_steps": ["c"], "_session_ids": ["s1"]},
            {"execution_id": "x2", "structural_steps": ["a", "b"], "_session_ids": ["s2"]},
            {"execution_id": "y2", "structural_steps": ["c"], "_session_ids": ["s2"]},
            {"execution_id": "z1", "structural_steps": ["d", "e"], "_session_ids": ["s3"]},
            {"execution_id": "z2", "structural_steps": ["d", "e"], "_session_ids": ["s4"]}]
    _flag_possible_fragments([first, second, other], runs)
    assert first["possible_complement_of"] == ["second"] and second["possible_complement_of"] == ["first"]
    assert other["possible_complement_of"] == [] and first["possible_fragment_of"] == []


def test_cluster_merging_three_workflows_names_all_three():
    from server.workflow_evidence import _flag_possible_interleaving
    rows = [{"candidate_cluster_id": cid, "core_structural_steps": steps, "execution_ids": [cid + "1"]}
            for cid, steps in (("a", ["a1", "a2", "a3"]), ("b", ["b1", "b2", "b3"]), ("c", ["c1", "c2", "c3"]))]
    mixed = {"candidate_cluster_id": "m", "core_structural_steps": ["a1", "b1", "c1", "a2", "b2", "c2", "a3", "b3", "c3"],
             "execution_ids": ["m1"]}
    runs = [{"execution_id": r["execution_ids"][0], "structural_steps": r["core_structural_steps"]} for r in rows + [mixed]]
    _flag_possible_interleaving(rows + [mixed], runs)
    assert mixed["possibly_interleaved_of"] == ["a", "b", "c"] and mixed["possibly_interleaved_execution_ids"] == ["m1"]


def test_clusters_count_the_people_who_did_the_work():
    for seed in (7, 11, 23):
        scenario = run(seed)["scenarios"]["several_people"]
        for mode in ("default", "navigation_ranked"):
            result = scenario[mode]
            assert result["contributor_count_exact"] == result["clusters_scored_for_contributors"] > 0, (seed, mode)
    # Single-person scenarios carry no contributor score at all.
    assert "contributor_count_exact" not in run(7)["scenarios"]["clean"]["default"]
