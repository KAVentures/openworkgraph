"""Cross-packet exact intake, saved lineage and rational scenario regression tests."""
import copy
import itertools
import json

import pytest

from shared import ai_implementation_cross_packet_portfolio as c
from shared import ai_implementation_review as contract
from shared import ai_opportunity_handoff as handoff
from shared import ai_implementation_planning as planning
from test_ai_implementation_review import source, proposal


def p(ch):
    return ch * 64


def item(key="routine", department="Operations", *, title="Human reviewed opportunity",
         observed="Original private observed example", eid="a", event="b", duration=1,
         changed_proposal=None, data=None, max_bytes=524288):
    s = source(True) if data is None else copy.deepcopy(data)
    if data is None:
        s["executions"][0]["execution_id"] = "execution:"+eid*16
        s["canonical_evidence"][0]["execution_id"] = "execution:"+eid*16
        s["canonical_evidence"][0]["events"][0]["event_ref"] = "event:"+event*16
        s["canonical_evidence"][0]["events"][0]["window_title"] = observed
        s["canonical_evidence"][0]["events"][0]["duration_seconds"] = duration
    sources = [s]
    prop = proposal(sources)
    if changed_proposal is not None:
        prop["title"] = changed_proposal
    draft = {"sources": sources, "proposal": prop, "title": title, "description": "Human scope"}
    reviewed = handoff.prepare(draft)
    cp = {"format": c.CHECKPOINT, "sources": [json.dumps(s, ensure_ascii=False, indent=2)],
          "max_bytes": max_bytes, "packet_sha256": reviewed["lineage"]["packet_sha256"],
          "draft": {"proposal": json.dumps(prop), "title": title, "description": "Human scope",
                    "preview_sha256": reviewed["preview_sha256"]}}
    return {"candidate_id": key, "department_label": department,
            "checkpoint_json": json.dumps(cp, ensure_ascii=False, indent=2)+"\n"}


def sample():
    a = item()
    b = item("exception", "Finance", observed="Different observed detail", duration=1.0, changed_proposal="Exception proposal")
    d = item("unrelated", "IT", eid="c", event="d", observed="Third private example", changed_proposal="Different process")
    dup = {**a, "candidate_id": "duplicate", "department_label": "Another label"}
    return [a, b, d, dup]


def assess(cases=("100", "100"), minutes=("60", "60"), capacity=("100", "100"),
           operating=("100", "100"), cost=("1000", "1000"), share=("1", "1"),
           risk="low", feasibility="plausible", deps=None):
    vals = {"cases_per_month": cases, "eligible_share": share,
            "net_human_minutes_saved_per_eligible_case": minutes,
            "human_capacity_value_per_hour": capacity,
            "incremental_operating_cost_per_month": operating,
            "one_time_implementation_cost": cost}
    return {"ranges": {k: list(v) if v is not None else None for k, v in vals.items()},
            "feasibility": feasibility, "risk": risk, "depends_on_candidate_ids": deps or [],
            "basis_note": "Human declared scope and uncertainty"}


def work(items, assessments=None):
    inv = c.inventory(items, True)
    plan = c.worklist(items, inv["inventory_sha256"], "SEK", True)
    plan["confirm_human_reviewed_assumptions"] = True
    for row in plan["candidates"]:
        row["assessment"] = (assessments or {}).get(row["candidate_id"])
    return inv, plan


def check_pin(v, field):
    assert contract._digest({k: x for k, x in v.items() if k != field}) == v[field]


