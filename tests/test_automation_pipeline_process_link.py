"""An idea without a process (e.g. from an AI proposal) links once to an exact saved revision (#1663)."""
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
from server.automation_pipeline import EASE_QUESTIONS
with TestClient(app) as client:
    h = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
    saved = client.post("/v1/process-catalog", headers=h, json={"title": "Support review", "process_model": model(),
                                                                 "user_confirmed": True}).json()
    ref = {"workflow_id": saved["workflow_id"], "revision": 1, "content_sha256": saved["content_sha256"]}
    idea = client.post("/v1/automation-pipeline", headers=h, json={"title": "From a proposal"}).json()
    iid, url = idea["idea_id"], "/v1/automation-pipeline/{}/process-link".format(idea["idea_id"])

    assert client.post(url, json={**ref, "expected_revision": 1}).status_code in (401, 403)
    assert client.post(url, headers=h, json={**ref, "content_sha256": "0" * 64, "expected_revision": 1}).status_code == 409
    assert client.post(url, headers=h, json={**ref, "revision": 9, "expected_revision": 1}).status_code == 422
    assert client.post(url, headers=h, json={**ref, "expected_revision": 1, "extra": 1}).status_code == 422

    # Approve first: linking afterwards clears the approval.
    rev = client.post(f"/v1/automation-pipeline/{iid}/assess", headers=h, json={
        "ease": {q: 4 for q in EASE_QUESTIONS}, "cases_per_month": 10, "minutes_per_case": 5,
        "eligible_share": 1, "expected_revision": 1}).json()["revision"]
    for to in ("assessing", "approved"):
        rev = client.post(f"/v1/automation-pipeline/{iid}/transition", headers=h,
                          json={"to": to, "expected_revision": rev}).json()["revision"]
    linked = client.post(url, headers=h, json={**ref, "expected_revision": rev})
    assert linked.status_code == 200, linked.text
    body = linked.json()
    assert body["process_reference"] == ref and body["state"] == "assessing"
    assert body["history"][-1]["action"] == "process_linked" and body["history"][-1]["approval_invalidated"] is True
    again = client.post(url, headers=h, json={**ref, "expected_revision": body["revision"]})
    assert again.status_code == 422 and "already linked" in again.text

    # The linked idea now takes a shadow evaluation of that exact revision.
    packet = client.get("/v1/process-catalog/export", headers=h,
                        params={"workflow_id": ref["workflow_id"], "revision": 1}).json()
    report = generated_report(packet, Path(sys.argv[1]) / "project")
    shadow = client.post(f"/v1/automation-pipeline/{iid}/shadow-evaluation", headers=h,
                         json={"report": report, "expected_revision": body["revision"]})
    assert shadow.status_code == 200, shadow.text
    stages = {s["key"]: s["done"] for s in client.get(f"/v1/automation-pipeline/{iid}/journey", headers=h).json()["stages"]}
    assert stages["shadow"] is True
'''


def test_idea_links_once_to_exact_saved_process(tmp_path):
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
           "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
           "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "tests")])}
    run = subprocess.run([sys.executable, "-c", CODE, str(tmp_path)], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stdout + run.stderr
