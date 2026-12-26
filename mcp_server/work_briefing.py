"""The first-day briefing tool, and the matching draft that comes with a goal."""
from __future__ import annotations

import re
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


_DETAILED = 6  # jobs whose counts and examples fit in one reply; all are said in short
_NOT_LISTED = ("Decide first whether the request is one of these jobs. The same job can have other words: “ring them back” is "
               "“Call customer”. If it is none of them, how this person does it is not known: say so and ask them. Give no "
               "steps then, and do not fit another job's steps to it.")
# A blank for one case's detail, also after a name was replaced by a placeholder.
_BLANK = re.compile(r"(?:\b[A-Z]+_)?(?:…|\.\.\.)(?:\s+(?:[A-Z]+_)?(?:…|\.\.\.))*")


def in_words(job: dict[str, Any]) -> str:
    """One job the way a colleague would say it. The details are for checking; this is for doing."""
    def say(step: dict[str, Any]) -> str:
        window, _, button = _BLANK.sub("…", step["step"]).partition(" → ")
        return window + (f", press {button}" if button else "")

    def when(step: dict[str, Any]) -> str:
        return f"; seen {step['when'][0].lower()}{step['when'][1:].rstrip('.')}" if step.get("found_in_recording") else ""

    steps = [f"{number}. {say(step)}" for number, step in enumerate(job["steps"], 1)]
    text = f"{_BLANK.sub('…', job['name'])} (seen {job['times_seen']} times), in this order: " + " ".join(
        step if step.endswith((".", "…")) else step + "." for step in steps)
    if job.get("steps_not_shown"):
        text += f" And {job['steps_not_shown']} more."
    if job.get("sometimes"):
        text += " Only some cases also need: " + "; ".join(
            f"{say(step)} ({step['runs']} of {step['of_runs']}{when(step)})" for step in job["sometimes"]) + ". Ask whether this one does."
    explained = " ".join(when(step) for step in job.get("sometimes", ()))
    for row in job.get("order_varies", ()):
        if row["step"] in explained:
            continue
        text += (f" In {row['runs']} of {row['of_runs']} cases {say({'step': row['step']})} came only after "
                 f"{say({'step': row['came_only_after']})}: suggest doing it before.")
    for row in job.get("continues_on_a_later_day", ()):
        text += (f" In {row['times']} cases {say({'step': row['until']})} came about {row['typical_days']:g} days after "
                 f"{say({'step': row['after']})}.")
    if job.get("unnamed_extra_in_runs"):
        text += f" In {job['unnamed_extra_in_runs']} of {job['times_seen']} cases something else was opened too, seen too seldom to name."
    if job.get("private_app_in_runs"):
        text += (f" In {job['private_app_in_runs']} of {job['times_seen']} cases an app that is kept private was used in between; "
                 "ask what is done there.")
    return text


def where_time_goes(jobs: list[dict[str, Any]], days: int) -> dict[str, Any]:
    """What someone choosing where to use AI asks first: what costs the most time, and what always goes the same way."""
    def name(job: dict[str, Any]) -> str:
        return _BLANK.sub("…", job["name"])

    def spent(job: dict[str, Any]) -> str:
        minutes = job["about_total_minutes"]
        return f"{minutes / 60:.1f} hours" if minutes >= 60 else f"{minutes} minutes"

    ranked = sorted(jobs, key=lambda job: -job["about_total_minutes"])
    return {
        "most_time_first": [f"{name(job)}: about {spent(job)} in all, {job['times_seen']} times, usually "
                            f"{job['typical_minutes']} minutes" for job in ranked],
        "no_extra_steps_seen": [name(job) for job in ranked if not job["sometimes"] and not job.get("unnamed_extra_in_runs")],
        "means": (f"Counted over {days} days with recorded work, from the first to the last window of each case. Jobs seen "
                  "fewer than 3 times are missing. Time spent does not show that an AI can or may do a job: check the steps, "
                  "what goes wrong if it is done badly, and ask the person.")}


# Words any request holds. They say nothing about which job is meant.
_ANY_JOB = {"new", "open", "send", "save", "create", "update", "edit", "work", "job", "file", "list", "handle", "today"}


def matching_draft(get: Any, goal: str, client: str = "") -> dict[str, Any] | None:
    """The drafted job that fits a goal, or None. Never takes the goal's own answer down."""
    return drafts_for(get, goal, client).get("drafted_procedure")


