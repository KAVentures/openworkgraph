from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from server.local_auth import ensure_api_token

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait(
    url: str,
    process: subprocess.Popen,
    timeout: float = 45,
    log_path: Path | None = None,
) -> None:
    """Allow slow Windows CI startup without hiding actual server exceptions.

    Using a file for child output avoids deadlocking uvicorn if the stdout/stderr
    PIPE buffer fills before the fixture starts reading from it.
    """
    deadline = time.monotonic() + timeout
    last_status = "no HTTP response"
    while time.monotonic() < deadline:
        exit_code = process.poll()
        if exit_code is not None:
            last_status = f"server exited with code {exit_code}"
            break
        try:
            response = httpx.get(url, timeout=0.8)
            if response.status_code == 200:
                return
            last_status = f"health HTTP {response.status_code}"
        except httpx.RequestError as exc:
            last_status = type(exc).__name__
        time.sleep(0.15)
    log_tail = ""
    if log_path is not None and log_path.exists():
        log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
    raise AssertionError(
        f"process did not become ready: {url}; {last_status}; "
        f"startup output (tail): {log_tail or '(none)'}"
    )


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill(); process.wait(timeout=5)


@pytest.fixture
def v49_api(tmp_path):
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    data = tmp_path / "data"; auth = tmp_path / "auth"
    token = ensure_api_token(directory=auth)
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(data),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(auth),
        "WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP": "v49-bootstrap",
        "WORKFLOW_OBSERVER_MODE": "observe",
        "WORKFLOW_OBSERVER_RUN_STARTED_AT": "2026-09-18T15:00:00+00:00",
        "WORKFLOW_OBSERVER_API": base,
    })
    # The child runs in a real process; write its output to disk rather than
    # unconsumed PIPEs, and retain the last logs if Windows CI startup fails.
    log_path = tmp_path / "v49-uvicorn.log"
    with log_path.open("w", encoding="utf-8") as server_log:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server.secure_app:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, env=env, stdout=server_log, stderr=subprocess.STDOUT,
        )
        try:
            _wait(base + "/health", process, log_path=log_path)
            login = httpx.post(
                base + "/v1/dashboard-session",
                json={"bootstrap": "v49-bootstrap"},
                timeout=10,
            )
            assert login.status_code == 200, login.text
            dashboard_headers = {"Authorization": f"OWG-Session {login.json()['session']}"}
            yield {"base": base, "env": env, "auth": auth, "token": token, "headers": {"Authorization": f"Bearer {token}"}, "dashboard_headers": dashboard_headers}
        finally:
            _stop(process)


def _event(i: int, at: str, *, title: str | None = None, label: str = "") -> dict:
    return {
        "event_id": f"v49-{i}", "observed_at": at, "schema_version": "1.0",
        "organization_id": "org-internal", "actor_id": "actor-internal",
        "device_id": "device-internal", "sensor_id": "browser:test", "source": "browser_extension",
        "session_id": "session-v49", "app": "Fortnox",
        "window_title": title or f"Leverantörsfaktura 2026-{4400+i} – Northwind Industries AB",
        "event_type": "browser_click", "duration_seconds": 0.2, "screenshot_path": "/never/expose.png",
        "metadata": {
            "action": "click",
            "page": {"hostname": "fortnox.se", "pathname": "/invoices"},
            "target": {"role": "button", "label": label or f"Attestera faktura {i}"},
            "activity": {"keypress_count": i % 4, "click_count": 1, "engaged_seconds": 2.0},
        },
    }


def _insert(api, events: list[dict]) -> None:
    r = httpx.post(api["base"] + "/v1/events", json={"events": events}, headers=api["headers"], timeout=15)
    assert r.status_code == 200, r.text


