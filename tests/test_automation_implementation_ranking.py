"""Implementation ranking keeps deterministic values, assumptions, evidence and AI content apart (#1663)."""
import pytest

from server import automation_pipeline as pipeline
from shared.external_ai_proposal import digest
from test_external_ai_proposal import evidence, proposal


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)


def _assess(idea, ease, cases, minutes=30, **extra):
    return pipeline.assess(idea["idea_id"], {
        "ease": {q: ease for q in pipeline.EASE_QUESTIONS}, "cases_per_month": cases,
        "minutes_per_case": minutes, "eligible_share": 1, "expected_revision": idea["revision"], **extra})


def test_ranking_orders_by_weighted_hours_and_separates_provenance():
    b = evidence()
    ai = pipeline.create_from_proposal({"title": "AI idea", "evidence": b, "evidence_sha256": digest(b),
                                        "proposal": proposal(b)})
    ai = _assess(ai, 5, 100)                       # 50 h, ease 100 -> 50
    manual = _assess(pipeline.create({"title": "Manual"}), 3, 400)  # 200 h, ease 50 -> 100
    manual = pipeline.plan(manual["idea_id"], {"owner": "Ana", "team": "Finance", "expected_revision": manual["revision"],
                                               "budget": {"amount": 1000, "currency": "EUR"}})
    pipeline.create({"title": "Unassessed"})
    gone = pipeline.create({"title": "Rejected"})
    pipeline.transition(gone["idea_id"], {"to": "rejected", "expected_revision": 1})

    out = pipeline.implementation_ranking()
    assert [r["title"] for r in out["ideas"]] == ["Manual", "AI idea", "Unassessed"]
    assert [r["rank"] for r in out["ideas"]] == [1, 2, 3]
    top, second, last = out["ideas"]
    assert top["deterministic"]["priority_hours_ease_weighted"] == 100
    assert top["entered_assumptions"]["budget"]["currency"] == "EUR"
    assert top["ai_authored"] is None and "not linked to observed evidence" in top["unknowns"]
    assert second["ai_authored"]["semantic_claims_verified"] is False
    assert second["observed_evidence"]["evidence_sha256"] == digest(b)
    assert "no owner" in second["unknowns"] and "no cost estimate or budget entered" in second["unknowns"]
    assert last["deterministic"]["priority_hours_ease_weighted"] is None and last["entered_assumptions"] is None
    assert out["savings_claimed"] is False and out["approval_authorizes_execution"] is False

    assert [r["title"] for r in pipeline.implementation_ranking("Finance")["ideas"]] == ["Manual"]


def test_budget_without_assessment_and_unfinished_dependency_are_reported():
    dep = pipeline.create({"title": "Dependency"})
    idea = pipeline.create({"title": "Blocked"})
    idea = pipeline.plan(idea["idea_id"], {"depends_on": [dep["idea_id"]], "expected_revision": 1,
                                           "budget": {"amount": 5, "currency": "USD"}})
    row = next(r for r in pipeline.implementation_ranking()["ideas"] if r["title"] == "Blocked")
    assert row["entered_assumptions"] == {"budget": {"amount": 5, "currency": "USD", "basis": "estimate"}}
    assert row["deterministic"]["unfinished_dependencies"] == [dep["idea_id"]]
    assert "waiting on 1 unfinished dependency" in row["unknowns"]


def test_ranking_route_requires_dashboard():
    from fastapi.testclient import TestClient
    from server.secure_app import app
    from server import local_auth
    with TestClient(app) as client:
        assert client.get("/v1/automation-pipeline/ranking").status_code in (401, 403)
        h = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
        ok = client.get("/v1/automation-pipeline/ranking", headers=h)
        assert ok.status_code == 200 and ok.json()["format"] == "openworkgraph.implementation-ranking.v1"
        assert client.get("/v1/automation-pipeline/ranking", params={"team": "x" * 81}, headers=h).status_code == 400


