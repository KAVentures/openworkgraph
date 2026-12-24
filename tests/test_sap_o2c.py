"""SAP S/4HANA order-to-cash extraction: paging, retries, grants, checkpoints, pseudonyms (#370 R3)."""
from datetime import datetime, timedelta, timezone
from email.message import Message
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.error
from urllib.parse import parse_qs, urlsplit

import pytest

from shared import sap_odata_o2c as sap

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://my-erp.s4hana.example/sap/opu/odata/sap"
T0 = datetime(2026, 3, 2, tzinfo=timezone.utc)


def ms(moment):
    return f"/Date({int(moment.timestamp() * 1000)})/"


def documents(extra_order=False):
    orders = [{"SalesOrder": f"SO-SECRET-{i}", "SalesOrderType": "OR", "CreationDate": ms(T0 + timedelta(days=i)),
               "LastChangeDateTime": ms(T0 + timedelta(days=i)) .replace(")/", "+0000)/"),
               "OverallSDProcessStatus": "C", "CreatedByUser": "ALICE.SMITH", "TotalNetAmount": "1200.00",
               "TransactionCurrency": "EUR", "to_Item": {"results": [{"SalesOrderItem": "10"}, {"SalesOrderItem": "20"}]}}
              for i in range(3 + extra_order)]
    deliveries = [{"DeliveryDocument": f"DL-{i}", "CreationDate": ms(T0 + timedelta(days=i + 1)), "CreationTime": "PT09H30M00S",
                   "PickingDate": ms(T0 + timedelta(days=i + 1)), "PickingTime": "PT11H00M00S",
                   "ActualGoodsMovementDate": ms(T0 + timedelta(days=i + 2)), "ActualGoodsMovementTime": "PT14H00M00S",
                   "LastChangeDate": ms(T0 + timedelta(days=i + 2)), "OverallGoodsMovementStatus": "C", "CreatedByUser": "BOB",
                   "to_DeliveryDocumentItem": {"results": [{"ReferenceSDDocument": f"SO-SECRET-{i}", "ReferenceSDDocumentItem": "10"},
                                                           {"ReferenceSDDocument": f"SO-SECRET-{i}", "ReferenceSDDocumentItem": "20"}]}}
                  for i in range(2)]
    billing = [{"BillingDocument": f"BD-{i}", "CreationDate": ms(T0 + timedelta(days=i + 3)), "CreationTime": "PT08H00M00S",
                "LastChangeDateTime": ms(T0 + timedelta(days=i + 4)).replace(")/", "+0000)/"),
                "BillingDocumentIsCancelled": i == 1, "CreatedByUser": "CAROL", "TotalNetAmount": "1200.00",
                "TransactionCurrency": "EUR",
                "to_Item": {"results": [{"ReferenceSDDocument": f"DL-{i}", "SalesDocument": f"SO-SECRET-{i}"}]}}
               for i in range(2)]
    return {"A_SalesOrder": orders, "A_OutbDeliveryHeader": deliveries, "A_BillingDocument": billing}


class FakeSap:
    def __init__(self, page_size=2, fail=None, metadata=b"<edmx>v1</edmx>", extra_order=False):
        self.page_size, self.fail, self.metadata, self.calls = page_size, list(fail or []), metadata, []
        self.data = documents(extra_order)

    def __call__(self, url, raw=False):
        self.calls.append(url)
        if self.fail:
            code = self.fail.pop(0)
            headers = Message()
            headers["Retry-After"] = "1"
            raise urllib.error.HTTPError(url, code, "x", headers, None)
        parts = urlsplit(url)
        if parts.path.endswith("$metadata"):
            return self.metadata
        entity = parts.path.rsplit("/", 1)[1]
        query = parse_qs(parts.query)
        skip = int(query.get("$skiptoken", ["0"])[0])
        rows = self.data[entity][skip:skip + self.page_size]
        body = {"results": rows}
        if skip + self.page_size < len(self.data[entity]):
            body["__next"] = f"{BASE}/x/{entity}?$skiptoken={skip + self.page_size}"
        return {"d": body}


