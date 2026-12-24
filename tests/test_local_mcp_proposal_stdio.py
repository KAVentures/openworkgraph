"""Production local API + actual compact MCP stdio proposal acceptance.

This is deliberately separate from callback mocks. A successful round trip
must traverse the real database, privacy middleware, history guard, MCP
schema registration and response serialization.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
import os
import subprocess
import sys

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from server.local_auth import ensure_api_token
from shared.external_ai_proposal import FORMAT, SECTIONS, digest, evidence_pin
from shared.time_utils import normalize_timestamp
from test_ai_context_mcp_v092 import ROOT, _free_port, _stop, _text, _wait


def _fixture_events(now):
    events = []
    for day in range(1, 4):
        base = now - timedelta(days=day)
        for index, app in enumerate(("Gmail", "Google Sheets", "Salesforce")):
            stamp = base + timedelta(seconds=index * 35)
            events.append({
                "event_id": f"proposal-{day}-{index}",
                "observed_at": stamp.isoformat(),
                "device_id": "fixture",
                "session_id": f"proposal-session-{day}",
                "source": "desktop",
                "app": app,
                "window_title": f"{app} - Client review",
                "event_type": "focus_span",
                "duration_seconds": 30.0,
                "metadata": {},
            })
    return events


def test_local_proposal_roundtrip_actual_stdio_and_history_grant(tmp_path):
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    data, auth, config = tmp_path / "data", tmp_path / "auth", tmp_path / "config.json"
    token = ensure_api_token(directory=auth)
    now = datetime.now(timezone.utc)
    since = normalize_timestamp((now - timedelta(days=4)).isoformat())
    until = normalize_timestamp((now + timedelta(minutes=5)).isoformat())
    current_start = now.isoformat()
    env = {**os.environ,
           "WORKFLOW_OBSERVER_DATA": str(data),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(auth),
           "WORKFLOW_OBSERVER_CONFIG": str(config),
           "WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP": "proposal-stdio-test",
           "WORKFLOW_OBSERVER_RUN_STARTED_AT": current_start,
           "WORKFLOW_OBSERVER_API": base,
           "PYTHONPATH": str(ROOT)}
    api = subprocess.Popen(
        [sys.executable, "-m", "server.enterprise_runner", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
    )
    headers = {"Authorization": f"Bearer {token}"}
    try:
        _wait(base + "/health", api)
        login = httpx.post(base + "/v1/dashboard-session", json={"bootstrap": "proposal-stdio-test"})
        assert login.status_code == 200, login.text
        dashboard = {"Authorization": f"OWG-Session {login.json()['session']}"}
        retention = httpx.put(base + "/v1/history-policy",
                              json={"human_mode": "forever", "agent_mode": "forever", "onboarding_complete": True},
                              headers=dashboard)
        assert retention.status_code == 200, retention.text
        inserted = httpx.post(base + "/v1/events", json={"events": _fixture_events(now)}, headers=headers)
        assert inserted.status_code == 200, inserted.text
        assert httpx.post(base + "/v1/ai-access", json={"enabled": True}, headers=dashboard).json()["enabled"]
        grant = httpx.post(base + "/v1/history/ai-access", headers=dashboard,
                          json={"mode": "selected_range", "since": since, "until": until, "expires_minutes": 60})
        assert grant.status_code == 200, grant.text
        assert grant.json()["access"]["mode"] == "selected_range"

        # Resolve real execution identifiers using the same permitted window
        # and source budget as the later MCP request; no guessed fixture IDs.
        candidates = httpx.get(base + "/v1/workflow-evidence/families", headers=headers,
                               params={"since": since, "until": until, "source_event_limit": 100, "min_runs": 1})
        assert candidates.status_code == 200, candidates.text
        ids = list(dict.fromkeys(
            rid for family in candidates.json()["families"] for rid in family["execution_ids"]
        ))
        assert ids, "fixture did not produce any structural executions"

        async def exercise():
            params = StdioServerParameters(
                command=sys.executable, args=["-m", "mcp_server.compact_stdio"],
                cwd=str(ROOT), env=env,
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                    assert "get_workflow_evidence" in tools
                    assert "source_event_limit" in tools["get_workflow_evidence"].input_schema["properties"]

                    async def call(arguments, *, error=False):
                        result = await session.call_tool("get_workflow_evidence", arguments)
                        assert bool(result.is_error) == error, _text(result)[:800]
                        if not error:
                            assert isinstance(result.structured_content, dict)
                            return result.structured_content

                    arguments = {"execution_ids": ",".join(ids[:2]), "max_runs": 1,
                                 "source_event_limit": 100, "max_events_per_run": 10,
                                 "include_proposal_request": True}
                    prepared = await call(arguments)
                    request = prepared["proposal_request"]
                    replay = request["review_parameters"]
                    assert replay["since"] == since and replay["until"] == until
                    assert replay["execution_ids"] == ids[0]
                    assert prepared["detail_level"] == "redacted"
                    assert prepared["local_mcp_replay_parameters"] == replay
                    visible = {k: v for k, v in prepared.items() if k not in {"proposal_request", "mcp_tool_semantics"}}
                    assert request["evidence_sha256"] == evidence_pin(visible)
                    assert request["proposal_shape"]["sections"] == {key: [] for key in SECTIONS}
                    occurrence = prepared["canonical_evidence"][0]
                    assert occurrence["events"]
                    authored = {"format": FORMAT, "evidence_sha256": request["evidence_sha256"],
                                "sections": {key: [{"kind": "unknown", "text": "Unresolved", "citations": []}]
                                             for key in SECTIONS}}
                    authored["sections"]["goal"] = [{"kind": "observed", "text": "Observed app activity",
                        "citations": [{"execution_id": occurrence["execution_id"],
                                       "event_ref": occurrence["events"][0]["event_ref"]}]}]
                    review_args = {**replay, "proposal_json": json.dumps(authored),
                                   "evidence_sha256": request["evidence_sha256"]}
                    receipt = await call(review_args)
                    assert receipt["schema_and_citation_membership_validated"] is True
                    assert receipt["execution_authorized"] is False
                    assert receipt["semantic_claims_verified"] is False
                    assert receipt["proposal_sha256"] == digest(authored)
                    assert receipt["review_sha256"] == digest({k: v for k, v in receipt.items() if k != "review_sha256"})
                    await call({**review_args, "max_runs": 2}, error=True)
                    # Current recording started after all fixture observations.
                    # Revoking the historical grant must not reuse the previous
                    # proposal's broader window, even while general AI is on.
                    revoked = httpx.post(base + "/v1/history/ai-access", headers=dashboard,
                                         json={"mode": "off"})
                    assert revoked.status_code == 200, revoked.text
                    await call(review_args, error=True)
                    await call(arguments, error=True)

        asyncio.run(exercise())
    finally:
        _stop(api)
