"""The first-day briefing tool, and the matching draft that comes with a goal."""
from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from .job_freedom import add_freedom
from .saved_knowledge import relevant_knowledge

_PATH = "/v1/workflow-evidence/briefing"
_HOW_TO_USE = (
    "Counted from recorded work by fixed rules; nobody has confirmed the drafts. Use them as working assumptions for "
    "reading and preparing work, and tell the person which one you followed. saved_knowledge comes from the person and wins "
    "over a draft. Ask one short question only when a wrong guess would matter, and always before a step that sends, "
    "submits, pays or deletes: seeing it done before is not permission. An unmarked step may change something too. When the "
    "person confirms or corrects a draft, save what they agreed to with save_workflow_knowledge, using its draft_id as "
    "workflow_id; if they say it is not a job, save that. The draft is then no longer offered. Report each case "
    "you did with record_job_result."
)


def matching_draft(get: Any, goal: str, client: str = "") -> dict[str, Any] | None:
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
    draft = {**jobs[-ranked[0][2]], "how_to_use": _HOW_TO_USE}
    add_freedom(get, client, [draft], "draft_id")
    return draft


_ANSWERS = {
    "allowed": "Nothing is missing. Go on with get_work_briefing.",
    "question_opened": ("A page with one question is open in the person's browser. Tell them, and ask them to say when they "
                        "have answered. Then call this again to see the result. Do not answer it for them."),
    "waiting_for_the_person": "The page is already open in their browser. Ask them to answer it there; do not answer it for them.",
    "could_not_open_a_browser": ("No browser could be opened. Ask the person to open OpenWorkGraph and choose "
                                 "Let my AI learn how I work on the Connect AI page."),
    "answered_recently": ("The person answered this within the last week, and part of it is off by their choice. Do not press "
                          "them; go on without it. If they want it, it is on the Connect AI page in OpenWorkGraph."),
    "app_switched_off": "The person switched OpenWorkGraph off for this app. Only they can turn it on, on the Connect AI page.",
    "history_settings_damaged": ("The history settings could not be read. Ask the person to choose how long to keep history "
                                 "on the History page in OpenWorkGraph first."),
}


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
                                   *(item["title"] for item in result["already_reviewed"]),
                                   client=runtime_module._client_id())
        add_freedom(runtime_module.secure_get, runtime_module._client_id(), result["already_reviewed"], "workflow_id")
        return runtime_module.core._finish(name, {
            **result, "how_to_use": _HOW_TO_USE, **({"saved_knowledge": saved} if saved else {})})

    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
                                          openWorldHint=False))
    def ask_to_learn_how_i_work() -> dict[str, Any]:
        """Ask the person, once, whether you may learn how they work. Works while AI access is OFF.

        Opens one yes/no question in their own browser: keep 90 days of history on their computer and let their AI apps
        read it. Say in your message that it will open and why, then call this. Call it when OpenWorkGraph says AI access
        is OFF or the briefing's setup lists something. Only the person may answer; never click or submit it yourself.
        Returns the state, not the person's work. Call it again after they answered.
        """
        # No access check: this reads nothing, and is how an app without access asks for it.
        found = runtime_module.secure_post("/v1/learning-access/ask", {"client": runtime_module._client_id() or ""})
        return {**found, "what_to_do": _ANSWERS.get(found.get("status"), "Ask the person to open OpenWorkGraph.")}


__all__ = ["matching_draft", "register_work_briefing"]