def test_compact_trace_preserves_business_context_without_internal_fields(v49_api):
    same = "2026-09-18T16:00:00+00:00"
    _insert(v49_api, [_event(i, same if i < 4 else f"2026-09-18T16:00:{i:02d}+00:00") for i in range(12)])
    r = httpx.get(v49_api["base"] + "/v1/workflow-trace", params={"scope": "current", "limit": 5}, headers=v49_api["headers"])
    assert r.status_code == 200
    first = r.json()
    assert first["returned"] == 5 and first["has_more"] is True and first["next_cursor"]
    row = first["rows"][0]
    assert "Northwind Industries AB" in row["window_title"]
    assert "Attestera faktura" in row["target_label"]
    for forbidden in ("organization_id", "actor_id", "device_id", "sensor_id", "screenshot_path", "metadata_json", "schema_version"):
        assert forbidden not in row

    seen = [x["target_label"] for x in first["rows"]]
    cursor = first["next_cursor"]
    while cursor:
        page = httpx.get(v49_api["base"] + "/v1/workflow-trace", params={"cursor": cursor, "limit": 5}, headers=v49_api["headers"]).json()
        seen.extend(x["target_label"] for x in page["rows"])
        cursor = page["next_cursor"]
    assert len(seen) == 12
    assert len(set(seen)) == 12  # same-timestamp rows are neither skipped nor duplicated


def test_trace_snapshot_is_stable_while_new_events_arrive(v49_api):
    _insert(v49_api, [_event(i, f"2026-09-18T16:10:{i:02d}+00:00") for i in range(8)])
    first = httpx.get(v49_api["base"] + "/v1/workflow-trace", params={"limit": 3}, headers=v49_api["headers"]).json()
    snap = datetime.fromisoformat(first["snapshot_until"].replace("Z", "+00:00"))
    future = (snap + timedelta(seconds=2)).isoformat()
    _insert(v49_api, [_event(999, future, title="NEW AFTER SNAPSHOT", label="NEW AFTER SNAPSHOT")])
    labels = [x["target_label"] for x in first["rows"]]
    cursor = first["next_cursor"]
    while cursor:
        page = httpx.get(v49_api["base"] + "/v1/workflow-trace", params={"cursor": cursor, "limit": 3}, headers=v49_api["headers"]).json()
        labels.extend(x["target_label"] for x in page["rows"])
        cursor = page["next_cursor"]
    assert "NEW AFTER SNAPSHOT" not in labels
    assert len(labels) == 8


def test_trace_cursor_scope_and_recording_boundary_over_http(v49_api):
    _insert(v49_api, [_event(i, f"2026-09-18T16:10:{i:02d}+00:00") for i in range(4)])
    endpoint = v49_api["base"] + "/v1/workflow-trace"
    headers = v49_api["headers"]
    state = Path(v49_api["env"]["WORKFLOW_OBSERVER_DATA"]) / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-09-18T15:00:00+00:00", "generation": 1}))
    current = httpx.get(endpoint, params={"scope": "current", "limit": 1}, headers=headers)
    assert current.status_code == 200, current.text
    cursor = current.json()["next_cursor"]
    assert httpx.get(endpoint, params={"cursor": cursor, "limit": 1}, headers=headers).status_code == 200
    changed_scope = httpx.get(endpoint, params={"cursor": cursor, "scope": "all"}, headers=headers)
    assert changed_scope.status_code == 400
    state.write_text(json.dumps({"run_started_at": "2026-09-18T16:10:02+00:00", "generation": 2}))
    changed_run = httpx.get(endpoint, params={"cursor": cursor}, headers=headers)
    assert changed_run.status_code == 400 and "boundary changed" in changed_run.text
    history = httpx.get(endpoint, params={"scope": "all", "limit": 1}, headers=headers).json()
    continued = httpx.get(endpoint, params={"cursor": history["next_cursor"], "limit": 1}, headers=headers)
    assert continued.status_code == 200 and continued.json()["scope"] == "all"


