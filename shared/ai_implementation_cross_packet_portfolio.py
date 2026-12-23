"""Cross-packet implementation intake, scenario comparison and exact selection.

A company discovers different workflows from separately scoped selected work.
This bridge reuses ordinary structural review and saved pipeline lineage; it
does not semantically cluster, infer policy or produce an automatic portfolio
total. It compares exact declared scenario intervals across independent
packets without treating repeated source references as unique business cases.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
import json
import re

from . import ai_implementation_review as contract
from . import ai_implementation_packet as packets
from . import ai_opportunity_handoff as handoff
from . import ai_implementation_batch as batch
from . import ai_implementation_planning as planning
from . import ai_implementation_portfolio_link as link

INVENTORY = "openworkgraph.implementation-cross-packet-inventory.v1"
WORKLIST = "openworkgraph.implementation-cross-packet-worklist.v1"
COMPARISON = "openworkgraph.implementation-cross-packet-comparison.v1"
RECONCILIATION = "openworkgraph.implementation-cross-packet-reconciliation.v1"
SELECTION = "openworkgraph.implementation-cross-packet-selection.v1"
CHECKPOINT = "openworkgraph.ai-implementation-checkpoint.v1"
MAX_CANDIDATES = 16
MAX_CHECKPOINT_BYTES = 6 * 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_ARTIFACT_BYTES = 4 * 1024 * 1024
MAX_PLAN_BYTES = 256 * 1024
MAX_SELECTED_EVENTS = 12000
BUDGETS = (131072, 524288, 2097152, 8388608)
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
HEX = re.compile(r"[a-f0-9]{64}\Z")
ITEM_FIELDS = {"candidate_id", "department_label", "checkpoint_json"}
PLAN_FIELDS = {"format", "inventory_sha256", "currency", "confirm_human_reviewed_assumptions", "candidates"}
ASSESSMENT_FIELDS = {"ranges", "feasibility", "risk", "depends_on_candidate_ids", "basis_note"}
FLAGS = {
    "semantic_correctness_verified": False, "source_authenticity_verified": False,
    "representative_coverage_verified": False, "actual_business_case_identity_verified": False,
    "actual_workload_independence_verified": False, "actual_cost_verified": False,
    "realized_savings_verified": False, "feasibility_verified": False,
    "risk_verified": False, "execution_authorized": False, "deployment_verified": False,
    "company_approval_granted": False, "portfolio_written": False, "knowledge_written": False,
    "external_model_invoked": False, "external_sharing_authorized": False,
}
METRICS = (
    "modeled_net_human_hours_per_month",
    "modeled_capacity_value_per_month",
    "modeled_capacity_value_less_operating_cost_per_month",
    "modeled_first_year_capacity_value_less_incremental_costs",
)
RISK_ORDER = {"low": 0, "medium": 1, "high": 2}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(value, fields, label):
    require(isinstance(value, dict) and set(value) == set(fields), f"Invalid exact {label} fields")


def bounded_text(value, label, maximum):
    require(isinstance(value, str) and 0 < len(value.strip()) <= maximum and len(value) <= maximum,
            f"Invalid {label}")
    require(not any((ord(c) < 32 and c not in "\n\t") or 0xD800 <= ord(c) <= 0xDFFF for c in value),
            f"Invalid {label} control character")
    return value


def ident(value):
    require(isinstance(value, str) and ID.fullmatch(value), "Invalid opaque candidate ID")
    return value


def pin(value):
    require(isinstance(value, str) and HEX.fullmatch(value), "Invalid independently retained digest")
    return value


def decode(raw, limit):
    require(isinstance(raw, str) and 0 < len(raw.encode("utf-8")) <= limit, "Invalid bounded original document")
    value = json.loads(raw, object_pairs_hook=contract._unique_object)
    contract._json(value)
    return value


def seal(format_name, body, field):
    result = {"format": format_name, **body}
    result[field] = contract._digest(result)
    require(len(contract._json(result)) <= MAX_ARTIFACT_BYTES, "Cross-packet artifact exceeds local budget")
    return result


def candidate_checkpoint(raw):
    """Replay the existing ordinary checkpoint contract, not a new review schema."""
    c = decode(raw, MAX_CHECKPOINT_BYTES)
    exact(c, {"format", "sources", "max_bytes", "packet_sha256", "draft"}, "ordinary workflow checkpoint")
    require(c["format"] == CHECKPOINT and type(c["max_bytes"]) is int and c["max_bytes"] in BUDGETS,
            "Select an ordinary reviewed workflow checkpoint")
    pin(c["packet_sha256"])
    require(isinstance(c["sources"], list) and 1 <= len(c["sources"]) <= contract.MAX_BUNDLES,
            "Select original ordered evidence sources")
    require(all(isinstance(x, str) for x in c["sources"]), "Select exact original source text")
    sources = [decode(s, MAX_TOTAL_BYTES) for s in c["sources"]]
    d = c["draft"]
    exact(d, {"proposal", "title", "description", "preview_sha256"}, "ordinary reviewed draft")
    pin(d["preview_sha256"])
    proposal = decode(d["proposal"], 1024 * 1024)
    draft = {"sources": sources, "proposal": proposal, "title": d["title"], "description": d["description"]}
    packet = contract.prepare(sources, max_bytes=c["max_bytes"])
    require(packet["event_count"] > 0 and packet["packet_sha256"] == c["packet_sha256"],
            "Original exact checkpoint packet changed or is empty")
    ordinary = handoff.prepare(draft)
    require(ordinary["preview_sha256"] == d["preview_sha256"] and
            ordinary["lineage"]["packet_sha256"] == c["packet_sha256"], "Original exact reviewed draft changed")
    return c, packet, ordinary, proposal


def evidence_membership(packet, proposal):
    """Map exact original scoped citations to reported reference pairs.

    The same reference pair or payload digest across bundles is a collision
    hint, not proof of shared business identity or observed membership.
    """
    refs = batch._citations(proposal)
    sources, runs, events, cited = set(), set(), defaultdict(set), defaultdict(set)
    for bundle in packet["bundles"]:
        sources.add(bundle["source_sha256"])
        for run in bundle["runs"]:
            eid = run["ref"].split("/", 1)[1]
            runs.add(eid)
            for event in run["events"]:
                key = (eid, event["ref"].rsplit("/", 1)[1])
                payload = contract._digest(event["untrusted_observed_data"])
                events[key].add(payload)
                if event["ref"] in refs:
                    cited[key].add(payload)
    return {"sources": sources, "runs": runs, "events": events, "cited": cited}


def pairwise(a, b):
    event_overlap = set(a["events"]) & set(b["events"])
    cited_overlap = set(a["cited"]) & set(b["cited"])
    same_event = sum(a["events"][k] == b["events"][k] for k in event_overlap)
    same_cited = sum(a["cited"][k] == b["cited"][k] for k in cited_overlap)
    return {
        "shared_canonical_source_digest_count": len(a["sources"] & b["sources"]),
        "shared_reported_execution_reference_count": len(a["runs"] & b["runs"]),
        "shared_reported_event_reference_pair_count": len(event_overlap),
        "same_selected_payload_set_reference_pair_count": same_event,
        "different_selected_payload_set_reference_pair_count": len(event_overlap) - same_event,
        "shared_cited_reported_reference_pair_count": len(cited_overlap),
        "same_cited_payload_set_reference_pair_count": same_cited,
        "different_cited_payload_set_reference_pair_count": len(cited_overlap) - same_cited,
        "absence_of_shared_reference_not_independence": True,
    }


def _inventory(items):
    require(isinstance(items, list) and 1 <= len(items) <= MAX_CANDIDATES,
            "Select one to sixteen reviewed workflow checkpoints")
    require(len(contract._json(items)) <= MAX_TOTAL_BYTES, "Original checkpoints exceed local encoded request budget")
    rows, retained, memberships, first = [], {}, {}, {}
    total_events = 0
    for item in items:
        exact(item, ITEM_FIELDS, "cross-packet intake row")
        key = ident(item["candidate_id"])
        require(key not in retained, "Duplicate candidate ID")
        label = bounded_text(item["department_label"], "declared department label", 120)
        raw = item["checkpoint_json"]
        c, packet, ordinary, proposal = candidate_checkpoint(raw)
        lin = ordinary["lineage"]
        duplicate_key = (lin["packet_sha256"], lin["proposal_sha256"])
        prior = first.get(duplicate_key)
        if prior is None:
            first[duplicate_key] = key
        retained[key] = (c, packet, ordinary, proposal)
        memberships[key] = evidence_membership(packet, proposal)
        total_events += packet["event_count"]
        require(total_events <= MAX_SELECTED_EVENTS, "Selected evidence occurrence population exceeds local bound")
        rows.append({
            "candidate_id": key, "department_label": label,
            "checkpoint_raw_sha256": sha256(raw.encode("utf-8")).hexdigest(),
            "checkpoint_utf8_bytes": len(raw.encode("utf-8")),
            "packet_sha256": lin["packet_sha256"], "proposal_sha256": lin["proposal_sha256"],
            "structural_review_sha256": lin["structural_review_sha256"],
            "ordinary_preview_sha256": ordinary["preview_sha256"],
            "human_entered_title": ordinary["idea"]["title"],
            "status": "distinct_structurally_reviewed" if prior is None else "exact_packet_proposal_duplicate",
            "duplicate_of_candidate_id": prior,
            "source_count": len(packet["bundles"]), "selected_event_occurrence_count": packet["event_count"],
            "distinct_scoped_cited_event_count": ordinary["review"]["cited_event_count"],
            "selected_run_occurrence_count": sum(len(b["runs"]) for b in packet["bundles"]),
            "uncited_run_occurrence_count": len(ordinary["review"]["runs_without_citations"]),
            "coverage_gap_counts": {k: sum(g["kind"] == k for g in packet["coverage_gaps"]) for k in
                ("source_limit_reached", "truncated_execution", "empty_execution", "unverified_membership")},
            "declared_execution_environments": ordinary["review"]["environments"],
            "unresolved_question_count": ordinary["review"]["unresolved_question_count"],
            "approval_requirement_count": len(proposal["approval_requirements"]),
        })
    comparisons = []
    for i, a in enumerate(rows):
        for b in rows[i+1:]:
            left, right = a["candidate_id"], b["candidate_id"]
            comparisons.append({"left_candidate_id": left, "right_candidate_id": right,
                                "same_exact_packet": a["packet_sha256"] == b["packet_sha256"],
                                **pairwise(memberships[left], memberships[right])})
    report = seal(INVENTORY, {
        "candidate_count": len(rows),
        "distinct_candidate_count": len(first),
        "exact_duplicate_count": len(rows) - len(first),
        "distinct_packet_count": len({r["packet_sha256"] for r in rows}),
        "declared_department_count": len({r["department_label"] for r in rows}),
        "retained_selected_event_occurrence_count": total_events,
        "candidate_rows": rows,
        "pairwise_reference_overlap": comparisons,
        "exact_duplicates_retained_not_semantic_deduplication": True,
        "source_occurrence_counts_not_unique_work": True,
        "department_labels_are_human_declarations": True,
        "original_checkpoint_payloads_not_attached": True,
        "raw_observed_payloads_included": False,
        "human_review_required": True, **FLAGS,
    }, "inventory_sha256")
    return report, retained


def inventory(items, confirmed):
    require(confirmed is True, "Explicit local cross-packet review required")
    return _inventory(items)[0]


def require_inventory(items, expected):
    pin(expected)
    result, retained = _inventory(items)
    require(result["inventory_sha256"] == expected, "Exact cross-packet candidate inventory changed")
    return result, retained


def worklist(items, expected, currency, confirmed):
    require(confirmed is True, "Explicit cross-packet planning worklist required")
    inv, _ = require_inventory(items, expected)
    require(isinstance(currency, str) and re.fullmatch(r"[A-Z]{3}", currency), "Specify a common currency")
    return {
        "format": WORKLIST, "inventory_sha256": expected, "currency": currency,
        "confirm_human_reviewed_assumptions": False,
        "candidates": [{"candidate_id": row["candidate_id"], "proposal_sha256": row["proposal_sha256"], "assessment": None}
                       for row in inv["candidate_rows"] if row["status"] == "distinct_structurally_reviewed"],
    }


def validate_plan(inv, spec):
    exact(spec, PLAN_FIELDS, "cross-packet planning worklist")
    require(len(contract._json(spec)) <= MAX_PLAN_BYTES and spec["format"] == WORKLIST and
            spec["inventory_sha256"] == inv["inventory_sha256"] and spec["confirm_human_reviewed_assumptions"] is True,
            "Review exact frozen candidates and explicit scenario assumptions")
    currency = spec["currency"]
    require(isinstance(currency, str) and re.fullmatch(r"[A-Z]{3}", currency), "Specify a common currency")
    allowed = [r for r in inv["candidate_rows"] if r["status"] == "distinct_structurally_reviewed"]
    keys = [r["candidate_id"] for r in allowed]
    by_id = {r["candidate_id"]: r for r in allowed}
    idx = {key: i for i, key in enumerate(keys)}
    require(isinstance(spec["candidates"], list) and len(spec["candidates"]) == len(keys),
            "Retain every distinct reviewed candidate, including unknown assessment")
    assessments, graph, normalized = {}, {}, {}
    for value in spec["candidates"]:
        exact(value, {"candidate_id", "proposal_sha256", "assessment"}, "cross-packet scenario candidate")
        key = ident(value["candidate_id"])
        require(key in by_id and key not in assessments and value["proposal_sha256"] == by_id[key]["proposal_sha256"],
                "Unknown, duplicate or stale scenario candidate")
        a = value["assessment"]
        if a is None:
            computed, deps = None, []
        else:
            exact(a, ASSESSMENT_FIELDS, "cross-packet reviewed assessment")
            bounded_text(a["basis_note"], "reviewed assumption basis", 2000)
            deps = a["depends_on_candidate_ids"]
            require(isinstance(deps, list) and len(deps) < MAX_CANDIDATES and
                    all(isinstance(d, str) and d in idx and d != key for d in deps) and len(set(deps)) == len(deps),
                    "Invalid candidate dependency")
            # Reuse the ordinary exact interval producer. Its item-index
            # representation is projected back to opaque cross-packet IDs.
            legacy = {k: v for k, v in a.items() if k != "depends_on_candidate_ids"}
            legacy["depends_on_item_indexes"] = [idx[d] for d in deps]
            computed, _ = planning._assessment(legacy, idx[key], set(idx.values()))
            computed["declared_assessment"] = a
        assessments[key] = computed
        graph[key] = deps
        normalized[key] = {"candidate_id": key, "proposal_sha256": value["proposal_sha256"], "assessment": a}
    active, done = set(), set()

    def visit(key):
        require(key not in active, "Declared cross-packet dependency cycle")
        if key in done:
            return
        active.add(key)
        for dep in graph[key]:
            visit(dep)
        active.remove(key)
        done.add(key)

    for key in keys:
        visit(key)
    return keys, assessments, graph, {**spec, "candidates": [normalized[k] for k in keys]}


def closure(graph, key):
    found = set()
    todo = list(graph[key])
    while todo:
        current = todo.pop()
        if current not in found:
            found.add(current)
            todo.extend(graph[current])
    return sorted(found)


def eligibility(assessment, deps, assessments):
    if assessment is None:
        return "unassessed"
    declared = assessment["declared_assessment"]
    if declared["feasibility"] != "plausible":
        return "feasibility_not_declared_plausible"
    if declared["risk"] not in RISK_ORDER:
        return "risk_unknown"
    if any(assessments[d] is None or assessments[d]["declared_assessment"]["feasibility"] != "plausible" for d in deps):
        return "dependency_not_assessed_plausible"
    if assessment["unknown_ranges"]:
        return "incomplete_assumption_ranges"
    return "comparable_assumption_scenario"


def interval(value):
    return Fraction(value["low"]), Fraction(value["high"])


def dominates(left, right):
    """Conservative interval dominance on explicit assumptions only.

    The entire left range must be no worse on net hours and first-year
    capacity value less incremental costs, and declared risk must be no
    worse. Equality in every dimension is not dominance. No weighting,
    expected-value probability, or recommendation to deploy is inferred.
    """
    a, b = left["assessment"], right["assessment"]
    if left["comparison_eligibility"] != "comparable_assumption_scenario" or right["comparison_eligibility"] != "comparable_assumption_scenario":
        return False
    a_hours = interval(a["modeled_net_human_hours_per_month"])
    b_hours = interval(b["modeled_net_human_hours_per_month"])
    a_value = interval(a["modeled_first_year_capacity_value_less_incremental_costs"])
    b_value = interval(b["modeled_first_year_capacity_value_less_incremental_costs"])
    a_risk = RISK_ORDER[a["declared_assessment"]["risk"]]
    b_risk = RISK_ORDER[b["declared_assessment"]["risk"]]
    return (a_hours[0] >= b_hours[1] and a_value[0] >= b_value[1] and a_risk <= b_risk and
            (a_hours[0] > b_hours[1] or a_value[0] > b_value[1] or a_risk < b_risk))


def compare(items, inventory_pin, spec, confirmed):
    require(confirmed is True, "Explicit cross-packet comparison required")
    inv, _ = require_inventory(items, inventory_pin)
    keys, assessments, graph, normalized = validate_plan(inv, spec)
    rows = []
    for original in inv["candidate_rows"]:
        key = original["candidate_id"]
        a = assessments.get(key)
        deps = closure(graph, key) if key in graph else []
        rows.append({
            "candidate_id": key, "proposal_sha256": original["proposal_sha256"],
            "packet_sha256": original["packet_sha256"], "status": original["status"],
            "duplicate_of_candidate_id": original["duplicate_of_candidate_id"],
            "assessment": a, "declared_direct_dependency_candidate_ids": graph.get(key, []),
            "declared_transitive_dependency_candidate_ids": deps,
            "comparison_eligibility": eligibility(a, deps, assessments) if key in graph else "exact_duplicate_not_assessed",
        })
    comparable = [r for r in rows if r["comparison_eligibility"] == "comparable_assumption_scenario"]
    relation = []
    dominated = defaultdict(list)
    for a in comparable:
        for b in comparable:
            if a is b:
                continue
            # A prerequisite and the dependent candidate are not treated as
            # substitutes. No standalone ordering is inferred for that pair.
            if b["candidate_id"] in a["declared_transitive_dependency_candidate_ids"] or a["candidate_id"] in b["declared_transitive_dependency_candidate_ids"]:
                continue
            if dominates(a, b):
                relation.append({"dominant_candidate_id": a["candidate_id"], "other_candidate_id": b["candidate_id"]})
                dominated[b["candidate_id"]].append(a["candidate_id"])
    for row in rows:
        key = row["candidate_id"]
        row["strict_interval_dominators"] = dominated[key]
        row["nondominated_among_comparable_scenarios"] = not dominated[key] if row in comparable else None
    return seal(COMPARISON, {
        "inventory_sha256": inventory_pin, "planning_input_sha256": contract._digest(normalized),
        "currency": normalized["currency"], "candidate_count": len(rows), "distinct_candidate_count": len(keys),
        "assessed_count": sum(x is not None for x in assessments.values()),
        "comparison_eligible_count": len(comparable),
        "eligibility_counts": dict(sorted(Counter(r["comparison_eligibility"] for r in rows).items())),
        "candidate_rows": rows, "strict_interval_dominance_pairs": relation,
        "nondominated_candidate_ids": [r["candidate_id"] for r in comparable if not dominated[r["candidate_id"]]],
        "pairwise_reference_overlap": inv["pairwise_reference_overlap"],
        "combined_portfolio_capacity_or_savings": None,
        "combined_portfolio_reason": "Cross-candidate workload overlap, shared costs, implementation resources and dependencies are not resolved.",
        "comparison_is_conditional_on_human_assumptions": True,
        "risk_is_declared_not_measured": True,
        "released_capacity_is_not_cash_savings": True,
        "no_deployment_recommendation": True,
        "human_review_required": True, **FLAGS,
    }, "comparison_sha256")


def reconcile(items, inventory_pin, ideas, confirmed):
    require(confirmed is True, "Explicit current saved portfolio reconciliation required")
    inv, retained = require_inventory(items, inventory_pin)
    saved = link.inventory(ideas)
    relevant = [x for x in saved if x["lineage"].get("packet_sha256") in {r["packet_sha256"] for r in inv["candidate_rows"]}]
    by_lineage = defaultdict(list)
    for row in relevant:
        by_lineage[(row["lineage"].get("packet_sha256"), row["lineage"].get("proposal_sha256"))].append(row)
    result = []
    for candidate in inv["candidate_rows"]:
        key = candidate["candidate_id"]
        matches = by_lineage[(candidate["packet_sha256"], candidate["proposal_sha256"])]
        ordinary = retained[key][2]
        saved_row = None
        if candidate["status"] != "distinct_structurally_reviewed":
            status = "exact_duplicate_not_matched_independently"
        elif not matches:
            status = "not_recorded"
        elif len(matches) != 1:
            status = "ambiguous_saved_lineage"
        else:
            match = matches[0]
            lin = match["lineage"]
            valid = (lin.get("format") == handoff.FORMAT and lin.get("structural_review_sha256") == candidate["structural_review_sha256"] and
                     lin.get("structural_review_only") is True and all(lin.get(k) is False for k in
                     ("semantic_correctness_verified", "source_authenticity_verified", "execution_authorized")) and
                     isinstance(lin.get("preview_sha256"), str) and HEX.fullmatch(lin["preview_sha256"]) and
                     match["source"] == ordinary["idea"]["source"])
            status = "matched" if valid else "lineage_conflict"
            if valid:
                saved_row = {k: match[k] for k in ("idea_id", "revision", "state", "budget", "depends_on", "has_assessment")}
                saved_row["saved_preview_matches_retained_checkpoint"] = lin["preview_sha256"] == ordinary["preview_sha256"]
        result.append({"candidate_id": key, "packet_sha256": candidate["packet_sha256"], "proposal_sha256": candidate["proposal_sha256"],
                       "mapping_status": status, "saved_idea": saved_row, "matching_saved_lineage_count": len(matches)})
    return seal(RECONCILIATION, {
        "inventory_sha256": inventory_pin, "portfolio_lineage_snapshot_sha256": contract._digest(relevant),
        "candidate_count": len(result), "matched_count": sum(r["mapping_status"] == "matched" for r in result),
        "mapping_status_counts": dict(sorted(Counter(r["mapping_status"] for r in result).items())),
        "candidate_rows": result, "live_portfolio_snapshot_not_future_state": True,
        "no_new_idea_created": True, "human_review_required": True, **FLAGS,
    }, "reconciliation_sha256")


def select(items, inventory_pin, candidate_id, confirmed):
    require(confirmed is True, "Explicit ordinary candidate editor selection required")
    inv, retained = require_inventory(items, inventory_pin)
    key = ident(candidate_id)
    row = next((r for r in inv["candidate_rows"] if r["candidate_id"] == key), None)
    require(row is not None and row["status"] == "distinct_structurally_reviewed", "Select a distinct reviewed candidate")
    c, packet, ordinary, _ = retained[key]
    preview = packets.preview([decode(s, MAX_TOTAL_BYTES) for s in c["sources"]], c["max_bytes"])
    require(preview["packet_sha256"] == packet["packet_sha256"], "Original candidate packet changed")
    receipt = seal(SELECTION, {
        "inventory_sha256": inventory_pin, "candidate_id": key,
        "checkpoint_raw_sha256": row["checkpoint_raw_sha256"],
        "packet_sha256": row["packet_sha256"], "proposal_sha256": row["proposal_sha256"],
        "ordinary_preview_sha256": row["ordinary_preview_sha256"],
        "ordinary_review_required_again": True, "approval_restored": False,
        "no_new_idea_created": True, "human_review_required": True, **FLAGS,
    }, "selection_sha256")
    return receipt, c, preview