def test_cross_packet_inventory_preserves_duplicate_and_reported_overlap_without_raw_payloads():
    items = sample()
    inv = c.inventory(items, True)
    assert inv["candidate_count"] == 4
    assert inv["distinct_candidate_count"] == 3
    assert inv["exact_duplicate_count"] == 1
    assert inv["distinct_packet_count"] == 3
    assert inv["declared_department_count"] == 4
    assert inv["retained_selected_event_occurrence_count"] == 4
    assert inv["candidate_rows"][3]["duplicate_of_candidate_id"] == "routine"
    assert inv["candidate_rows"][3]["status"] == "exact_packet_proposal_duplicate"
    assert inv["candidate_rows"][0]["selected_run_occurrence_count"] == 1
    assert inv["candidate_rows"][0]["coverage_gap_counts"] == {
        "source_limit_reached": 0, "truncated_execution": 1, "empty_execution": 0, "unverified_membership": 1}
    pair = inv["pairwise_reference_overlap"][0]
    assert pair["left_candidate_id"] == "routine"
    assert pair["right_candidate_id"] == "exception"
    assert pair["same_exact_packet"] is False
    assert pair["shared_reported_execution_reference_count"] == 1
    assert pair["shared_reported_event_reference_pair_count"] == 1
    assert pair["shared_cited_reported_reference_pair_count"] == 1
    assert pair["different_selected_payload_set_reference_pair_count"] == 1
    assert pair["same_selected_payload_set_reference_pair_count"] == 0
    unrelated = inv["pairwise_reference_overlap"][1]
    assert unrelated["shared_reported_event_reference_pair_count"] == 0
    assert unrelated["absence_of_shared_reference_not_independence"] is True
    duplicate = inv["pairwise_reference_overlap"][2]
    assert duplicate["same_exact_packet"] is True
    assert duplicate["shared_canonical_source_digest_count"] == 1
    assert duplicate["same_selected_payload_set_reference_pair_count"] == 1
    assert "Original private observed example" not in json.dumps(inv)
    assert "Different observed detail" not in json.dumps(inv)
    assert "checkpoint_json" not in json.dumps(inv)
    assert all(inv[k] is False for k in c.FLAGS)
    check_pin(inv, "inventory_sha256")


def test_same_packet_different_proposal_remains_distinct():
    a, b = item(), item("different", changed_proposal="New proposal on same evidence")
    inv = c.inventory([a, b], True)
    assert inv["distinct_packet_count"] == 1
    assert inv["distinct_candidate_count"] == 2
    assert inv["pairwise_reference_overlap"][0]["same_exact_packet"] is True


@pytest.mark.parametrize("mutation", ["bad_id", "empty_department", "duplicate_key", "duplicate_id", "extra_field",
    "wrong_packet", "wrong_preview", "missing_draft", "wrong_format", "changed_source", "changed_proposal",
    "invalid_budget", "invalid_sources", "wrong_proposal_packet"])
def test_bad_original_checkpoints_refused(mutation):
    a = item()
    cp = json.loads(a["checkpoint_json"])
    if mutation == "bad_id":
        a["candidate_id"] = "bad id"
    elif mutation == "empty_department":
        a["department_label"] = " "
    elif mutation == "extra_field":
        a["execution_authorized"] = True
    elif mutation == "wrong_packet":
        cp["packet_sha256"] = p("0")
    elif mutation == "wrong_preview":
        cp["draft"]["preview_sha256"] = p("0")
    elif mutation == "missing_draft":
        cp["draft"] = None
    elif mutation == "wrong_format":
        cp["format"] = "unsupported"
    elif mutation == "changed_source":
        cp["sources"][0] = cp["sources"][0].replace("Original private observed example", "Changed original")
    elif mutation == "changed_proposal":
        cp["draft"]["proposal"] = cp["draft"]["proposal"].replace("Customer follow-up", "Changed proposal")
    elif mutation == "invalid_budget":
        cp["max_bytes"] = 1024
    elif mutation == "invalid_sources":
        cp["sources"] = [{}]
    elif mutation == "wrong_proposal_packet":
        prop = json.loads(cp["draft"]["proposal"])
        prop["packet_sha256"] = p("0")
        cp["draft"]["proposal"] = json.dumps(prop)
    a["checkpoint_json"] = '{"format":"a","format":"b"}' if mutation == "duplicate_key" else json.dumps(cp)
    with pytest.raises(ValueError):
        c.inventory([a, a] if mutation == "duplicate_id" else [a], True)


def test_inventory_pin_includes_exact_raw_checkpoint_bytes_and_order():
    items = sample()
    inv = c.inventory(items, True)
    changed = copy.deepcopy(items)
    changed[0]["checkpoint_json"] = changed[0]["checkpoint_json"].strip()
    assert c.inventory(changed, True)["inventory_sha256"] != inv["inventory_sha256"]
    assert c.inventory(list(reversed(items)), True)["inventory_sha256"] != inv["inventory_sha256"]
    with pytest.raises(ValueError):
        c.worklist(changed, inv["inventory_sha256"], "SEK", True)
    with pytest.raises(ValueError):
        c.inventory(items, False)
    with pytest.raises(ValueError):
        c.worklist(items, inv["inventory_sha256"], "sek", True)


