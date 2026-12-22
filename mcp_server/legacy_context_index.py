"""Navigation index for the older 24-tool MCP entry points.

Saved client configs from before v0.87 still start ``secure_stdio`` (or the
older ``http_app``). Those sessions keep their original tools, so their
``openworkgraph://index`` may only name tools they really have. The evidence
rules and context layers are taken from the current index so the two cannot
drift apart.
"""
from __future__ import annotations

from typing import Any

from .context_index import CONTEXT_INDEX_MD

_START = """# OpenWorkGraph context index

OpenWorkGraph is an evidence service for how work actually happened. This connection uses the older 24-tool menu. Choose the narrowest tool for the question, then inspect canonical evidence when a conclusion matters.

## Start here

- **Continue or resume work:** `get_current_work_context`
  - Returns recent evidence from the current run and small task hints. Task hints are derived; proximity does not prove that events belong to one task.
- **Find something specific or older:** `search_work_history`
  - Use `find_similar_work` for a described workflow, or `search_work_observations` to filter by app.
- **Canonical chronology / provenance:** `get_workflow_trace`
  - Use when reconstructing what happened or supporting a material conclusion. Follow `next_cursor` while `has_more` is true.
- **One session in detail:** `get_work_session`
- **Repeated work:** `automation_candidates`, `find_process_examples` and `get_procedural_memory`
  - Discovery only; repeated structure is not policy or task meaning.
- **How similar runs went:** `get_similar_runs`, `get_failure_patterns` and `get_approval_patterns`
- **Context for one kind of task:** `get_task_context`
- **Prior agent work:** `get_agent_runs`, then `get_agent_execution_trace` for one run
  - Structural activity is evidence of what happened, not permission to repeat it.
- **Automation feasibility:** read `openworkgraph://automation-capabilities`
  - Check the tools and connectors available to the executing AI before declaring something impossible.

"""

_FLOW = """## Default flow

For a new conversation, read this index once, then call the tool that matches the user's question. Do not load all work history by default.

For "continue what I was doing": call `get_current_work_context`, open the live source with authorized connectors when needed, use `get_workflow_trace` if chronology matters, and ask the user if material ambiguity remains.

For "how do I usually do this?": call `find_process_examples`, check the actual examples in `get_workflow_trace`, then draft a procedure. The user supplies and approves business rules and authorization boundaries.

OpenWorkGraph records. The connected AI interprets.
"""

# These older tools do not return capture_status, so do not send the AI to it.
_CAPTURE_STATUS_HINT = (
    "Check `capture_status` in `get_current_work_context` or `get_context_pulse`: when a recorder"
)
_LEGACY_CAPTURE_HINT = "When a recorder"


def _shared_rules() -> str:
    start = CONTEXT_INDEX_MD.index("## Evidence rules")
    end = CONTEXT_INDEX_MD.index("## Default flow")
    return CONTEXT_INDEX_MD[start:end].replace(_CAPTURE_STATUS_HINT, _LEGACY_CAPTURE_HINT)


LEGACY_CONTEXT_INDEX_MD = _START + _shared_rules() + _FLOW


def register_legacy_context_index(mcp: Any) -> None:
    """Register the index for an older session; a server has exactly one index."""
    if getattr(mcp, "_owg_context_index_registered", False):
        return
    mcp._owg_context_index_registered = True

    @mcp.resource("openworkgraph://index")
    def openworkgraph_index() -> str:
        """Small entry point describing which OWG tool to use and the evidence rules."""
        return LEGACY_CONTEXT_INDEX_MD


__all__ = ["LEGACY_CONTEXT_INDEX_MD", "register_legacy_context_index"]
