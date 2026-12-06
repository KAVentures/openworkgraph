"""Local HTTP structural review of external AI proposals; nothing is stored or executed."""
import os
from pathlib import Path
import subprocess
import sys


def test_proposal_review_route_auth_shape_and_pin(tmp_path):
    code = r"""
from copy import deepcopy
from fastapi.testclient import TestClient
from server.secure_app import app
from server import local_auth, db
from shared.external_ai_proposal import digest
from test_external_ai_proposal import evidence, proposal
with TestClient(app) as client:
    h = {'Authorization': 'OWG-Session ' + local_auth.create_dashboard_session()}
    bearer = {'Authorization': 'Bearer ' + local_auth.ensure_api_token()}
    url = '/v1/workflow-evidence/proposal-review'
    b = evidence(); body = {'evidence': b, 'evidence_sha256': digest(b), 'proposal': proposal(b)}
    assert client.post(url, json=body).status_code in (401, 403)
    assert client.post(url, json=body, headers=bearer).status_code == 403
    ok = client.post(url, json=body, headers=h)
    assert ok.status_code == 200, ok.text
    out = ok.json()
    assert out['distinct_cited_event_occurrences'] == 1 and out['execution_authorized'] is False
    assert out['semantic_claims_verified'] is False and 'PRIVATE' not in ok.text
    assert ok.headers['cache-control'] == 'no-store'
    stale = deepcopy(body); stale['evidence_sha256'] = '0' * 64
    r = client.post(url, json=stale, headers=h)
    assert r.status_code == 422 and 'pin mismatch' in r.text
    bad = deepcopy(body); bad['proposal']['sections']['policy'] = [{'kind': 'observed', 'text': 'x', 'citations': []}]
    assert client.post(url, json=bad, headers=h).status_code == 422
    assert client.post(url, json={**body, 'extra': 1}, headers=h).status_code == 422
    assert client.post(url, content=b'{"evidence":1,"evidence":2}', headers={**h, 'content-type': 'application/json'}).status_code == 422
    assert client.post(url, content=b'x', headers={**h, 'content-type': 'text/plain'}).status_code == 415
    with db.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM events').fetchone()[0] == 0
"""
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
           "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json")}
    run = subprocess.run([sys.executable, "-", str(tmp_path)],
                         input="import sys;sys.path.insert(0,'tests');\n" + code,
                         cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
