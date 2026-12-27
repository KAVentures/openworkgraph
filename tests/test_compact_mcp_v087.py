from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_TOOLS = {
    "get_current_work_context",
    "get_goal_context",
    "get_context_pulse",
    "list_history",
    "search_work",
    "get_workflow_trace",
    "get_work_profile",
    "find_repeated_workflows",
    "get_workflow_evidence",
    "get_record_graph",
    "get_workflow_knowledge",
    "save_workflow_knowledge",
    "forget_workflow_knowledge",
    "remember_rule",
    "get_work_briefing",
    "ask_to_learn_how_i_work",
    "change_setting",
    "how_openworkgraph_works",
    "record_job_result",
    "look_at_earlier_results",
    "set_job_freedom",
    "get_task_context",
    "how_did_similar_runs_go",
    "get_agent_runs",
    "get_agent_handoff",
    "get_playbooks",
    "get_automation_capabilities",
    "read_evidence_file",
    "get_opted_in_work_text",
    "list_process_analyses",
    "run_process_analysis",
    "get_captured_content",
}
EXPERIMENTAL_GOVERNANCE_TOOLS = {
    "get_action_policy_advisory",
    "get_governed_context_pack",
}


async def _listed_tools(tmp_path: Path, *, governance: bool, open_work: bool = False,
                        process_intelligence: bool = False, process_profile: str = "full") -> set[str]:
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(ROOT),
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_API": "http://127.0.0.1:1",
    })
    if governance:
        env["OWG_EXPERIMENTAL_GOVERNANCE"] = "1"
    else:
        env.pop("OWG_EXPERIMENTAL_GOVERNANCE", None)
    if open_work:
        env["OWG_OPEN_WORK_EXPERIMENTAL_TOOLS"] = "1"
    else:
        env.pop("OWG_OPEN_WORK_EXPERIMENTAL_TOOLS", None)

    env["OWG_PROCESS_INTELLIGENCE_TOOLS"] = "1" if process_intelligence else "0"
    env["OWG_PROCESS_INTELLIGENCE_PROFILE"] = process_profile

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.compact_stdio"],
        cwd=str(ROOT),
        env=env,
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            names = {tool.name for tool in listed.tools}
            assert len(listed.tools) == len(names)
            return names


def test_compact_stdio_exposes_exact_default_tool_surface(tmp_path):
    names = asyncio.run(_listed_tools(tmp_path, governance=False))
    from server.module_usage import MCP_TOOLS

    assert names == DEFAULT_TOOLS == MCP_TOOLS
    assert "get_agent_execution_trace" not in names
    assert "search_work_history" not in names
    assert "get_work_session" not in names
    assert "get_approval_patterns" not in names


def test_compact_stdio_adds_only_normative_governance_tools_when_enabled(tmp_path):
    names = asyncio.run(_listed_tools(tmp_path, governance=True))
    assert names == DEFAULT_TOOLS | EXPERIMENTAL_GOVERNANCE_TOOLS


def test_open_work_tools_are_opt_in_and_default_catalog_is_unchanged(tmp_path):
    names = asyncio.run(_listed_tools(tmp_path, governance=False, open_work=True))
    assert names == DEFAULT_TOOLS | {"get_case_context", "verify_case_operation",
                                     "list_offered_work", "claim_offered_work", "report_offered_work"}


def test_compact_agent_tool_uses_optional_execution_id_for_detail(monkeypatch):
    from mcp_server import compact

    calls: list[tuple[str, dict]] = []
    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)

    def fake_get(path: str, params: dict | None = None):
        calls.append((path, dict(params or {})))
        return {"executions": [{"execution_id": "execution:abc", "events": [{"operation": "tool_call"}]}]}

    monkeypatch.setattr(compact.secure_runtime, "secure_get", fake_get)

    listed = compact.get_agent_runs(limit=5)
    assert listed["events_omitted_from_list_view"] is True
    native_call = next(params for path, params in calls
                       if path == "/v1/agent-execution-traces")
    assert native_call["max_events_per_execution"] == 1
    assert "execution_id" not in native_call
    assert listed["web_ai_lifecycle_retrieval_available"] is True

    detailed = compact.get_agent_runs(execution_id="execution:abc", max_events=37)
    assert detailed["executions"][0]["events"][0]["operation"] == "tool_call"
    assert calls[-1][1]["execution_id"] == "execution:abc"
    assert calls[-1][1]["max_events_per_execution"] == 37
    assert calls[-1][1]["limit"] == 1


