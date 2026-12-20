"""History retention and range deletion reach the agent brief log and voice declarations.

The agent brief log recorded every brief delivered to an agent session and
was never expired, so it grew forever whatever history retention said. The
native hold-to-talk helper wrote its declaration only to a portable file
that neither retention nor "delete evidence for a time range" could reach.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PRELUDE = r'''
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from server.db import connect, init_db
from shared.history_policy import initialize_policy, update_retention

init_db(); initialize_policy(has_existing_evidence=False)
now = datetime.now(timezone.utc)

def log_brief(session_ref, at):
    from server.agent_brief import _ensure_trial_table
    with connect() as conn:
        _ensure_trial_table(conn)
        conn.execute("INSERT INTO agent_brief_log(delivered_at, framework, session_ref) VALUES (?, 'claude-code', ?)",
                     (at, session_ref))

def briefs():
    with connect() as conn:
        return sorted(row[0] for row in conn.execute("SELECT session_ref FROM agent_brief_log"))
'''


def _run(tmp_path: Path, code: str) -> str:
    env = {**os.environ,
           "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
           "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
           "PYTHONPATH": str(ROOT)}
    result = subprocess.run([sys.executable, "-c", PRELUDE + code], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=180)
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    return result.stdout


def test_brief_log_follows_agent_history_retention(tmp_path):
    _run(tmp_path, r'''
from server.history_retention import cleanup_expired_history
log_brief("old", (now - timedelta(days=30)).isoformat())
log_brief("recent", (now - timedelta(days=2)).isoformat())
log_brief("unreadable", "not a time")
update_retention(human_mode="days", human_days=1, agent_mode="forever", agent_days=None)
cleanup_expired_history()
assert briefs() == ["old", "recent", "unreadable"], briefs()
update_retention(human_mode="forever", human_days=None, agent_mode="days", agent_days=7)
cleanup_expired_history()
assert briefs() == ["recent"], briefs()
''')


def test_session_only_agent_history_keeps_only_briefs_of_this_run(tmp_path):
    _run(tmp_path, r'''
from server.history_retention import cleanup_expired_history
log_brief("earlier-run", (now - timedelta(minutes=5)).isoformat())
update_retention(human_mode="forever", human_days=None, agent_mode="ephemeral", agent_days=None)
log_brief("this-run", datetime.now(timezone.utc).isoformat())
cleanup_expired_history(startup=False)
assert briefs() == ["this-run"], briefs()
''')


def test_range_deletion_removes_brief_log_rows_in_range(tmp_path):
    _run(tmp_path, r'''
from server.evidence_delete_routes import delete_evidence_range
update_retention(human_mode="forever", human_days=None, agent_mode="forever", agent_days=None)
log_brief("inside", (now - timedelta(hours=2)).isoformat())
log_brief("outside", (now - timedelta(hours=5)).isoformat())
result = delete_evidence_range((now - timedelta(hours=3)).isoformat(), (now - timedelta(hours=1)).isoformat())
assert briefs() == ["outside"], briefs()
assert result["verification"]["verified_clean"] is True, result["verification"]
''')


VOICE = r'''
from shared import offline_voice as voice
from server import offline_work_store
update_retention(human_mode="days", human_days=7, agent_mode="days", agent_days=7)
start = (now - timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
day = start.date().isoformat()
args = SimpleNamespace(day=day, zone="UTC", offset="+00:00", out=None)
phrase = "meeting zero nine zero zero until one zero zero zero"
draft = voice.interval(phrase, day, "+00:00", "UTC")
assert voice.journal_available()
status = voice.save(args, draft)
assert "journal" in status, status
saved = offline_work_store.list_days()["days"]
assert [row["category"] for packet in saved for row in packet["intervals"]] == ["meeting"], saved
assert phrase not in json.dumps(saved)
'''


def test_voice_declaration_is_removed_by_range_deletion(tmp_path):
    _run(tmp_path, VOICE + r'''
from server.evidence_delete_routes import delete_evidence_range
result = delete_evidence_range(start.isoformat(), (start + timedelta(minutes=30)).isoformat())
assert result["deleted_offline_work_days"] == 1, result
assert result["verification"]["verified_clean"] is True, result["verification"]
assert offline_work_store.list_days()["days"] == []
''')


def test_voice_declaration_expires_with_history_retention(tmp_path):
    _run(tmp_path, VOICE + r'''
from server.history_retention import cleanup_expired_history
update_retention(human_mode="ephemeral", human_days=None, agent_mode="days", agent_days=7)
assert cleanup_expired_history()["offline_days_pruned"] == 1
assert offline_work_store.list_days()["days"] == []
''')


def test_voice_helper_refuses_to_open_the_microphone_when_it_cannot_keep_the_take(tmp_path):
    out = _run(tmp_path, r'''
import sys
from shared import offline_voice as voice
update_retention(human_mode="ephemeral", human_days=None, agent_mode="days", agent_days=7)
assert not voice.journal_available()
sys.argv = ["offline_voice", "--model-dir", ".", "--day", "2026-09-10", "--zone", "UTC", "--offset=+00:00"]
try:
    voice.main()
except SystemExit as exc:
    assert exc.code == 2
else:
    raise AssertionError("main() should refuse")
assert "sounddevice" not in sys.modules and "vosk" not in sys.modules
print("refused")
''')
    assert "refused" in out