def test_ranking_csv_keeps_column_groups_and_guards_formulas():
    import csv, io
    b = evidence()
    ai = pipeline.create_from_proposal({"title": "=HYPERLINK(1)", "evidence": b, "evidence_sha256": digest(b),
                                        "proposal": proposal(b)})
    _assess(ai, 5, 100)
    rows = list(csv.DictReader(io.StringIO(pipeline.export_ranking_csv())))
    assert len(rows) == 1 and rows[0]["title"] == "'=HYPERLINK(1)" and rows[0]["rank"] == "1"
    assert rows[0]["calculated_priority_hours_ease_weighted"] == "50.0"
    assert rows[0]["observed_evidence_sha256"] == digest(b) and rows[0]["ai_claims_verified"] == "false"
    assert rows[0]["shadow_cases"] == "" and "no owner" in rows[0]["unknowns"]


def test_ranking_csv_route_requires_dashboard():
    from fastapi.testclient import TestClient
    from server.secure_app import app
    from server import local_auth
    with TestClient(app) as client:
        assert client.get("/v1/automation-pipeline/ranking.csv").status_code in (401, 403)
        h = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
        ok = client.get("/v1/automation-pipeline/ranking.csv", headers=h)
        assert ok.status_code == 200 and ok.text.startswith("rank,idea_id,")
        assert "attachment" in ok.headers["content-disposition"]


def test_cost_range_value_and_payback_come_only_from_entered_assumptions():
    idea = _assess(pipeline.create({"title": "Invoices"}), 5, 120)  # 60 modeled hours / month
    idea = pipeline.plan(idea["idea_id"], {
        "expected_revision": idea["revision"], "hourly_cost": {"amount": 50, "currency": "EUR"},
        "budget": {"amount": 6000, "amount_high": 12000, "currency": "EUR"}})
    row = pipeline.implementation_ranking()["ideas"][0]
    d = row["deterministic"]
    assert d["cost_range"] == {"low": 6000, "high": 12000, "currency": "EUR", "basis": "estimate"}
    assert d["modeled_monthly_value"] == {"amount": 3000.0, "currency": "EUR"}
    assert d["payback_months_range"] == {"low": 2.0, "high": 4.0}
    assert row["entered_assumptions"]["hourly_cost"] == {"amount": 50, "currency": "EUR"}
    assert not any("hourly cost" in u or "payback" in u for u in row["unknowns"])

    csv_text = pipeline.export_ranking_csv()
    header, line = csv_text.splitlines()[:2]
    cells = dict(zip(header.split(","), line.split(",")))
    assert cells["assumed_budget_amount_high"] == "12000" and cells["calculated_payback_months_high"] == "4.0"


def test_currency_mismatch_and_missing_hourly_cost_are_unknowns_not_conversions():
    a = _assess(pipeline.create({"title": "Mismatch"}), 5, 120)
    pipeline.plan(a["idea_id"], {"expected_revision": a["revision"], "hourly_cost": {"amount": 50, "currency": "USD"},
                                 "budget": {"amount": 100, "currency": "EUR"}})
    b = _assess(pipeline.create({"title": "No rate"}), 5, 60)
    rows = {r["title"]: r for r in pipeline.implementation_ranking()["ideas"]}
    assert "payback_months_range" not in rows["Mismatch"]["deterministic"]
    assert any("currencies are not converted" in u for u in rows["Mismatch"]["unknowns"])
    assert "modeled_monthly_value" not in rows["No rate"]["deterministic"]
    assert any(u.startswith("no hourly cost entered") for u in rows["No rate"]["unknowns"])


def test_inverted_cost_range_is_refused():
    idea = pipeline.create({"title": "Bad range"})
    with pytest.raises(pipeline.PipelineError):
        pipeline.plan(idea["idea_id"], {"expected_revision": 1,
                                        "budget": {"amount": 10, "amount_high": 5, "currency": "EUR"}})


