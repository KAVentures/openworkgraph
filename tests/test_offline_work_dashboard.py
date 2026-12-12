from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_owner_journal_retention_and_range_deletion(tmp_path):
    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
               WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path / "config.json"))
    script = r'''
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from server import local_auth, offline_work_store
from server.db import init_db
from server.enterprise_app import app
import server.evidence_delete_routes
from shared.history_policy import update_retention
init_db()
now = datetime.now(timezone.utc).replace(microsecond=0)
start = (now - timedelta(days=1)).replace(hour=9, minute=0, second=0)
end = start + timedelta(hours=1)
payload = {"day":start.date().isoformat(),"zone":"UTC","confirm_self_report":True,
           "intervals":[{"category":"meeting","started_at":start.isoformat(),"ended_at":end.isoformat()}]}
path="/v1/offline-work-log"
with TestClient(app) as client:
    owner={"Authorization":"OWG-Session "+local_auth.create_dashboard_session()}
    bearer={"Authorization":"Bearer "+local_auth.ensure_api_token()}
    assert client.get(path).status_code==401
    assert client.get(path,headers=bearer).status_code==403
    assert client.post(path,headers=bearer,json=payload).status_code==403
    update_retention(human_mode="ephemeral",human_days=None,agent_mode="days",agent_days=7)
    assert client.post(path,headers=owner,json=payload).status_code==422
    update_retention(human_mode="days",human_days=7,agent_mode="days",agent_days=7)
    assert client.get(path,headers=owner).json()["days"]==[]
    assert '<script src="/offline-work-log.js"></script>' in client.get("/").text
    response=client.post(path,headers=owner,json=payload)
    assert response.status_code==200,response.text
    assert response.json()["capture_evidence"] is False
    assert len(client.get(path,headers=owner).json()["days"])==1
    assert client.delete(path+"/"+payload["day"],headers=owner).status_code==422
    assert client.delete(path+"/"+payload["day"],headers=bearer).status_code==403
    assert offline_work_store.count_range(start.isoformat(),end.isoformat())==1
    deletion=client.post("/v1/evidence/delete",headers=owner,json={"since":start.isoformat(),"until":end.isoformat()})
    assert deletion.status_code==200,deletion.text
    result=deletion.json()
    assert result["deleted_offline_work_days"]==1,result
    assert result["verification"]["verified_clean"] is True,result
    assert result["verification"]["remaining_in_deleted_stores"]["offline_work_days"]==0
    assert offline_work_store.count_range(start.isoformat(),end.isoformat())==0
    assert client.post(path,headers=owner,json=payload).status_code==422
    assert client.get(path,headers=owner).json()["days"]==[]
    start-=timedelta(days=1);end-=timedelta(days=1)
    payload.update(day=start.date().isoformat(),intervals=[{"category":"phone_call","started_at":start.isoformat(),"ended_at":end.isoformat()}])
    assert client.post(path,headers=owner,json=payload).status_code==200
    update_retention(human_mode="ephemeral",human_days=None,agent_mode="days",agent_days=7)
    assert offline_work_store.prune()==1
    assert client.get(path,headers=owner).json()["days"]==[]
'''
    result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr + result.stdout
