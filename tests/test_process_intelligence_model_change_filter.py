"""Agents can compare the discovered model before and after a date for one group of cases."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from io import BytesIO

import pytest

from server import event_log_agent_sharing as sharing
from server import event_log_workspace as workspace
from tests.test_process_intelligence_sharing import MAPPING, _dirs  # noqa: F401  (autouse fixture)


def _log():
    # "eu" switches Check -> Audit in April; "us" runs Receive -> Remind -> Pay throughout.
    rows = ["case,activity,time,who"]
    for i in range(40):
        who = "eu" if i % 2 else "us"
        month = 3 if i < 20 else 4
        day = 1 + i % 20
        middle = "Remind" if who == "us" else ("Check" if month == 3 else "Audit")
        rows.append(f"c{i},Receive,2024-{month:02d}-{day:02d}T08:00:00Z,{who}")
        rows.append(f"c{i},{middle},2024-{month:02d}-{day:02d}T09:00:00Z,{who}")
        rows.append(f"c{i},Pay,2024-{month:02d}-{day:02d}T10:00:00Z,{who}")
    log_id = workspace.import_log(BytesIO("\n".join(rows).encode()), name="mc", source_format="csv",
                                  mapping=MAPPING)["log_id"]
    sharing.set_share(log_id, "aggregates")
    return log_id


def test_model_change_of_one_group():
    log_id = _log()
    us = sharing.model_change(log_id, split="2024-04-01T00:00:00Z", noise=0.0, case_filter={"resource": "us"})
    eu = sharing.model_change(log_id, split="2024-04-01T00:00:00Z", noise=0.0, case_filter={"resource": "eu"})
    assert us["case_filter"] == {"resource": "us"}
    assert us["periods"]["before"]["cases"] == 10 and us["periods"]["after"]["cases"] == 10
    assert us["activities"]["only_after"] == [] and us["orderings"]["changed"] == 0
    assert eu["activities"]["only_before"] == ["Check"] and eu["activities"]["only_after"] == ["Audit"]
    assert "case_filter" not in sharing.model_change(log_id, split="2024-04-01T00:00:00Z", noise=0.0)
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.model_change(log_id, case_filter={"case_ids": ["c0"]})
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.model_change(log_id, case_filter={"resource": "us", "started_from": "2024-03-01"})


def test_model_change_route_accepts_case_filter(tmp_path):
    script = f"""
import json, sys
sys.path.insert(0, {os.getcwd()!r})
from fastapi.testclient import TestClient
from tests.test_process_intelligence_model_change_filter import _log
from server import process_intelligence_routes as r
from fastapi import FastAPI
r._require_agent_access = lambda request: None
app = FastAPI(); app.include_router(r.router)
log_id = _log()
c = TestClient(app)
ok = c.get(f"/v1/process-intelligence/{{log_id}}/model-change",
           params={{"split": "2024-04-01T00:00:00Z", "noise": 0, "case_filter": json.dumps({{"resource": "eu"}})}})
bad = c.get(f"/v1/process-intelligence/{{log_id}}/model-change", params={{"case_filter": "[1]"}})
print(json.dumps([ok.status_code, ok.json().get("activities"), bad.status_code]))
"""
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "d"), "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "a")}
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    status, activities, bad = json.loads(out.stdout.strip().splitlines()[-1])
    assert status == 200 and activities["only_after"] == ["Audit"] and bad == 422


def test_brief_of_one_group():
    log_id = _log()
    everyone = sharing.brief(log_id)
    eu = sharing.brief(log_id, case_filter={"resource": "eu"})
    assert eu["case_filter"] == {"resource": "eu"} and "case_filter" not in everyone
    assert eu["cases"] == 20 and everyone["cases"] == 40
    assert "next_tools_case_filter" in eu
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.brief(log_id, case_filter={"case_ids": ["c0"]})