def _windowed(bundle, windows, agent=()):
    for run, (since, until) in zip(bundle["canonical_evidence"], windows):
        run["trace_lookup"] = {"tool": "get_workflow_trace", "since": since, "until": until}
        run["event_membership_basis"] = ("native_agent_run" if run["execution_id"] in agent
                                         else "inferred_time_and_session_window")
    return bundle


def test_observed_human_baseline_is_compared_with_the_assumed_case_time():
    b = _windowed(evidence(), [("2026-11-02T09:00:00Z", "2026-11-02T09:10:00Z"),
                               ("2026-11-02T10:00:00Z", "2026-11-02T10:20:00Z")])
    idea = pipeline.create_from_proposal({"title": "AI idea", "evidence": b, "evidence_sha256": digest(b),
                                          "proposal": proposal(b)})
    baseline = idea["proposal_review"]["observed_human_baseline"]
    assert baseline["human_run_count"] == 2 and baseline["median_minutes_per_run"] == 15.0
    assert baseline["measured_case_time"] is False
    idea = _assess(idea, 5, 100, minutes=60)  # 4x the observed median
    row = pipeline.implementation_ranking()["ideas"][0]
    assert row["observed_evidence"]["human_baseline"]["min_minutes"] == 10.0
    assert any("differs from the observed median of 15.0 min" in u for u in row["unknowns"])


def test_agent_runs_and_unusable_windows_give_no_baseline():
    b = _windowed(evidence(), [("2026-11-02T09:00:00Z", "2026-11-02T09:10:00Z"),
                               ("2026-11-02T10:20:00Z", "2026-11-02T10:00:00Z")], agent={"run-a"})
    idea = pipeline.create_from_proposal({"title": "AI idea", "evidence": b, "evidence_sha256": digest(b),
                                          "proposal": proposal(b)})
    assert "observed_human_baseline" not in idea["proposal_review"]
    idea = _assess(idea, 5, 100, minutes=60)
    assert not any("observed median" in u for u in pipeline.implementation_ranking()["ideas"][0]["unknowns"])


def test_alternative_orders_by_payback_and_value_without_converting_currencies():
    def planned(title, cases, hourly, budget, currency="EUR"):
        idea = _assess(pipeline.create({"title": title}), 5, cases)
        return pipeline.plan(idea["idea_id"], {"expected_revision": idea["revision"],
                                               "hourly_cost": {"amount": hourly, "currency": currency},
                                               "budget": {"amount": budget, "currency": currency}})
    planned("Big but slow payback", 400, 50, 100000)   # 200 h -> 10000/month, 10 months
    planned("Small quick payback", 60, 50, 1500)       # 30 h -> 1500/month, 1 month
    planned("Dollars", 120, 40, 100, currency="USD")   # 60 h -> 2400 USD/month
    pipeline.create({"title": "Unplanned"})
    titles = lambda order: [r["title"] for r in pipeline.implementation_ranking(order=order)["ideas"]]
    assert titles("weighted_hours")[0] == "Big but slow payback"
    assert titles("payback")[:2] == ["Dollars", "Small quick payback"] and titles("payback")[-1] == "Unplanned"
    # Values are grouped by currency, never compared across currencies.
    assert titles("modeled_value") == ["Big but slow payback", "Small quick payback", "Dollars", "Unplanned"]
    out = pipeline.implementation_ranking(order="payback")
    assert out["order"] == "payback" and "ascending" in out["ordering"]
    with pytest.raises(pipeline.PipelineError):
        pipeline.implementation_ranking(order="savings")
    assert pipeline.export_ranking_csv(order="payback").splitlines()[1].split(",")[2] == "Dollars"


