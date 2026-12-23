"""Two always-listed tools that make the shared-log analyses discoverable and callable.

The individual process tools are listed only while a log is shared, and a connected app sees them
only after it reconnects. These two are always listed, so an agent can find out what is possible,
tell the person how to share a log, and run an analysis straight away. They grant nothing: the
AI-access switch and each log's own sharing level are checked on every call, by the same tools.
"""
from __future__ import annotations

from typing import Any

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from shared.compact_mcp_catalog import PROCESS_INTELLIGENCE_PROFILES

from .process_intelligence_tools import CASE_FILTER_GUIDE, register_process_intelligence_tools

_READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
_HOW_TO_SHARE = (
    "No process log is shared with AI agents. Only the person can share one: in the OpenWorkGraph dashboard, "
    "open the event-log workspace, import or open a log (a synthetic sample is available there), then choose "
    "\"Share with AI agents\". The analyses work on the next call; no reconnect is needed."
)


def register_process_analysis_tools(mcp: Any, runtime_module: Any) -> None:
    if getattr(mcp, "_owg_process_analysis_tools_registered", False):
        return
    mcp._owg_process_analysis_tools_registered = True
    # A private server holds the full catalog, so names, arguments and checks stay defined once.
    catalog = MCPServer("openworkgraph-process-analyses")
    register_process_intelligence_tools(catalog, runtime_module, profile="full")

    async def _analyses() -> dict[str, Any]:
        # Tagging changes something, so it is only available as its own listed tool.
        return {tool.name: tool for tool in await catalog.list_tools()
                if tool.annotations is not None and tool.annotations.read_only_hint is True}

    @mcp.tool(annotations=_READ_ONLY)
    async def list_process_analyses(analysis: str | None = None) -> dict[str, Any]:
        """Process analysis: see which business process logs the person shared and which analyses can run on them.

        Use for questions about a whole process (orders, tickets, invoices): how long cases take, where they wait,
        rework, bottlenecks, deviations, root causes, forecasts, what-if simulation and automation candidates.
        Without arguments it lists shared logs and every analysis with a one-line summary, or says how the person
        can share a log. Pass analysis to get that one's full description and arguments, then call
        run_process_analysis. A good first analysis is get_process_brief.
        """
        # Off the event loop: the access check and the local API call block.
        return await anyio.to_thread.run_sync(_describe, await _analyses(), analysis)

    def _describe(analyses: dict[str, Any], analysis: str | None) -> dict[str, Any]:
        name = "list_process_analyses"
        runtime_module.authorize_tool(name)
        if analysis is not None:
            tool = analyses.get(str(analysis))
            if tool is None:
                raise ToolError("Unknown analysis. Call list_process_analyses without arguments for the names.")
            result = {"analysis": tool.name, "description": tool.description, "arguments": tool.input_schema}
            if "case_filter" in (tool.input_schema.get("properties") or {}):
                result["case_filter_guide"] = CASE_FILTER_GUIDE
            return runtime_module.core._finish(name, result)
        try:
            shared = runtime_module.secure_get("/v1/process-intelligence/logs", {})
        except Exception as exc:
            raise ToolError(str(exc) or "process analysis is unavailable") from None
        logs = list(shared.get("logs") or [])
        result = {
            "shared_logs": logs,
            "start_with": sorted(PROCESS_INTELLIGENCE_PROFILES["starter"] - {"list_process_logs"}),
            "analyses": {tool.name: _summary(tool.description) for tool in analyses.values()
                         if tool.name != "list_process_logs"},
            "next": ("Call run_process_analysis with an analysis name and arguments such as "
                     "{\"log_id\": \"...\"}." if logs else _HOW_TO_SHARE),
        }
        return runtime_module.core._finish(name, result)

    @mcp.tool(annotations=_READ_ONLY)
    async def run_process_analysis(analysis: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run one read-only process analysis on a log the person shared, for example
        analysis="get_process_brief", arguments={"log_id": "log_..."}.

        Get names, log IDs and arguments from list_process_analyses. Answers describe recorded events: durations
        are elapsed time, associations are not causes, and nothing authorizes an action.
        """
        if arguments is not None and not isinstance(arguments, dict):
            raise ToolError("arguments must be an object")
        tool = (await _analyses()).get(str(analysis))
        if tool is None:
            raise ToolError("Unknown or not read-only analysis. Call list_process_analyses for the names.")
        given = dict(arguments or {})
        known = set((tool.input_schema.get("properties") or {}))
        unknown = sorted(str(key) for key in set(given) - known)
        if unknown:
            # Silently ignoring a misspelt filter would answer a different question.
            raise ToolError(f"Unknown arguments: {', '.join(unknown)[:200]}. {tool.name} takes: "
                            f"{', '.join(sorted(known)) or 'no arguments'}.")
        answer = await catalog.call_tool(tool.name, given)
        return answer.structured_content


def _summary(description: str | None) -> str:
    text = " ".join(str(description or "").split())
    first = text.split(". ", 1)[0].rstrip(".")
    return first if len(first) <= 200 else first[:197].rstrip() + "..."


__all__ = ["register_process_analysis_tools"]