def test_similar_run_feedback_combines_observational_views(monkeypatch):
    from mcp_server import compact

    paths: list[str] = []
    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)

    def fake_get(path: str, params: dict | None = None):
        paths.append(path)
        if path == "/v1/procedural-memory":
            return {
                "families": [
                    {
                        "family_key": "agent:test",
                        "actor_kind": "agent",
                        "family_basis": "structural_signature",
                        "execution_count": 2,
                        "positive_example_count": 2,
                        "explicit_failure_count": 0,
                        "confidence": "low",
                    }
                ]
            }
        return {"path": path, "evidence_refs": ["event:1"]}

    monkeypatch.setattr(compact.secure_runtime, "secure_get", fake_get)
    result = compact.how_did_similar_runs_go("agent:test")

    assert paths == [
        "/v1/procedural-memory",
        "/v1/procedural-memory/similar-runs",
        "/v1/procedural-memory/failure-patterns",
        "/v1/procedural-memory/approval-patterns",
        "/v1/procedural-memory/next-steps",
        "/v1/procedural-memory/context-pack",
    ]
    assert result["status"] == "ok"
    assert result["family_key"] == "agent:test"
    assert result["resolution_method"] == "exact_family_key"
    assert result["approval_request_hotspots"]["evidence_refs"] == ["event:1"]
    assert result["interpretation"] == {
        "derived": True,
        "authoritative": False,
        "prescriptive": False,
        "causal": False,
        "observed_behavior_becomes_policy": False,
        "approval_patterns_are_policy": False,
        "semantic_steps_change_family_identity": False,
    }


def test_legacy_stdio_entrypoint_remains_available_and_unchanged_in_source():
    source = (ROOT / "mcp_server" / "secure_stdio.py").read_text(encoding="utf-8")
    assert "from .secure_runtime import mcp" in source
    assert "register_agent_tools(mcp)" in source
    assert "compact" not in source


def test_new_connection_paths_use_compact_surface():
    bundle = (ROOT / "integrations" / "mcpb" / "server" / "index.js").read_text(encoding="utf-8")
    launcher = (ROOT / "mcp_server" / "launcher.py").read_text(encoding="utf-8")
    control = (ROOT / "server" / "mcp_http_control.py").read_text(encoding="utf-8")
    secure_app = (ROOT / "server" / "secure_app.py").read_text(encoding="utf-8")
    assert "launcher.py" in bundle
    assert "mcp_server.compact_stdio" in launcher
    assert "mcp_connection import stdio_connection_config" in secure_app
    assert "mcp_server.compact_http_app:app" in control
    assert "mcp_server.secure_stdio" not in bundle
    assert '"args": ["-m", "mcp_server.secure_stdio"]' not in secure_app
    assert "mcp_server.http_app:app" not in control


def test_compact_agent_summary_exposes_observed_successful_ending_without_upgrading_terminal_outcome():
    from mcp_server.compact import _agent_run_summary

    summary = _agent_run_summary({
        "execution_id": "execution:aaaaaaaaaaaaaaaa",
        "outcome_status": "unknown",
        "outcome_basis": "no_terminal_outcome_observed",
        "last_tool_status": "success",
        "last_observed_event_is_successful_tool_call": True,
        "observed_end_state": "successful_tool_call_observed_at_trace_end",
        "derived": True,
        "authoritative": False,
    })

    assert summary["outcome_status"] == "unknown"
    assert summary["last_tool_status"] == "success"
    assert summary["last_observed_event_is_successful_tool_call"] is True
    assert summary["observed_end_state"] == "successful_tool_call_observed_at_trace_end"
    assert summary["observed_outcome_summary"] == "succeeded (observed final step)"
    assert summary["observed_outcome_summary_is_terminal_run_status"] is False


def test_compact_agent_summary_uses_last_tool_before_session_end_bookkeeping():
    from mcp_server.compact import _agent_run_summary

    execution = {
        "execution_id": "execution:bbbbbbbbbbbbbbbb",
        "outcome_status": "unknown",
        "outcome_basis": "no_terminal_outcome_observed",
        "last_tool_status": "success",
        # SessionEnd is bookkeeping after the successful tool, so the legacy
        # "final event is tool" flag is false even though the last tool succeeded.
        "last_observed_event_is_successful_tool_call": False,
        "observed_end_state": "no_terminal_run_status_observed",
        "events": [
            {"operation": "tool_call", "status": "success"},
            {"event_type": "SessionEnd"},
        ],
        "derived": True,
        "authoritative": False,
    }

    summary = _agent_run_summary(execution)

    assert summary["outcome_status"] == "unknown"
    assert summary["last_tool_status"] == "success"
    assert summary["last_observed_event_is_successful_tool_call"] is False
    assert summary["observed_outcome_summary"] == "succeeded (observed final step)"
    assert summary["observed_outcome_summary_is_terminal_run_status"] is False


