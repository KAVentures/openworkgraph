"""Agents can mine decisions and rank automation candidates for one group of cases."""
from __future__ import annotations

import os
import subprocess
import sys
from io import BytesIO

import pytest

from server import event_log_agent_sharing as sharing
from server import event_log_workspace as workspace
from tests.test_process_intelligence_sharing import MAPPING, _dirs  # noqa: F401  (autouse fixture)


def _log():
    # "eu" cases branch after Check (Approve or Reject); "us" cases always Approve and get an extra Remind.
    rows = ["case,activity,time,who"]
    for i in range(40):
        who = "eu" if i % 2 else "us"
        day = 1 + i % 20
        rows.append(f"c{i},Receive,2024-03-{day:02d}T08:00:00Z,{who}")
        rows.append(f"c{i},Check,2024-03-{day:02d}T09:00:00Z,{who}")
        if who == "us":
            rows.append(f"c{i},Remind,2024-03-{day:02d}T10:00:00Z,{who}")
            rows.append(f"c{i},Approve,2024-03-{day:02d}T11:00:00Z,{who}")
        else:
            rows.append(f"c{i},{'Reject' if i % 4 == 1 else 'Approve'},2024-03-{day:02d}T11:00:00Z,{who}")
    log_id = workspace.import_log(BytesIO("\n".join(rows).encode()), name="d", source_format="csv",
                                  mapping=MAPPING)["log_id"]
    sharing.set_share(log_id, "aggregates")
    return log_id


def _points(result):
    return {p["activity"] for p in result["decision_points"]}


def test_decision_points_within_one_group():
    log_id = _log()
    everyone = sharing.decision_rules(log_id)
    us = sharing.decision_rules(log_id, case_filter={"resource": "us"})
    eu = sharing.decision_rules(log_id, case_filter={"resource": "eu"})
    assert everyone["cases"] == 40 and us["cases"] == 20 and eu["cases"] == 20
    assert "Check" in _points(everyone) and "Check" in _points(eu)
    assert "Check" not in _points(us)
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.decision_rules(log_id, case_filter={"case_ids": ["c0"]})
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.decision_rules(log_id, case_filter={})


def test_automation_candidates_within_one_group():
    log_id = _log()
    everyone = sharing.automation_candidates(log_id, limit=10)
    eu = sharing.automation_candidates(log_id, limit=10, case_filter={"resource": "eu"})
    assert eu["cases"] == 20 and everyone["cases"] == 40
    assert "Remind" in {c["activity"] for c in everyone["candidates"]}
    assert "Remind" not in {c["activity"] for c in eu["candidates"]}
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.automation_candidates(log_id, case_filter={"case_ids": ["c1", "c3"]})


def test_agent_routes_take_case_filter(tmp_path):
    code = r'''
import json
from io import BytesIO
from fastapi.testclient import TestClient
from server.secure_app import app
from server.ai_access import set_ai_access; set_ai_access(True)  # the person turned AI access on
from server import local_auth, event_log_workspace as workspace, event_log_agent_sharing as sharing
rows = ["case,activity,time,who"]
for i in range(20):
    who = "eu" if i % 2 else "us"
    rows += [f"c{i},Receive,2024-03-01T08:00:00Z,{who}", f"c{i},Pay,2024-03-01T09:00:00Z,{who}"]
log = workspace.import_log(BytesIO("\n".join(rows).encode()), name="q", source_format="csv",
    mapping={"case_column":"case","activity_column":"activity","timestamp_column":"time","resource_column":"who"})["log_id"]
sharing.set_share(log, "aggregates")
with TestClient(app) as client:
    bearer = {"Authorization": "Bearer " + local_auth.ensure_api_token()}
    for path in ("decision-rules", "automation-candidates"):
        url = "/v1/process-intelligence/" + log + "/" + path
        r = client.get(url, params={"case_filter": json.dumps({"resource": "eu"})}, headers=bearer)
        assert r.status_code == 200 and r.json()["cases"] == 10, r.text
        assert client.get(url, headers=bearer).json()["cases"] == 20
        assert client.get(url, params={"case_filter": "[1]"}, headers=bearer).status_code == 422
        assert client.get(url, params={"case_filter": "{"}, headers=bearer).status_code == 422
'''
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth")}
    subprocess.run([sys.executable, "-c", code], env=env, check=True, timeout=60)