def test_planned_requests_are_bounded_selects_with_change_filters():
    [orders, deliveries, billing] = sap.ENTITY_SETS
    url = sap.first_url(BASE, orders, T0, include_amounts=False)
    assert url.startswith(BASE + "/API_SALES_ORDER_SRV/A_SalesOrder?")
    assert "TotalNetAmount" not in url and "SoldToParty" not in url and "$top=500" in url
    from urllib.parse import unquote
    assert "LastChangeDateTime ge datetimeoffset'2026-03-02T00:00:00Z'" in unquote(url)
    assert "LastChangeDate ge datetime'2026-03-02T00:00:00'" in unquote(sap.first_url(BASE, deliveries, T0, include_amounts=False))
    assert "$expand=to_Item" in sap.first_url(BASE, billing, T0, include_amounts=True)
    for bad in ("http://x/sap", "https://user:pw@x/sap", "https://x/sap?a=1", "ftp://x"):
        with pytest.raises(sap.SapError):
            sap.validate_base(bad)


def test_odata_dates_times_and_paging_rules():
    assert sap.parse_date("/Date(1700000000000)/") == datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc)
    assert sap.parse_date("/Date(1700000000000+0000)/").year == 2023 and sap.parse_date("2023-01-01") is None
    moment, precision = sap.with_time(sap.parse_date("/Date(0)/"), "PT09H30M05S")
    assert moment.hour == 9 and moment.second == 5 and precision == "second"
    assert sap.with_time(sap.parse_date("/Date(0)/"), None)[1] == "day"
    assert sap.page({"d": {"results": [], "__next": "/sap/opu/odata/sap/x?$skiptoken=1"}}, BASE)[1].startswith("https://my-erp")
    with pytest.raises(sap.SapError, match="different host"):
        sap.page({"d": {"results": [], "__next": "https://evil.example/x"}}, BASE)
    with pytest.raises(sap.SapError):
        sap.page({"error": {}}, BASE)


def test_projection_links_documents_and_pseudonymizes_everything_identifying():
    extracted = sap.extract(BASE, FakeSap(), T0)
    assert extracted["counts"] == {"sales_orders": 3, "deliveries": 2, "billing_documents": 2}
    document = sap.project(extracted["records"], b"k" * 32)
    text = json.dumps(document)
    for secret in ("SO-SECRET", "ALICE", "BOB", "CAROL", "DL-0", "BD-1", "1200.00"):
        assert secret not in text
    types = {o["type"] for o in document["objects"]}
    assert types == {"sales_order", "sales_order_item", "delivery", "billing_document"}
    activities = sorted({e["type"] for e in document["events"]})
    assert activities == ["Cancel billing document", "Create billing document", "Create delivery",
                          "Create sales order", "Pick items", "Post goods issue"]
    delivery = next(o for o in document["objects"] if o["type"] == "delivery")
    assert sorted(r["qualifier"] for r in delivery["relationships"]) == ["carries", "carries", "fulfils"]
    created = [e for e in document["events"] if e["type"] == "Create sales order"]
    shipped_items = {r["objectId"] for e in document["events"] if e["type"] == "Post goods issue"
                     for r in e["relationships"] if r["qualifier"] == "item"}
    ordered_items = {r["objectId"] for e in created for r in e["relationships"] if r["qualifier"] == "item"}
    assert shipped_items and shipped_items <= ordered_items
    billed = next(e for e in document["events"] if e["type"] == "Create billing document")
    assert sorted(r["qualifier"] for r in billed["relationships"]) == ["delivery", "invoice", "order"]
    assert sap.project(extracted["records"], b"k" * 32) == document
    assert sap.project(extracted["records"], b"j" * 32) != document
    with_amounts = sap.project(extracted["records"], b"k" * 32, include_amounts=True)
    assert "1200.00" in json.dumps(with_amounts)


@pytest.fixture
def sync(tmp_path, monkeypatch):
    from server import event_log_workspace as workspace, sap_o2c_sync as module
    monkeypatch.setattr(module, "DATA_DIR", tmp_path)
    monkeypatch.setattr(workspace, "DATA_DIR", tmp_path)
    module.configure({"service_root": BASE, "credential_env": "OWG_SAP_TOKEN", "overlap_hours": 24, "initial_days": 30})
    return module, workspace


