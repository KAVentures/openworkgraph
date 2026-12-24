"""Faults at the boundaries that decide whether a retained feed loses or repeats events (#1572).

The provider is a real HTTP server on a loopback port. Only the address is rewritten: requests, responses,
retained event log, checkpoint, lease and worker are the shipped code.
"""
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest

from server import enterprise_connector_operations as ops
from server import enterprise_rest_feed as rest
from server import event_log_workspace as workspace
from server import local_scheduler as scheduler

ROOT = Path(__file__).resolve().parents[1]
URL = "https://customer.example.com/events"
ENV = "OWG_REST_TOKEN_TEST"
TOKEN = "private-test-token-123456"


class Source:
    """A change feed over ``records`` (identity -> (changed, step)), read with half-open windows and cursors."""

    def __init__(self):
        self.records, self.requests, self.fault, self.date = {}, [], None, lambda: datetime.now(timezone.utc)
        source = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def date_time_string(self, timestamp=None):
                return format_datetime(source.date(), usegmt=True)

            def answer(self, status, body, headers=()):
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                query = dict(parse_qsl(urlsplit(self.path).query))
                source.requests.append(query)
                if source.fault and source.fault(self, query):
                    return
                self.answer(200, json.dumps(source.page(query)).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        assert self.port != 8787
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def page(self, query):
        since, before = rest._stamp(query["updated_since"]), rest._stamp(query["updated_before"])
        rows = [{"id": k, "case": "case-1", "step": step, "time": rest._iso(at), "changed": rest._iso(at), "actor": "u"}
                for k, (at, step) in sorted(self.records.items()) if since <= at < before]
        start, size = int(query.get("cursor", "0")), int(query["limit"])
        return {"records": rows[start:start + size],
                "next_cursor": str(start + size) if start + size < len(rows) else None}

    def client(self, **kwargs):
        port = self.port

        class Loopback(httpx.HTTPTransport):
            def handle_request(self, request):
                request.url = request.url.copy_with(scheme="http", host="127.0.0.1", port=port)
                return super().handle_request(request)
        return httpx.Client(transport=Loopback(), **kwargs)


@pytest.fixture
def source():
    value = Source()
    yield value
    value.server.shutdown()
    value.server.server_close()


@pytest.fixture(autouse=True)
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scheduler, "DATA_DIR", tmp_path)
    monkeypatch.setenv("OWG_REST_ALLOWED_ENDPOINTS", json.dumps([URL]))
    monkeypatch.setenv(ENV, TOKEN)
    monkeypatch.setattr(scheduler, "_recording", lambda: True)


def feed(source, *, records=7, **overrides):
    since = (datetime.now(timezone.utc) - timedelta(days=2)).replace(microsecond=0)
    p = rest.create({"name": "Customer events", "endpoint": URL, "credential_env": ENV, "initial_since": since.isoformat(),
                     "window_hours": 24, "overlap_minutes": 60, "page_size": 3,
                     "mapping": {"event_id": "id", "case_id": "case", "activity": "step", "event_time": "time",
                                 "change_time": "changed", "resource": "actor"},
                     "confirm_configuration": True, "confirm_activity_labels": True, **overrides})
    for i in range(records):
        source.records[f"event-{i}"] = (since + timedelta(hours=1 + i), f"Step {i}")
    return p, since


def read(p, source):
    return rest.run(p["profile_id"], p["revision"], confirm_reads=True, confirm_retention=True, client_factory=source.client)


def state():
    return rest.inventory()["profiles"][0]


def retained():
    """Every retained activity, with repeats."""
    logs = workspace.list_logs()["logs"]
    if not logs:
        return []
    assert len(logs) == 1
    with workspace._LOCK:
        c = workspace._connect()
        try:
            return [r[0] for r in c.execute("SELECT activity FROM events WHERE log_id=? ORDER BY activity",
                                            [logs[0]["log_id"]]).fetchall()]
        finally:
            c.close()


def steps(n):
    return [f"Step {i}" for i in range(n)]


def second_page(action):
    def fault(handler, query):
        if query.get("cursor") != "3":
            return False
        action(handler)
        return True
    return fault


def drop(handler):
    handler.close_connection = True
    handler.connection.close()


