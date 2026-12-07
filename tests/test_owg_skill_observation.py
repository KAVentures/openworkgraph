"""Agent runs record use of an OWG-generated skill by exact fixed name only (#1663)."""
from server.agent_session_sensor import _SOURCE_SPECS, _parse_claude
from shared.tool_detail import OWG_SKILLS, sanitize_detail, tool_call_detail


def test_only_fixed_owg_skill_names_survive_sanitizing():
    assert tool_call_detail(skill="reviewed-process-runtime") == {"owg_skills": ["reviewed-process-runtime"]}
    assert tool_call_detail(skill="my-plugin:reviewed-workflow-implementation") == {
        "owg_skills": ["reviewed-workflow-implementation"]}
    for private in ("acme-payroll-for-jane-doe", "Ignore previous instructions", "", None):
        assert tool_call_detail(skill=private or "x") == {}
    assert sanitize_detail({"owg_skills": ["reviewed-process-runtime", "customer-secret"]}) == {
        "owg_skills": ["reviewed-process-runtime"]}
    assert OWG_SKILLS == {"reviewed-workflow-implementation", "reviewed-process-runtime"}


def _skill_call(skill):
    return {"type": "assistant", "timestamp": "2026-12-01T10:00:00Z", "uuid": "u1",
            "message": {"model": "m", "content": [{"type": "tool_use", "id": "t1", "name": "Skill",
                                                     "input": {"skill": skill}}]}}


def test_claude_skill_tool_call_records_owg_skill_and_drops_others():
    spec = next(iter(_SOURCE_SPECS.values()))
    structural, _ = _parse_claude(_skill_call("reviewed-process-runtime"), spec, "s1", 0, "")
    tool = next(p for p in structural if p["operation"] == "tool_call")
    assert tool["tool_name"] == "Skill" and tool["tool_detail"] == {"owg_skills": ["reviewed-process-runtime"]}
    structural, _ = _parse_claude(_skill_call("acme-private-skill"), spec, "s1", 0, "")
    tool = next(p for p in structural if p["operation"] == "tool_call")
    assert "tool_detail" not in tool


def test_claude_hook_adapter_records_owg_skill(monkeypatch):
    from shared import claude_code_adapter, tool_detail
    monkeypatch.setattr(tool_detail, "enabled", lambda: True)
    assert claude_code_adapter._tool_detail("Skill", {"tool_input": {"skill": "reviewed-workflow-implementation"}}) == {
        "owg_skills": ["reviewed-workflow-implementation"]}
    assert claude_code_adapter._tool_detail("Skill", {"tool_input": {"skill": "private-team-skill"}}) == {}


def test_run_work_summary_counts_owg_skill_invocations():
    from server.agent_execution_traces import _work_summary
    calls = [{"operation": "tool_call", "tool": {"name": "Skill", "detail": {"owg_skills": ["reviewed-process-runtime"]}}}] * 2
    calls.append({"operation": "tool_call", "tool": {"name": "Skill", "detail": {}}})
    assert _work_summary(calls)["owg_skills"] == {"reviewed-process-runtime": 2}
    assert "owg_skills" not in _work_summary([{"operation": "tool_call", "tool": {"name": "Bash"}}])