def test_current_context_orients_ai_to_repeated_and_agent_evidence(monkeypatch):
    import mcp_server.compact as compact

    def fake_get(path, params=None):
        if path == "/v1/ai-access":
            return {"enabled": True, "detail_level": "redacted"}
        if path == "/v1/history/ai-access":
            return {"access": {"mode": "off"}, "history_state_fingerprint": "a" * 64}
        if path == "/v1/workflow-trace":
            return {"rows": [{"event_id": "e1", "observed_at": "2026-10-06T10:00:00+00:00", "app": "Gmail"}]}
        if path == "/v1/context-pulse":
            return {"recent_evidence": [{"event_id": "e1", "observed_at": "2026-10-06T10:00:00+00:00", "app": "Gmail"}], "snapshot_at": "2026-10-06T10:01:00+00:00"}
        if path == "/v1/agent-execution-traces":
            return {"executions": [{"execution_id": "execution:1", "started_at": "2026-10-06T10:00:00+00:00", "ended_at": "2026-10-06T10:01:00+00:00"}]}
        if path == "/v1/tasks":
            return {"tasks": [], "patterns": [{"task_family": "email.reply", "observed_count": 3, "action_skeleton": ["gmail:open", "gmail:send"]}]}
        if path == "/v1/semantic-activity":
            return {"events": []}
        raise AssertionError(path)

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    monkeypatch.setattr(compact.secure_runtime, "secure_get", fake_get)
    monkeypatch.setattr(compact.secure_runtime, "detail_level", lambda: "redacted")
    result = compact.get_current_work_context(limit=6)
    hints = result["navigation_hints"]
    assert result["orientation"]["recent_canonical_evidence_available"] is True
    assert result["orientation"]["repeated_work_candidates_available"] is True
    assert result["orientation"]["nearby_agent_runs_available"] is True
    assert any(hint.get("tool") == "find_repeated_workflows" and hint.get("then") == "get_workflow_evidence" for hint in hints)
    assert any(hint.get("tool") == "get_agent_runs" for hint in hints)
    assert result["orientation"]["hints_are_navigation_not_ground_truth"] is True



def test_current_context_supplements_sparse_rich_tail_and_bounds_agent_lookup(monkeypatch):
    from mcp_server import compact

    a, b = "owg:r:" + "a" * 32, "owg:r:" + "b" * 32

    def event(event_id, ref, at, title=""):
        return {
            "event_id": event_id, "observed_at": at, "window_title": title,
            "metadata": {"resource_reference": {"resource_ref": ref, "provider": "github"}},
        }

    rich = event("rich", a, "2026-10-06T10:00:00+00:00", "Observed title")
    older = event("older", b, "2026-10-06T09:00:00+00:00", "Must not copy this")
    future = event("future", "owg:r:" + "f" * 32, "2026-10-06T10:01:00.000001+00:00")
    calls = []

    def fake_get(path, params=None):
        calls.append((path, params))
        if path == "/v1/workflow-trace":
            return {"rows": [rich]}
        if path == "/v1/history/ai-access":
            return {"access": {"mode": "off"}, "history_state_fingerprint": "a" * 64}
        if path == "/v1/context-pulse":
            return {"recent_evidence": [rich], "snapshot_at": "2026-10-06T10:01:00+00:00"}
        if path == "/v1/continuity-references":
            assert params["snapshot_at"] == "2026-10-06T10:01:00+00:00"
            return {"recent_evidence": [future, rich, older], "reference_rows_examined": 12,
                    "reference_rows_unexamined": True, "history_access_limited": True,
                    "reference_snapshot_at": "2026-10-06T10:01:00.000000+00:00"}
        if path == "/v1/agent-execution-traces":
            return {"executions": []}
        if path == "/v1/work-resumption":
            return {"candidates": []}
        if path == "/v1/tasks":
            return {"tasks": [], "patterns": []}
        if path == "/v1/semantic-activity":
            return {"events": []}
        raise AssertionError(path)

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    monkeypatch.setattr(compact.secure_runtime, "secure_get", fake_get)
    monkeypatch.setattr(compact.secure_runtime, "detail_level", lambda: "redacted")
    monkeypatch.setattr(compact, "_today_since", lambda: "2026-10-06T00:00:00+00:00")
    result = compact.get_current_work_context(limit=1)
    graph = result["continuity_context"]
    assert {resource["resource_ref"] for resource in graph["resources"]} == {a, b}
    assert graph["coverage"]["resource_occurrences"] == 2
    assert graph["reference_tail"]["rows_added"] == 1
    assert graph["reference_tail"]["reference_rows_examined"] == 12
    assert graph["reference_tail"]["reference_rows_unexamined"] is True
    assert graph["reference_tail"]["response_rows_outside_snapshot_or_invalid"] == 1
    assert graph["reference_tail"]["server_snapshot_confirmed"] is True
    assert graph["reference_tail"]["snapshot_is_transactional"] is False
    assert graph["agent_source_status"] == "available"
    assert "Must not copy this" not in str(graph)
    params = next(params for path, params in calls if path == "/v1/agent-execution-traces")
    assert params["since"] == "2026-10-06T08:50:00+00:00"
    assert params["until"] == "2026-10-06T10:01:00+00:00"


