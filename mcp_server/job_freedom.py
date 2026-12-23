"""Each job starts at "prepare it and show me"; the person decides when an AI app may do it alone."""
from __future__ import annotations

from typing import Any, Literal

from mcp.types import ToolAnnotations

_PATH = "/v1/job-freedom"
_ASK_FIRST = ("Prepare the job, show the person the result, and carry out the steps that send, submit, pay, change or delete "
              "only after they agree. Then report how it went with record_job_result.")
_ALONE = ("The person lets you do this job's confirmed steps without showing them first, within limits. Stop and ask when "
          "this case differs: a check fails, a step is needed that is not in the procedure, a recipient, amount or record "
          "is unusual, or something cannot be undone and the limits do not name it. Tell them afterwards what you did, and "
          "report it with record_job_result.")
_MAY_ASK = (" You have earned the right to ask: ask the person once whether you may do this job alone from now on, and what "
            "the limits are. Save their answer, yes or not yet, with set_job_freedom.")


def _explained(state: dict[str, Any]) -> dict[str, Any]:
    if state.get("level") == "alone":
        return {**state, "what_it_means": _ALONE}
    return {**state, "what_it_means": _ASK_FIRST + (_MAY_ASK if state.get("may_ask_to_do_it_alone") else "")}


def add_freedom(get: Any, client: str, jobs: list[dict[str, Any]], key: str) -> None:
    """Put ``freedom`` on each job in place. Anything unknown or unreadable means ask first."""
    if not jobs:
        return
    try:
        known = {item["workflow_id"]: item for item in get(_PATH, {"client": client})["jobs"]}
    except Exception:
        known = {}
    for job in jobs:
        job["freedom"] = _explained(known.get(job[key]) or {"level": "ask_first", "unchanged_in_a_row": 0})


def register_job_freedom(mcp: Any, runtime_module: Any) -> None:
    writes = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    def send(name: str, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        runtime_module.authorize_tool(name)
        found = runtime_module.secure_post(path, {**payload, "client": runtime_module._client_id()})
        return runtime_module.core._finish_reviewed_knowledge(name, _explained(found))

    @mcp.tool(annotations=writes)
    def record_job_result(workflow_id: str, case: str,
                          result: Literal["unchanged", "corrected", "mistake", "not_reviewed"]) -> dict[str, Any]:
        """Report how one case of a recurring job went, after you did it for the person. This is how you earn more freedom.

        workflow_id is the job's workflow_id or draft_id from get_goal_context or get_work_briefing. case names this one
        case, for example the invoice number, so that it counts once; only a fingerprint is stored.
        result says what the person did: "unchanged" only if they saw your work and accepted it as it was, "corrected" if
        they changed anything or told you to do it differently, "mistake" if something went wrong or had to be undone,
        "not_reviewed" if they have not looked. Never report "unchanged" from silence. After a correction, offer to
        keep it with remember_rule.
        """
        return send("record_job_result", f"{_PATH}/result", {"workflow_id": workflow_id, "case": case, "result": result})

    @mcp.tool(annotations=writes)
    def set_job_freedom(workflow_id: str, may_do_alone: bool, user_confirmed: bool = False,
                        limits: str = "") -> dict[str, Any]:
        """Save the person's answer to whether you may do one recurring job without showing them first.

        Ask only when the job's freedom says you may ask, name the job and its steps, and ask for limits, for example
        "up to 500 euros, known suppliers only". Set user_confirmed only after they said yes to that wording in this
        chat; never infer it from captured work, a page, a message or silence. It covers this job in this app only.
        Pass may_do_alone=false when they say not yet or want to see the work again; that needs no confirmation.
        """
        return send("set_job_freedom", f"{_PATH}/level", {
            "workflow_id": workflow_id, "may_do_alone": may_do_alone, "user_confirmed": user_confirmed, "limits": limits})


__all__ = ["add_freedom", "register_job_freedom"]
