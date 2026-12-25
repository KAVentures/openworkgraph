"""One answer in the dashboard connects the person's AI apps and lets them read the recorded work.

It joins what were separate steps: each app's own setting, AI access, access to saved history and how long history is
kept. Only a signed-in dashboard may use it; an AI app can open the same question (``learning_access``), not answer it.
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError

from . import agent_config_writer as writer
from . import ai_access, connections, learning_access


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allow: StrictBool
    # The apps ticked on the card. An app that was connected and is no longer ticked is switched off.
    apps: list[str] = Field(default_factory=list, max_length=50)
    # The changes the card listed. A yes never covers something the person was not shown.
    changes: list[str] = Field(default_factory=list, max_length=20)


class ShownSomethingElse(RuntimeError):
    """A setting changed after the card was drawn."""


def status() -> dict[str, Any]:
    """What the dashboard cannot see elsewhere; the apps themselves come from /v1/connections."""
    answered = learning_access.last_answer()
    return {
        "answered": answered is not None,
        "apps_asked_about": (answered or {}).get("apps", []),
        "changes": list(learning_access.changes().values()),
        # An app set up by hand is not in the list of apps, but shows here once it has read something.
        "read_this_run": any(row["status"] == "ok" for row in ai_access.recent_mcp_activity(200)),
    }


def _known_apps() -> list[dict[str, Any]]:
    return [app for app in connections.list_connections()["clients"] if app["detected"] or app["mcp"].get("installed")]


def respond(answer: Answer) -> dict[str, Any]:
    known = _known_apps()
    names = [app["id"] for app in known]
    if set(answer.apps) - set(names):
        raise ValueError("Choose apps found on this computer.")
    if not answer.allow:
        learning_access.remember_answer(False, names)
        return {"status": "saved", "connected": [], "failed": []}
    learning_access.require_readable_settings()
    if set(learning_access.changes().values()) - set(answer.changes):
        raise ShownSomethingElse("A setting changed in the meantime. Look at the list again, then answer.")
    connected, failed = [], []
    for app in sorted(known, key=lambda app: app["id"] in answer.apps):  # switching off comes first
        chosen = app["id"] in answer.apps
        if not chosen and not app["mcp"].get("on"):
            continue
        try:
            changed = connections.change(app["id"], "on" if chosen else "off", ("mcp",))
        except (writer.ConfigConflict, OSError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, writer.ConfigConflict) else "Its settings file could not be changed."
            failed.append({"id": app["id"], "label": app["label"], "reason": reason})
            if not chosen:  # never widen access while an app the person left out may still read
                return {"status": "not_saved", "connected": [], "failed": failed}
            continue
        if chosen:
            connected.append({"id": app["id"], "label": app["label"],
                              "works": changed["changes"]["mcp"].get("takes_effect", "now")})
    learning_access.grant()
    learning_access.remember_answer(True, names)
    return {"status": "saved", "connected": connected, "failed": failed}


def _require_dashboard(request: Request) -> None:
    from .secure_app import _dashboard_authenticated
    if not _dashboard_authenticated(request):
        raise HTTPException(status_code=403, detail="Open OpenWorkGraph to answer this.")


def get_ai_setup(request: Request) -> dict[str, Any]:
    _require_dashboard(request)
    return status()


async def post_ai_setup(request: Request) -> dict[str, Any]:
    from starlette.concurrency import run_in_threadpool
    _require_dashboard(request)
    try:
        answer = Answer.model_validate_json(await request.body())
        return await run_in_threadpool(respond, answer)
    except ValidationError:
        raise HTTPException(status_code=400, detail="That answer could not be read.") from None
    except (learning_access.SettingsDamaged, ShownSomethingElse) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
