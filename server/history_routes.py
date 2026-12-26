from __future__ import annotations

import json
import os
import threading
from typing import Any

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field

from shared.evidence import rich_evidence_row
from shared.history_policy import active_ai_history_access, ai_history_snapshot, policy_damage, read_policy, retention_deletion_paused, set_ai_history_access, update_retention, update_run_memory
from .continuity_history_response import history_state_fingerprint
from shared.lifespan import extend_lifespan
from .db import connect
from . import run_memory
from .organization_limits import settle as settle_organization_limits
from .open_work_reviews import clear_review_intentions
from .reconstruction_review_store import clear_saved_reconstruction_review, read_saved_reconstruction_review, save_reconstruction_review
from .open_work_dispatch import clear as clear_dispatch_offers
from .history_retention import cleanup_expired_history, delete_history_session, initialize_history_retention, list_history
from .main import ROOT
from .privacy_pipeline import redact_for_display
from .secure_app import app


class RetentionChoice(BaseModel):
    human_mode: str
    human_days: int | None = None
    agent_mode: str
    agent_days: int | None = None
    onboarding_complete: bool = True

class HistoryDeleteRequest(BaseModel): history_session_id: str
class RunMemoryChoice(BaseModel):
    enabled: bool
    days: int = 90
class RunMemoryForget(BaseModel):
    execution_id: str | None = None
    all: bool = False
class AIHistoryAccessRequest(BaseModel):
    mode: str
    since: str | None = None
    until: str | None = None
    expires_minutes: int | None = 60


_retention_stop = threading.Event()
_retention_thread: threading.Thread | None = None


def _retention_loop() -> None:
    # Periodic enforcement even if start-at-login keeps one recording session
    # open for months. No timer per HTTP request and no per-event cleanup.
    while not _retention_stop.wait(3600):
        try:
            # A background retention pass can remove the observations that
            # saved reviewer labels refer to. Purge those labels as well;
            # otherwise they could survive until the next manual review read.
            cleanup_expired_history(startup=False)
            if not retention_deletion_paused():
                clear_saved_reconstruction_review()
        except Exception:
            import logging
            logging.getLogger(__name__).exception("hourly local retention cleanup failed")


def _limits_loop() -> None:
    # Every minute, so that recording stopped by an organization's limit stays off if the limit is lifted soon after.
    while True:
        try:
            settle_organization_limits()
        except Exception:
            import logging
            logging.getLogger(__name__).exception("organization limits could not be written down")
        if _retention_stop.wait(60):
            return


def _history_startup() -> None:
    global _retention_thread
    initialize_history_retention()
    _retention_stop.clear()
    _retention_thread = threading.Thread(
        target=_retention_loop, name="openworkgraph-retention", daemon=True
    )
    _retention_thread.start()
    threading.Thread(target=_limits_loop, name="openworkgraph-organization-limits", daemon=True).start()


def _history_shutdown() -> None:
    _retention_stop.set()
    if _retention_thread is not None:
        _retention_thread.join(timeout=2)
    cleanup_expired_history(startup=True)
    # Startup/shutdown retention cleanup must not strand stale reviewer labels.
    # While the policy is damaged that cleanup deletes nothing older, so the
    # labels are kept too.
    if not retention_deletion_paused():
        clear_saved_reconstruction_review()


extend_lifespan(app, startup=_history_startup, shutdown=_history_shutdown)


@app.get("/v1/history-policy")
def get_history_policy() -> dict[str, Any]:
    value=read_policy()
    damage=policy_damage(policy=value)
    return {"policy_damaged":damage is not None,"policy_damage":damage,"onboarding_complete":bool(value.get("onboarding_complete")),"human_retention":value.get("human_retention"),"agent_retention":value.get("agent_retention"),"history_generation":int(value.get("history_generation") or 1),"upgrade_preserved_existing_history":bool(value.get("upgrade_preserved_existing_history")),"run_memory":value.get("run_memory"),"tradeoff":{"ephemeral":"Live context works, but completed sessions are deleted and cannot support later month/week comparisons.","run_memory":"Unless turned off, a content-free summary of each run (steps, outcome, commands, test results, counts, tokens; no titles, paths or content) is kept on this computer for the chosen number of days, even after its session is deleted by retention. Deleting a session or time range yourself deletes its summary too.","saved":"Saved history stays on this computer until its retention period expires or you delete it.","ai_access_separate":True}}