def test_exact_interval_comparison_unknowns_risk_and_duplicate_not_ranked():
    items = sample()
    inv, plan = work(items, {"routine": assess(), "exception": assess(cases=("10", "20"), risk="medium"),
                             "unrelated": assess(cases=None)})
    v = c.compare(items, inv["inventory_sha256"], plan, True)
    rows = {r["candidate_id"]: r for r in v["candidate_rows"]}
    a = rows["routine"]["assessment"]
    assert a["modeled_net_human_hours_per_month"] == {"low": "100", "high": "100"}
    assert a["modeled_capacity_value_less_operating_cost_per_month"] == {"low": "9900", "high": "9900"}
    assert a["modeled_first_year_capacity_value_less_incremental_costs"] == {"low": "117800", "high": "117800"}
    assert rows["unrelated"]["comparison_eligibility"] == "incomplete_assumption_ranges"
    assert rows["unrelated"]["assessment"]["modeled_net_human_hours_per_month"] is None
    assert rows["duplicate"]["comparison_eligibility"] == "exact_duplicate_not_assessed"
    assert rows["duplicate"]["assessment"] is None
    assert v["comparison_eligible_count"] == 2
    assert v["strict_interval_dominance_pairs"] == [{"dominant_candidate_id": "routine", "other_candidate_id": "exception"}]
    assert v["nondominated_candidate_ids"] == ["routine"]
    assert v["combined_portfolio_capacity_or_savings"] is None
    assert v["realized_savings_verified"] is False
    assert all(v[k] is False for k in c.FLAGS)
    check_pin(v, "comparison_sha256")


def test_interval_overlap_and_risk_tradeoff_never_forces_order():
    items = sample()[:3]
    inv, plan = work(items, {"routine": assess(cases=("10", "100"), risk="medium"),
        "exception": assess(cases=("50", "200"), risk="low"),
        "unrelated": assess(cases=("1000", "1000"), risk="high")})
    v = c.compare(items, inv["inventory_sha256"], plan, True)
    assert v["strict_interval_dominance_pairs"] == []
    assert v["nondominated_candidate_ids"] == ["routine", "exception", "unrelated"]


def test_prerequisite_pairs_not_ranked_as_substitutes_and_transitive_unknowns_preserved():
    items = sample()[:3]
    inv, plan = work(items, {"routine": assess(cases=("1000", "1000"), deps=["exception"]),
        "exception": assess(cases=("10", "10"), deps=["unrelated"]), "unrelated": assess(cases=("1", "1"))})
    v = c.compare(items, inv["inventory_sha256"], plan, True)
    assert v["candidate_rows"][0]["declared_transitive_dependency_candidate_ids"] == ["exception", "unrelated"]
    assert v["strict_interval_dominance_pairs"] == []
    plan["candidates"][2]["assessment"] = None
    v = c.compare(items, inv["inventory_sha256"], plan, True)
    assert [r["comparison_eligibility"] for r in v["candidate_rows"]] == [
        "dependency_not_assessed_plausible", "dependency_not_assessed_plausible", "unassessed"]


@pytest.mark.parametrize("mutation", ["cycle", "self_dependency", "unknown_dependency", "duplicate_dependency",
    "unknown_candidate", "duplicate_candidate", "missing_candidate", "wrong_proposal", "wrong_pin", "currency",
    "no_confirmation", "extra_field", "bad_range", "reversed_range", "float_range", "bad_risk", "bad_feasibility", "empty_note"])
def test_exact_scenario_worklist_refuses_bad_declarations(mutation):
    items = sample()
    inv, plan = work(items, {k: assess() for k in ("routine", "exception", "unrelated")})
    a = plan["candidates"][0]
    if mutation == "cycle":
        a["assessment"]["depends_on_candidate_ids"] = ["exception"]
        plan["candidates"][1]["assessment"]["depends_on_candidate_ids"] = ["routine"]
    elif mutation == "self_dependency":
        a["assessment"]["depends_on_candidate_ids"] = ["routine"]
    elif mutation == "unknown_dependency":
        a["assessment"]["depends_on_candidate_ids"] = ["not-in-scope"]
    elif mutation == "duplicate_dependency":
        a["assessment"]["depends_on_candidate_ids"] = ["exception", "exception"]
    elif mutation == "unknown_candidate":
        a["candidate_id"] = "unknown"
    elif mutation == "duplicate_candidate":
        plan["candidates"][1] = copy.deepcopy(a)
    elif mutation == "missing_candidate":
        plan["candidates"].pop()
    elif mutation == "wrong_proposal":
        a["proposal_sha256"] = p("0")
    elif mutation == "wrong_pin":
        plan["inventory_sha256"] = p("0")
    elif mutation == "currency":
        plan["currency"] = "sek"
    elif mutation == "no_confirmation":
        plan["confirm_human_reviewed_assumptions"] = False
    elif mutation == "extra_field":
        a["assessment"]["approval"] = True
    elif mutation == "bad_range":
        a["assessment"]["ranges"]["eligible_share"] = ["0", "2"]
    elif mutation == "reversed_range":
        a["assessment"]["ranges"]["cases_per_month"] = ["20", "10"]
    elif mutation == "float_range":
        a["assessment"]["ranges"]["cases_per_month"] = [10.0, 20.0]
    elif mutation == "bad_risk":
        a["assessment"]["risk"] = "verified"
    elif mutation == "bad_feasibility":
        a["assessment"]["feasibility"] = "approved"
    else:
        a["assessment"]["basis_note"] = ""
    with pytest.raises(ValueError):
        c.compare(items, inv["inventory_sha256"], plan, True)


