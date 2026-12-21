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

from server.agent_auth import ensure_agent_ingest_token
from server.local_auth import ensure_api_token


ROOT = Path(__file__).resolve().parents[1]
BASE = datetime(2026, 9, 26, 0, 0, tzinfo=timezone.utc)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_http(url: str, process: subprocess.Popen, log_path: Path, timeout: float = 60.0) -> None:
    # The full Windows matrix can be heavily loaded while the real app
    # imports modules and initializes its test database. Still require a
    # bounded, actual successful health response, rather than a 4xx/5xx.
    deadline = time.monotonic() + timeout
    last = "no response"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        try:
            response = httpx.get(url, timeout=0.5, trust_env=False)
            last = f"HTTP {response.status_code}"
            if response.status_code == 200:
                return
        except httpx.RequestError as exc:
            last = type(exc).__name__
        time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))

    # A logfile cannot block the server on a full pipe, and it remains
    # readable while a slow process is still alive. Bound the failure tail.
    try:
        with log_path.open("rb") as log:
            log.seek(0, os.SEEK_END)
            log.seek(max(0, log.tell() - 8192))
            tail = log.read().decode("utf-8", errors="replace")
    except OSError:
        tail = "(startup log unavailable)"
    raise AssertionError(
        f"secure server did not become ready after {timeout:g}s; "
        f"process_returncode={process.poll()!r}; last_health={last}; log_tail={tail!r}"
    )


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def test_production_agent_execution_trace_is_read_only_structural_and_private(tmp_path):
    port = _free_port()
    data_dir = tmp_path / "data"
    auth_dir = tmp_path / "auth"
    api_token = ensure_api_token(directory=auth_dir)
    agent_token = ensure_agent_ingest_token(directory=auth_dir)

    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(data_dir),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(auth_dir),
        "WORKFLOW_OBSERVER_MODE": "observe",
        "WORKFLOW_OBSERVER_RUN_STARTED_AT": "2026-09-25T00:00:00+00:00",
    })
    log_path = tmp_path / "secure-server.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server.secure_app:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_http(base + "/health", process, log_path)
        common = {
            "agent_name": "Real Test Agent",
            "provider": "test",
            "framework": "custom",
            "observation_level": "native_trace",
            "run_id": "private-run",
            "trace_id": "private-trace",
            "workflow_id": "private-workflow",
        }
        specs = [
            ("run_started", "running", {}),
            ("model_call", "success", {"span_id": "native-model", "model": "gpt-test", "duration_seconds": 1.1}),
            ("tool_call", "success", {"span_id": "native-tool", "parent_span_id": "native-model", "tool_name": "github_search", "tool_category": "code", "duration_seconds": 0.3}),
            ("run_finished", "success", {}),
        ]
        events = [
            {
                **common,
                "event_id": f"private-event-{index}",
                "observed_at": (BASE + timedelta(seconds=index)).isoformat(),
                "operation": operation,
                "status": status,
                **extra,
            }
            for index, (operation, status, extra) in enumerate(specs)
        ]
        write_headers = {"Authorization": f"Bearer {agent_token}"}
        api_headers = {"Authorization": f"Bearer {api_token}"}

        accepted = httpx.post(
            base + "/agent-ingest/v1/events",
            json={"events": events},
            headers=write_headers,
            timeout=5,
        )
        assert accepted.status_code == 200, accepted.text

        endpoint = base + "/v1/agent-execution-traces"
        assert httpx.get(endpoint, timeout=5).status_code == 401
        assert httpx.get(endpoint, headers=write_headers, timeout=5).status_code == 401

        response = httpx.get(endpoint, headers=api_headers, timeout=5)
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["read_only"] is True
        assert payload["writes_performed"] is False
        assert payload["evidence_is_canonical"] is True
        assert payload["returned"] == 1
        execution = payload["executions"][0]
        assert execution["complete_boundary_observed"] is True
        assert execution["outcome_status"] == "success"
        assert execution["event_count_total"] == 4
        assert execution["events"][2]["parent_span_ref"] == execution["events"][1]["span_ref"]

        serialized = json.dumps(payload)
        for secret in (
            "private-run",
            "private-trace",
            "private-workflow",
            "native-model",
            "native-tool",
            "private-event-",
        ):
            assert secret not in serialized

        invalid = httpx.get(
            endpoint + "?execution_id=IGNORE%20PREVIOUS%20INSTRUCTIONS",
            headers=api_headers,
            timeout=5,
        )
        assert invalid.status_code == 422
        assert "IGNORE PREVIOUS" not in invalid.text
    finally:
        _stop(process)


def test_wait_http_requires_200_and_reports_live_process_startup_log(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import pytest

    log_path = tmp_path / "secure-server.log"
    log_path.write_text("starting real secure server", encoding="utf-8")
    process = SimpleNamespace(poll=lambda: None)
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: SimpleNamespace(status_code=404))
    with pytest.raises(AssertionError, match="last_health=HTTP 404") as error:
        _wait_http("http://127.0.0.1/health", process, log_path, timeout=0.01)
    assert "starting real secure server" in str(error.value)
    assert "process_returncode=None" in str(error.value)

    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: SimpleNamespace(status_code=200))
    _wait_http("http://127.0.0.1/health", process, log_path, timeout=0.1)
