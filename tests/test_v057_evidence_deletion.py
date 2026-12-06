from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from shared import capture_control, evidence_deletion

ROOT = Path(__file__).resolve().parents[1]


def test_deletion_tombstone_suppresses_late_events_and_clips_duration(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    evidence_deletion.add_tombstone(
        "2026-09-23T08:05:00+00:00",
        "2026-09-23T08:06:00+00:00",
    )
    capture_control.initialize_run("2026-09-23T08:00:00+00:00")

    kept, suppressed = capture_control.filter_recordable([
        {"event_id": "inside", "observed_at": "2026-09-23T08:05:20+00:00", "duration_seconds": 0},
        {"event_id": "crossing", "observed_at": "2026-09-23T08:04:50+00:00", "duration_seconds": 30, "metadata": {}},
        {"event_id": "after", "observed_at": "2026-09-23T08:06:10+00:00", "duration_seconds": 0},
    ])
    assert suppressed == 1
    assert [row["event_id"] for row in kept] == ["crossing", "after"]
    crossing = kept[0]
    assert crossing["duration_seconds"] == 10.0
    assert crossing["metadata"]["local_deletion_clipped"] is True


def test_authenticated_delete_removes_all_local_copies_and_prevents_reappearance(tmp_path):
    code = r'''
import json
from pathlib import Path
from fastapi.testclient import TestClient

from server.db import init_db, insert_events, rows
from collector.outbox import EventOutbox
from connector.state import SyncState
from server.local_auth import ensure_api_token

DATA=Path(__import__('os').environ['WORKFLOW_OBSERVER_DATA'])
DATA.mkdir(parents=True,exist_ok=True)
(DATA/'screenshots').mkdir(parents=True,exist_ok=True)
shot=DATA/'screenshots'/'inside.jpg'; shot.write_bytes(b'test')

base={
  'schema_version':'1.0','organization_id':'','actor_id':'','device_id':'d1','sensor_id':'s1',
  'source':'desktop','session_id':'run1','app':'Editor','window_title':'Work','event_type':'screen_click',
  'duration_seconds':0,'screenshot_path':None,'metadata':{}
}
inside=dict(base,event_id='inside',observed_at='2026-09-23T08:05:20+00:00',screenshot_path=str(shot))
crossing=dict(base,event_id='crossing',observed_at='2026-09-23T08:04:50+00:00',event_type='focus_span',duration_seconds=30)
outside=dict(base,event_id='outside',observed_at='2026-09-23T08:07:00+00:00')
init_db(); assert insert_events([inside,crossing,outside])==3

with (DATA/'events.jsonl').open('w',encoding='utf-8') as handle:
    for event in (inside,crossing,outside): handle.write(json.dumps(event)+'\n')
outbox=EventOutbox(DATA/'collector_outbox.db')
for event in (inside,crossing,outside): outbox.enqueue(event)
state=SyncState(DATA/'gateway_sync_state.db'); state.set_int('last_local_event_id',1)

from server.enterprise_app import app
import server.evidence_delete_routes  # registers the additive authenticated route
headers={'Authorization':f'Bearer {ensure_api_token()}'}
with TestClient(app) as client:
    unauth=client.post('/v1/evidence/delete',json={'since':'2026-09-23T08:05:00+00:00','until':'2026-09-23T08:06:00+00:00'})
    assert unauth.status_code==401, unauth.text
    response=client.post('/v1/evidence/delete',headers=headers,json={'since':'2026-09-23T08:05:00+00:00','until':'2026-09-23T08:06:00+00:00'})
    assert response.status_code==200, response.text
    payload=response.json()
    assert payload['deleted_events']==2, payload
    assert payload['late_delivery_suppressed'] is True
    assert payload['gateway_recall_performed'] is False
    assert payload['collector_outbox_events_removed']==2
    assert payload['gateway_local_rows_marked_never_share']==2

    remaining=rows('SELECT event_id FROM events ORDER BY id')
    assert [row['event_id'] for row in remaining]==['outside'], remaining
    assert [row['event_id'] for row in rows('SELECT event_id FROM normalized_events ORDER BY id')]==['outside']
    assert [row['event_id'] for row in rows('SELECT event_id FROM context_events ORDER BY id')]==['outside']
    assert not shot.exists()
    assert [row['event_id'] for row in outbox.pending(10)]==['outside']
    assert state.skipped(1) and state.skipped(2)

    jsonl=[json.loads(line) for line in (DATA/'events.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    assert [row['event_id'] for row in jsonl]==['outside']

    # A queued/sensor event arriving after deletion cannot recreate the range.
    late=dict(base,event_id='late-inside',observed_at='2026-09-23T08:05:30+00:00')
    late_response=client.post('/v1/events',headers=headers,json={'events':[late]})
    assert late_response.status_code==200 and late_response.json()['inserted']==0, late_response.text
    assert not rows("SELECT event_id FROM events WHERE event_id='late-inside'")

audit=[json.loads(line) for line in (DATA/'evidence_deletion_audit.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
assert len(audit)==1
assert audit[0]['deleted_events']==2
assert 'event_id' not in audit[0] and 'event_ids' not in audit[0]
'''
    env=os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_MODE": "observe",
        "WORKFLOW_OBSERVER_RUN_STARTED_AT": "2026-09-23T08:00:00+00:00",
    })
    result=subprocess.run([sys.executable,"-c",code],cwd=ROOT,env=env,text=True,capture_output=True,timeout=45)
    assert result.returncode==0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_delete_route_is_registered_only_as_additive_enterprise_extension():
    runner=(ROOT/'server'/'enterprise_runner.py').read_text(encoding='utf-8')
    route=(ROOT/'server'/'evidence_delete_routes.py').read_text(encoding='utf-8')
    assert 'import server.evidence_delete_routes' in runner
    assert '@app.post("/v1/evidence/delete")' in route
    assert 'gateway_recall_performed' in route
    assert 'add_tombstone(since, until)' in route