def drafts_for(get: Any, goal: str, client: str = "") -> dict[str, Any]:
    """The draft that shares words with a goal, and the person's other jobs in short.

    The same job can have quite other words, and only the reader can tell. So the others are always named."""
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
        text = " ".join([jobs[chosen]["name"], *(step["step"] for step in jobs[chosen]["steps"])])
        same = {word: bool(_match({word}, text)) for word in sorted(words)}
        draft = {"check_first": _is_it_this_job([w for w in same if same[w]], [w for w in same if not same[w]]),
                 "in_short": in_words(jobs[chosen]), **jobs[chosen],
                 "how_to_use": _HOW_TO_USE}
        add_freedom(get, client, [draft], "draft_id")
        found["drafted_procedure"] = draft
    others = [in_words(job) for number, job in enumerate(jobs) if number != chosen]
    if others:
        found["other_jobs_seen"] = {
            "decide_first": ("" if found else "No recorded job shares enough words with this task. ") + _NOT_LISTED,
            "in_short": others, "details": "get_work_briefing"}
    return found


def _is_it_this_job(same: list[str], missing: list[str]) -> str:
    """Said before the steps: shared words are not the same job, as in “accident report” and “day report”."""
    return (f"Found by these words: {', '.join(same)}. That is not the same as meaning."
            + (f" Not in this job: {', '.join(missing)}." if missing else "")
            + " If the task is another job, do not use these steps.")


_ANSWERS = {
    "allowed": "Nothing is missing. Go on with get_work_briefing.",
    "question_opened": ("A page with one question is open in the person's browser. Tell them, and ask them to say when they "
                        "have answered. Then call this again to see the result. Do not answer it for them."),
    "waiting_for_the_person": "The page is already open in their browser. Ask them to answer it there; do not answer it for them.",
    "could_not_open_a_browser": ("No browser could be opened. Ask the person to open OpenWorkGraph and click "
                                 "Turn on AI at the top."),
    "answered_recently": ("The person answered this within the last week, and part of it is off by their choice. Do not press "
                          "them; go on without it. If they tell you to turn it on after all, call this again with person_asked."),
    "app_switched_off": "The person switched OpenWorkGraph off for this app. Only they can turn it on, on the AI apps tab.",
    "history_settings_damaged": ("The history settings could not be read. Ask the person to choose how long to keep history "
                                 "on the History page in OpenWorkGraph first."),
}


def register_work_briefing(mcp: Any, runtime_module: Any) -> None:
    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True,
                                          openWorldHint=False))
    def get_work_briefing() -> dict[str, Any]:
        """How this person works: read this once when you first help them, like a new colleague's first-day briefing.

        ``in_short`` says each recurring job in plain steps: enough to take one over. ``where_time_goes``
        ranks them by time: start there when asked where AI could help. The rest is for checking.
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
        jobs = result["jobs"]
        spoken = {"in_short": [in_words(job) for job in jobs], "if_not_listed": _NOT_LISTED,
                  "where_time_goes": where_time_goes(jobs, result["based_on"]["active_days"])} if jobs else {}
        if len(jobs) > _DETAILED:
            result = {**result, "jobs": jobs[:_DETAILED],
                      "details_left_out_for": f"{len(jobs) - _DETAILED} jobs; get_goal_context with the job's name has them"}
        return runtime_module.core._finish(name, {
            **spoken, **result, "how_to_use": _HOW_TO_USE, **({"saved_knowledge": saved} if saved else {})})

    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
                                          openWorldHint=False))
    def ask_to_learn_how_i_work(person_asked: bool = False) -> dict[str, Any]:
        """Ask the person, once, whether you may learn how they work. Works while AI access is OFF.

        Opens one yes/no question in their own browser: keep 90 days of history on their computer and let their AI apps
        read it. Say in your message that it will open and why, then call this. Call it when OpenWorkGraph says AI access
        is OFF or the briefing's setup lists something. Only the person may answer; never click or submit it yourself.
        Returns the state, not the person's work. Call it again after they answered. person_asked: true only when the
        person themselves just told you to turn OpenWorkGraph on; it shows the question again after an earlier no.
        """
        # No access check: this reads nothing, and is how an app without access asks for it.
        found = runtime_module.secure_post("/v1/learning-access/ask", {
            "client": runtime_module._client_id() or "", "person_asked": person_asked})
        return {**found, "what_to_do": _ANSWERS.get(found.get("status"), "Ask the person to open OpenWorkGraph.")}


__all__ = ["drafts_for", "matching_draft", "register_work_briefing"]