def test_runs_are_incremental_overlap_safe_and_checkpointed(sync, tmp_path):
    module, workspace = sync
    fake = FakeSap()
    first = module.run(fetch=fake, sleep=lambda s: None, now=T0 + timedelta(days=10))
    assert first["outcome"] == "succeeded" and first["events_added"] > 0 and first["pages"] == 4
    assert first["window_since"] == (T0 + timedelta(days=10) - timedelta(days=30)).isoformat()
    log_id = first["log_id"]
    second = module.run(fetch=FakeSap(extra_order=True), sleep=lambda s: None, now=T0 + timedelta(days=11))
    assert second["window_since"] == (T0 + timedelta(days=10) - timedelta(hours=24)).isoformat()
    assert second["log_id"] == log_id and second["events_added"] == 1, second
    assert second["duplicates_skipped"] == first["events_added"]
    types = workspace.object_types(log_id)
    assert {t["object_type"] for t in types["object_types"]} == {"sales_order", "sales_order_item", "delivery",
                                                                  "billing_document"}
    if os.name == "posix":
        assert (tmp_path / "sap_o2c_source.json").stat().st_mode & 0o777 == 0o600
    assert "SO-SECRET" not in (tmp_path / "sap_o2c_source.json").read_text()


def test_rate_limits_are_retried_and_expired_grants_leave_the_checkpoint(sync):
    module, _ = sync
    slept = []
    ok = module.run(fetch=FakeSap(fail=[429, 503]), sleep=slept.append, now=T0 + timedelta(days=10))
    assert ok["retries"] == 2 and slept and all(s <= 61 for s in slept)
    before = module.status()["checkpoint"]
    with pytest.raises(module.SyncError) as err:
        module.run(fetch=FakeSap(fail=[401]), sleep=lambda s: None, now=T0 + timedelta(days=12))
    assert err.value.code == "grant_expired_or_insufficient"
    state = module.status()
    assert state["checkpoint"] == before and state["last_run"]["checkpoint_unchanged"] is True
    with pytest.raises(module.SyncError) as err:
        module.run(fetch=FakeSap(fail=[503] * 4), sleep=lambda s: None, now=T0 + timedelta(days=12))
    assert err.value.code == "source_error" and module.status()["checkpoint"] == before


def test_schema_changes_are_flagged_and_disconnect_keeps_the_log(sync):
    module, workspace = sync
    module.run(fetch=FakeSap(), sleep=lambda s: None, now=T0 + timedelta(days=10))
    changed = module.run(fetch=FakeSap(metadata=b"<edmx>v2</edmx>"), sleep=lambda s: None, now=T0 + timedelta(days=11))
    assert len(changed["schema_changed_services"]) == 3
    log_id = changed["log_id"]
    with pytest.raises(module.SyncError):
        module.configure({"service_root": "https://other.example/sap/opu/odata/sap"})
    out = module.disconnect()
    assert out["event_log_kept"] == log_id and module.status() == {"configured": False, "extraction_by_default": False}
    assert any(l["log_id"] == log_id for l in workspace.list_logs()["logs"])


def test_configuration_is_validated_and_credentials_come_from_the_environment(sync, monkeypatch):
    module, _ = sync
    for bad in ({"service_root": BASE, "credential_env": "PATH"}, {"service_root": BASE, "overlap_hours": 500},
                {"service_root": BASE, "auth_type": "cookie"}, {"service_root": BASE, "token": "x"}):
        with pytest.raises(module.SyncError):
            module.configure(bad)
    monkeypatch.delenv("OWG_SAP_TOKEN", raising=False)
    with pytest.raises(module.SyncError) as err:
        module.run(now=T0)
    assert err.value.code == "missing_credential"
    assert module.status()["credential_stored"] is False