def test_canonical_ingestion_and_deletion_serialize_both_transaction_orderings(tmp_path):
    code = r'''
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from server import db, evidence_delete
from shared import evidence_deletion, discovery_scope

START = "2026-09-23T08:05:00+00:00"
END = "2026-09-23T08:06:00+00:00"
base = {"device_id": "d", "session_id": "s", "event_type": "focus_span",
        "app": "Editor", "metadata": {}, "duration_seconds": 0}
inside = dict(base, event_id="waiting-insert", observed_at="2026-09-23T08:05:20+00:00")
db.init_db()

# The request passes initial discovery preparation but waits for a writer.
# Publish a deletion boundary before releasing the SQLite writer slot.
prepared = Event()
original_prepare = discovery_scope.prepare_recordable_event
def prepare(event, **kwargs):
    value = original_prepare(event, **kwargs)
    if event["event_id"] == "waiting-insert":
        prepared.set()
    return value
discovery_scope.prepare_recordable_event = prepare
with ThreadPoolExecutor(max_workers=1) as pool:
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        insertion = pool.submit(db.insert_events, [inside])
        assert prepared.wait(5)
        evidence_deletion.add_tombstone(START, END)
    assert insertion.result(timeout=10) == 0
discovery_scope.prepare_recordable_event = original_prepare
for table in ("events", "normalized_events", "context_events"):
    assert not db.rows(f"SELECT event_id FROM {table} WHERE event_id='waiting-insert'")

# A different request already owns the writer slot and has passed the
# final boundary check. The deletion must wait and include that new row.
start2 = "2026-09-23T09:05:00+00:00"
end2 = "2026-09-23T09:06:00+00:00"
racing = dict(base, event_id="writer-insert", observed_at="2026-09-23T09:05:20+00:00")
entered, release, deletion_started = Event(), Event(), Event()
original_insert = db._insert_event
def slow_insert(conn, table, value):
    if table == "events" and value["event_id"] == "writer-insert":
        entered.set()
        assert release.wait(10)
    return original_insert(conn, table, value)
db._insert_event = slow_insert
def delete():
    deletion_started.set()
    return evidence_delete.delete_database_range(start2, end2)
with ThreadPoolExecutor(max_workers=2) as pool:
    insertion = pool.submit(db.insert_events, [racing])
    try:
        assert entered.wait(5)
        evidence_deletion.add_tombstone(start2, end2)
        deletion = pool.submit(delete)
        assert deletion_started.wait(5)
    finally:
        release.set()
    assert insertion.result(timeout=10) == 1
    assert deletion.result(timeout=10)["deleted_events"] == 1
db._insert_event = original_insert
for table in ("events", "normalized_events", "context_events"):
    assert not db.rows(f"SELECT event_id FROM {table} WHERE event_id='writer-insert'")
assert db.insert_events([racing]) == 0

# Preserve the existing clipping contract and unaffected evidence.
crossing = dict(base, event_id="crossing", observed_at="2026-09-23T08:04:50+00:00",
                duration_seconds=30)
outside = dict(base, event_id="outside", observed_at=END)
assert db.insert_events([crossing, outside]) == 2
rows = db.rows("SELECT event_id,duration_seconds FROM events ORDER BY id")
assert [(row["event_id"], row["duration_seconds"]) for row in rows] == [
    ("crossing", 10.0), ("outside", 0.0)]
'''
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_MODE": "observe",
        "WORKFLOW_OBSERVER_RUN_STARTED_AT": "2026-09-23T08:00:00+00:00",
    })
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=45)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


