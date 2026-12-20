"""Agents can profile the attributes of one group of cases."""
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
    # "eu" cases use channel web or phone; "us" cases always use mail.
    rows = ["case,activity,time,who,channel"]
    for i in range(30):
        who = "eu" if i % 3 else "us"
        channel = "mail" if who == "us" else ("web" if i % 2 else "phone")
        rows.append(f"c{i},Receive,2024-03-{1 + i % 20:02d}T08:00:00Z,{who},{channel}")
        rows.append(f"c{i},Pay,2024-03-{1 + i % 20:02d}T10:00:00Z,{who},{channel}")
    log_id = workspace.import_log(BytesIO("\n".join(rows).encode()), name="a", source_format="csv",
                                  mapping={**MAPPING, "attribute_columns": ["channel"]})["log_id"]
    sharing.set_share(log_id, "aggregates")
    return log_id


def _channel_values(result):
    entry = next(a for a in result["attributes"] if a["attribute"] == "channel")
    return {v["value"] for v in entry["top_values"]}


def test_attributes_within_one_group():
    log_id = _log()
    everyone = sharing.attributes(log_id)
    eu = sharing.attributes(log_id, case_filter={"resource": "eu"})
    assert everyone["cases"] == 30 and eu["cases"] == 20
    assert _channel_values(everyone) == {"mail", "web", "phone"}
    assert _channel_values(eu) == {"web", "phone"}
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.attributes(log_id, case_filter={"case_ids": ["c0"]})
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.attributes(log_id, case_filter={})


def test_agent_route_takes_case_filter(tmp_path):
    code = r'''
import json
from io import BytesIO
from fastapi.testclient import TestClient
from server.secure_app import app
from server.ai_access import set_ai_access; set_ai_access(True)  # the person turned AI access on
from server import local_auth, event_log_workspace as workspace, event_log_agent_sharing as sharing
rows = ["case,activity,time,who"] + [f"c{i},A,2024-03-01T08:00:00Z,{'eu' if i % 2 else 'us'}" for i in range(20)]
log = workspace.import_log(BytesIO("\n".join(rows).encode()), name="q", source_format="csv",
    mapping={"case_column":"case","activity_column":"activity","timestamp_column":"time","resource_column":"who"})["log_id"]
sharing.set_share(log, "aggregates")
with TestClient(app) as client:
    bearer = {"Authorization": "Bearer " + local_auth.ensure_api_token()}
    url = "/v1/process-intelligence/" + log + "/attributes"
    r = client.get(url, params={"case_filter": json.dumps({"resource": "eu"})}, headers=bearer)
    assert r.status_code == 200 and r.json()["cases"] == 10, r.text
    assert client.get(url, headers=bearer).json()["cases"] == 20
    assert client.get(url, params={"case_filter": "[1]"}, headers=bearer).status_code == 422
'''
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth")}
    subprocess.run([sys.executable, "-c", code], env=env, check=True, timeout=60)
