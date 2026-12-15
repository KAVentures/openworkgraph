"""Owner-only, stateless process-model verification and conversion HTTP routes.

These endpoints operate on explicitly supplied model bytes, not retained
event-log records. Their existing URL, byte-limit and response contracts
are preserved. No new data access, persistence or execution is granted.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import event_log_workspace as workspace
from .local_auth import dashboard_session_valid
from .route_json import read_json_body as _json_body

router = APIRouter()


def _require_dashboard(request: Request) -> None:
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for event logs")



@router.post("/v1/event-logs/petri-soundness")
async def event_log_petri_soundness(request: Request):
    """Bounded structural and behavioral validation of one explicitly marked ordinary PNML net."""
    from . import event_log_petri_soundness as soundness
    from . import event_log_petri_replay as replay
    _require_dashboard(request)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > replay.MAX_BYTES:
            raise HTTPException(413, "the Petri net file is larger than 2 MB")
        data.extend(chunk)
    try:
        result = await run_in_threadpool(soundness.analyze, bytes(data))
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/petri-release/{action}")
async def event_log_petri_release(request: Request, action: str):
    """Freeze exact inputs or recompute all requested model release criteria."""
    from . import event_log_petri_release as release
    from . import event_log_petri_acceptance as acceptance
    from . import event_log_petri_replay as replay
    _require_dashboard(request)
    if action not in {"pin", "review"}:
        raise HTTPException(404, "unknown release action")
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "send framed release specification and PNML bytes")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 8 + release.MAX_SPEC_BYTES + 2 * replay.MAX_BYTES:
            raise HTTPException(413, "release review payload is too large")
        data.extend(chunk)
    if len(data) < 8:
        raise HTTPException(422, "missing specification or model length")
    n = int.from_bytes(data[:4], "big")
    if n > release.MAX_SPEC_BYTES:
        raise HTTPException(413, "release spec is too large")
    if n < 1 or len(data) < 8 + n:
        raise HTTPException(422, "invalid spec framing")
    offset = 8 + n
    m = int.from_bytes(data[4+n:offset], "big")
    if m > replay.MAX_BYTES or len(data) - offset - m > replay.MAX_BYTES:
        raise HTTPException(413, "each model must be at most 2 MB")
    if m < 1 or len(data) <= offset + m:
        raise HTTPException(422, "both models are required")
    try:
        spec = acceptance._strict_json(bytes(data[4:4+n]))
        result = await run_in_threadpool(release.pin if action == "pin" else release.review,
                                         bytes(data[offset:offset+m]), bytes(data[offset+m:]), spec)
    except (workspace.EventLogWorkspaceError, UnicodeError, RecursionError) as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/petri-mutation-review")
async def event_log_petri_mutation_review(request: Request):
    """Assess one supplied suite against independent synthetic model faults."""
    from . import event_log_petri_mutation as mutation
    from . import event_log_petri_acceptance as acceptance
    from . import event_log_petri_replay as replay
    _require_dashboard(request)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "send framed mutation settings and PNML bytes")
    data = bytearray()
    max_spec = acceptance.MAX_SUITE_BYTES + 4096
    async for chunk in request.stream():
        if len(data) + len(chunk) > 4 + max_spec + replay.MAX_BYTES:
            raise HTTPException(413, "mutation review payload is too large")
        data.extend(chunk)
    if len(data) < 4:
        raise HTTPException(422, "missing settings length")
    n = int.from_bytes(data[:4], "big")
    if n > max_spec or len(data) - 4 - n > replay.MAX_BYTES:
        raise HTTPException(413, "mutation review input exceeds the byte limit")
    if n < 1 or len(data) <= 4 + n:
        raise HTTPException(422, "invalid mutation review framing")
    try:
        spec = acceptance._strict_json(bytes(data[4:4+n]))
        result = await run_in_threadpool(mutation.review, bytes(data[4+n:]), spec)
    except (workspace.EventLogWorkspaceError, UnicodeError) as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/petri-test-generation")
async def event_log_petri_test_generation(request: Request,
                                          max_cases: int = Query(default=20, ge=1, le=40),
                                          max_depth: int = Query(default=20, ge=1, le=99)):
    """Generate characterization scenarios from one explicitly submitted PNML model."""
    from . import event_log_petri_test_generation as generation
    from . import event_log_petri_replay as replay
    _require_dashboard(request)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > replay.MAX_BYTES:
            raise HTTPException(413, "the Petri net file is larger than 2 MB")
        data.extend(chunk)
    try:
        result = await run_in_threadpool(generation.generate, bytes(data),
                                         {"max_cases": max_cases, "max_depth": max_depth})
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/petri-acceptance")
async def event_log_petri_acceptance(request: Request):
    """Run an explicitly supplied acceptance suite on one or two models."""
    from . import event_log_petri_acceptance as acceptance
    from . import event_log_petri_replay as replay
    _require_dashboard(request)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "send framed acceptance suite and PNML bytes")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 8 + acceptance.MAX_SUITE_BYTES + 2 * replay.MAX_BYTES:
            raise HTTPException(413, "acceptance payload is too large")
        data.extend(chunk)
    if len(data) < 8:
        raise HTTPException(422, "missing suite or model length")
    n = int.from_bytes(data[:4], "big")
    if n > acceptance.MAX_SUITE_BYTES:
        raise HTTPException(413, "acceptance suite is too large")
    if n < 1 or len(data) < 8 + n:
        raise HTTPException(422, "invalid suite framing")
    offset = 8 + n
    m = int.from_bytes(data[4+n:offset], "big")
    if m > replay.MAX_BYTES or len(data) - offset - m > replay.MAX_BYTES:
        raise HTTPException(413, "each model must be at most 2 MB")
    if m < 1 or len(data) < offset + m:
        raise HTTPException(422, "invalid baseline framing")

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Repeated JSON key")
            result[key] = value
        return result

    def constant(_):
        raise ValueError("Non-finite JSON value")

    try:
        spec = json.loads(bytes(data[4:4+n]).decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(422, "suite must be strict UTF-8 JSON") from None
    try:
        result = await run_in_threadpool(acceptance.review, bytes(data[offset:offset+m]), spec,
                                         bytes(data[offset+m:]) or None)
    except (workspace.EventLogWorkspaceError, UnicodeError) as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/petri-policy-review")
async def event_log_petri_policy_review(request: Request):
    """Check one or two PNML models against a declared untimed policy suite.

    Binary framing: u32 rules length, UTF-8 JSON rules, u32 baseline length,
    baseline bytes, optional candidate bytes. No source or report is retained.
    """
    from . import event_log_petri_policy as policy
    from . import event_log_petri_replay as replay
    _require_dashboard(request)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "send framed model and rule bytes")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 8 + policy.MAX_RULE_BYTES + 2 * replay.MAX_BYTES:
            raise HTTPException(413, "model policy review payload is too large")
        data.extend(chunk)
    if len(data) < 8:
        raise HTTPException(422, "missing rule or model length")
    n = int.from_bytes(data[:4], "big")
    if n > policy.MAX_RULE_BYTES:
        raise HTTPException(413, "rule specification is too large")
    if n < 1 or len(data) < 8 + n:
        raise HTTPException(422, "invalid rule framing")
    m = int.from_bytes(data[4+n:8+n], "big")
    offset = 8 + n
    if m > replay.MAX_BYTES or len(data) - offset - m > replay.MAX_BYTES:
        raise HTTPException(413, "each model must be at most 2 MB")
    if m < 1 or len(data) < offset + m:
        raise HTTPException(422, "invalid baseline framing")

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Repeated JSON key")
            result[key] = value
        return result

    def constant(_):
        raise ValueError("Non-finite JSON value")

    try:
        spec = json.loads(bytes(data[4:4+n]).decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(422, "rules must be strict UTF-8 JSON") from None
    try:
        result = await run_in_threadpool(policy.review, bytes(data[offset:offset+m]), spec,
                                         bytes(data[offset+m:]) or None)
    except (workspace.EventLogWorkspaceError, UnicodeError) as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/petri-language-comparison")
async def event_log_petri_language_comparison(request: Request):
    """Compare two exact PNML byte streams, with no storage or external execution.

    Binary body: four-byte unsigned big-endian baseline length, baseline bytes,
    then candidate bytes. Each model is independently limited to 2 MB.
    """
    from . import event_log_petri_language as language
    from . import event_log_petri_replay as replay
    _require_dashboard(request)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "send two framed PNML byte streams")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 4 + 2 * replay.MAX_BYTES:
            raise HTTPException(413, "the model pair is too large")
        data.extend(chunk)
    if len(data) < 4:
        raise HTTPException(422, "missing baseline length")
    size = int.from_bytes(data[:4], "big")
    if size > replay.MAX_BYTES or len(data) - 4 - size > replay.MAX_BYTES:
        raise HTTPException(413, "each model must be at most 2 MB")
    if size < 1 or size >= len(data) - 4:
        raise HTTPException(422, "both models must be nonempty")
    try:
        result = await run_in_threadpool(language.compare, bytes(data[4:4+size]), bytes(data[4+size:]))
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/bpmn-processes")
async def inspect_bpmn_replay_processes(request: Request):
    """List independent process identities without asserting conversion support."""
    from . import event_log_bpmn_replay_import as importer
    _require_dashboard(request)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > importer.MAX_BYTES:
            raise HTTPException(413, "the BPMN file is larger than 2 MB")
        data.extend(chunk)
    try:
        result = await run_in_threadpool(importer.inspect_processes, bytes(data))
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/bpmn-to-pnml")
async def convert_bpmn_replay_model(request: Request, process_id: str | None = Query(default=None, max_length=200)):
    """Convert supported BPMN control flow to an ordinary PNML net. Nothing is stored."""
    from . import event_log_bpmn_replay_import as importer
    _require_dashboard(request)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > importer.MAX_BYTES:
            raise HTTPException(413, "the BPMN file is larger than 2 MB")
        data.extend(chunk)
    try:
        result = await run_in_threadpool(importer.to_pnml, bytes(data), process_id)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/ptml-to-pnml")
async def convert_ptml_process_tree(request: Request):
    """Convert a PTML process tree (ProM, PM4Py) to a PNML workflow net for replay. Nothing is stored."""
    from . import event_log_ptml_import as ptml_import
    _require_dashboard(request)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > ptml_import.MAX_BYTES:
            raise HTTPException(413, "the process tree file is larger than 2 MB")
    try:
        result = await run_in_threadpool(ptml_import.to_pnml, bytes(data))
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/process-tree-to-pnml")
async def convert_process_tree_notation(request: Request):
    """Convert a process tree in PM4Py's printed notation to a PNML net: {"notation": "->( 'A', 'B' )"}."""
    from . import event_log_ptml_import as ptml_import
    _require_dashboard(request)
    spec = await _json_body(request, "process tree", strict=True, limit=ptml_import.MAX_NOTATION_CHARS * 2)
    if not isinstance(spec, dict) or set(spec) != {"notation"}:
        raise HTTPException(422, "send the tree as notation")
    try:
        result = await run_in_threadpool(ptml_import.notation_to_pnml, spec["notation"])
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    # A long analysis can overlap session revocation.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})
