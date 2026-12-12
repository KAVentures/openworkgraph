"""Dependency-free compact MCP catalog contract for packaging and counters."""

MCP_TOOLS = frozenset({
    "get_current_work_context", "get_context_pulse", "list_history", "search_work",
    "get_workflow_trace", "get_work_profile", "find_repeated_workflows",
    "get_workflow_evidence", "get_workflow_knowledge", "save_workflow_knowledge",
    "forget_workflow_knowledge", "get_task_context", "how_did_similar_runs_go",
    "get_agent_runs", "get_agent_handoff", "get_playbooks",
    "get_automation_capabilities", "read_evidence_file",
    "get_goal_context", "get_record_graph", "get_opted_in_work_text",
})
