"""The app's capture worker wraps the collector's persist step.

The wrapper must accept everything the collector loop passes, or every
observation raises inside the worker instead of reaching the durable queue.
Importing the worker patches module globals, so it runs in a subprocess.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
import inspect, json, sys
from pathlib import Path
from collector import secure_worker
from collector import main as base
from collector.outbox import EventOutbox
from shared.capture_control import set_state

outbox = EventOutbox(Path(sys.argv[1]) / "outbox.db")
event = {
    "event_id": "worker-health-1", "observed_at": "2026-12-19T09:00:00+00:00", "schema_version": "1.0",
    "organization_id": "local", "actor_id": "local", "device_id": "d", "sensor_id": "desktop",
    "source": "desktop_collector", "session_id": "s", "app": "Notes", "window_title": "Plan",
    "event_type": "app_focus", "duration_seconds": 1.0, "screenshot_path": None, "metadata": {},
}
health = {}
set_state("start")
recorded = base.persist_event(event, outbox, health=health)
set_state("pause")
paused = base.persist_event(dict(event, event_id="worker-health-2", observed_at="2099-01-01T00:00:00+00:00"),
                            outbox, health=health)
print(json.dumps({
    "wrapped": base.persist_event is secure_worker._controlled_persist,
    "recorded": recorded, "paused": paused, "queued": outbox.count(),
    "accepts_health": "health" in inspect.signature(secure_worker._real_persist).parameters,
}))
"""


def test_capture_worker_persists_with_health_counters_and_skips_paused_capture(tmp_path):
    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"), PYTHONPATH=str(ROOT))
    done = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(tmp_path)], cwd=ROOT, env=env,
        capture_output=True, text=True, timeout=120,
    )
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert result == {"wrapped": True, "recorded": True, "paused": False, "queued": 1, "accepts_health": True}