def test_routes_require_the_dashboard_and_explicit_confirmation(tmp_path):
    code = r'''
from fastapi.testclient import TestClient
from server.secure_app import app
from server import local_auth
with TestClient(app) as client:
    owner = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
    bearer = {"Authorization": "Bearer " + local_auth.ensure_api_token()}
    assert client.get("/v1/sources/sap-o2c", headers=bearer).status_code == 403
    assert client.get("/v1/sources/sap-o2c", headers=owner).json()["configured"] is False
    made = client.put("/v1/sources/sap-o2c", headers=owner, json={"service_root": "https://erp.example/sap/opu/odata/sap"})
    assert made.status_code == 200 and made.json()["credential_stored"] is False, made.text
    assert client.post("/v1/sources/sap-o2c/run", headers=owner).status_code == 403
    missing = client.post("/v1/sources/sap-o2c/run", headers={**owner, "x-owg-source-read-confirmed": "true"})
    assert missing.status_code == 409 and missing.json()["detail"]["code"] == "missing_credential"
    assert client.post("/v1/sources/sap-o2c/disconnect", headers=owner).json()["disconnected"] is True
'''
    env = os.environ.copy()
    env.pop("OWG_SAP_TOKEN", None)
    env.update({"WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"), "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
                "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json")})
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_disabled_sap_manual_read_keeps_owner_disconnect(tmp_path):
    code = r'''
from fastapi.testclient import TestClient
from server.secure_app import app, _module_registry, _disabled_local_modules
from server import local_auth, sap_o2c_sync as sap
# Simulate a pre-existing, explicitly configured connection. Never read SAP.
sap.configure({"service_root": "https://erp.example/sap/opu/odata/sap"})
_module_registry.assert_disabled_routes_absent(app.routes, _disabled_local_modules)
with TestClient(app) as client:
    owner = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
    bearer = {"Authorization": "Bearer " + local_auth.ensure_api_token()}
    base = "/v1/sources/sap-o2c"
    assert client.get(base, headers=owner).json()["configured"] is True
    assert client.get(base, headers=bearer).status_code == 403
    assert client.put(base, headers=owner, json={}).status_code in (404, 405)
    assert client.post(base + "/run", headers={**owner, "x-owg-source-read-confirmed": "true"}).status_code == 404
    assert client.post(base + "/disconnect", headers=bearer).status_code == 403
    assert client.post(base + "/disconnect", headers=owner).json()["disconnected"] is True
    assert client.get(base, headers=owner).json()["configured"] is False
    html = client.get("/").text
    assert '"sap-o2c": false' in html
    assert '"sap-o2c-management": true' in html
    assert '<script src="/sap-o2c.js"></script>' in html
'''
    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
               WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path / "config.json"),
               OWG_DISABLED_LOCAL_MODULES="sap-o2c")
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr + result.stdout


class ODataSap(FakeSap):
    """Applies $filter, $orderby and $top as SAP does: $top ends the result without a next link."""

    def __call__(self, url, raw=False):
        import re
        parts = urlsplit(url)
        if parts.path.endswith("$metadata"):
            return self.metadata
        self.calls.append(url)
        entity = next(e for e in sap.ENTITY_SETS if e.entity == parts.path.rsplit("/", 1)[1])
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        times = [datetime.fromisoformat(t.rstrip("Z")).replace(tzinfo=timezone.utc)
                 for t in re.findall(r"datetime(?:offset)?'([^']+)'", query["$filter"])]
        after = re.search(r"gt '([^']*)'\)", query["$filter"])
        rows = sorted((sap.parse_date(r[entity.changed_field]), r[entity.id_field], r) for r in self.data[entity.entity])
        rows = [r for at, number, r in rows
                if (at >= times[0] if after is None else at > times[0] or at == times[0] and number > after[1])]
        return {"d": {"results": rows[:int(query["$top"])]}}


def order(number, at):
    return {**documents()["A_SalesOrder"][0], "SalesOrder": number, "CreationDate": ms(at), "LastChangeDateTime": ms(at)}


def counts(workspace, log_id):
    return next(log["events"] for log in workspace.list_logs()["logs"] if log["log_id"] == log_id)


def test_more_documents_than_one_request_returns_are_all_read(sync):
    module, workspace = sync
    fake = ODataSap()
    # A mass change gives many orders the same time, across the 500-document boundary and with milliseconds.
    at = T0 + timedelta(milliseconds=250)
    fake.data = {"A_SalesOrder": [order(f"{i:06}", at if i > 200 else T0) for i in range(1203)],
                 "A_OutbDeliveryHeader": [], "A_BillingDocument": []}
    result = module.run(fetch=fake, sleep=lambda s: None, now=T0 + timedelta(days=10))
    assert result["documents"]["sales_orders"] == 1203 and result["events_added"] == 1203
    fake.data["A_SalesOrder"] = fake.data["A_SalesOrder"][:500]
    assert len(sap.extract(BASE, fake, T0)["records"]["sales_orders"]) == 500


