"""The first-day briefing tool, and the matching draft that comes with a goal."""
from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from .job_freedom import add_freedom
from .saved_knowledge import relevant_knowledge

_PATH = "/v1/workflow-evidence/briefing"
_HOW_TO_USE = (
    "Counted from recorded work by fixed rules; nobody has confirmed the drafts. Use them as working assumptions for "
    "reading and preparing work, and tell the person which one you followed. People forget steps when they explain a job: "
    "a step here that they did not mention belongs in your plan, or in a question to them, and is not left out. The drafts "
    "can be wrong or miss a job; to check, read the recording itself with get_workflow_trace, detail='plain' and the "
    "dates of an example or of some weeks. saved_knowledge comes from the person and wins "
    "over a draft. A step's when is what went together in the recording, not a proven reason: say it and ask whether it "
    "is right. What a person says about their own work can differ from what they do. If it does, tell them kindly with the "
    "count and ask which should hold; what they want from now on wins. When order_varies, a repeated correction or copying "
    "between programs shows a better way to do what they ask, suggest it and do not just change it. Ask one short "
    "question only when a wrong guess would matter, and always before a step that sends, "
    "submits, pays or deletes: seeing it done before is not permission. An unmarked step may change something too. When the "
    "person confirms or corrects a draft, save what they agreed to with save_workflow_knowledge, using its draft_id as "
    "workflow_id; if they say it is not a job, save that. The draft is then no longer offered. Report each case "
    "you did with record_job_result."
)


# Words any request holds. They say nothing about which job is meant.
_ANY_JOB = {"new", "open", "send", "save", "create", "update", "edit", "work", "job", "file", "list", "handle", "today"}


def matching_draft(get: Any, goal: str, client: str = "") -> dict[str, Any] | None:
    """The drafted job that fits a goal, or None. Never takes the goal's own answer down."""
    return drafts_for(get, goal, client).get("drafted_procedure")


def drafts_for(get: Any, goal: str, client: str = "") -> dict[str, Any]:
    """The draft that shares words with a goal, and the person's other jobs in short.

    "Post the bill" and "Post invoice" are the same job, but only the reader can tell. So the others are always named."""
    from gateway.goal_context import _match, _terms

    try:
        jobs = get(_PATH, {})["jobs"]
    except Exception:
        return {}
    words = _terms(goal) - _ANY_JOB
    # The most different words first, then the job's name: one word of a name can be a coincidence.
    ranked = sorted(((_match(words, " ".join([job["name"], *(step["step"] for step in job["steps"])])),
                      _match(words, job["name"]), -number) for number, job in enumerate(jobs)), reverse=True)
    chosen = -ranked[0][2] if ranked and (ranked[0][0] >= 2 or ranked[0][1]) else None
    found: dict[str, Any] = {}
    if chosen is not None:
        draft = {**jobs[chosen], "matched_by": "shared words, not meaning: check that this is the job asked for",
                 "how_to_use": _HOW_TO_USE}
        add_freedom(get, client, [draft], "draft_id")
        found["drafted_procedure"] = draft
    others = [{"draft_id": job["draft_id"], "times_seen": job["times_seen"],
               "steps": [step["step"] for step in job["steps"]],
               **({"sometimes": [step["step"] for step in job["sometimes"]]} if job.get("sometimes") else {})}
              for number, job in enumerate(jobs) if number != chosen]
    if others:
        found["other_jobs_seen"] = {
            "jobs": others,
            "means": ("This person's other recurring jobs. If the goal is one of these in other words, follow that one; "
                      "get_work_briefing has the details. If it is none of the jobs shown, how they do it is not known: "
                      "say so and do not fit another job to it.")}
    return found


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


__all__ = ["drafts_for", "matching_draft", "register_work_briefing"]