def test_current_context_distinguishes_unavailable_agent_lookup_from_empty_runs(monkeypatch):
    from mcp_server import compact

    rich = {"event_id": "rich", "observed_at": "2026-10-06T10:00:00+00:00"}

    def fake_get(path, params=None):
        if path == "/v1/workflow-trace":
            return {"rows": [rich]}
        if path == "/v1/history/ai-access":
            return {"access": {"mode": "off"}, "history_state_fingerprint": "a" * 64}
        if path == "/v1/context-pulse":
            return {"recent_evidence": [rich]}
        if path == "/v1/continuity-references":
            raise RuntimeError("local reference lookup unavailable")
        if path == "/v1/agent-execution-traces":
            raise RuntimeError("outside the granted history access")
        if path == "/v1/work-resumption":
            return {"candidates": []}
        if path == "/v1/tasks":
            return {"tasks": [], "patterns": []}
        if path == "/v1/semantic-activity":
            return {"events": []}
        raise AssertionError(path)

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    monkeypatch.setattr(compact.secure_runtime, "secure_get", fake_get)
    monkeypatch.setattr(compact.secure_runtime, "detail_level", lambda: "redacted")
    monkeypatch.setattr(compact, "_today_since", lambda: "2026-10-06T00:00:00+00:00")
    graph = compact.get_current_work_context()["continuity_context"]
    assert graph["reference_tail"]["status"] == "unavailable"
    assert graph["agent_source_status"] == "history_access_limited"
    assert graph["agent_runs"] == []
    assert "do not prove" in graph["agent_source_notice"]


def test_installed_launcher_isolated_readiness_probe():
    from mcp_server.readiness import probe_stdio

    receipt = asyncio.run(probe_stdio())
    assert receipt["default_tools"] == len(DEFAULT_TOOLS)
    assert receipt["static_index_read"] is True
    assert receipt["tool_calls"] == 0
    assert receipt["live_evidence_access_verified"] is False
    assert receipt["local_model_tool_calling_verified"] is False


def test_optional_compact_groups_have_disjoint_exact_tool_inventories():
    import ast
    from shared.compact_mcp_catalog import (
        MCP_TOOLS, GOVERNANCE_TOOLS, OPEN_WORK_TOOLS,
        PROCESS_INTELLIGENCE_TOOLS, expected_compact_tools,
    )

    groups = (MCP_TOOLS, GOVERNANCE_TOOLS, OPEN_WORK_TOOLS, PROCESS_INTELLIGENCE_TOOLS)
    assert len(MCP_TOOLS) == 32
    assert len(set().union(*groups)) == sum(map(len, groups))
    assert expected_compact_tools() == DEFAULT_TOOLS
    assert GOVERNANCE_TOOLS == EXPERIMENTAL_GOVERNANCE_TOOLS
    source = (ROOT / "mcp_server/process_intelligence_tools.py").read_text(encoding="utf-8")
    actual = {node.name for node in ast.walk(ast.parse(source))
              if isinstance(node, ast.FunctionDef)
              and any(isinstance(d, ast.Call) and isinstance(d.func, ast.Name)
                      and d.func.id == "_profile_tool" for d in node.decorator_list)}
    assert actual == PROCESS_INTELLIGENCE_TOOLS


