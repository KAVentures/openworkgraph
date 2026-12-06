"""Local routes for the automation opportunity pipeline (dashboard session only)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from . import automation_pipeline as pipeline
from . import opportunity_projects
from . import project_report_links
from . import project_source_checks
from . import opportunity_journey
from .local_auth import dashboard_session_valid

router = APIRouter()
from .automation_investment_stress_routes import router as investment_stress_router
router.include_router(investment_stress_router)
_SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "automation_pipeline.js"


def _require_dashboard(request: Request) -> None:
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for the automation pipeline")


async def _json(request: Request, limit: int = 32768) -> Any:
    if not str(request.headers.get("content-type") or "").startswith("application/json"):
        raise HTTPException(415, "request must be JSON")
    body = await request.body()
    if len(body) > limit:
        raise HTTPException(413, "request is too large")
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise HTTPException(422, "request is not valid JSON") from None


def _respond(operation: Callable[..., Any], *args: Any) -> JSONResponse:
    try:
        return JSONResponse(operation(*args), headers={"Cache-Control": "no-store"})
    except pipeline.PipelineError as exc:
        status = 409 if "changed" in str(exc) else 404 if str(exc) == "unknown idea" else 422
        raise HTTPException(status, str(exc)) from None


@router.get("/automation-pipeline.js")
def automation_pipeline_script() -> FileResponse:
    return FileResponse(_SCRIPT, media_type="application/javascript")


@router.get("/v1/automation-pipeline")
def list_pipeline(request: Request, state: str | None = Query(default=None, max_length=20)):
    _require_dashboard(request)
    return _respond(pipeline.pipeline, state)


@router.get("/v1/automation-pipeline/export.csv")
def export_pipeline(request: Request, state: str | None = Query(default=None, max_length=20)):
    _require_dashboard(request)
    try:
        body = pipeline.export_csv(state)
    except pipeline.PipelineError as exc:
        raise HTTPException(422, str(exc)) from None
    return Response(body, media_type="text/csv", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="automation-pipeline.csv"'})


@router.get("/v1/automation-pipeline/ranking.csv")
def export_implementation_ranking(request: Request, team: str | None = Query(default=None, max_length=80),
                                  order: str = Query(default="weighted_hours", max_length=20)):
    _require_dashboard(request)
    try:
        body = pipeline.export_ranking_csv(team, order)
    except pipeline.PipelineError as exc:
        raise HTTPException(422, str(exc)) from None
    return Response(body, media_type="text/csv", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="implementation-ranking.csv"'})


@router.get("/v1/automation-pipeline/ranking")
def implementation_ranking(request: Request, team: str | None = None,
                           order: str = Query(default="weighted_hours", max_length=20)):
    _require_dashboard(request)
    if team is not None and len(team) > 80:
        raise HTTPException(status_code=400, detail="team must be at most 80 characters")
    return _respond(lambda: pipeline.implementation_ranking(team, order))


@router.get("/v1/automation-pipeline/portfolio")
def portfolio_rollup(request: Request):
    _require_dashboard(request)
    return _respond(pipeline.portfolio)


@router.get("/v1/automation-pipeline/budget-scenario/inventory")
async def portfolio_budget_inventory(request: Request):
    from . import automation_budget_scenario as scenario
    _require_dashboard(request)
    return await run_in_threadpool(_respond, scenario.inventory)


@router.post("/v1/automation-pipeline/budget-scenario")
async def portfolio_budget_scenario(request: Request):
    from . import automation_budget_scenario as scenario
    from .event_log_routes import _json_body
    _require_dashboard(request)
    spec = await _json_body(request, "portfolio budget scenario", strict=True, limit=16384)
    _require_dashboard(request)
    return await run_in_threadpool(_respond, scenario.solve, spec)


from .deadline_schedule_routes import router as deadline_schedule_router
router.include_router(deadline_schedule_router)


@router.get("/v1/automation-pipeline/resource-schedule/inventory")
async def resource_schedule_inventory(request: Request):
    from . import automation_resource_schedule as schedule
    _require_dashboard(request)
    return await run_in_threadpool(_respond, schedule.inventory)


@router.post("/v1/automation-pipeline/resource-schedule")
async def resource_schedule(request: Request):
    from . import automation_resource_schedule as schedule
    from .event_log_routes import _json_body
    _require_dashboard(request)
    spec = await _json_body(request, "portfolio resource schedule", strict=True, limit=32768)
    _require_dashboard(request)
    response = await run_in_threadpool(_respond, schedule.solve, spec)
    _require_dashboard(request)
    return response


@router.get("/v1/automation-pipeline/benefit-overlap")
def benefit_overlap_review(request: Request):
    """Read-only potential benefit duplication review, never an aggregate savings claim."""
    _require_dashboard(request)
    from . import automation_benefit_overlap
    return JSONResponse(automation_benefit_overlap.review(), headers={"Cache-Control": "no-store"})


@router.get("/v1/automation-pipeline/benefit-readiness")
def benefit_evidence_readiness(request: Request):
    """One bounded human review worklist; never an additive realized-savings claim."""
    _require_dashboard(request)
    from . import automation_benefit_readiness
    return JSONResponse(automation_benefit_readiness.review(),
                        headers={"Cache-Control": "no-store"})


@router.get("/v1/automation-pipeline/dependency-schedule")
def dependency_schedule_review(request: Request):
    """Bounded human review of declared dependency timing, no delivery predictions."""
    _require_dashboard(request)
    from . import automation_dependency_schedule
    return JSONResponse(automation_dependency_schedule.review(), headers={"Cache-Control": "no-store"})


@router.post("/v1/automation-pipeline")
async def create_idea(request: Request):
    _require_dashboard(request)
    return _respond(pipeline.create, await _json(request))


@router.post("/v1/automation-pipeline/from-proposal")
async def create_idea_from_proposal(request: Request):
    """Track a structurally reviewed external AI proposal as an idea (16 MiB body)."""
    _require_dashboard(request)
    return _respond(pipeline.create_from_proposal, await _json(request, 16 * 1024 * 1024))


@router.post("/v1/automation-pipeline/from-process")
async def create_idea_from_process(request: Request):
    _require_dashboard(request)
    return _respond(pipeline.create_from_process, await _json(request))


@router.post("/v1/automation-pipeline/{idea_id}/process-link")
async def link_idea_process(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(lambda payload: pipeline.link_process(idea_id, payload), await _json(request))


@router.post("/v1/automation-pipeline/{idea_id}/shadow-evaluation")
async def attach_idea_shadow_evaluation(request: Request, idea_id: str):
    _require_dashboard(request)
    payload = await _json(request, 262144)
    return _respond(pipeline.attach_shadow_evaluation, idea_id, payload)


@router.post("/v1/automation-pipeline/{idea_id}/agent-project")
async def export_idea_project(request: Request, idea_id: str):
    _require_dashboard(request)
    try:
        payload = await _json(request)
        archive, record = await run_in_threadpool(opportunity_projects.export_project, idea_id, payload)
    except pipeline.PipelineError as exc:
        status = 409 if "changed" in str(exc) else 404 if str(exc) == "unknown idea" else 422
        raise HTTPException(status, str(exc)) from None
    return Response(archive, media_type="application/zip", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="owg-opportunity-project.zip"',
        "X-OWG-Project-ID": record['project_id'], "X-OWG-Archive-SHA256": record['archive_sha256']})


@router.get("/v1/automation-pipeline/{idea_id}/projects/{project_id}/source-check-options")
def source_check_options(request: Request,idea_id: str,project_id: str):
    _require_dashboard(request)
    return _respond(project_source_checks.options,idea_id,project_id)


@router.get("/v1/automation-pipeline/{idea_id}/projects/{project_id}/source-check-exports")
def source_check_exports(request: Request,idea_id: str,project_id: str):
    _require_dashboard(request)
    return _respond(project_source_checks.exports,idea_id,project_id)


@router.post("/v1/automation-pipeline/{idea_id}/projects/{project_id}/source-check-review")
async def review_source_check(request: Request, idea_id: str, project_id: str):
    """Review original bytes without storing the supplied receipt or reading providers."""
    _require_dashboard(request)
    if str(request.headers.get("content-type", "")).split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "select the original JSON source-check download")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > project_source_checks.MAX_REVIEW_BYTES:
            raise HTTPException(413, "source-check document exceeds 64 KiB")
        content.extend(chunk)
    return await run_in_threadpool(_respond, project_source_checks.review_export,
                                   idea_id, project_id, bytes(content))


@router.post("/v1/automation-pipeline/{idea_id}/projects/{project_id}/source-check-export")
async def export_source_check(request: Request,idea_id: str,project_id: str):
    _require_dashboard(request)
    try:
        content,metadata=await run_in_threadpool(project_source_checks.export_check,idea_id,project_id,await _json(request))
    except project_source_checks.ConsentRequired as exc:
        raise HTTPException(403,str(exc)) from None
    except pipeline.PipelineError as exc:
        status=409 if "changed" in str(exc) else 404 if str(exc)=="unknown idea" else 422
        raise HTTPException(status,str(exc)) from None
    return Response(content,media_type="application/json",headers={
        "Cache-Control":"no-store","Content-Disposition":'attachment; filename="owg-project-source-check.json"',
        "X-OWG-Source-Export-ID":metadata['export_id'],"X-OWG-Document-SHA256":metadata['document_sha256']})


@router.get("/v1/automation-pipeline/{idea_id}/project-reports")
def list_project_reports(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(project_report_links.links, idea_id)


@router.post("/v1/automation-pipeline/{idea_id}/project-reports")
async def link_project_report(request: Request, idea_id: str):
    _require_dashboard(request)
    return await run_in_threadpool(_respond, project_report_links.link, idea_id, await _json(request))


@router.post("/v1/automation-pipeline/{idea_id}/project-reports/unlink")
async def unlink_project_report(request: Request, idea_id: str):
    _require_dashboard(request)
    return await run_in_threadpool(_respond, project_report_links.unlink, idea_id, await _json(request))


@router.get("/v1/automation-pipeline/evidence-drift")
def all_evidence_drift(request: Request):
    _require_dashboard(request)
    return _respond(pipeline.evidence_drift_all)


@router.get("/v1/automation-pipeline/{idea_id}/evidence-drift")
def idea_evidence_drift(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(pipeline.evidence_drift, idea_id)


@router.get("/v1/automation-pipeline/{idea_id}/journey")
def idea_journey(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(opportunity_journey.journey, idea_id)


@router.post("/v1/automation-pipeline/{idea_id}/project-archive-review")
async def review_project_archive(request: Request, idea_id: str):
    _require_dashboard(request)
    from . import project_archive_review
    if str(request.headers.get("content-type", "")).split(";")[0].strip().lower() != "application/zip":
        raise HTTPException(415, "select the original tracked project ZIP")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > project_archive_review.MAX_ARCHIVE_BYTES:
            raise HTTPException(413, "project ZIP exceeds 16 MiB")
        content.extend(chunk)
    return await run_in_threadpool(_respond, project_archive_review.review_archive,
                                   idea_id, bytes(content))


@router.get("/v1/automation-pipeline/{idea_id}/projects")
def list_idea_projects(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(opportunity_projects.projects, idea_id)


@router.get("/v1/automation-pipeline/{idea_id}/process-status")
def process_status(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(pipeline.process_status, idea_id)


@router.get("/v1/automation-pipeline/{idea_id}")
def get_idea(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(pipeline.get, idea_id)


@router.post("/v1/automation-pipeline/{idea_id}/assess")
async def assess_idea(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(pipeline.assess, idea_id, await _json(request))


@router.post("/v1/automation-pipeline/{idea_id}/planning")
async def plan_idea(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(pipeline.plan, idea_id, await _json(request))


@router.post("/v1/automation-pipeline/{idea_id}/transition")
async def move_idea(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(pipeline.transition, idea_id, await _json(request))


@router.post("/v1/automation-pipeline/{idea_id}/delete")
def delete_idea(request: Request, idea_id: str):
    _require_dashboard(request)
    return _respond(pipeline.delete, idea_id)


def _benefit(operation: Callable[..., Any], *args: Any) -> JSONResponse:
    from . import automation_benefits
    try:
        return JSONResponse(operation(*args), headers={"Cache-Control": "no-store"})
    except automation_benefits.BenefitError as exc:
        raise HTTPException(404 if str(exc) in {"unknown idea", "unknown measurement"} else 422, str(exc)) from None


@router.get("/v1/automation-pipeline/{idea_id}/quality-benefit/inventory")
async def quality_benefit_inventory(request: Request, idea_id: str):
    from . import automation_quality_benefit as quality
    _require_dashboard(request)
    return await run_in_threadpool(_benefit, quality.inventory, idea_id)


@router.post("/v1/automation-pipeline/{idea_id}/quality-benefit")
async def quality_benefit_scenario(request: Request, idea_id: str):
    from . import automation_quality_benefit as quality
    from .event_log_routes import _json_body
    _require_dashboard(request)
    spec = await _json_body(request, "quality and adoption scenario", strict=True, limit=65536)
    _require_dashboard(request)
    return await run_in_threadpool(_benefit, quality.analyze, idea_id, spec)


@router.get("/v1/automation-pipeline/{idea_id}/investment-case/inventory")
async def investment_case_inventory(request: Request, idea_id: str):
    from . import automation_investment_case as investment
    _require_dashboard(request)
    response = await run_in_threadpool(_benefit, investment.inventory, idea_id)
    _require_dashboard(request)
    return response


@router.post("/v1/automation-pipeline/{idea_id}/investment-case")
async def investment_case(request: Request, idea_id: str):
    from . import automation_investment_case as investment
    from .event_log_routes import _json_body
    _require_dashboard(request)
    spec = await _json_body(request, "phased investment business case", strict=True, limit=65536)
    _require_dashboard(request)
    response = await run_in_threadpool(_benefit, investment.evaluate, idea_id, spec)
    _require_dashboard(request)
    return response


@router.get("/v1/automation-pipeline/{idea_id}/realized-value")
def realized_value(request: Request, idea_id: str):
    from . import automation_benefits
    _require_dashboard(request)
    return _benefit(automation_benefits.report, idea_id)


@router.post("/v1/automation-pipeline/{idea_id}/retained-effort/preview")
async def preview_retained_effort(request: Request, idea_id: str):
    from . import automation_retained_effort as effort
    from .event_log_routes import _json_body
    from .event_log_workspace import EventLogWorkspaceError
    from starlette.concurrency import run_in_threadpool
    _require_dashboard(request)
    body = await _json_body(request, "retained effort measurement", strict=True, limit=16384)
    _require_dashboard(request)
    try:
        return await run_in_threadpool(_benefit, effort.preview, idea_id, body)
    except EventLogWorkspaceError:
        raise HTTPException(422, "retained log or case notion unavailable") from None


@router.post("/v1/automation-pipeline/{idea_id}/retained-effort/record")
async def record_retained_effort(request: Request, idea_id: str):
    from . import automation_retained_effort as effort
    from .event_log_routes import _json_body
    from .event_log_workspace import EventLogWorkspaceError
    from starlette.concurrency import run_in_threadpool
    _require_dashboard(request)
    body = await _json_body(request, "retained effort measurement", strict=True, limit=16384)
    _require_dashboard(request)
    try:
        return await run_in_threadpool(_benefit, effort.record, idea_id, body)
    except EventLogWorkspaceError:
        raise HTTPException(422, "retained log or case notion unavailable") from None


@router.post("/v1/automation-pipeline/{idea_id}/measurements")
async def record_measurement(request: Request, idea_id: str):
    from . import automation_benefits
    _require_dashboard(request)
    return _benefit(automation_benefits.record, idea_id, await _json(request))


@router.post("/v1/automation-pipeline/{idea_id}/measurements/{measurement_id}/delete")
def delete_measurement(request: Request, idea_id: str, measurement_id: str):
    from . import automation_benefits
    _require_dashboard(request)
    return _benefit(automation_benefits.delete, idea_id, measurement_id)

from .project_source_cohort_routes import router as _source_cohort_router
router.include_router(_source_cohort_router)
