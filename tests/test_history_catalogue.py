from __future__ import annotations

"""History lists the same sessions as a full recomputation, without re-reading old evidence."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_PRELUDE = r'''
import copy, random
from datetime import datetime, timedelta, timezone
from server import history_retention as h
from server.context_layers import factual_context_timeline
from server.db import connect, init_db, insert_events
from shared.history_policy import initialize_policy, update_retention

init_db(); initialize_policy(has_existing_evidence=False)
update_retention(human_mode="days", human_days=90, agent_mode="days", agent_days=30)
base = datetime(2026, 5, 4, 8, tzinfo=timezone.utc)
rng = random.Random(7)
count = 0

def event(session, minute, kind="focus_span", *, agent=False, offset=0, **extra):
    global count
    count += 1
    at = (base + timedelta(minutes=minute)).astimezone(timezone(timedelta(hours=offset)))
    row = {"event_id": f"e{count}", "observed_at": at.isoformat(), "device_id": "d",
           "session_id": session, "app": rng.choice(["Editor", "Google Chrome", "Slack", ""]),
           "window_title": rng.choice(["Budget", "Inbox"]), "event_type": kind,
           "duration_seconds": rng.choice([0, 12.5, 300]),
           "metadata": {"activity": {"engaged_seconds": rng.choice([0, 3.3337, 11.1])}}}
    if kind.startswith("browser_"):
        row["metadata"] = {"page": {"hostname": rng.choice(["mail.google.com", "example.com"]),
                                    "pathname": "/a", "title": "Inbox"}}
    if agent:
        row.update(source="agent", actor_id="agent:helper", event_type="agent_tool_call", app="Helper",
                   metadata={"actor_kind": "agent", "agent_name": "Helper", "operation": "tool_call",
                             "status": "success", "agent_trace": {"run_id": f"run-{session}"}})
    row.update(extra)
    return row

def history():
    rows = []
    for day in range(6):
        for step in range(40):
            minute = day * 1440 + step * rng.choice([1, 2, 9])
            rows.append(event(f"s{day}", minute, rng.choice(["focus_span", "focus_span", "browser_page", "screen_click"])))
            if step % 8 == 0:
                # One agent shares the person's session, one has its own.
                rows.append(event(f"s{day}" if day % 2 else f"a{day}", minute, agent=True))
    return rows

def full_recomputation(since=None, until=None):
    """The listing as it was derived before: every row, and the whole factual timeline."""
    start, end = h._parse(since) if since else None, h._parse(until) if until else None
    rows = [row for row in h._all_rows() if not (start or end) or (
        (at := h._parse(row["observed_at"])) is not None
        and not (start and at < start) and not (end and at >= end))]
    human = [row for row in rows if not h._is_agent(row)]
    spans = factual_context_timeline(_raw_events=human)
    out = []
    for sid in dict.fromkeys(row["session_id"] for row in human):
        mine = [row for row in human if row["session_id"] == sid]
        focus = [span for span in spans if span["session_id"] == sid]
        ends = [h._parse(row["observed_at"]) + timedelta(seconds=row["duration_seconds"]) for row in mine]
        out.append({
            "history_session_id": f"human:{sid}", "kind": "human",
            "started_at": min(h._parse(row["observed_at"]) for row in mine).isoformat(),
            "ended_at": max(ends).isoformat(), "activity_blocks": h._activity_blocks(mine),
            "event_count": len(mine),
            "engaged_seconds": round(sum(float(span["engaged_seconds"]) for span in focus), 3),
            "surfaces": sorted({span["work_surface"] or span["container_app"] for span in focus} - {""})[:20],
            "retention_mode": "days", "expires_at": (max(ends) + timedelta(days=90)).isoformat()})
    for item in h._agent_sessions([row for row in rows if h._is_agent(row)]):
        out.append({**item, "retention_mode": "days",
                    "expires_at": (h._parse(item["ended_at"]) + timedelta(days=30)).isoformat()})
    return sorted(out, key=lambda item: item["history_session_id"])

def check(**window):
    listed = h.list_history(limit=1000, **window)
    assert listed["total"] == listed["returned"] == len(listed["sessions"])
    starts = [item["started_at"] for item in listed["sessions"]]
    assert starts == sorted(starts, reverse=True)
    actual = sorted(listed["sessions"], key=lambda item: item["history_session_id"])
    expected = full_recomputation(**window)
    assert actual == expected, (actual, expected)
    return listed

parsed = []
original_event = h._event
def counting(row):
    parsed.append(row["event_id"])
    return original_event(row)
def read_by(call):
    parsed.clear(); h._event = counting
    try: call()
    finally: h._event = original_event
    return len(parsed)
'''


def _run(code: str, tmp_path: Path) -> None:
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
           "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"), "PYTHONPATH": str(ROOT)}
    result = subprocess.run([sys.executable, "-c", _PRELUDE + code], cwd=ROOT, env=env, text=True,
                            capture_output=True, timeout=120)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_listing_equals_full_recomputation_through_appends_edits_and_deletion(tmp_path):
    _run(r'''
insert_events(history())
kinds = {item["kind"] for item in check()["sessions"]}
assert kinds == {"human", "agent"}
insert_events([event("s5", 5 * 1440 + 500), event("s9", 9 * 1440), event("s2", 2 * 1440 + 700, agent=True),
               event("s1", 1440 - 5, offset=5)])
check()
for since, until in ((None, 2 * 1440), (1440 + 7, 3 * 1440 + 11), (5 * 1440 + 499, None), (30 * 1440, None)):
    window = {}
    if since is not None: window["since"] = (base + timedelta(minutes=since)).isoformat()
    if until is not None: window["until"] = (base + timedelta(minutes=until)).isoformat()
    check(**window)
with connect() as conn:
    conn.execute("UPDATE events SET app = 'Renamed' WHERE session_id = 's0' AND event_type = 'focus_span'")
assert any("Renamed" in item.get("surfaces", []) for item in check()["sessions"])
h.delete_sessions("human", ["s0"], reason="test")
assert not h._CATALOGUE  # nothing about a deleted session stays in memory
assert "human:s0" not in {item["history_session_id"] for item in check()["sessions"]}
''', tmp_path)


def test_only_sessions_with_new_events_are_read_again(tmp_path):
    _run(r'''
insert_events(history())
total = read_by(h.list_history)
with connect() as conn:
    assert total >= conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
assert read_by(h.list_history) == 0
insert_events([event("s4", 4 * 1440 + 600), event("new", 8 * 1440)])
with connect() as conn:
    s4 = conn.execute("SELECT COUNT(*) FROM events WHERE session_id = 's4'").fetchone()[0]
assert read_by(h.list_history) == s4 + 1
''', tmp_path)


def test_retention_change_and_edited_result_do_not_leak_into_the_next_listing(tmp_path):
    _run(r'''
insert_events(history())
first = h.list_history()
pristine = copy.deepcopy(first)
for item in first["sessions"]:
    item.get("surfaces", []).append("edited"); item.get("activity_blocks", []).clear()
assert h.list_history() == pristine
update_retention(human_mode="forever", human_days=None, agent_mode="days", agent_days=5)
for item in h.list_history()["sessions"]:
    if item["kind"] == "human":
        assert item["retention_mode"] == "forever" and item["expires_at"] is None
    else:
        assert h._parse(item["expires_at"]) - h._parse(item["ended_at"]) == timedelta(days=5)
''', tmp_path)


def test_an_interrupted_read_is_not_reused(tmp_path):
    _run(r'''
insert_events(history())
h.list_history()
insert_events([event("s3", 3 * 1440 + 900)])
original = h._human_session
def fail(*_args): raise RuntimeError("interrupted")
h._human_session = fail
try: h.list_history()
except RuntimeError: pass
else: raise AssertionError("expected the interruption")
h._human_session = original
check()
''', tmp_path)


def test_agent_runs_are_the_same_without_inferring_human_tasks(tmp_path):
    _run(r'''
from server.procedural_memory import derive_executions
rows = history()
rows += [event("a0", 30, agent=True, metadata={"actor_kind": "agent", "agent_name": "Helper",
         "operation": "tool_call", "status": "error", "agent_trace": {"run_id": "run-a0"}})]
rows.sort(key=lambda row: row["observed_at"])
complete = derive_executions(rows)
agents = [item for item in complete if item["actor_kind"] == "agent"]
assert agents and len(agents) < len(complete)
assert derive_executions(rows, _task_data={"tasks": []}) == agents
''', tmp_path)


def test_playbook_list_reads_only_agent_rows_of_the_same_window(tmp_path):
    _run(r'''
from server import playbooks
from server.procedural_memory import load_recent_evidence
base = datetime.now(timezone.utc) - timedelta(days=8)
insert_events(history())
since = (base + timedelta(days=1)).isoformat()
for playbooks._MAX_SOURCE_EVENTS in (100_000, 90):
    window = load_recent_evidence(limit=playbooks._MAX_SOURCE_EVENTS, since=since)
    agents = [row for row in window if row["source"] == "agent"]
    assert agents and len(agents) < len(window)
    assert playbooks._recent_agent_evidence(since) == agents
playbooks._MAX_SOURCE_EVENTS = 100_000
listed = playbooks.local_families()
assert listed and listed[0]["runs_observed"] >= playbooks.MIN_RUNS
fast = playbooks._local_runs
playbooks._local_runs = lambda **_kwargs: fast(human_context=True)
assert playbooks.local_families() == listed
''', tmp_path)