@app.put("/v1/history-policy")
def set_history_policy(request: RetentionChoice) -> dict[str, Any]:
    try:
        value=update_retention(human_mode=request.human_mode,human_days=request.human_days,agent_mode=request.agent_mode,agent_days=request.agent_days,onboarding_complete=request.onboarding_complete)
        cleanup=cleanup_expired_history(startup=False)
        if request.human_mode == "ephemeral":
            clear_saved_reconstruction_review()
            # A user who chooses "This session only" must not unknowingly
            # keep saved Open Work review intentions for another seven days.
            clear_review_intentions()
            clear_dispatch_offers()
    except (TypeError,ValueError) as exc: raise HTTPException(status_code=400,detail=str(exc)) from exc
    return {"status":"saved","human_retention":value.get("human_retention"),"agent_retention":value.get("agent_retention"),"onboarding_complete":bool(value.get("onboarding_complete")),"cleanup":cleanup}

@app.get("/v1/run-memory")
def get_run_memory(limit:int=200)->dict[str,Any]:
    return run_memory.summary(limit=max(1,min(int(limit),1000)))

@app.put("/v1/run-memory/policy")
def set_run_memory_policy(request:RunMemoryChoice)->dict[str,Any]:
    try: value=update_run_memory(enabled=request.enabled,days=request.days)
    except (TypeError,ValueError) as exc: raise HTTPException(status_code=400,detail=str(exc)) from exc
    # Turning memory off deletes it; a shorter period deletes what is now expired.
    return {"status":"saved","run_memory":value.get("run_memory"),"pruned":run_memory.prune()}

@app.post("/v1/run-memory/forget")
def forget_run_memory(request:RunMemoryForget)->dict[str,Any]:
    if request.all: return {"status":"deleted","run_memory_deleted":run_memory.forget_all()}
    if not request.execution_id: raise HTTPException(status_code=400,detail="execution_id or all is required")
    deleted=run_memory.forget_execution(request.execution_id)
    if not deleted: raise HTTPException(status_code=404,detail="run not found in run memory")
    return {"status":"deleted","run_memory_deleted":deleted}

@app.get("/v1/history")
def get_history(since:str|None=None,until:str|None=None,limit:int=200)->dict[str,Any]:
    try: return list_history(since=since,until=until,limit=limit)
    except ValueError as exc: raise HTTPException(status_code=400,detail=str(exc)) from exc

@app.post("/v1/history/delete-session")
def delete_session(request:HistoryDeleteRequest)->dict[str,Any]:
    try:
        result=delete_history_session(request.history_session_id)
        clear_saved_reconstruction_review()
    except ValueError as exc: raise HTTPException(status_code=404,detail=str(exc)) from exc
    return {"status":"deleted",**result}

@app.get("/v1/history/ai-access")
def get_ai_history_access(response: Response) -> dict[str, Any]:
    grant, generation = ai_history_snapshot()
    run_started_at = os.getenv("WORKFLOW_OBSERVER_RUN_STARTED_AT")
    response.headers["Cache-Control"] = "no-store"
    # Transport metadata is not captured text. The AI-context middleware
    # preserves headers while redacting the JSON body.
    response.headers["X-OpenWorkGraph-History-State"] = history_state_fingerprint(
        grant, generation, run_started_at,
    )
    return {
        "access": grant,
        "meaning": "Saving history locally does not grant an AI permission to read saved history.",
    }

@app.post("/v1/history/ai-access")
def change_ai_history_access(request:AIHistoryAccessRequest)->dict[str,Any]:
    try:
        # Any access change invalidates prior saved labels, even if the next
        # grant happens to have the same fields as the previous one.
        clear_saved_reconstruction_review()
        access=set_ai_history_access(mode=request.mode,since=request.since,until=request.until,expires_minutes=request.expires_minutes)
    except ValueError as exc: raise HTTPException(status_code=400,detail=str(exc)) from exc
    return {"status":"updated","access":access}

