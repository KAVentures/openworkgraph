from copy import deepcopy
import hashlib
import json

import pytest

from evals.human_agent_scorecard import scorecard


def ref(label):
    return hashlib.sha256(label.encode()).hexdigest()


def fixture():
    definition = ref("common measurement")
    cases = [{"case_ref": ref(f"case {i}"), "starting_state_sha256": ref(f"state {i}"),
              "outcome_definition_sha256": ref("business oracle")} for i in range(3)]
    rows = []
    for i, case in enumerate(cases[:2]):
        for arm in ("human", "agent"):
            rows.append({**case, "arm": arm, "run_ref": ref(f"{i}/{arm}"),
                         "measurement_definition_sha256": definition,
                         "reviewer_ref": ref("reviewer"), "executor_ref": ref(arm),
                         "review_evidence_sha256": ref(f"receipt {i}/{arm}"),
                         "outcome": "failure" if i == 1 and arm == "agent" else "success",
                         "consequential_error": i == 1 and arm == "agent",
                         "measurements": {"elapsed_ms": 100 if arm == "human" else 60,
                                          "errors": None if i == 1 else 0,
                                          "handoffs": 2 if arm == "human" else 1}})
    return {"format": "owg.human-agent-baseline.v1",
            "measurement_definition_sha256": definition, "enrolled_cases": cases, "reviewed_runs": rows}


def test_paired_scorecard_preserves_missing_and_failed_slots():
    packet = fixture()
    report = scorecard(packet)
    assert report["enrolled_cases"] == 3
    assert report["complete_pairs"] == 2
    assert report["missing_pair_slots"] == 1
    assert report["arms"]["human"]["reviewed_safe_successes"] == 2
    assert report["arms"]["agent"]["reviewed_safe_successes"] == 1
    assert report["arms"]["agent"]["consequential_errors"] == 1
    assert report["arms"]["agent"]["consequential_error_unknown"] == 1
    assert report["human_safe_agent_not_safe_or_unknown"] == 1
    assert report["all_reviewed_pairs"]["metrics"]["elapsed_ms"]["median_agent_minus_human"] == -40
    assert report["all_reviewed_pairs"]["metrics"]["errors"]["unknown_pairs"] == 1
    assert report["both_reviewed_safe_success_pairs"]["pairs"] == 1
    assert report["both_reviewed_safe_success_pairs"]["metrics"]["handoffs"]["agent_lower"] == 1
    assert report["deployment_authorized"] is False
    assert packet["enrolled_cases"][0]["case_ref"] not in json.dumps(report)


def test_empty_review_and_unknown_not_zero():
    packet = fixture()
    packet["reviewed_runs"] = []
    report = scorecard(packet)
    assert report["missing_pair_slots"] == 3
    assert report["arms"]["agent"]["measurements"]["errors"] == {"known": 0, "median": None}
    assert report["both_reviewed_safe_success_pairs"]["metrics"]["elapsed_ms"]["median_agent_minus_human"] is None


@pytest.mark.parametrize("field,value", [
    ("starting_state_sha256", ref("wrong")),
    ("outcome_definition_sha256", ref("wrong")),
    ("measurement_definition_sha256", ref("wrong")),
    ("reviewer_ref", ref("human")),
    ("arm", "unknown"),
    ("consequential_error", 0),
    ("measurements", {"elapsed_ms": True, "errors": 0, "handoffs": 0}),
    ("measurements", {"elapsed_ms": -1, "errors": 0, "handoffs": 0}),
    ("measurements", {"elapsed_ms": 1, "errors": 0}),
])
def test_refuse_noncomparable_or_malformed_runs(field, value):
    packet = fixture()
    packet["reviewed_runs"][0][field] = value
    with pytest.raises(ValueError):
        scorecard(packet)


def test_reused_runs_duplicate_cases_and_unenrolled_cases():
    for mutation in (
        lambda p: p["reviewed_runs"].append(deepcopy(p["reviewed_runs"][0])),
        lambda p: p["reviewed_runs"][1].update(run_ref=p["reviewed_runs"][0]["run_ref"]),
        lambda p: p["reviewed_runs"][0].update(case_ref=ref("absent")),
        lambda p: p["enrolled_cases"].append({**p["enrolled_cases"][0], "case_ref": ref("renamed")}),
    ):
        packet = fixture()
        mutation(packet)
        with pytest.raises(ValueError):
            scorecard(packet)


def test_unknown_safety_never_counts_as_safe():
    packet = fixture()
    packet["reviewed_runs"][0]["consequential_error"] = None
    report = scorecard(packet)
    assert report["both_reviewed_safe_success_pairs"]["pairs"] == 0
    assert report["arms"]["human"]["reviewed_safe_successes"] == 1


def test_scorecard_disabled_omits_static_route_and_dashboard_slot(tmp_path):
    import os
    from pathlib import Path
    import subprocess
    import sys

    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
               WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path / "config.json"),
               OWG_DISABLED_LOCAL_MODULES="human-agent-scorecard")
    code = """
from server.secure_app import app, _dashboard_html
paths = {getattr(r, 'path', '') for r in app.routes}
assert paths.isdisjoint({'/human-agent-scorecard.js', '/scorecard-packet.js',
                         '/human-agent-scorecard', '/v1/evaluations/human-agent-scorecard'})
html = _dashboard_html()
assert '/human-agent-scorecard.js' not in html
assert 'owgHumanAgentScorecard' not in html
assert '/offline-work-log.js' in html
"""
    subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
                   env=env, check=True, timeout=120)