def test_reviewer_entered_risks_are_assumptions_and_unmitigated_high_impact_is_unknown():
    idea = pipeline.create({"title": "Risky"})
    risks = [{"description": " Wrong refund amount ", "likelihood": "medium", "impact": "high"},
             {"description": "Slow vendor API", "likelihood": "high", "impact": "low", "mitigation": "Retry queue"}]
    planned = pipeline.plan(idea["idea_id"], {"expected_revision": idea["revision"], "risks": risks})
    assert planned["planning"]["risks"][0] == {"description": "Wrong refund amount", "likelihood": "medium",
                                               "impact": "high", "mitigation": ""}
    row = pipeline.implementation_ranking()["ideas"][0]
    assert row["entered_assumptions"]["risks"] == planned["planning"]["risks"]
    assert "1 high-impact risk without a mitigation" in row["unknowns"]
    csv_row = pipeline.export_ranking_csv().splitlines()[1]
    assert "Slow vendor API (high likelihood, low impact; mitigation: Retry queue)" in csv_row
    # Plans without risks keep their original shape; blank or unknown levels are refused.
    plain = pipeline.plan(idea["idea_id"], {"expected_revision": planned["revision"]})
    assert "risks" not in plain["planning"]
    for bad in ({"description": "  ", "likelihood": "low", "impact": "low"},
                {"description": "x", "likelihood": "certain", "impact": "low"}):
        with pytest.raises(pipeline.PipelineError):
            pipeline.plan(idea["idea_id"], {"expected_revision": plain["revision"], "risks": [bad]})


def test_baseline_from_one_contributor_is_listed_as_an_unknown():
    b = _windowed(evidence(), [("2026-11-02T09:00:00Z", "2026-11-02T09:10:00Z"),
                               ("2026-11-02T10:00:00Z", "2026-11-02T10:20:00Z")])
    for run in b["canonical_evidence"]:
        for event in run["events"]:
            event["device_id"] = "laptop-1"
    one = pipeline.create_from_proposal({"title": "One person", "evidence": b, "evidence_sha256": digest(b),
                                         "proposal": proposal(b)})
    assert one["proposal_review"]["observed_human_baseline"]["distinct_contributors"] == 1
    _assess(one, 5, 100, minutes=15)
    assert any("one person or device" in u for u in pipeline.implementation_ranking()["ideas"][0]["unknowns"])
    for n, run in enumerate(b["canonical_evidence"]):
        for event in run["events"]:
            event["actor_id"] = f"person-{n}"
    two = pipeline.create_from_proposal({"title": "Two people", "evidence": b, "evidence_sha256": digest(b),
                                         "proposal": proposal(b)})
    assert two["proposal_review"]["observed_human_baseline"]["distinct_contributors"] == 2
    assert "person-0" not in str(two)


def test_team_rollup_adds_cost_upper_ends_modeled_value_and_open_high_risks():
    a = _assess(pipeline.create({"title": "A"}), 5, 60)  # 30 modeled hours / month
    pipeline.plan(a["idea_id"], {"expected_revision": a["revision"], "team": "Finance",
                                 "budget": {"amount": 1000, "amount_high": 3000, "currency": "EUR"},
                                 "hourly_cost": {"amount": 50, "currency": "EUR"},
                                 "risks": [{"description": "x", "likelihood": "low", "impact": "high"}]})
    b = pipeline.create({"title": "B"})
    pipeline.plan(b["idea_id"], {"expected_revision": b["revision"], "team": "Finance",
                                 "budget": {"amount": 500, "currency": "EUR"}})
    finance = next(r for r in pipeline.portfolio()["by_team"] if r["team"] == "Finance")
    assert finance["budgets"] == {"EUR:estimate": 1500} and finance["budgets_high"] == {"EUR:estimate": 3500}
    assert finance["modeled_monthly_value"] == {"EUR": 1500} and finance["high_impact_risks"] == 1