FAULTS = {
    "server error": (lambda h: h.answer(503, b"private provider error"), "provider_http_failure", "Run the window again"),
    "rate limit": (lambda h: h.answer(429, b"", [("Retry-After", "90")]), "provider_rate_limited", "asked for a pause"),
    "dropped connection": (drop, "provider_transport_failure", "Run the window again"),
    "expired credential": (lambda h: h.answer(401, b""), "source_access_denied", "has not expired"),
    "redirect": (lambda h: h.answer(302, b"", [("Location", "https://other.example.com/")]), "provider_http_failure",
                 "Run the window again"),
    "truncated JSON": (lambda h: h.answer(200, b'{"records":['), "invalid_provider_json", "changed field"),
    "changed schema": (lambda h: h.answer(200, json.dumps({"records": [{"identifier": "event-3"}], "next_cursor": None}).encode()),
                       "missing_mapped_source_field", "changed field"),
}


@pytest.mark.parametrize("name", FAULTS)
def test_fault_on_the_second_page_retains_nothing_and_the_retry_is_exact(source, name):
    action, code, advice = FAULTS[name]
    p, since = feed(source)
    source.fault = second_page(action)
    with pytest.raises(rest.FeedError) as error:
        read(p, source)
    assert error.value.code == code and retained() == []
    failed = state()
    assert failed["checkpoint"] is None and failed["status"] == "failed" and failed["last_result"]["error"] == code
    assert advice in failed["next_step"] and "private" not in failed["next_step"]
    source.fault = None
    if name == "rate limit":
        assert failed["retry_not_before"] > time.time() + 80
        with workspace._LOCK:
            c = rest._connect()
            live = rest._get(c, p["profile_id"])
            live["retry_not_before"] = 0
            rest._put(c, live)
            c.close()
    done = read(p, source)
    assert retained() == steps(7) and done["next_step"] is None
    assert rest._stamp(done["checkpoint"]) == since + timedelta(hours=24)


