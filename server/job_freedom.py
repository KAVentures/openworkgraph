"""How far one AI app may go with one of the person's jobs, earned case by case.

Every job starts at "ask first": prepare it, show it, act after the person agrees. After enough cases in a row that
the person left unchanged, the app may ask to do the job alone. One correction puts it back. This is a shared record of
what the person allowed, not a lock: OpenWorkGraph does not carry out or block an app's actions.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, StrictBool

from .db import connect
from .local_process_catalog import knowledge
from shared.remembered_rules import RULES_ONLY

NEEDED, NEEDED_DAYS, KEPT = 5, 2, 200
UNNAMED = frozenset({"", "local_http"})  # connections several apps may share
_LOCK = threading.RLock()
_ID, _CLIENT = r"^[a-zA-Z0-9_-]{1,80}$", r"^[a-zA-Z0-9_.-]{0,80}$"


class JobResult(BaseModel):
    workflow_id: str = Field(pattern=_ID)
    client: str = Field(default="", pattern=_CLIENT)
    case: str = Field(min_length=1, max_length=200)
    result: Literal["unchanged", "corrected", "mistake", "not_reviewed"]


class FreedomChange(BaseModel):
    workflow_id: str = Field(pattern=_ID)
    client: str = Field(default="", pattern=_CLIENT)
    may_do_alone: StrictBool
    limits: str = Field(default="", max_length=500)
    user_confirmed: StrictBool = False


def _today() -> str:
    return datetime.now().astimezone().date().isoformat()


def _read(conn: Any, workflow_id: str, client: str) -> dict[str, Any]:
    conn.execute("CREATE TABLE IF NOT EXISTS job_freedom (workflow_id TEXT NOT NULL, client TEXT NOT NULL, "
                 "payload TEXT NOT NULL, PRIMARY KEY(workflow_id, client))")
    row = conn.execute("SELECT payload FROM job_freedom WHERE workflow_id = ? AND client = ?",
                       (workflow_id, client)).fetchone()
    return json.loads(row[0]) if row else {"cases": [], "alone": None}


def _write(conn: Any, workflow_id: str, client: str, record: dict[str, Any]) -> None:
    record["cases"] = record["cases"][-KEPT:]
    conn.execute("INSERT OR REPLACE INTO job_freedom(workflow_id, client, payload) VALUES (?, ?, ?)",
                 (workflow_id, client, json.dumps(record)))


def _procedure(workflow_id: str) -> str | None:
    """A fingerprint of the steps the person confirmed. Rules may be added to a job without starting over."""
    found = knowledge.list("local", workflow_id, 1)["workflows"]
    if not found or found[0]["procedure"] == RULES_ONLY or found[0].get("execution_grouping"):
        return None
    return hashlib.sha256(found[0]["procedure"].encode()).hexdigest()


def _state(workflow_id: str, client: str, record: dict[str, Any]) -> dict[str, Any]:
    row = []
    for case in reversed(record["cases"]):
        if case["result"] in {"corrected", "mistake", "back_to_ask_first"}:
            break
        if case["result"] == "unchanged":
            row.append(case["day"])
    confirmed, given = _procedure(workflow_id), record["alone"]
    state = {"workflow_id": workflow_id, "client": client, "level": "ask_first", "unchanged_in_a_row": len(row),
             "on_days": len(set(row)), "needed": {"in_a_row": NEEDED, "on_days": NEEDED_DAYS}}
    if given and confirmed == given["procedure"]:
        return {**state, "level": "alone", "limits": given["limits"], "since": given["since"]}
    if given:
        state["why"] = "The confirmed procedure changed since the person allowed this."
    earned = len(row) >= NEEDED and len(set(row)) >= NEEDED_DAYS and client not in UNNAMED
    return {**state, "procedure_confirmed": confirmed is not None, "may_ask_to_do_it_alone": earned and confirmed is not None}


def states(client: str | None = None) -> dict[str, Any]:
    with _LOCK, connect() as conn:
        _read(conn, "", "")
        rows = conn.execute("SELECT workflow_id, client, payload FROM job_freedom ORDER BY workflow_id, client").fetchall()
    return {"jobs": [_state(row[0], row[1], json.loads(row[2])) for row in rows if client is None or row[1] == client]}


def record_result(request: JobResult) -> dict[str, Any]:
    """The first result of a case counts, so showing it again after a correction earns nothing."""
    case = hashlib.sha256(" ".join(request.case.lower().split()).encode()).hexdigest()[:24]
    bad = request.result in {"corrected", "mistake"}
    with _LOCK:
        with connect() as conn:
            record = _read(conn, request.workflow_id, request.client)
            earlier = [item["result"] for item in record["cases"] if item["case"] == case]
            counted = request.result not in earlier and (bad or not set(earlier) - {"not_reviewed"})
            if counted:
                record["cases"].append({"case": case, "result": request.result, "day": _today()})
            if bad:
                record["alone"] = None
            _write(conn, request.workflow_id, request.client, record)
        return {**_state(request.workflow_id, request.client, record), "counted": counted}


def change(request: FreedomChange) -> dict[str, Any]:
    with _LOCK:
        with connect() as conn:
            record = _read(conn, request.workflow_id, request.client)
        if request.may_do_alone:
            state = _state(request.workflow_id, request.client, record)
            if request.client in UNNAMED:
                raise ValueError("This connection does not say which AI app it is, so the job stays at ask first")
            if state["level"] != "alone" and not state["may_ask_to_do_it_alone"]:
                raise ValueError(
                    "Confirm the job's steps with the person and save them with save_workflow_knowledge first"
                    if not state.get("procedure_confirmed") else
                    f"Not yet: {state['unchanged_in_a_row']} cases in a row without a correction, on {state['on_days']} days; "
                    f"{NEEDED} on {NEEDED_DAYS} days are needed")
            if not request.user_confirmed:
                raise ValueError("Ask the person whether you may do this job without showing them first, and name the limits")
            record["alone"] = {"procedure": _procedure(request.workflow_id), "limits": request.limits.strip(),
                               "since": datetime.now(timezone.utc).isoformat()}
        else:
            # Also when the person says "not yet": the count starts again, so nobody is asked after every case.
            record["alone"] = None
            record["cases"].append({"case": "", "result": "back_to_ask_first", "day": _today()})
        with connect() as conn:
            _read(conn, request.workflow_id, request.client)
            _write(conn, request.workflow_id, request.client, record)
        return _state(request.workflow_id, request.client, record)


def forget(workflow_id: str) -> None:
    with _LOCK, connect() as conn:
        _read(conn, workflow_id, "")
        conn.execute("DELETE FROM job_freedom WHERE workflow_id = ?", (workflow_id,))