def test_ideas_csv_appends_cost_upper_end_hourly_cost_and_risk_counts():
    import csv, io
    idea = pipeline.create({"title": "Exported"})
    pipeline.plan(idea["idea_id"], {"expected_revision": 1, "budget": {"amount": 10, "amount_high": 20, "currency": "EUR"},
                                    "hourly_cost": {"amount": 40, "currency": "EUR"},
                                    "risks": [{"description": "a", "likelihood": "low", "impact": "high"},
                                              {"description": "b", "likelihood": "low", "impact": "low"}]})
    rows = list(csv.DictReader(io.StringIO(pipeline.export_csv())))
    assert list(rows[0])[-7:] == ["budget_amount_high", "hourly_cost", "hourly_cost_currency", "risk_count",
                                  "high_impact_risk_count", "supersedes_idea_id", "superseded_by_idea_id"]
    assert (rows[0]["budget_amount_high"], rows[0]["hourly_cost"], rows[0]["risk_count"],
            rows[0]["high_impact_risk_count"]) == ("20", "40", "2", "1")


def test_assumed_volume_below_the_observed_run_floor_is_an_unknown():
    b = _windowed(evidence(), [("2026-11-02T09:00:00Z", "2026-11-02T09:10:00Z"),
                               ("2026-11-02T10:00:00Z", "2026-11-02T10:20:00Z")])
    idea = pipeline.create_from_proposal({"title": "Volume", "evidence": b, "evidence_sha256": digest(b),
                                          "proposal": proposal(b)})
    assert idea["proposal_review"]["observed_human_baseline"]["observed_span_days"] == 0.0
    low = _assess(idea, 5, 1, minutes=15)  # 1 case a month, but 2 runs were observed within a month
    assert any("below the 2 human runs already observed within 30 days" in u
               for u in pipeline.implementation_ranking()["ideas"][0]["unknowns"])
    _assess(low, 5, 100, minutes=15)
    assert not any("already observed" in u for u in pipeline.implementation_ranking()["ideas"][0]["unknowns"])


def test_review_attention_is_computed_from_the_rechecked_review():
    b = evidence()
    b["executions"] = [{"execution_id": "run-a", "steps": ["mail", "crm"]},
                       {"execution_id": "run-b", "steps": ["mail", "approval", "crm"]}]
    idea = pipeline.create_from_proposal({"title": "Attention", "evidence": b, "evidence_sha256": digest(b),
                                          "proposal": proposal(b)})
    att = idea["proposal_review"]["review_attention"]
    assert att["unreferenced_execution_ids"] == ["run-b"]
    assert "goal" not in att["sections_without_cited_evidence"] and "policy" in att["sections_without_cited_evidence"]
    assert "goal" not in att["sections_only_unknown"] and "exceptions" in att["sections_only_unknown"]
    assert att["observed_step_variants_not_addressed"] == 2
    assert att["runs_without_record_reference"] == ["run-a", "run-b"]
    unknowns = pipeline.implementation_ranking()["ideas"][0]["unknowns"]
    assert "observed runs with no exact record reference: 2" in unknowns
    assert "observed runs the proposal did not reference: 1" in unknowns
    assert "2 observed step variants, but the proposal states no variants or exceptions" in unknowns
    p = proposal(b)
    p["sections"]["exceptions"] = [{"kind": "proposed", "text": "Approval needed above a limit", "citations": []}]
    addressed = pipeline.create_from_proposal({"title": "Addressed", "evidence": b, "evidence_sha256": digest(b),
                                               "proposal": p})
    assert addressed["proposal_review"]["review_attention"]["observed_step_variants_not_addressed"] == 0
    assert "PRIVATE" not in str(addressed["proposal_review"])


def test_approval_history_records_the_shadow_evidence_present():
    idea = _assess(pipeline.create({"title": "No shadow"}), 5, 10)
    if idea["state"] == "idea":
        idea = pipeline.transition(idea["idea_id"], {"to": "assessing", "expected_revision": idea["revision"]})
    approved = pipeline.transition(idea["idea_id"], {"to": "approved", "expected_revision": idea["revision"]})
    assert approved["history"][-1]["shadow_evaluation_at_approval"] is None


def test_runs_with_an_exact_record_reference_are_not_flagged():
    b = evidence()
    b["canonical_evidence"][0]["events"][0]["metadata"]["resource_reference"] = {"resource_ref": "owg:r:case", "provider": "crm"}
    idea = pipeline.create_from_proposal({"title": "Linked", "evidence": b, "evidence_sha256": digest(b),
                                          "proposal": proposal(b)})
    assert idea["proposal_review"]["review_attention"]["runs_without_record_reference"] == ["run-b"]