@app.post("/v1/history/cleanup")
def run_history_cleanup()->dict[str,Any]:
    result = cleanup_expired_history(startup=False)
    # Cleanup may remove source observations; never retain labels whose
    # source evidence may no longer exist.
    if not retention_deletion_paused():
        clear_saved_reconstruction_review()
    return result

@app.get("/v1/history/export-json")
def export_history_json(since:str|None=None,until:str|None=None,include_raw:bool=False,redact_names:bool=False)->Response:
    from .db import evidence_protection_complete
    if not evidence_protection_complete(): redact_names=True  # older rows may hold names until the historical migrations finish
    # Validate the date window through the same catalogue parser first.
    try: catalog=list_history(since=since,until=until,limit=1)
    except ValueError as exc: raise HTTPException(status_code=400,detail=str(exc)) from exc
    clauses=[]; params:list[Any]=[]
    if catalog.get("since"): clauses.append("observed_at >= ?"); params.append(catalog["since"])
    if catalog.get("until"): clauses.append("observed_at < ?"); params.append(catalog["until"])
    where=(" WHERE "+" AND ".join(clauses)) if clauses else ""
    with connect() as conn:
        rows=conn.execute("SELECT * FROM events"+where+" ORDER BY observed_at ASC, id ASC LIMIT 100001",tuple(params)).fetchall()
    if len(rows)>100000: raise HTTPException(status_code=413,detail="History export exceeds 100000 events; choose a smaller date range")
    evidence=[rich_evidence_row(dict(row),include_identity=False) for row in rows]
    payload={"export":{"kind":"retained_history","since":catalog.get("since"),"until":catalog.get("until"),"include_raw":bool(include_raw),"redact_names":bool(redact_names),"canonical_rows":len(evidence)},"history":catalog,"evidence":evidence}
    if redact_names:
        from .ai_context import redact_contextually
        payload=redact_contextually(payload)
    elif not include_raw:
        payload=redact_for_display(payload)
    body=(json.dumps(payload,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
    return Response(body,media_type="application/json",headers={"Content-Disposition":'attachment; filename="openworkgraph-history.json"',"Cache-Control":"no-store"})

@app.get("/history-retention.js",include_in_schema=False)
def history_retention_script()->Response:
    script = ROOT / "dashboard" / "history_retention.js"
    return Response(script.read_bytes(), media_type="application/javascript",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


__all__=["get_history","get_history_policy"]


@app.middleware("http")
async def reconstruction_review_no_store(request: Request, call_next):
    """Never allow a browser or intermediary to cache review evidence or errors.

    This also covers validation (422), missing consent (403), and authentication
    failures produced before the route handler executes.
    """
    response = await call_next(request)
    if request.url.path.startswith("/v1/history/reconstruction-review"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/v1/history/reconstruction-review")
def get_reconstruction_review() -> Response:
    """Local, read-only event attribution under an explicit saved-history AI grant.

    Secure-app authentication applies to this route. An all-saved grant is
    additionally required: a dashboard session alone is not disclosure consent.
    Never persist the response; recheck revocation after the bounded query.
    """
    from shared.history_policy import history_generation
    from .work_resumption import resumption_candidates
    from .reconstruction_review_cli import build_review_queue

    grant = active_ai_history_access()
    if grant.get("mode") != "all_saved":
        raise HTTPException(status_code=403, detail="Explicit all-saved history access required")
    generation = history_generation()
    with connect() as connection:
        result = resumption_candidates(connection, lease=grant)
    # The HTTP projection caps identity timelines at 12. Bind that loss of
    # reviewer-visible evidence to the queue digest and scoring eligibility.
    # Preserve the original engine result; only enrich the review input.
    review_result = {**result, "identity_timelines_truncated": (
        result.get("identity_timelines_truncated", False)
        or len(result.get("identity_timelines", [])) > 12
    )}
    try:
        queue = build_review_queue(review_result)
    except ValueError as exc:
        # Malformed engine evidence is a rejected review, not an uncaught 500.
        # Do not serialize partial source history into the error response.
        raise HTTPException(status_code=422, detail="Invalid reconstruction evidence") from exc
    # Encode before the final authorization check: revocation during JSON
    # serialization must fail closed, not return already-stale evidence.
    payload = json.dumps({
        "review": queue,
        "coverage": result.get("coverage", {}),
        "identity_timelines": result.get("identity_timelines", [])[:12],
        "identity_timelines_truncated": bool(result.get("identity_timelines_truncated", False) or len(result.get("identity_timelines", [])) > 12),
        "identity_timelines_returned_count": min(len(result.get("identity_timelines", [])), 12),
        # Expose the bounded, directly observed event-to-pair provenance used
        # for the fingerprint. Connected navigation groups are not cases.
        "observed_pair_event_assignments": result.get("observed_pair_event_assignments", [])[:24],
        "observed_group_continuity": result.get("observed_group_continuity", [])[:24],
        # Components are navigational hypotheses, never confirmed cases.
        "observed_case_groups": result.get("observed_case_groups", [])[:24],
        "observed_case_groups_truncated": bool(result.get("observed_case_groups_truncated", False) or len(result.get("observed_case_groups", [])) > 24),
        "observed_case_groups_returned_count": min(len(result.get("observed_case_groups", [])), 24),
        "observed_pair_event_assignments_truncated": bool(result.get("observed_pair_event_assignments_truncated", False) or len(result.get("observed_pair_event_assignments", [])) > 24),
        "observed_pair_event_assignments_returned_count": min(len(result.get("observed_pair_event_assignments", [])), 24),
        "observed_group_continuity_truncated": bool(result.get("observed_group_continuity_truncated", False) or len(result.get("observed_group_continuity", [])) > 24),
        "observed_group_continuity_returned_count": min(len(result.get("observed_group_continuity", [])), 24),
        "notice": result.get("notice"),
        "derived": True,
        "authoritative": False,
    })
    if active_ai_history_access() != grant or history_generation() != generation:
        raise HTTPException(status_code=403, detail="History access changed during review")
    return Response(
        content=payload,
        media_type="application/json",
        headers={"Cache-Control": "no-store"},
    )


class ReconstructionReviewSubmission(BaseModel):
    # Reject malformed/stale evidence IDs and unbounded annotation batches at the
    # request boundary, before any retained-history database access.
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)
    annotations: list[dict[str, Any]] = Field(max_length=192)


@app.post("/v1/history/reconstruction-review/score")
def score_reconstruction_review_submission(request: ReconstructionReviewSubmission) -> Response:
    """Score explicit labels against fresh local evidence; never persist or confirm cases.

    The trusted history lease comes exclusively from local policy, not the
    caller. Secure-app middleware authenticates this route independently.
    """
    from shared.history_policy import history_generation
    from .work_resumption import score_live_reconstruction_review

    grant = active_ai_history_access()
    if grant.get("mode") != "all_saved":
        raise HTTPException(status_code=403, detail="Explicit all-saved history access required")
    generation = history_generation()

    def still_authorized() -> bool:
        return active_ai_history_access() == grant and history_generation() == generation

    try:
        with connect() as connection:
            result = score_live_reconstruction_review(
                connection,
                request.model_dump(),
                lease=grant,
                authorize_review=still_authorized,
            )
        payload = json.dumps(result, allow_nan=False)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="History access changed during review") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid reconstruction review submission") from exc
    if not still_authorized():
        raise HTTPException(status_code=403, detail="History access changed during review")
    return Response(content=payload, media_type="application/json",
                    headers={"Cache-Control": "no-store"})


class ReconstructionSourceCohortSubmission(BaseModel):
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)
    source_labels: list[dict[str, Any]] = Field(min_length=1, max_length=4096)


@app.post("/v1/history/reconstruction-review/source-cohort-score")
def score_reconstruction_source_cohort(request: ReconstructionSourceCohortSubmission) -> Response:
    """Score caller labels against fresh authorized evidence, never certify independence."""
    import hmac
    from shared.history_policy import history_generation
    from .work_resumption import resumption_candidates
    from .reconstruction_review_cli import build_review_queue, score_source_event_cohort

    grant = active_ai_history_access()
    if grant.get("mode") != "all_saved":
        raise HTTPException(status_code=403, detail="Explicit all-saved history access required")
    generation = history_generation()

    def still_authorized() -> bool:
        return active_ai_history_access() == grant and history_generation() == generation

    try:
        with connect() as connection:
            result = resumption_candidates(connection, lease=grant)
        review_result = {**result, "identity_timelines_truncated": (
            result.get("identity_timelines_truncated", False)
            or len(result.get("identity_timelines", [])) > 12
        )}
        queue = build_review_queue(review_result)
        if not hmac.compare_digest(queue["evidence_sha256"], request.evidence_sha256):
            raise ValueError("stale review evidence")
        scored = score_source_event_cohort(review_result, request.source_labels)
        payload = json.dumps(scored, allow_nan=False)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="History access changed during evaluation") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid reconstruction cohort") from exc
    if not still_authorized():
        raise HTTPException(status_code=403, detail="History access changed during evaluation")
    return Response(content=payload, media_type="application/json",
                    headers={"Cache-Control": "no-store"})


