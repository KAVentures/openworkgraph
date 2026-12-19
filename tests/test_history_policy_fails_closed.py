"""A damaged history_policy.json must fail closed, never back to "forever"."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_SETUP = r'''
import json, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from shared import history_policy as hp

def seven_days_with_tombstone():
    hp.initialize_policy(has_existing_evidence=False)
    hp.update_retention(human_mode="days", human_days=7, agent_mode="days", agent_days=7)
    hp.add_session_tombstones("human", ["deleted-session"], reason="user_deleted_session")
    return hp.policy_path()

def truncate(path):
    text = path.read_bytes()
    path.write_bytes(text[: len(text) * 2 // 3])
    return text[: len(text) * 2 // 3]

def aside(path):
    return sorted(p for p in path.parent.iterdir() if p.name.startswith("history_policy.json.unreadable-"))
'''


def _run(code: str, tmp_path: Path, timeout: int = 120) -> str:
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
        "PYTHONPATH": str(ROOT),
    })
    result = subprocess.run([sys.executable, "-c", _SETUP + code], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=timeout)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"
    return result.stdout


def test_truncated_policy_uses_shortest_retention_and_keeps_tombstones(tmp_path):
    _run(r'''
path = seven_days_with_tombstone()
damaged = truncate(path)
value = hp.read_policy()
assert value["human_retention"] == {"mode": "ephemeral", "days": None}, value["human_retention"]
assert value["agent_retention"] == {"mode": "ephemeral", "days": None}
assert value["ai_history_access"]["mode"] == "off"
assert value["onboarding_complete"] is False
assert hp.session_is_tombstoned("human", "deleted-session", policy=value)
damage = hp.policy_damage(policy=value)
assert damage and damage["reason"] == "not_valid_json" and damage["tombstones_recovered"] == 1
copies = aside(path)
assert [p.name for p in copies] == [damage["kept_aside_as"]]
assert copies[0].read_bytes() == damaged
# Reading again does not make another copy and stays damaged.
assert hp.policy_damage() is not None and len(aside(path)) == 1
''', tmp_path)


def test_automatic_writes_never_replace_damage_with_defaults(tmp_path):
    _run(r'''
path = seven_days_with_tombstone()
damaged = truncate(path)
hp.read_policy()
hp.bump_history_generation(reason="automatic")
hp.add_session_tombstones("agent", ["later-run"], reason="retention_expired")
hp.set_ai_history_access(mode="off", expires_minutes=None)
hp.update_run_memory(enabled=True, days=30)
value = json.loads(path.read_text(encoding="utf-8"))
assert value["policy_damaged"]["kept_aside_as"]
assert value["human_retention"]["mode"] == "ephemeral" and value["agent_retention"]["mode"] == "ephemeral"
assert hp.session_is_tombstoned("human", "deleted-session") and hp.session_is_tombstoned("agent", "later-run")
assert aside(path)[0].read_bytes() == damaged
''', tmp_path)


def test_wrong_typed_policy_is_damaged_not_silently_repaired(tmp_path):
    _run(r'''
path = seven_days_with_tombstone()
good = json.loads(path.read_text(encoding="utf-8"))
for mutate, reason in (
    (lambda v: v.update(human_retention="7 days"), "human_retention_missing_or_wrong_type"),
    (lambda v: v.update(agent_retention={"mode": "weekly"}), "agent_retention_invalid"),
    (lambda v: v.update(session_tombstones={"0": "deleted-session"}), "session_tombstones_wrong_type"),
    (lambda v: v.update(history_generation="three"), "history_generation_wrong_type"),
):
    value = json.loads(json.dumps(good)); mutate(value)
    path.write_text(json.dumps(value), encoding="utf-8")
    read = hp.read_policy()
    assert hp.policy_damage(policy=read)["reason"] == reason, (reason, read.get("policy_damaged"))
    assert read["human_retention"]["mode"] == "ephemeral"
    hp.update_retention(human_mode="days", human_days=7, agent_mode="days", agent_days=7)
# Legible tombstones are recovered from the damaged text (the last case).
assert hp.session_is_tombstoned("human", "deleted-session")
''', tmp_path)


def test_explicit_retention_save_replaces_damaged_policy(tmp_path):
    _run(r'''
path = seven_days_with_tombstone()
truncate(path)
hp.read_policy()
saved = hp.update_retention(human_mode="days", human_days=30, agent_mode="forever", agent_days=None)
assert "policy_damaged" not in saved
assert saved["human_retention"] == {"mode": "days", "days": 30}
assert saved["agent_retention"] == {"mode": "forever", "days": None}
assert hp.policy_damage() is None
assert hp.session_is_tombstoned("human", "deleted-session")
assert len(aside(path)) == 1  # the damaged copy is kept for the person
''', tmp_path)


def test_damaged_policy_rejects_events_from_before_the_damage(tmp_path):
    _run(r'''
path = seven_days_with_tombstone()
truncate(path)
damage = hp.policy_damage()
detected = datetime.fromisoformat(damage["detected_at"])
before = {"event_id": "a", "session_id": "other", "observed_at": (detected - timedelta(minutes=1)).isoformat()}
after = {"event_id": "b", "session_id": "other", "observed_at": (detected + timedelta(seconds=1)).isoformat()}
undated = {"event_id": "c", "session_id": "other"}
assert hp.prepare_recordable_event(before) is None
assert hp.prepare_recordable_event(undated) is None
assert hp.prepare_recordable_event(after) is not None
assert hp.prepare_recordable_event({**after, "session_id": "deleted-session"}) is None
''', tmp_path)


def test_startup_cleanup_deletes_nothing_older_while_policy_is_damaged(tmp_path):
    _run(r'''
from server.db import init_db, insert_events, connect
from server.history_retention import initialize_history_retention, cleanup_expired_history, cleanup_ephemeral_session
from server.history_routes import get_history_policy
init_db()
now = datetime.now(timezone.utc)
def event(eid, sid, at):
    return {"event_id": eid, "observed_at": at.isoformat(), "device_id": "d", "session_id": sid,
            "app": "Editor", "event_type": "focus_span", "duration_seconds": 1, "metadata": {}}
insert_events([event("old", "kept-session", now - timedelta(days=10)),
               event("recent", "kept-session", now - timedelta(hours=1))])
path = seven_days_with_tombstone()
truncate(path)
result = initialize_history_retention()
assert hp.policy_damage(policy=result) is not None
cleanup = cleanup_expired_history(startup=True)
assert cleanup["skipped"] == "history_policy_damaged" and cleanup["cleanups"] == []
assert cleanup_ephemeral_session("human", "kept-session")["skipped"] == "history_policy_damaged"
with connect() as c:
    assert c.execute("SELECT COUNT(*) FROM events WHERE session_id='kept-session'").fetchone()[0] == 2
# A session recorded entirely after the damage follows the protective rule.
detected = datetime.fromisoformat(hp.policy_damage()["detected_at"])
insert_events([event("new", "new-session", detected + timedelta(seconds=1))])
assert cleanup_ephemeral_session("human", "new-session")["sessions_deleted"] == 1
with connect() as c:
    assert c.execute("SELECT COUNT(*) FROM events WHERE session_id='new-session'").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM events WHERE session_id='kept-session'").fetchone()[0] == 2
status = get_history_policy()
assert status["policy_damaged"] is True and status["policy_damage"]["kept_aside_as"]
hp.update_retention(human_mode="days", human_days=7, agent_mode="days", agent_days=7)
assert get_history_policy()["policy_damaged"] is False
after = cleanup_expired_history(startup=True)
assert "skipped" not in after
with connect() as c:
    assert [r[0] for r in c.execute("SELECT event_id FROM events WHERE session_id='kept-session'")] == ["recent"]
''', tmp_path)


def test_missing_policy_file_is_still_the_uninitialized_fallback(tmp_path):
    _run(r'''
value = hp.read_policy()
assert hp.policy_damage(policy=value) is None
assert value["human_retention"]["mode"] == "forever"
assert not hp.policy_path().exists()
''', tmp_path)
