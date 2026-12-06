"""Shadow evaluations attach to process-linked ideas only, bound to the exact revision (#1663)."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

CODE = r'''
import sys
from pathlib import Path
from fastapi.testclient import TestClient
from test_process_shadow_review import generated_report, model
from server.secure_app import app
from server import local_auth
with TestClient(app) as client:
    h = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
    saved = client.post("/v1/process-catalog", headers=h, json={"title": "Support review", "process_model": model(),
                                                                 "user_confirmed": True}).json()
    params = {"workflow_id": saved["workflow_id"], "revision": 1}
    packet = client.get("/v1/process-catalog/export", headers=h, params=params).json()
    report = generated_report(packet, Path(sys.argv[1]) / "project")
    manual = client.post("/v1/automation-pipeline", headers=h, json={"title": "Manual"}).json()
    idea = client.post("/v1/automation-pipeline/from-process", headers=h,
                       json={**params, "content_sha256": saved["content_sha256"]}).json()
    url = "/v1/automation-pipeline/{}/shadow-evaluation"
    ranking = client.get("/v1/automation-pipeline/ranking", headers=h).json()["ideas"]
    row = next(r for r in ranking if r["idea_id"] == idea["idea_id"])
    assert "no shadow evaluation against the linked process" in row["unknowns"]

    assert client.post(url.format(idea["idea_id"]), json={"report": report, "expected_revision": 1}).status_code in (401, 403)
    refused = client.post(url.format(manual["idea_id"]), headers=h, json={"report": report, "expected_revision": 1})
    assert refused.status_code == 422 and "saved process" in refused.text
    tampered = dict(report, spec_sha256="0" * 64)
    assert client.post(url.format(idea["idea_id"]), headers=h,
                       json={"report": tampered, "expected_revision": 1}).status_code == 422
    assert client.post(url.format(idea["idea_id"]), headers=h,
                       json={"report": report, "expected_revision": 1, "extra": 1}).status_code == 422

    ok = client.post(url.format(idea["idea_id"]), headers=h, json={"report": report, "expected_revision": 1})
    assert ok.status_code == 200, ok.text
    body = ok.json()
    shadow = body["shadow_evaluation"]
    assert body["revision"] == 2 and body["state"] == "idea" and body["execution_authorized"] is False
    assert shadow["case_count"] == report["case_count"] and shadow["source_outcomes_verified"] is False
    assert shadow["report_origin"] == "customer_supplied_unverified_evaluation"
    assert body["history"][-1]["action"] == "shadow_evaluation_attached"
    assert "cases" not in shadow and "case_sha256" not in str(shadow)
    stale = client.post(url.format(idea["idea_id"]), headers=h, json={"report": report, "expected_revision": 1})
    assert stale.status_code == 409

    iid = idea["idea_id"]
    from server.automation_pipeline import EASE_QUESTIONS
    assessed = client.post(f"/v1/automation-pipeline/{iid}/assess", headers=h, json={
        "ease": {q: 4 for q in EASE_QUESTIONS}, "cases_per_month": 10, "minutes_per_case": 5,
        "eligible_share": 1, "expected_revision": 2})
    assert assessed.status_code == 200, assessed.text
    rev = assessed.json()["revision"]
    for to in ("assessing", "approved"):
        moved = client.post(f"/v1/automation-pipeline/{iid}/transition", headers=h,
                            json={"to": to, "expected_revision": rev})
        assert moved.status_code == 200, moved.text
        rev = moved.json()["revision"]
    recorded = moved.json()["history"][-1]["shadow_evaluation_at_approval"]
    assert recorded == {"results_sha256": report["results_sha256"], "case_count": report["case_count"],
                        "matching_case_count": report["matching_case_count"],
                        "spec_sha256": report["spec_sha256"], "suite_sha256": report["suite_sha256"]}
    again = client.post(url.format(iid), headers=h, json={"report": report, "expected_revision": rev}).json()
    assert again["state"] == "assessing" and again["history"][-1]["approval_invalidated"] is True
    assert again["history"][-1]["previous_results_sha256"] == report["results_sha256"]

    ranking = client.get("/v1/automation-pipeline/ranking", headers=h).json()["ideas"]
    row = next(r for r in ranking if r["idea_id"] == idea["idea_id"])
    assert row["shadow_evaluation"]["case_count"] == report["case_count"]
    assert "no shadow evaluation against the linked process" not in row["unknowns"]
'''


def test_shadow_evaluation_attaches_to_exact_process_revision(tmp_path):
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
           "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
           "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "tests")])}
    run = subprocess.run([sys.executable, "-c", CODE, str(tmp_path)], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
