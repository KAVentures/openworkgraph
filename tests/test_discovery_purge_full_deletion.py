"""Discovery purge uses the full local range deletion, not a partial table delete (#247)."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

CODE = r'''
from server import db
db.init_db()
from server import discovery_routes as routes
from server import evidence_delete_routes as deletion

calls = []
def fake_delete(since, until, **kwargs):
    calls.append((since, until, kwargs))
    return {"deleted_events": 3, "deleted_work_text_snapshots": 1, "jsonl_events_removed": 2,
            "collector_outbox_events_removed": 0, "gateway_local_rows_marked_never_share": 3,
            "screenshots_removed": 0, "verification": {"verified_clean": True}, "receipt": {"ok": True}}
deletion.delete_evidence_range = fake_delete
state = {"starts_at": "2026-01-01T00:00:00+00:00", "ends_at": "2026-01-02T00:00:00+00:00",
         "status": "completed", "retention_days_after_end": 14}
routes.read_state = lambda: dict(state)
routes.mark_purged = lambda rows: {"purged_at": "2026-02-01T00:00:00+00:00"}
routes.forget_references = lambda refs: 0
result = routes._purge_discovery_evidence(force=True)
assert calls == [("2026-01-01T00:00:00+00:00", "2026-01-02T00:00:00+00:00", {"reason": "discovery_purge"})], calls
assert result["purged"] is True and result["deleted_event_rows"] == 3
assert result["deletion"]["jsonl_events_removed"] == 2 and result["deletion"]["verification"]["verified_clean"]

# Not yet due and not forced: nothing is deleted.
calls.clear()
state["ends_at"] = "2999-01-01T00:00:00+00:00"; state["starts_at"] = "2998-12-01T00:00:00+00:00"
assert routes._purge_discovery_evidence(force=False)["purged"] is False and calls == []
'''


def test_purge_delegates_to_full_range_deletion(tmp_path):
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
           "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"), "PYTHONPATH": str(ROOT)}
    run = subprocess.run([sys.executable, "-c", CODE], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