def test_change_dates_without_a_time_are_not_missed_later_the_same_day(sync):
    module, workspace = sync
    module.configure({"service_root": BASE, "overlap_hours": 2, "initial_days": 30})
    fake = ODataSap()
    delivery = documents()["A_OutbDeliveryHeader"][0]
    fake.data = {"A_SalesOrder": [], "A_OutbDeliveryHeader": [], "A_BillingDocument": []}
    module.run(fetch=fake, sleep=lambda s: None, now=T0 + timedelta(days=5, hours=12))
    # Changed at 15:00; SAP reports only the date, which is before the new window's start of 10:00.
    fake.data["A_OutbDeliveryHeader"] = [{**delivery, "LastChangeDate": ms(T0 + timedelta(days=5))}]
    result = module.run(fetch=fake, sleep=lambda s: None, now=T0 + timedelta(days=5, hours=16))
    assert result["documents"]["deliveries"] == 1 and result["events_added"] == 3


@pytest.mark.parametrize("damage", [{"SalesOrder": None}, {"CreationDate": None}, {"to_Item": None}])
def test_unreadable_documents_stop_the_read_instead_of_being_skipped(sync, damage):
    module, workspace = sync
    fake = FakeSap()
    fake.data["A_SalesOrder"][1].update(damage)
    with pytest.raises(module.SyncError) as error:
        module.run(fetch=fake, sleep=lambda s: None, now=T0 + timedelta(days=10))
    assert error.value.code == "invalid_response" and "SO-SECRET" not in str(error.value)
    state = module.status()
    assert state["checkpoint"] is None and state["last_run"]["outcome"] == "failed"
    assert workspace.list_logs()["logs"] == []


def test_an_item_added_later_does_not_repeat_the_saved_event(sync):
    module, workspace = sync
    fake = FakeSap()
    first = module.run(fetch=fake, sleep=lambda s: None, now=T0 + timedelta(days=10))
    fake.data["A_SalesOrder"][0]["to_Item"]["results"].append({"SalesOrderItem": "30"})
    second = module.run(fetch=fake, sleep=lambda s: None, now=T0 + timedelta(days=10, hours=1))
    assert second["events_added"] == 0 and counts(workspace, first["log_id"]) == first["events_added"]