def test_negative_minutes_preserved_and_normalized_candidate_order():
    items = sample()
    inv, plan = work(items, {"routine": assess(cases=("1", "2"), minutes=("-5", "7"), share=("0.5", "1"),
                                               capacity=("1", "2"), operating=("0", "3"), cost=("0", "1"))})
    v = c.compare(items, inv["inventory_sha256"], plan, True)
    a = v["candidate_rows"][0]["assessment"]
    assert a["modeled_net_human_hours_per_month"] == {"low": "-1/6", "high": "7/30"}
    assert a["modeled_capacity_value_per_month"] == {"low": "-1/3", "high": "7/15"}
    assert a["modeled_first_year_capacity_value_less_incremental_costs"] == {"low": "-41", "high": "28/5"}
    plan["candidates"].reverse()
    assert c.compare(items, inv["inventory_sha256"], plan, True) == v


def saved(item, key="1", *, state="idea", changed_preview=False):
    _, _, ordinary, _ = c.candidate_checkpoint(item["checkpoint_json"])
    lin = {**ordinary["lineage"], "preview_sha256": p("f") if changed_preview else ordinary["preview_sha256"]}
    return {"idea_id": "idea_"+key*16, "revision": 1, "state": state,
            "source": ordinary["idea"]["source"], "ai_proposal_handoff": lin,
            "planning": {"budget": None, "depends_on": []}, "assessment": None}


def test_current_saved_portfolio_lineage_not_manual_text_or_duplicate():
    items = sample()
    inv = c.inventory(items, True)
    a = saved(items[0], changed_preview=True)
    b = saved(items[1], key="2")
    manual = {"idea_id": "idea_"+"3"*16, "revision": 1, "state": "idea", "source": saved(items[2])["source"]}
    v = c.reconcile(items, inv["inventory_sha256"], [a, b, manual], True)
    assert v["matched_count"] == 2
    assert [r["mapping_status"] for r in v["candidate_rows"]] == ["matched", "matched", "not_recorded", "exact_duplicate_not_matched_independently"]
    assert v["candidate_rows"][0]["saved_idea"]["saved_preview_matches_retained_checkpoint"] is False
    assert v["candidate_rows"][1]["saved_idea"]["saved_preview_matches_retained_checkpoint"] is True
    assert v["candidate_rows"][3]["saved_idea"] is None
    assert v["portfolio_written"] is False
    check_pin(v, "reconciliation_sha256")
    changed = copy.deepcopy(b)
    changed["ai_proposal_handoff"]["execution_authorized"] = True
    assert c.reconcile(items, inv["inventory_sha256"], [a, changed], True)["candidate_rows"][1]["mapping_status"] == "lineage_conflict"
    ambiguous = saved(items[0], key="4")
    assert c.reconcile(items, inv["inventory_sha256"], [a, ambiguous], True)["candidate_rows"][0]["mapping_status"] == "ambiguous_saved_lineage"


def test_select_exact_candidate_returns_original_draft_and_no_approval():
    items = sample()
    inv = c.inventory(items, True)
    receipt, cp, preview = c.select(items, inv["inventory_sha256"], "exception", True)
    assert cp == json.loads(items[1]["checkpoint_json"])
    assert preview["packet_sha256"] == cp["packet_sha256"] == receipt["packet_sha256"]
    assert receipt["ordinary_preview_sha256"] == cp["draft"]["preview_sha256"]
    assert receipt["ordinary_review_required_again"] is True
    assert receipt["approval_restored"] is False
    assert receipt["no_new_idea_created"] is True
    assert all(receipt[k] is False for k in c.FLAGS)
    check_pin(receipt, "selection_sha256")
    for args in [(inv["inventory_sha256"], "duplicate", True), (p("0"), "exception", True),
                 (inv["inventory_sha256"], "unknown", True), (inv["inventory_sha256"], "exception", False)]:
        with pytest.raises(ValueError):
            c.select(items, *args)