_REGISTRY_START = "2026-09-23T08:05:00+00:00"
_REGISTRY_END = "2026-09-23T08:06:00+00:00"


@pytest.mark.parametrize("registry_name", ["evidence", "conversation"])
@pytest.mark.parametrize("bad", [
    b"{", b"null", b"[]", b"{}", b'{"version":2,"intervals":[]}',
    b'{"version":true,"intervals":[]}', b'{"version":1,"intervals":null}',
    b'{"version":1,"intervals":[{}]}',
    b'{"version":1,"intervals":[{"since":"bad","until":"2026-09-23T08:06:00+00:00"}]}',
    b'{"version":1,"intervals":[],"intervals":[]}', b"\xff",
])
def test_unreadable_deletion_registry_is_never_an_empty_registry(tmp_path, monkeypatch, registry_name, bad):
    from shared import conversation_deletion
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    module = evidence_deletion if registry_name == "evidence" else conversation_deletion
    path = module.state_path()
    assert module.read_state() == {"version": 1, "intervals": []}
    path.write_bytes(bad)
    with pytest.raises(evidence_deletion.DeletionStateUnavailable):
        module.read_state()
    with pytest.raises(evidence_deletion.DeletionStateUnavailable):
        module.add_tombstone(_REGISTRY_START, _REGISTRY_END)
    assert path.read_bytes() == bad


def test_missing_evidence_registry_with_prior_audit_is_not_initialized_again(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    evidence_deletion.audit_path().write_text('{"deleted_events":1}\n')
    assert not evidence_deletion.state_path().exists()
    with pytest.raises(evidence_deletion.DeletionStateUnavailable, match="missing despite prior audit"):
        evidence_deletion.read_state()
    with pytest.raises(evidence_deletion.DeletionStateUnavailable):
        evidence_deletion.add_tombstone(_REGISTRY_START, _REGISTRY_END)
    assert not evidence_deletion.state_path().exists()


def test_explicit_root_does_not_accidentally_read_another_installation(tmp_path, monkeypatch):
    from shared import conversation_deletion
    local, other = tmp_path / "local", tmp_path / "other"
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(local))
    evidence_deletion.add_tombstone(_REGISTRY_START, _REGISTRY_END)
    conversation_deletion.add_tombstone(_REGISTRY_START, _REGISTRY_END)
    assert evidence_deletion.read_state(root=other)["intervals"] == []
    assert conversation_deletion.read_state(root=other)["intervals"] == []
    assert evidence_deletion.timestamp_is_deleted(_REGISTRY_START)
    assert conversation_deletion.is_deleted(_REGISTRY_START)


def test_overlapping_stored_evidence_is_not_clipped_for_export():
    state = {"intervals": [{"since": _REGISTRY_START, "until": _REGISTRY_END}]}
    crossing = {"observed_at": "2026-09-23T08:04:50+00:00", "duration_seconds": 30}
    assert evidence_deletion.event_intersects_deleted_range(crossing, state=state)
    clipped = evidence_deletion.prepare_recordable_event(crossing, state=state)
    assert clipped["duration_seconds"] == 10
    assert not evidence_deletion.event_intersects_deleted_range(clipped, state=state)
    assert not evidence_deletion.event_intersects_deleted_range({"observed_at": _REGISTRY_END}, state=state)
    assert evidence_deletion.event_intersects_deleted_range({"observed_at": _REGISTRY_START}, state=state)
    for malformed in ({"observed_at": "unknown"}, {"observed_at": _REGISTRY_END, "duration_seconds": float("inf")},
                      {"observed_at": _REGISTRY_END, "duration_seconds": -1}):
        with pytest.raises(ValueError):
            evidence_deletion.event_intersects_deleted_range(malformed, state=state)