@pytest.mark.parametrize("window", ["first", "second"])
def test_process_killed_around_the_log_write_does_not_repeat_or_lose_events(sync, tmp_path, window):
    module, workspace = sync
    saved = module.run(fetch=FakeSap(), sleep=lambda s: None, now=T0 + timedelta(days=10)) if window == "second" else None
    code = f"""
import os, sys
from datetime import timedelta
sys.path[:0] = [{str(ROOT / 'tests')!r}]
from test_sap_o2c import FakeSap, T0
from server import sap_o2c_sync as module
# On Windows os._exit still unloads libraries under DuckDB's running threads, which can crash; os.kill ends it at once.
die = (lambda: os.kill(os.getpid(), 42)) if os.name == "nt" else (lambda: os._exit(42))
module._write = lambda data: die()      # the log write is complete, the configuration file is not
module.run(fetch=FakeSap(extra_order=True), sleep=lambda s: None, now=T0 + timedelta(days=11))
"""
    child = subprocess.run([sys.executable, "-X", "faulthandler", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                           env={**os.environ, "PYTHONPATH": str(ROOT), "WORKFLOW_OBSERVER_DATA": str(tmp_path)})
    assert child.returncode == 42, child.stderr
    logs = workspace.list_logs()["logs"]
    assert len(logs) == 1
    state = module.status()
    assert state["log_id"] == logs[0]["log_id"] and state["last_run"]["outcome"] == "succeeded"
    assert state["checkpoint"] == (T0 + timedelta(days=11)).isoformat()
    again = module.run(fetch=FakeSap(extra_order=True), sleep=lambda s: None, now=T0 + timedelta(days=11, hours=1))
    assert again["events_added"] == 0 and again["log_id"] == logs[0]["log_id"]
    assert len(workspace.list_logs()["logs"]) == 1
    if saved:
        assert logs[0]["events"] == saved["events_added"] + 1


def test_deleted_log_is_named_and_does_not_start_a_partial_new_one(sync):
    module, workspace = sync
    first = module.run(fetch=FakeSap(), sleep=lambda s: None, now=T0 + timedelta(days=10))
    workspace.delete_log(first["log_id"])
    fake = FakeSap()
    with pytest.raises(module.SyncError, match="disconnect and set up") as error:
        module.run(fetch=fake, sleep=lambda s: None, now=T0 + timedelta(days=11))
    assert error.value.code == "dataset_deleted" and fake.calls == [] and workspace.list_logs()["logs"] == []


def test_unexpected_failure_is_recorded_without_its_details(sync, monkeypatch):
    module, workspace = sync

    def full(*args, **kwargs):
        raise OSError("No space left on /private/path")
    monkeypatch.setattr(workspace, "import_log", full)
    with pytest.raises(module.SyncError) as error:
        module.run(fetch=FakeSap(), sleep=lambda s: None, now=T0 + timedelta(days=10))
    state = module.status()
    assert error.value.code == state["last_run"]["error"] == "failed" and state["checkpoint"] is None
    assert "private" not in json.dumps(state)


def test_local_clock_ahead_of_sap_leaves_the_checkpoint(sync):
    module, workspace = sync
    fake = FakeSap()
    now = T0 + timedelta(days=10)
    fake.served_at = now - timedelta(hours=30)
    with pytest.raises(module.SyncError, match="clock is behind") as error:
        module.run(fetch=fake, sleep=lambda s: None, now=now)
    assert error.value.code == "clock_mismatch" and module.status()["checkpoint"] is None
    fake.served_at = now - timedelta(hours=20)      # the 24-hour overlap covers this
    assert module.run(fetch=fake, sleep=lambda s: None, now=now)["outcome"] == "succeeded"


def test_redirect_is_refused_so_the_credential_stays_with_the_configured_host(monkeypatch):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import threading
    from server import sap_o2c_sync as module
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            seen.append((self.path, self.headers.get("Authorization")))
            if self.path == "/first":
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        fetch = module._http_fetch("Bearer synthetic")
        address = f"http://127.0.0.1:{server.server_address[1]}"
        with pytest.raises(urllib.error.HTTPError) as error:
            fetch(address + "/first")
        assert error.value.code == 302 and seen == [("/first", "Bearer synthetic")]
        assert fetch(address + "/plain") == {} and fetch.served_at is not None
    finally:
        server.shutdown()
        server.server_close()


def test_error_after_the_window_was_committed_is_not_reported_as_a_failed_read(sync, monkeypatch):
    module, workspace = sync
    real = workspace.import_log

    def late(*args, **kwargs):
        real(*args, **kwargs)
        raise RuntimeError("report could not be written")
    monkeypatch.setattr(workspace, "import_log", late)
    result = module.run(fetch=FakeSap(), sleep=lambda s: None, now=T0 + timedelta(days=10))
    assert result["outcome"] == "succeeded" and result["checkpoint"] == (T0 + timedelta(days=10)).isoformat()
    assert counts(workspace, result["log_id"]) == result["events_added"] == module.status()["last_run"]["events_added"]


@pytest.mark.parametrize("fault", ["trickle", "cut"])
def test_a_slow_or_cut_sap_response_cannot_hold_or_pass_for_a_read(monkeypatch, fault):
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from server import sap_o2c_sync as module

    requests, stop = [], threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", "5000")
            self.end_headers()
            try:
                self.wfile.write(b"{}")
                self.wfile.flush()
                while fault == "trickle" and not stop.wait(0.05):
                    self.wfile.write(b" ")
                    self.wfile.flush()
            except OSError:
                pass

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(module, "MAX_RESPONSE_SECONDS", 0.5)
    try:
        call = module._with_retries(module._http_fetch("Bearer synthetic"), lambda _: None, {"retries": 0})
        started = time.monotonic()
        with pytest.raises(ValueError, match="too slowly" if fault == "trickle" else "could not be reached"):
            call(f"http://127.0.0.1:{server.server_port}/x")
        assert time.monotonic() - started < 10
        assert len(requests) == (1 if fault == "trickle" else module.MAX_ATTEMPTS)
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