def test_a_revised_proposal_links_both_ideas_and_leaves_the_earlier_decision_alone():
    b = evidence()
    first = pipeline.create_from_proposal({"title": "V1", "evidence": b, "evidence_sha256": digest(b),
                                           "proposal": proposal(b)})
    first = _assess(first, 4, 10)
    approved = pipeline.transition(first["idea_id"], {"to": "assessing", "expected_revision": first["revision"]})
    approved = pipeline.transition(first["idea_id"], {"to": "approved", "expected_revision": approved["revision"]})
    p = proposal(b)
    p["sections"]["exceptions"] = [{"kind": "proposed", "text": "Escalate refunds above a limit", "citations": []}]
    request = {"title": "V2", "evidence": b, "evidence_sha256": digest(b), "proposal": p,
               "supersedes": {"idea_id": first["idea_id"], "expected_revision": approved["revision"] - 1}}
    with pytest.raises(pipeline.PipelineError, match="changed"):
        pipeline.create_from_proposal(request)
    request["supersedes"]["expected_revision"] = approved["revision"]
    second = pipeline.create_from_proposal(request)
    assert second["state"] == "idea" and second["assessment"] is None
    assert second["supersedes"]["idea_id"] == first["idea_id"]
    earlier = pipeline.get(first["idea_id"])
    assert earlier["state"] == "approved" and earlier["assessment"] == approved["assessment"]
    assert earlier["superseded_by"] == second["idea_id"]
    assert earlier["history"][-1]["note"] == "revised by a newer AI proposal; this decision is unchanged"
    ranked = {row["idea_id"]: row for row in pipeline.implementation_ranking()["ideas"]}
    assert any("newer AI proposal revises" in u for u in ranked[first["idea_id"]]["unknowns"])
    assert not any("newer AI proposal revises" in u for u in ranked[second["idea_id"]]["unknowns"])
    dependent = pipeline.create({"title": "Builds on V1"})
    pipeline.plan(dependent["idea_id"], {"owner": "", "team": "", "depends_on": [first["idea_id"]],
                                         "expected_revision": dependent["revision"]})
    ranked = {row["idea_id"]: row for row in pipeline.implementation_ranking()["ideas"]}
    assert "depends on 1 idea(s) a newer AI proposal revises; check the dependency still holds" in ranked[dependent["idea_id"]]["unknowns"]
    pipeline.plan(dependent["idea_id"], {"owner": "", "team": "", "depends_on": [],
                                         "expected_revision": pipeline.get(dependent["idea_id"])["revision"]})
    with pytest.raises(pipeline.PipelineError, match="already has a revision"):
        pipeline.create_from_proposal(dict(request, supersedes={"idea_id": first["idea_id"],
                                                                "expected_revision": earlier["revision"]}))
    manual = pipeline.create({"title": "Manual"})
    with pytest.raises(pipeline.PipelineError, match="only an idea added from an AI proposal"):
        pipeline.create_from_proposal(dict(request, supersedes={"idea_id": manual["idea_id"], "expected_revision": 1}))
    # Once the newer idea is deleted, the earlier one can be revised again.
    pipeline.delete(second["idea_id"])
    third = pipeline.create_from_proposal(dict(request, supersedes={"idea_id": first["idea_id"],
                                                                    "expected_revision": earlier["revision"]}))
    assert pipeline.get(first["idea_id"])["superseded_by"] == third["idea_id"]
    import csv, io
    rows = {r["idea_id"]: r for r in csv.DictReader(io.StringIO(pipeline.export_csv()))}
    assert rows[first["idea_id"]]["superseded_by_idea_id"] == third["idea_id"]
    assert rows[third["idea_id"]]["supersedes_idea_id"] == first["idea_id"]