@pytest.mark.parametrize("when", ["before_commit", "after_commit"])
def test_killed_process_neither_loses_nor_repeats_events(source, tmp_path, monkeypatch, when):
    p, since = feed(source)
    code = f'''
import os, httpx
from server import enterprise_rest_feed as rest, event_log_workspace as workspace
# On Windows os._exit still unloads libraries under DuckDB's running threads, which can crash; os.kill ends it at once.
die = (lambda: os.kill(os.getpid(), 42)) if os.name == "nt" else (lambda: os._exit(42))
if {when!r} == "before_commit":
    # Events are appended and the new checkpoint is written, inside the still open transaction.
    put = rest._put
    def kill(conn, value):
        put(conn, value)
        if value["checkpoint"]:
            assert conn.execute("SELECT count(*) FROM events").fetchone()[0] == 7
            die()
    rest._put = kill
else:
    load = workspace.import_log
    def kill(*args, **kwargs):
        load(*args, **kwargs)
        die()
    workspace.import_log = kill
class Loopback(httpx.HTTPTransport):
    def handle_request(self, request):
        request.url = request.url.copy_with(scheme="http", host="127.0.0.1", port={source.port})
        return super().handle_request(request)
rest.run({p["profile_id"]!r}, 1, confirm_reads=True, confirm_retention=True,
         client_factory=lambda **kw: httpx.Client(transport=Loopback(), **kw))
'''
    child = subprocess.run([sys.executable, "-X", "faulthandler", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                           env={**os.environ, "PYTHONPATH": str(ROOT), "WORKFLOW_OBSERVER_DATA": str(tmp_path)})
    assert child.returncode == 42, child.stderr
    if when == "after_commit":
        assert retained() == steps(7) and rest._stamp(state()["checkpoint"]) == since + timedelta(hours=24)
    else:
        assert retained() == [] and state()["checkpoint"] is None and state()["status"] == "running"
        with pytest.raises(rest.FeedError, match="rest_run_in_progress"):
            read(p, source)
        later = time.time() + rest.LEASE_SECONDS + 1
        monkeypatch.setattr(time, "time", lambda: later)
        stuck = state()
        assert stuck["status"] == "interrupted" and "reconciliation action" in stuck["next_step"]
        with pytest.raises(rest.FeedError, match="expired_routine_intent_requires_reconciliation"):
            read(p, source)
        from server import enterprise_routine_reconciliation as routine
        intent = routine.inventory()["intents"][0]
        reviewed = {k: intent[k] for k in ("profile_id", "revision", "run_id")}
        plan = routine.preview(reviewed)
        routine.apply({**reviewed, "reviewed_at": plan["reviewed_at"],
                       "plan_sha256": plan["plan_sha256"], **{k: True for k in routine.Apply.model_fields
                                                              if k.startswith("confirm_")}})
        p = state()
        if not p["enabled"]:
            p = rest.change(p["profile_id"], p["revision"], True)
    done = read(p, source)
    assert retained() == steps(7) and rest._stamp(done["checkpoint"]) > since + timedelta(hours=23)


def test_second_worker_is_refused_and_a_lease_that_expires_during_a_slow_page_cannot_commit(source):
    p, _ = feed(source)

    def overtaken(handler, query):
        if query.get("cursor") == "3":
            with pytest.raises(rest.FeedError, match="rest_run_in_progress"):
                read(p, source)
            with workspace._LOCK:
                c = rest._connect()
                live = rest._get(c, p["profile_id"])
                live["lease_until"] = time.time() - 1
                rest._put(c, live)
                c.close()
            source.fault = None
        return False
    source.fault = overtaken
    with pytest.raises(rest.FeedError):
        read(p, source)
    assert source.fault is None, "the overlapping attempt was not refused"
    assert retained() == [] and state()["checkpoint"] is None


def test_provider_that_trickles_bytes_cannot_outlast_the_read_budget(source, monkeypatch):
    p, _ = feed(source)
    monkeypatch.setattr(rest, "MAX_SECONDS", 1)

    def trickle(handler, query):
        body = json.dumps(source.page(query)).encode()
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        try:
            for value in body:
                handler.wfile.write(bytes([value]))
                time.sleep(0.05)
        except OSError:
            handler.close_connection = True
        return True
    source.fault = trickle
    started = time.monotonic()
    with pytest.raises(rest.FeedError, match="read_time_budget_exceeded"):
        read(p, source)
    assert time.monotonic() - started < 5
    assert retained() == [] and state()["checkpoint"] is None and "Run the window again" in state()["next_step"]


def test_every_feed_checks_its_deadline_on_each_received_chunk():
    for path in (ROOT / "server").glob("*.py"):
        assert "iter_bytes(chunk_size" not in path.read_text(encoding="utf-8"), \
            f"{path.name}: a sized read waits for a full chunk, so a slow provider never reaches the deadline check"


def test_local_clock_ahead_of_the_provider_does_not_skip_events(source):
    now = datetime.now(timezone.utc)
    p, _ = feed(source, records=0, initial_since=(now - timedelta(hours=5)).isoformat())
    source.records["event-0"] = (now - timedelta(hours=4), "Step 0")
    source.date = lambda: datetime.now(timezone.utc) - timedelta(hours=2)
    with pytest.raises(rest.FeedError, match="provider_clock_behind_requested_window"):
        read(p, source)
    held = state()
    assert held["checkpoint"] is None and retained() == [] and "date and time on this computer" in held["next_step"]
    # Created now by the provider's clock: a checkpoint at the local "now" would have been two hours past it.
    source.records["event-1"] = (now - timedelta(hours=2), "Step 1")
    # Drift within the overlap is what the overlap is for.
    source.date = lambda: datetime.now(timezone.utc) - timedelta(minutes=50)
    assert read(p, source)["events_added"] == 2
    assert retained() == steps(2)


def test_equal_times_on_window_edges_late_arrivals_and_source_deletions(source):
    p, since = feed(source, records=0)
    edge = since + timedelta(hours=24)
    for i, at in enumerate([since, edge - timedelta(microseconds=1), edge, edge, edge + timedelta(minutes=1)]):
        source.records[f"event-{i}"] = (at, f"Step {i}")
    first = read(p, source)
    assert rest._stamp(first["checkpoint"]) == edge and retained() == steps(2)
    # Between the windows one retained record disappears at the source and one arrives late, inside the overlap.
    del source.records["event-1"]
    source.records["event-5"] = (edge - timedelta(minutes=30), "Step 5")
    second = read(p, source)
    assert second["events_added"] == 4 and retained() == steps(6)
    assert rest._stamp(second["checkpoint"]) > edge


def test_record_changed_after_retention_stops_the_feed_and_says_why(source):
    p, since = feed(source, records=1)
    source.records["event-0"] = (since + timedelta(hours=23, minutes=30), "Step 0")
    first = read(p, source)
    source.records["event-0"] = (since + timedelta(hours=23, minutes=30), "Changed")
    source.records["event-1"] = (since + timedelta(hours=25), "Step 1")
    with pytest.raises(rest.FeedError, match="retention_or_source_failed_source_changed_retained_event"):
        read(first, source)
    held = state()
    assert held["checkpoint"] == first["checkpoint"] and retained() == ["Step 0"]
    assert "different details for an event that is already retained" in held["next_step"]


def test_credential_replaced_during_a_read_commits_nothing(source, monkeypatch):
    p, _ = feed(source)

    def rotate(handler, query):
        monkeypatch.setenv(ENV, "private-test-token-replaced")
        return False
    source.fault = rotate
    with pytest.raises(rest.FeedError, match="credential_changed_reconfigure_required"):
        read(p, source)
    held = state()
    assert retained() == [] and held["checkpoint"] is None and held["credential_binding_available"] is False
    assert "stored credential" in held["next_step"] and "replaced" not in held["next_step"]
    monkeypatch.setenv(ENV, TOKEN)
    source.fault = None
    read(p, source)
    assert retained() == steps(7)


def test_labels_that_look_like_file_syntax_are_retained_unchanged(source):
    p, since = feed(source, records=0)
    labels = ['a,b', 'say "hi"', "it's", "#1", "x;y", "NULL", "null", " padded ", "=1+1", "Prüfung", "100%", "\\N", "0012"]
    for i, label in enumerate(labels):
        source.records[f"event-{i}"] = (since + timedelta(hours=1, minutes=i), label)
    read(p, source)
    assert sorted(retained()) == sorted(labels)


@pytest.mark.skipif(os.name != "posix", reason="dedicated POSIX worker")
@pytest.mark.parametrize("fault,receipt,pause", [
    ("credential", ("blocked", "local_profile_unavailable"), "local_profile_unavailable"),
    ("changed record", ("failed", "source_failed"), None),
    ("other rate limit code", ("failed", "rate_limited"), None),
])
def test_gateway_receipt_tells_the_administrator_what_happened(source, tmp_path, monkeypatch, fault, receipt, pause):
    from gateway.connector_jobs import Claim, Create, JobError, Jobs, Receipt, profile_digest
    from gateway.db import GatewayDB
    from server.enterprise_connector_worker import Worker
    p, since = feed(source, records=1)
    source.records["event-0"] = (since + timedelta(hours=23, minutes=30), "Step 0")
    p = read(p, source)
    db = GatewayDB("sqlite:///" + str(tmp_path / "gateway.db"))
    db.init()
    jobs = Jobs(db)
    jobs.initialize()
    made = jobs.create(Create(organization_id="customer", name="Feed", provider="rest", profile_id=p["profile_id"],
                              profile_revision=p["revision"], profile_sha256=profile_digest(p), interval_minutes=15,
                              confirm_dispatch=True, confirm_counts_only_receipts=True), "admin:fixture")

    def gateway(request):
        token, body = request.headers["Authorization"].removeprefix("Bearer "), json.loads(request.content)
        try:
            return httpx.Response(200, json=jobs.claim(token, Claim.model_validate(body)) if request.url.path.endswith("/claim")
                                  else jobs.complete(token, Receipt.model_validate(body)))
        except JobError as error:
            return httpx.Response(error.status, json={"detail": error.code})
    worker = Worker(gateway="https://gateway.example.test", token=made["worker_token"], organization="customer",
                    job=made["job"]["job_id"], profile_id=p["profile_id"], revision=p["revision"], digest=profile_digest(p),
                    outbox=tmp_path / "outbox",
                    client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(gateway), **kw))
    if fault == "credential":
        def rotate(handler, query):
            monkeypatch.setenv(ENV, "private-test-token-replaced")
            return False
        source.fault = rotate
    elif fault == "changed record":
        source.records["event-0"] = (since + timedelta(hours=23, minutes=30), "Changed")
    else:
        # The code Snowflake uses while a statement is still queued.
        def queued(*args):
            raise rest.FeedError("provider_rate_limited_or_pending", 429, 600)
        monkeypatch.setattr(rest, "_extract", queued)
    raw = rest.run
    monkeypatch.setattr(rest, "run", lambda *a, **k: raw(*a, **k, client_factory=source.client))
    result = worker.once()
    assert (result["outcome"], result["code"]) == receipt
    job = jobs.inventory("customer")["jobs"][0]
    assert job["paused_reason"] == pause
    if fault != "other rate limit code":
        assert "worker's computer" in job["next_step"]
    else:
        assert job["last_receipt"]["retry_after_seconds"] >= 590 and "after the cooldown" in job["next_step"]
    assert state()["checkpoint"] == p["checkpoint"] and retained() == ["Step 0"]


def test_failed_jira_profile_is_reported_as_failed(monkeypatch):
    profile = {"profile_id": "jira_" + "a" * 24, "status": "error", "log_id": None, "last_success_at": None,
               "revision": 1, "issue_keys": ["A-1"]}
    monkeypatch.setattr(ops, "_local_rows", lambda: ({}, [profile], [], []))
    row = next(r for r in ops.inventory()["profiles"] if r["adapter"] == "retained_jira_profile")
    assert row["local_state"] == "failed" and "profile_failed" in row["review_flags"]
