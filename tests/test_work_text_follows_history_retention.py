"""Opted-in browser work text never outlives the person's history retention.

Work text keeps its own retention (7 days by default, at most 30). When the
main history retention is shorter, or ephemeral, the shorter one wins.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

IMPORTS = r'''
from datetime import datetime, timedelta, timezone
from server import work_text_capture as wt
from server.db import init_db
from server.history_retention import cleanup_expired_history
from shared.history_policy import update_retention

init_db()
now = datetime.now(timezone.utc)
'''

PRELUDE = IMPORTS + r'''

def snapshot(days_ago, title):
    observed = (now - timedelta(days=days_ago)).isoformat()
    with wt._conn() as db:
        db.execute(
            "INSERT INTO work_text (observed_at, expires_at, hostname, page_title, kind, redacted_text, digest) "
            "VALUES (?, ?, 'docs.example', ?, 'page', 'body', ?)",
            (observed, (now + timedelta(days=30)).isoformat(), title, title))
        db.commit()

def titles():
    with wt._conn() as db:
        return sorted(row[0] for row in db.execute("SELECT page_title FROM work_text"))

snapshot(5, "five-days-old")
snapshot(0.1, "fresh")
'''


def _run(code: str, tmp_path: Path, prelude: str = PRELUDE) -> None:
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
        "PYTHONPATH": str(ROOT),
    })
    result = subprocess.run([sys.executable, "-c", prelude + code], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=180)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_shorter_history_retention_prunes_work_text(tmp_path):
    _run(r'''
update_retention(human_mode="days", human_days=1, agent_mode="forever", agent_days=None)
result = cleanup_expired_history(startup=False)
assert result["work_text_pruned"] == 1, result
assert titles() == ["fresh"]
''', tmp_path)


def test_longer_or_forever_history_keeps_work_texts_own_retention(tmp_path):
    _run(r'''
update_retention(human_mode="days", human_days=30, agent_mode="days", agent_days=1)
assert cleanup_expired_history(startup=False)["work_text_pruned"] == 0
update_retention(human_mode="forever", human_days=None, agent_mode="forever", agent_days=None)
assert cleanup_expired_history(startup=True)["work_text_pruned"] == 0
assert titles() == ["five-days-old", "fresh"]
''', tmp_path)


def test_ephemeral_history_clears_work_text_at_startup(tmp_path):
    _run(r'''
update_retention(human_mode="ephemeral", human_days=None, agent_mode="forever", agent_days=None)
assert cleanup_expired_history(startup=False)["work_text_pruned"] == 0
assert cleanup_expired_history(startup=True)["work_text_pruned"] == 2
assert titles() == []
''', tmp_path)


def test_no_work_text_database_is_created_by_retention(tmp_path):
    # Never create the database here: deleting a just-written SQLite file can
    # fail on Windows while another process (such as a scanner) holds it.
    _run(r'''
assert not wt._DB.exists()
update_retention(human_mode="days", human_days=1, agent_mode="forever", agent_days=None)
assert cleanup_expired_history(startup=False)["work_text_pruned"] == 0
update_retention(human_mode="ephemeral", human_days=None, agent_mode="forever", agent_days=None)
assert cleanup_expired_history(startup=True)["work_text_pruned"] == 0
assert not wt._DB.exists()
''', tmp_path, prelude=IMPORTS)


def test_ephemeral_session_end_clears_work_text(tmp_path):
    _run(r'''
from server.history_retention import cleanup_ephemeral_session
update_retention(human_mode="days", human_days=30, agent_mode="ephemeral", agent_days=None)
assert "work_text_pruned" not in cleanup_ephemeral_session("human", "s1")
assert "work_text_pruned" not in cleanup_ephemeral_session("agent", "a1")
assert titles() == ["five-days-old", "fresh"]
update_retention(human_mode="ephemeral", human_days=None, agent_mode="forever", agent_days=None)
assert cleanup_ephemeral_session("human", "s1")["work_text_pruned"] == 2
assert titles() == []
''', tmp_path)