def test_ai_trace_http_rechecks_history_grant_and_excludes_range_end(v49_api):
    _insert(v49_api, [_event(1, "2026-09-18T14:30:00Z"),
                      _event(2, "2026-09-18T15:59:59.999999Z"),
                      _event(3, "2026-09-18T16:00:00Z"),
                      _event(4, "2026-09-18T17:00:00Z")])
    endpoint = v49_api["base"] + "/v1/workflow-trace"
    ai_headers = {**v49_api["headers"], "X-OpenWorkGraph-Context": "ai"}
    def grant(mode, **kwargs):
        code = ("from shared.history_policy import set_ai_history_access\n"
                f"set_ai_history_access(mode={mode!r}, expires_minutes=None, **{kwargs!r})")
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=v49_api["env"],
                                capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr

    off = httpx.get(endpoint, params={"scope": "all"}, headers=ai_headers)
    assert off.status_code == 200, off.text
    assert [row["event_id"] for row in off.json()["rows"]] == ["v49-2", "v49-3", "v49-4"]
    human = httpx.get(endpoint, params={"scope": "all"}, headers=v49_api["headers"])
    assert human.status_code == 200 and human.json()["returned"] == 4
    grant("all_saved")
    first = httpx.get(endpoint, params={"scope": "all", "limit": 1}, headers=ai_headers).json()
    assert first["rows"][0]["event_id"] == "v49-1" and first["next_cursor"]
    grant("selected_range", since="2026-09-18T15:00:00Z", until="2026-09-18T16:00:00Z")
    second = httpx.get(endpoint, params={"cursor": first["next_cursor"], "limit": 10}, headers=ai_headers)
    assert second.status_code == 200, second.text
    assert [row["event_id"] for row in second.json()["rows"]] == ["v49-2"]
    assert second.json()["access_until_exclusive"].startswith("2026-09-18T16:00:00")
    first_selected = httpx.get(endpoint, params={"scope": "all"}, headers=ai_headers)
    assert [row["event_id"] for row in first_selected.json()["rows"]] == ["v49-2"]


def test_ai_record_graph_http_obeys_saved_history_grant(v49_api):
    old_ref, new_ref = "owg:r:" + "a" * 32, "owg:r:" + "b" * 32
    old, new = _event(1, "2026-09-18T14:30:00Z"), _event(2, "2026-09-18T15:00:00Z")
    for row, ref in ((old, old_ref), (new, new_ref)):
        row["metadata"]["resource_reference"] = {"resource_ref": ref, "provider": "github",
                                                  "resource_kind": "pull_request", "host": "github.com"}
    _insert(v49_api, [old, new])
    endpoint = v49_api["base"] + "/v1/record-graph"
    ai_headers = {**v49_api["headers"], "X-OpenWorkGraph-Context": "ai"}
    def read(ref, headers):
        response = httpx.get(endpoint, params={"resource_ref": ref}, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()
    assert not read(old_ref, ai_headers)["record_observed"]
    assert read(old_ref, v49_api["headers"])["record_observed"]
    assert read(new_ref, ai_headers)["record_observed"]
    code = ("from shared.history_policy import set_ai_history_access\n"
            "set_ai_history_access(mode='selected_range', since='2026-09-18T14:00:00Z', "
            "until='2026-09-18T15:00:00Z', expires_minutes=None)")
    changed = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=v49_api["env"],
                             capture_output=True, text=True, timeout=15)
    assert changed.returncode == 0, changed.stderr
    assert read(old_ref, ai_headers)["record_observed"]
    assert not read(new_ref, ai_headers)["record_observed"]
    continued = httpx.get(endpoint, params={"resource_ref": old_ref, "timeline_offset": 150}, headers=ai_headers)
    assert continued.status_code == 200 and continued.json()["timeline_page"]["offset"] == 150
    assert continued.json()["timeline"] == []
    hidden = httpx.get(endpoint, params={"resource_ref": new_ref, "timeline_offset": 150}, headers=ai_headers)
    assert hidden.status_code == 200 and hidden.json()["record_observed"] is False
    invalid = httpx.get(endpoint, params={"resource_ref": old_ref, "timeline_offset": -1}, headers=ai_headers)
    assert invalid.status_code == 422
    outside = httpx.get(v49_api["base"] + "/v1/workflow-evidence/export",
                        params={"since": "2026-09-18T17:00:00Z"}, headers=ai_headers)
    assert outside.status_code == 403, outside.text


