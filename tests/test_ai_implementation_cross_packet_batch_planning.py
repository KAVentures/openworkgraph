"""Batch planning contracts reuse ordinary previews and reject combined cycles."""
import copy
from collections import Counter

import pytest

from shared import ai_implementation_cross_packet_portfolio as c
from shared import ai_implementation_cross_packet_planning as single
from shared import ai_implementation_cross_packet_batch_planning as batch
from shared import ai_implementation_review as contract
from test_ai_implementation_cross_packet_portfolio import item, sample, assess, saved, work
from test_ai_implementation_cross_packet_planning import basis


def selections():
    return [{"candidate_id": "routine", "budget_estimate": "150.25"},
            {"candidate_id": "exception", "budget_estimate": None}]


def args(items, inv, plan, ideas, selected=None):
    comparison = c.compare(items, inv["inventory_sha256"], plan, True)
    reconciliation = c.reconcile(items, inv["inventory_sha256"], ideas, True)
    return (items, inv["inventory_sha256"], plan, comparison["comparison_sha256"],
            reconciliation["reconciliation_sha256"], selections() if selected is None else selected, ideas)


def test_batch_reuses_exact_ordinary_previews_and_reports_all_declared_links():
    items, inv, plan, ideas = basis()
    a = args(items, inv, plan, ideas)
    preview = batch.prepare(*a, True)
    assert preview["selected_count"] == 2
    assert preview["selected_updates"] == selections()
    assert preview["planning_previews"] == [
        single.preview(*a[:5], row["candidate_id"], row["budget_estimate"], ideas, True)
        for row in selections()
    ]
    assert preview["added_dependency_count"] == 2
    assert preview["missing_budget_estimate_count"] == 1
    assert preview["current_dependency_graph_sha256"] != preview["proposed_dependency_graph_sha256"]
    assert preview["declared_direct_link_review"] == [
        {"candidate_id": "routine", "prerequisite_candidate_id": "exception",
         "target_selected_for_update": True, "disposition": "link_present_after_selected_changes"},
        {"candidate_id": "exception", "prerequisite_candidate_id": "unrelated",
         "target_selected_for_update": True, "disposition": "link_present_after_selected_changes"},
    ]
    assert preview["declared_direct_link_disposition_counts"] == {"link_present_after_selected_changes": 2}
    assert preview["whole_proposed_graph_cycle_checked"] is True
    assert preview["unselected_candidates_not_updated"] is True
    assert preview["combined_portfolio_capacity_or_savings"] is None
    assert all(preview[k] is False for k in c.FLAGS)
    assert preview["batch_planning_preview_sha256"] == contract._digest({
        k: v for k, v in preview.items() if k != "batch_planning_preview_sha256"})
    assert batch.prepare(*args(items, inv, plan, ideas, list(reversed(selections()))), True)["batch_planning_preview_sha256"] != preview["batch_planning_preview_sha256"]


def test_unselected_transitive_link_is_not_silently_installed():
    items, inv, plan, ideas = basis()
    preview = batch.prepare(*args(items, inv, plan, ideas, selections()[:1]), True)
    assert preview["selected_count"] == 1
    assert preview["added_dependency_count"] == 1
    assert preview["declared_direct_link_review"][1] == {
        "candidate_id": "exception", "prerequisite_candidate_id": "unrelated",
        "target_selected_for_update": False, "disposition": "declared_link_not_saved",
    }
    assert preview["declared_direct_link_disposition_counts"] == {
        "declared_link_not_saved": 1, "link_present_after_selected_changes": 1}


def test_budget_only_does_not_change_graph():
    items, inv, plan, ideas = basis()
    ideas[0]["planning"]["depends_on"].append(ideas[1]["idea_id"])
    preview = batch.prepare(*args(items, inv, plan, ideas, selections()[:1]), True)
    assert preview["added_dependency_count"] == 0
    assert preview["missing_budget_estimate_count"] == 1
    assert preview["current_dependency_graph_sha256"] == preview["proposed_dependency_graph_sha256"]


def test_combined_cycle_not_visible_to_either_individual_preview():
    items = sample()[:3]+[item("fourth", "Legal", eid="d", event="e", changed_proposal="Fourth opportunity")]
    inv, plan = work(items, {
        "routine": assess(deps=["exception"]), "exception": assess(),
        "unrelated": assess(deps=["fourth"]), "fourth": assess(),
    })
    ideas = [saved(x, str(i+1)) for i, x in enumerate(items)]
    # Existing B -> C and D -> A. Proposed A -> B and C -> D.
    # Either proposed edge alone is safe; together they close a cycle.
    ideas[1]["planning"]["depends_on"] = [ideas[2]["idea_id"]]
    ideas[3]["planning"]["depends_on"] = [ideas[0]["idea_id"]]
    choices = [{"candidate_id": key, "budget_estimate": None} for key in ("routine", "unrelated")]
    a = args(items, inv, plan, ideas, choices)
    for x in choices:
        assert single.preview(*a[:5], x["candidate_id"], None, ideas, True)["added_dependency_idea_ids"]
    with pytest.raises(ValueError, match="Combined selected changes"):
        batch.prepare(*a, True)


@pytest.mark.parametrize("selected", [[], [{"candidate_id": "routine", "budget_estimate": None}]*2,
    [{"candidate_id": "absent", "budget_estimate": None}], [{"candidate_id": "routine", "budget_estimate": "99"}],
    [{"candidate_id": "routine", "budget_estimate": "150", "approval": True}], [{"candidate_id": "unrelated", "budget_estimate": None}],
    [{"candidate_id": "routine", "budget_estimate": 150.25}], [{"candidate_id": "duplicate", "budget_estimate": None}]])
def test_bad_or_noop_selected_updates_refused(selected):
    items, inv, plan, ideas = basis()
    with pytest.raises(ValueError):
        batch.prepare(*args(items, inv, plan, ideas, selected), True)


@pytest.mark.parametrize("index", [1, 3, 4])
def test_independent_pins_refused(index):
    items, inv, plan, ideas = basis()
    a = list(args(items, inv, plan, ideas))
    a[index] = "0"*64
    with pytest.raises(ValueError):
        batch.prepare(*a, True)


def test_outside_graph_changes_require_a_new_preview_even_if_reconciliation_unchanged():
    items, inv, plan, ideas = basis()
    ext = {"idea_id": "idea_"+"5"*16, "revision": 1, "state": "idea", "planning": {"depends_on": []}}
    ideas.append(ext)
    a = args(items, inv, plan, ideas)
    prior = batch.prepare(*a, True)
    ideas[-1]["planning"]["depends_on"] = [ideas[3]["idea_id"]]
    after = batch.prepare(*args(items, inv, plan, ideas), True)
    assert after["reconciliation_sha256"] == prior["reconciliation_sha256"]
    assert after["current_dependency_graph_sha256"] != prior["current_dependency_graph_sha256"]
    assert after["batch_planning_preview_sha256"] != prior["batch_planning_preview_sha256"]


def test_iterative_graph_checks_complete_long_paths_and_bad_references():
    graph = {str(i): [str(i+1)] if i < 999 else [] for i in range(1000)}
    assert batch.graph_check(graph) is True
    assert batch.graph_pin(graph) == batch.graph_pin(dict(reversed(list(graph.items()))))
    graph["999"] = ["0"]
    with pytest.raises(ValueError, match="cycle"):
        batch.graph_check(graph)
    graph["999"] = ["missing"]
    with pytest.raises(ValueError, match="missing"):
        batch.graph_check(graph)
    graph["999"] = ["999"]
    with pytest.raises(ValueError, match="self"):
        batch.graph_check(graph)
