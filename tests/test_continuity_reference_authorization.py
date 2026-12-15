from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(code: str, tmp_path: Path, timeout: int = 120) -> str:
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
        "PYTHONPATH": str(ROOT),
    })
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"
    return result.stdout



def test_continuity_reference_route_rechecks_grant_and_history_generation(tmp_path):
    _run(r'''
import json
import os
from contextlib import contextmanager
from unittest.mock import patch
from fastapi import HTTPException, Request
from server import context_pulse_routes as routes
from server import db
from server import recent_resource_references as refs
from shared import history_policy

request = Request({"type": "http", "method": "GET", "path": "/v1/continuity-references",
                   "headers": [(b"x-openworkgraph-context", b"ai")]})
grant = {"mode": "all_saved"}
state = {"grant": grant, "generation": 1}

@contextmanager
def connection():
    yield object()

def run(change):
    def lookup(_connection, *, lease, run_started_at, limit, snapshot_at):
        assert lease == grant
        assert snapshot_at == "2026-10-14T10:00:00Z"
        change()
        return {"recent_evidence": [{"event_id": "synthetic"}]}

    with patch.object(routes, "ai_history_snapshot", lambda: (dict(state["grant"]), state["generation"])), \
         patch.object(history_policy, "ai_history_snapshot", lambda: (dict(state["grant"]), state["generation"])), \
         patch.object(db, "connect", connection), \
         patch.object(refs, "reference_tail", lookup):
        return routes.get_continuity_references(request, limit=1, snapshot_at="2026-10-14T10:00:00Z")

os.environ["WORKFLOW_OBSERVER_RUN_STARTED_AT"] = "2026-10-14T10:00:00Z"
response = run(lambda: None)
assert response.headers["Cache-Control"] == "no-store"
assert json.loads(response.body)["recent_evidence"] == [{"event_id": "synthetic"}]
for change in (
    lambda: state.update(grant={"mode": "off"}),
    lambda: state.update(generation=2),
    lambda: os.environ.update(WORKFLOW_OBSERVER_RUN_STARTED_AT="2026-10-14T11:00:00Z"),
):
    state.update(grant=grant, generation=1)
    os.environ["WORKFLOW_OBSERVER_RUN_STARTED_AT"] = "2026-10-14T10:00:00Z"
    try:
        run(change)
    except HTTPException as error:
        assert error.status_code == 403
    else:
        raise AssertionError("stale authorization permitted reference evidence")
''', tmp_path)