def test_ai_unbounded_evidence_endpoints_require_full_history(v49_api):
    _insert(v49_api, [_event(1, "2026-09-18T14:30:00Z"), _event(2, "2026-09-18T15:30:00Z")])
    ai_headers = {**v49_api["headers"], "X-OpenWorkGraph-Context": "ai"}
    endpoint = v49_api["base"] + "/v1/events"
    assert httpx.get(endpoint, headers=ai_headers).status_code == 403
    human = httpx.get(endpoint, headers=v49_api["headers"])
    assert human.status_code == 200 and len(human.json()["events"]) == 2
    def grant(mode, **kwargs):
        code = ("from shared.history_policy import set_ai_history_access\n"
                f"set_ai_history_access(mode={mode!r}, expires_minutes=None, **{kwargs!r})")
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=v49_api["env"],
                                capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
    grant("selected_range", since="2026-09-18T14:00:00Z", until="2026-09-18T15:00:00Z")
    assert httpx.get(endpoint, headers=ai_headers).status_code == 403
    grant("all_saved")
    authorized = httpx.get(endpoint, headers=ai_headers)
    assert authorized.status_code == 200 and len(authorized.json()["events"]) == 2


def test_ai_scoped_summary_uses_actual_default_and_durable_current_boundary(v49_api):
    _insert(v49_api, [_event(1, "2026-09-18T15:30:00Z"), _event(2, "2026-09-18T16:30:00Z")])
    ai_headers = {**v49_api["headers"], "X-OpenWorkGraph-Context": "ai"}
    endpoint = v49_api["base"] + "/v1/summary"
    assert httpx.get(endpoint, headers=ai_headers).status_code == 403
    assert httpx.get(endpoint, params={"scope": ""}, headers=ai_headers).status_code == 403
    human = httpx.get(endpoint, headers=v49_api["headers"])
    assert human.status_code == 200 and human.json()["events"] == 2
    state = Path(v49_api["env"]["WORKFLOW_OBSERVER_DATA"]) / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-09-18T16:00:00Z", "generation": 2}))
    current = httpx.get(endpoint, params={"scope": "current"}, headers=ai_headers)
    assert current.status_code == 200, current.text
    assert current.json()["events"] == 1
    assert current.json()["run_started_at"] == "2026-09-18T16:00:00Z"
    state.write_text("invalid")
    assert httpx.get(endpoint, params={"scope": "current"}, headers=ai_headers).status_code == 403


def test_default_trace_budget_is_compact_for_one_hundred_events(v49_api):
    start = datetime(2026, 9, 18, 16, 20, tzinfo=timezone.utc)
    events = [_event(i, (start + timedelta(seconds=i)).isoformat()) for i in range(100)]
    _insert(v49_api, events)
    payload = httpx.get(v49_api["base"] + "/v1/workflow-trace", params={"limit": 100}, headers=v49_api["headers"]).json()
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert payload["returned"] == 100
    assert len(encoded) < 120_000  # safely below the old multi-hundred-KB duplicated bundles


