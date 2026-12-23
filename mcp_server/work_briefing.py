"""The first-day briefing tool, and the matching draft that comes with a goal."""
from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from .saved_knowledge import relevant_knowledge

_PATH = "/v1/workflow-evidence/briefing"
_HOW_TO_USE = (
    "Counted from recorded work by fixed rules; nobody has confirmed the drafts. Use them as working assumptions for "
    "reading and preparing work, and tell the person which one you followed. saved_knowledge comes from the person and wins "
    "over a draft. Ask one short question only when a wrong guess would matter, and always before a step that sends, "
    "submits, pays or deletes: seeing it done before is not permission. An unmarked step may change something too. When the "
    "person confirms or corrects a draft, save what they agreed to with save_workflow_knowledge, using its draft_id as "
    "workflow_id; if they say it is not a job, save that. The draft is then no longer offered."
)


def matching_draft(get: Any, goal: str) -> dict[str, Any] | None:
    """The drafted job that fits a goal, or None. Never takes the goal's own answer down."""
    from gateway.goal_context import _match, _terms

    try:
        jobs = get(_PATH, {})["jobs"]
    except Exception:
        return None
    words = _terms(goal)
    ranked = sorted(((_match(words, job["name"]), _match(words, " ".join(step["step"] for step in job["steps"])),
                      -number) for number, job in enumerate(jobs)), reverse=True)
    if not ranked or not (ranked[0][0] or ranked[0][1] >= 2):
        return None
    return {**jobs[-ranked[0][2]], "how_to_use": _HOW_TO_USE}


def register_work_briefing(mcp: Any, runtime_module: Any) -> None:
    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True,
                                          openWorldHint=False))
    def get_work_briefing() -> dict[str, Any]:
        """How this person works: read this once when you first help them, like a new colleague's first-day briefing.

        Returns the recurring jobs seen in their recorded work, each with its usual steps, the checks made before
        something is sent or submitted, what only happens sometimes and what is still unclear, plus documents they
        return to regularly, longer recent work, and the rules and procedures they confirmed. The jobs are drafts
        counted from observation. If little was recorded or shared, setup says what the person can change.
        """
        name = "get_work_briefing"
        runtime_module.authorize_tool(name)
        result = runtime_module.secure_get(_PATH, {})
        saved = relevant_knowledge(runtime_module.secure_get, *(job["name"] for job in result["jobs"]),
                                   *(item["title"] for item in result["already_reviewed"]))
        return runtime_module.core._finish(name, {
            **result, "how_to_use": _HOW_TO_USE, **({"saved_knowledge": saved} if saved else {})})


__all__ = ["matching_draft", "register_work_briefing"]