@pytest.mark.parametrize("registry_name", ["evidence", "conversation"])
def test_concurrent_registry_mutations_preserve_every_disjoint_interval(tmp_path, registry_name):
    code = r'''
import sys, time
from datetime import datetime, timedelta, timezone
from shared import evidence_deletion as e, conversation_deletion as c
module = e if sys.argv[1] == "evidence" else c
offset = int(sys.argv[2])
actual = e._read_interval_state
def slow_read(*args, **kwargs):
    value = actual(*args, **kwargs)
    time.sleep(.015)
    return value
e._read_interval_state = slow_read
c._read_interval_state = slow_read
base = datetime(2026, 9, 23, tzinfo=timezone.utc)
for i in range(offset, offset + 10):
    start = base + timedelta(minutes=2*i)
    module.add_tombstone(start.isoformat(), (start+timedelta(minutes=1)).isoformat())
'''
    from shared import conversation_deletion
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path)}
    children = []
    try:
        for offset in (0, 10):
            children.append(subprocess.Popen([sys.executable, "-c", code, registry_name, str(offset)],
                cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
        for child in children:
            out, err = child.communicate(timeout=25)
            assert child.returncode == 0, (out, err)
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.communicate()
    module = evidence_deletion if registry_name == "evidence" else conversation_deletion
    state = module.read_state(root=tmp_path)
    assert len(state["intervals"]) == 20
    assert state["intervals"][0]["since"] == "2026-09-23T00:00:00+00:00"
    assert state["intervals"][-1]["until"] == "2026-09-23T00:39:00+00:00"


def test_registry_read_rejects_nonregular_files(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    evidence_deletion.state_path().mkdir()
    with pytest.raises(evidence_deletion.DeletionStateUnavailable):
        evidence_deletion.read_state()


def test_registry_lock_timeout_leaves_existing_state_untouched(tmp_path, monkeypatch):
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    evidence_deletion.add_tombstone(_REGISTRY_START, _REGISTRY_END)
    path = evidence_deletion.state_path()
    before = path.read_bytes()
    entered, release = Event(), Event()
    def hold():
        with evidence_deletion._registry_writer(path):
            entered.set()
            assert release.wait(5)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(hold)
        try:
            assert entered.wait(5)
            with pytest.raises(evidence_deletion.DeletionStateUnavailable, match="lock unavailable"):
                with evidence_deletion._registry_writer(path, timeout=.05):
                    pytest.fail("contended registry lock was acquired")
            assert path.read_bytes() == before
        finally:
            release.set()
        future.result(timeout=5)


def test_auxiliary_rewrite_preserves_unclassifiable_bytes_and_reports_uncertainty(tmp_path, monkeypatch):
    from server import evidence_delete, evidence_deletion_receipt
    monkeypatch.setattr(evidence_delete, "DATA_DIR", tmp_path)
    path = tmp_path / "events.jsonl"
    rotated = tmp_path / "events.jsonl.1"
    inside = json.dumps({"event_id": "inside", "observed_at": _REGISTRY_START}).encode() + b"\n"
    outside = json.dumps({"event_id": "outside", "observed_at": _REGISTRY_END}).encode() + b"\n"
    malformed = b'{"missing":true}\n{"broken":\n\xff\n'
    path.write_bytes(inside + malformed + outside)
    rotated.write_bytes(inside + outside)
    assert evidence_deletion_receipt._jsonl([path, rotated], _REGISTRY_START, _REGISTRY_END) == (2, 3)
    assert evidence_delete.rewrite_jsonl_range(_REGISTRY_START, _REGISTRY_END) == 2
    assert path.read_bytes() == malformed + outside
    assert rotated.read_bytes() == outside
    assert evidence_deletion_receipt._jsonl([path, rotated], _REGISTRY_START, _REGISTRY_END) == (0, 3)


def test_recorder_respects_deletion_and_retains_queue_when_auxiliary_write_fails(tmp_path, monkeypatch):
    from collector import main
    from collector.outbox import EventOutbox
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setattr(main, "LOCAL_DIR", tmp_path)
    queue = EventOutbox(tmp_path / "queue.db")
    evidence_deletion.add_tombstone(_REGISTRY_START, _REGISTRY_END)
    health = {}
    base = {"device_id": "d", "session_id": "s", "event_type": "focus_span",
            "app": "Editor", "metadata": {}, "duration_seconds": 0}
    inside = dict(base, event_id="inside", observed_at=_REGISTRY_START)
    crossing = dict(base, event_id="crossing", observed_at="2026-09-23T08:04:50+00:00", duration_seconds=30)
    outside = dict(base, event_id="outside", observed_at=_REGISTRY_END)
    assert main.persist_event(inside, queue, health=health) is False
    assert main.persist_event(crossing, queue, health=health) is False
    assert main.persist_event(outside, queue, health=health) is True
    assert health == {}
    assert [row["event_id"] for row in queue.pending()] == ["outside"]
    assert [json.loads(line)["event_id"] for line in (tmp_path/"events.jsonl").read_text().splitlines()] == ["outside"]

    path = evidence_deletion.state_path()
    saved = path.read_bytes()
    path.write_bytes(b"{")
    assert main.persist_event(dict(outside, event_id="uncertain"), queue, health=health) is False
    assert health == {"persistence_errors": 1}
    assert [row["event_id"] for row in queue.pending()] == ["outside"]
    path.write_bytes(saved)
    def disk_error(event):
        raise OSError("synthetic disk error")
    monkeypatch.setattr(main, "append_local", disk_error)
    assert main.persist_event(dict(outside, event_id="queued-only"), queue, health=health) is True
    assert health == {"persistence_errors": 2}
    assert [row["event_id"] for row in queue.pending()] == ["outside", "queued-only"]


def test_recorder_startup_sanitization_does_not_erase_unknown_auxiliary_lines(tmp_path, monkeypatch):
    from collector import main
    monkeypatch.setattr(main, "LOCAL_DIR", tmp_path)
    raw = b'{"event_id":"valid","observed_at":"2026-09-23T08:06:00+00:00"}\n{\n\xff\n'
    path = tmp_path / "events.jsonl"
    path.write_bytes(raw)
    main._sanitize_existing_jsonl()
    lines = path.read_bytes().splitlines(keepends=True)
    assert json.loads(lines[0])["event_id"] == "valid"
    assert lines[1:] == [b"{\n", b"\xff\n"]


def test_corrupt_registry_or_unclassifiable_auxiliary_evidence_never_claims_verified_deletion(tmp_path):
    code = r'''
import os
from pathlib import Path
from fastapi.testclient import TestClient
from server.db import init_db, insert_events
from server.local_auth import ensure_api_token
from connector.state import SyncState
from shared import evidence_deletion
from server.enterprise_app import app
import server.evidence_delete_routes
DATA=Path(os.environ["WORKFLOW_OBSERVER_DATA"])
init_db()
body={"since":"2026-09-23T08:05:00+00:00","until":"2026-09-23T08:06:00+00:00"}
state=SyncState(DATA/"gateway_sync_state.db")
path=evidence_deletion.state_path()
bad=b'{"private":"SYNTHETIC PRIVATE CONTENT"'
path.write_bytes(bad)
headers={"Authorization":f"Bearer {ensure_api_token()}"}
with TestClient(app) as client:
    failed=client.post("/v1/evidence/delete",headers=headers,json=body)
    assert failed.status_code==500,failed.text
    assert "No successful deletion is claimed" in failed.text
    assert "SYNTHETIC PRIVATE CONTENT" not in failed.text
    assert state.get_bool("sharing_paused")
    assert path.read_bytes()==bad
    try:
        insert_events([{"event_id":"late","observed_at":body["since"],"device_id":"d",
                        "session_id":"s","event_type":"focus_span","metadata":{}}])
    except evidence_deletion.DeletionStateUnavailable:
        pass
    else:
        raise AssertionError("Corrupt registry must not authorize insertion")
    # Simulate an operator restoring a known-good empty registry for this
    # fresh synthetic installation, then exercise receipt uncertainty.
    path.write_text('{"version":1,"intervals":[]}')
    state.set_bool("sharing_paused",False)
    (DATA/"events.jsonl").write_bytes(b"{\n\xff\n")
    result=client.post("/v1/evidence/delete",headers=headers,json=body)
    assert result.status_code==200,result.text
    value=result.json()
    assert value["verification"]["verified_clean"] is False
    assert value["verification"]["unclassifiable_collector_jsonl_rows"]==2
    assert value["sharing_paused_after_unverified_deletion"] is True
    assert state.get_bool("sharing_paused")
    assert (DATA/"events.jsonl").read_bytes()==b"{\n\xff\n"
'''
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path/"data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path/"auth"),
           "WORKFLOW_OBSERVER_MODE": "observe"}
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


@pytest.mark.parametrize("channel", ["events", "messages"])
def test_split_gateway_delivery_rechecks_deletion_before_every_request(tmp_path, monkeypatch, channel):
    import httpx
    from connector import sync
    from shared import conversation_deletion
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    module = evidence_deletion if channel == "events" else conversation_deletion
    snapshot = module.read_state()
    calls = []
    def push(client, url, items):
        calls.append(items)
        # Simulate a deletion during a request that then receives a batch
        # validation rejection. No subsequent split request may be sent.
        module.add_tombstone(_REGISTRY_START, _REGISTRY_END)
        response = httpx.Response(422, request=httpx.Request("POST", url))
        response.raise_for_status()
    def before_send():
        if module.read_state() != snapshot:
            raise evidence_deletion.DeletionStateUnavailable("Deletion state changed")
    if channel == "events":
        monkeypatch.setattr(sync, "_push_batch", push)
        deliver = sync._push_batch_resilient
        items = [{"event_id": "a"}, {"event_id": "b"}]
    else:
        monkeypatch.setattr(sync, "_push_agent_message_batch", push)
        deliver = sync._push_agent_message_batch_resilient
        items = [{"message_ref": "a"}, {"message_ref": "b"}]
    with pytest.raises(evidence_deletion.DeletionStateUnavailable, match="state changed"):
        deliver(object(), "https://synthetic.invalid", items, before_send=before_send)
    assert calls == [items]


def test_gateway_message_cursor_excludes_only_opted_in_conversation_tombstones(tmp_path, monkeypatch):
    from connector import sync
    from connector.state import SyncState
    from shared import conversation_deletion
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setattr(sync, "STOP", False)
    state = SyncState(tmp_path/"sync.db")
    evidence_deletion.add_tombstone(_REGISTRY_START, _REGISTRY_END)
    rows = [(1, {"message_ref":"a","observed_at":_REGISTRY_START}),
            (2, {"message_ref":"b","observed_at":_REGISTRY_END})]
    monkeypatch.setattr(sync, "_read_local_agent_message_rows",
                        lambda db, cursor, limit: [(i,m) for i,m in rows if i>cursor])
    monkeypatch.setattr(sync, "read_discovery_state", lambda **kwargs: {})
    transmitted = []
    def send(client, url, messages):
        transmitted.extend(m["message_ref"] for m in messages)
        return {m["message_ref"] for m in messages}
    monkeypatch.setattr(sync, "_push_agent_message_batch", send)
    kwargs = {"url":"https://synthetic.invalid", "db_path":tmp_path/"workflow_observer.db",
              "state":state, "policy":{"allow_agent_session_messages":True}, "batch_size":100}
    assert sync._sync_agent_session_messages(object(), **kwargs) == 2
    assert transmitted == ["a","b"]
    state.set_int("last_local_agent_message_id",0)
    transmitted.clear()
    conversation_deletion.add_tombstone(_REGISTRY_START, _REGISTRY_END)
    assert sync._sync_agent_session_messages(object(), **kwargs) == 1
    assert transmitted == ["b"]
    assert state.get_int("last_local_agent_message_id",0) == 2
    state.set_int("last_local_agent_message_id",0)
    transmitted.clear()
    conversation_deletion.state_path().write_bytes(b"{")
    with pytest.raises(evidence_deletion.DeletionStateUnavailable):
        sync._sync_agent_session_messages(object(), **kwargs)
    assert transmitted == []
    assert state.get_int("last_local_agent_message_id",0) == 0