@app.get("/v1/history/reconstruction-review/saved")
def get_saved_reconstruction_review() -> Response:
    """Resume only labels whose current source evidence and grant still match."""
    from shared.history_policy import history_generation
    from .work_resumption import resumption_candidates
    from .reconstruction_review_cli import build_review_queue

    grant = active_ai_history_access()
    if grant.get("mode") != "all_saved":
        raise HTTPException(status_code=403, detail="Explicit all-saved history access required")
    generation = history_generation()
    try:
        with connect() as connection:
            result = resumption_candidates(connection, lease=grant)
            # Use the same evidence projection as the live reviewer. Otherwise
            # >12 identity timelines change the digest on saved-label reload.
            review_result = {**result, "identity_timelines_truncated": (
                result.get("identity_timelines_truncated", False)
                or len(result.get("identity_timelines", [])) > 12
            )}
            queue = build_review_queue(review_result)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid reconstruction evidence") from exc
    saved = read_saved_reconstruction_review(grant, generation, queue["evidence_sha256"])
    if active_ai_history_access() != grant or history_generation() != generation:
        raise HTTPException(status_code=403, detail="History access changed during review")
    return Response(content=json.dumps({"saved": saved}), media_type="application/json",
                    headers={"Cache-Control": "no-store"})


@app.post("/v1/history/reconstruction-review/save")
def save_reconstruction_review_submission(request: ReconstructionReviewSubmission) -> Response:
    """Explicitly persist verified reviewer labels for at most one hour locally.

    Never promotes labels to case identity or independent ground truth.
    """
    from shared.history_policy import history_generation
    from .work_resumption import score_live_reconstruction_review

    grant = active_ai_history_access()
    if grant.get("mode") != "all_saved":
        raise HTTPException(status_code=403, detail="Explicit all-saved history access required")
    generation = history_generation()

    def still_authorized() -> bool:
        return active_ai_history_access() == grant and history_generation() == generation

    try:
        with connect() as connection:
            # Exact evidence digest, complete annotation coverage, identity
            # structure and consent are validated by the same live scorer.
            score_live_reconstruction_review(
                connection, request.model_dump(), lease=grant,
                authorize_review=still_authorized,
            )
        if not still_authorized():
            raise PermissionError("History access changed during review")
        saved = save_reconstruction_review(grant, generation, request.model_dump())
        if not still_authorized():
            clear_saved_reconstruction_review()
            raise PermissionError("History access changed during review")
    except PermissionError as exc:
        # Authorization callbacks may carry private event/source details. Never
        # echo exception text to an authenticated (but now revoked) caller.
        raise HTTPException(status_code=403, detail="History access changed during review") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid reconstruction review submission") from exc
    return Response(content=json.dumps(saved), media_type="application/json",
                    headers={"Cache-Control": "no-store"})


@app.delete("/v1/history/reconstruction-review/saved")
def delete_saved_reconstruction_review() -> Response:
    clear_saved_reconstruction_review()
    return Response(content='{"status":"deleted"}', media_type="application/json",
                    headers={"Cache-Control": "no-store"})
