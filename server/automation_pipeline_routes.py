"""Local routes for the automation opportunity pipeline (dashboard session only)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from . import automation_pipeline as pipeline
from . import opportunity_projects
from . import project_report_links
from . import project_source_checks
from . import opportunity_journey
from .automation_pipeline_http import _require_dashboard, _json, _respond, _benefit

router = APIRouter()
from .automation_investment_stress_routes import router as investment_stress_router
router.include_router(investment_stress_router)
_SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "automation_pipeline.js"


@router.get("/automation-pipeline.js")
def automation_pipeline_script() -> FileResponse:
    return FileResponse(_SCRIPT, media_type="application/javascript")


@router.get("/ai-implementation-campaign.js")
def campaign_script() -> FileResponse:
    return FileResponse(_SCRIPT.with_name("ai_implementation_campaign.js"), media_type="application/javascript")


@router.get("/ai-implementation-campaign-outcomes.js")
def campaign_outcomes_script() -> FileResponse:
    return FileResponse(_SCRIPT.with_name("ai_implementation_campaign_outcomes.js"), media_type="application/javascript")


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


@router.get("/v1/automation-pipeline/portfolio")
def portfolio_rollup(request: Request):
    _require_dashboard(request)
    return _respond(pipeline.portfolio)


from .deadline_schedule_routes import router as deadline_schedule_router
router.include_router(deadline_schedule_router)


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


@router.get("/v1/automation-pipeline/{idea_id}/realized-value")
def realized_value(request: Request, idea_id: str):
    from . import automation_benefits
    _require_dashboard(request)
    return _benefit(automation_benefits.report, idea_id)


@router.post("/v1/automation-pipeline/{idea_id}/retained-effort/preview")
async def preview_retained_effort(request: Request, idea_id: str):
    from . import automation_retained_effort as effort
    from .route_json import read_json_body as _json_body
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
    from .route_json import read_json_body as _json_body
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

# Additive local external-AI opportunity handoff.
from .ai_opportunity_routes import router as _ai_opportunity_router
router.include_router(_ai_opportunity_router)

from .native_skill_download_routes import router as _native_skill_router
router.include_router(_native_skill_router)