def test_ai_access_defaults_on_and_secure_runtime_honours_explicit_off(v49_api):
    state = httpx.get(v49_api["base"] + "/v1/ai-access", headers=v49_api["headers"]).json()
    # New installs are ON at Redacted; explicit user choices are still remembered.
    assert state == {"enabled": True, "resets_on_restart": False}
    disabled = httpx.post(
        v49_api["base"] + "/v1/ai-access",
        json={"enabled": False},
        headers=v49_api["dashboard_headers"],
    )
    assert disabled.status_code == 200 and disabled.json()["enabled"] is False

    code = "from mcp_server.secure_runtime import authorize_tool; authorize_tool('get_workflow_trace')"
    denied = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=v49_api["env"], capture_output=True, text=True)
    assert denied.returncode != 0
    assert "AI access is OFF" in (denied.stderr + denied.stdout)
    activity = httpx.get(v49_api["base"] + "/v1/mcp-activity", headers=v49_api["headers"]).json()["items"]
    assert activity and activity[0]["tool"] == "get_workflow_trace" and activity[0]["status"] == "denied"

    enabled = httpx.post(v49_api["base"] + "/v1/ai-access", json={"enabled": True}, headers=v49_api["dashboard_headers"])
    assert enabled.json()["enabled"] is True
    allowed = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=v49_api["env"], capture_output=True, text=True)
    assert allowed.returncode == 0, allowed.stderr


def test_activity_log_records_shape_not_sensitive_search_arguments(v49_api):
    payload = {"tool": "search_work_history", "status": "ok", "rows": 18, "bytes": 4096, "range_start": "2026-09-18T15:00:00Z", "range_end": "2026-09-18T16:00:00Z", "query": "Secret Project Falcon"}
    r = httpx.post(v49_api["base"] + "/v1/mcp-activity", json=payload, headers=v49_api["headers"])
    assert r.status_code == 200
    item = r.json()
    assert item["tool"] == "search_work_history" and item["rows"] == 18
    assert "query" not in item and "Falcon" not in json.dumps(item)


def test_stdio_connection_config_contains_no_long_lived_mcp_bearer(v49_api):
    cfg = httpx.get(v49_api["base"] + "/v1/mcp-connection-config", headers=v49_api["headers"]).json()
    assert cfg["transport"] == "stdio"
    assert cfg["command"] == sys.executable
    assert len(cfg["args"]) == 1
    assert cfg["args"][0].endswith("mcp_server/launcher.py") or cfg["args"][0].endswith("mcp_server\\launcher.py")
    assert cfg["env"] == {}
    assert "token" not in cfg
    assert "Authorization" not in json.dumps(cfg)


def test_http_mcp_is_off_by_default_and_avoids_occupied_8788(v49_api):
    initial = httpx.get(v49_api["base"] + "/v1/mcp-http", headers=v49_api["headers"]).json()
    assert initial["running"] is False and initial["endpoint"] is None

    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        try:
            blocker.bind(("127.0.0.1", 8788)); blocker.listen(1)
        except OSError:
            pytest.skip("port 8788 is already occupied by the CI environment")
        started = httpx.post(v49_api["base"] + "/v1/mcp-http", json={"action": "start"}, headers=v49_api["headers"], timeout=15)
        assert started.status_code == 200, started.text
        data = started.json()
        assert data["running"] is True
        assert data["endpoint"] != "http://127.0.0.1:8788/mcp"
        port = int(data["endpoint"].split(":")[2].split("/")[0])
        assert port != 8788
        stopped = httpx.post(v49_api["base"] + "/v1/mcp-http", json={"action": "stop"}, headers=v49_api["headers"])
        assert stopped.json()["running"] is False
    finally:
        blocker.close()


def test_mcpb_manifest_and_builder_are_local_compact_stdio_wrapper():
    manifest = json.loads((ROOT / "integrations" / "mcpb" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == "0.3"
    assert manifest["server"]["type"] == "node"
    assert manifest["server"]["entry_point"] == "server/index.js"
    assert any(x.get("name") == "get_workflow_trace" for x in manifest["tools"])
    wrapper = (ROOT / "integrations" / "mcpb" / "server" / "index.js").read_text(encoding="utf-8")
    assert "mcp_server" in wrapper and "launcher.py" in wrapper
    assert "WORKFLOW_OBSERVER_API" not in wrapper