def test_process_intelligence_and_other_optional_groups_compose_without_default_drift(tmp_path):
    from shared.compact_mcp_catalog import expected_compact_tools

    listed = asyncio.run(_listed_tools(tmp_path, governance=True, open_work=True,
                                      process_intelligence=True))
    assert listed == expected_compact_tools(governance=True, open_work=True,
                                            process_intelligence=True)


def test_compact_transports_use_one_composition_root():
    for path in ("mcp_server/compact_stdio.py", "mcp_server/compact_http_app.py"):
        source = (ROOT / path).read_text(encoding="utf-8")
        assert "from .compact_composition import mcp" in source
        assert "register_process_intelligence_tools(" not in source


def test_index_only_describes_advertised_optional_groups():
    from mcp_server.context_index import CONTEXT_INDEX_MD, register_context_index

    class FakeMCP:
        def resource(self, _uri):
            def register(fn):
                self.read = fn
                return fn
            return register

    default = FakeMCP()
    enabled = FakeMCP()
    register_context_index(default)
    register_context_index(enabled, process_intelligence=True)
    assert default.read() == CONTEXT_INDEX_MD
    assert "list_process_logs" in enabled.read()
    assert "get_case_context" not in enabled.read()
    assert "get_action_policy_advisory" not in enabled.read()


def test_process_intelligence_profiles_are_bounded_and_keep_common_navigation():
    import pytest
    from shared.compact_mcp_catalog import (
        PROCESS_INTELLIGENCE_PROFILES, PROCESS_INTELLIGENCE_TOOLS,
        process_intelligence_index, expected_compact_tools, MCP_TOOLS,
    )

    assert PROCESS_INTELLIGENCE_PROFILES["full"] == PROCESS_INTELLIGENCE_TOOLS
    for name, tools in PROCESS_INTELLIGENCE_PROFILES.items():
        assert tools <= PROCESS_INTELLIGENCE_TOOLS
        assert {"list_process_logs", "get_process_brief", "get_process_data_quality",
                "list_process_filter_sets"} <= tools
        if name != "full":
            assert len(tools) <= 12
            assert "tag_process_cases" not in tools
        index = process_intelligence_index(name)
        assert f"Current startup profile: {name} ({len(tools)} tools)." in index
        assert all(f"`{tool}`" in index for tool in tools)
    assert expected_compact_tools(process_profile="starter") == MCP_TOOLS
    with pytest.raises(ValueError, match="unknown process intelligence"):
        expected_compact_tools(process_intelligence=True, process_profile="invalid")


def test_starter_process_catalog_is_exact_and_still_requires_sharing(tmp_path):
    from shared.compact_mcp_catalog import expected_compact_tools

    listed = asyncio.run(_listed_tools(tmp_path, governance=False,
        process_intelligence=True, process_profile="starter"))
    assert listed == expected_compact_tools(process_intelligence=True, process_profile="starter")
    assert len(listed) == 40
    assert "tag_process_cases" not in listed
    blocked = asyncio.run(_listed_tools(tmp_path, governance=False,
        process_intelligence=False, process_profile="starter"))
    assert blocked == DEFAULT_TOOLS


def test_process_profile_registrar_matches_actual_tools_without_work_access():
    from mcp_server.process_intelligence_tools import register_process_intelligence_tools
    from shared.compact_mcp_catalog import PROCESS_INTELLIGENCE_PROFILES

    class FakeMCP:
        def __init__(self):
            self.tools = {}
            self.resources = {}
            self.prompts = {}

        def tool(self, **options):
            def register(fn):
                assert fn.__name__ not in self.tools
                self.tools[fn.__name__] = fn
                return fn
            return register

        def resource(self, uri):
            def register(fn):
                self.resources[uri] = fn
                return fn
            return register

        def prompt(self):
            def register(fn):
                self.prompts[fn.__name__] = fn
                return fn
            return register

    servers = [FakeMCP() for _ in PROCESS_INTELLIGENCE_PROFILES]
    for server, (name, tools) in zip(servers, PROCESS_INTELLIGENCE_PROFILES.items()):
        register_process_intelligence_tools(server, None, profile=name)
        assert set(server.tools) == tools
        assert "openworkgraph://process-tool-index" in server.resources
        assert f"Current startup profile: {name}" in server.resources["openworkgraph://process-tool-index"]()
        assert "investigate_process" in server.prompts
        assert ("propose_process_monitors" in server.prompts) == (
            {"get_process_signals", "preview_process_signal"} <= tools)
        assert ("evaluate_process_change" in server.prompts) == (
            {"simulate_process_scenario", "compare_process_scenarios"} <= tools)
