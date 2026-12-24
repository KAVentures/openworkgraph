from __future__ import annotations

import contextvars
import hashlib
import json
import os
import re
import ssl
from dataclasses import dataclass
from functools import lru_cache, wraps
from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from server.local_auth import ensure_api_token
from shared.local_proposal_limits import ProposalResponseTooLarge, append_response_chunk
from shared.local_proposal_json import decode_strict_json_object
from . import main as core
from . import task_knowledge_companion, task_case_companion

API_URL = os.getenv("WORKFLOW_OBSERVER_API", "http://127.0.0.1:8787").rstrip("/")
_TASK_CONTEXT_PROVENANCE_KEY = "_openworkgraph_task_context_provenance"


# Detail levels the server applied to the responses of the current tool call.
_DETAIL_LEVELS: contextvars.ContextVar[tuple[str, ...]] = contextvars.ContextVar("owg_mcp_detail_levels", default=())


def _headers() -> dict[str, str]:
    # Mark every request as AI context: the server then applies the user's AI
    # context detail level (Redacted by default) to the whole response.
    return {"Authorization": f"Bearer {ensure_api_token()}", "X-OpenWorkGraph-Context": "ai"}


def _record_detail(response: httpx.Response) -> None:
    level = str(response.headers.get("X-OpenWorkGraph-Detail-Level") or "").strip().lower()
    if level:
        _DETAIL_LEVELS.set(_DETAIL_LEVELS.get() + (level,))


def detail_level() -> str | None:
    levels = _DETAIL_LEVELS.get()
    if not levels:
        return None
    # Report the least-redacted level the AI actually received.
    return "full" if "full" in levels else "redacted"


@dataclass
class _OverviewTransportState:
    client: str
    marker: str | None = None
    detail: str | None = None
    failed: bool = False


_OVERVIEW_STATE: contextvars.ContextVar[_OverviewTransportState | None] = contextvars.ContextVar(
    "owg_overview_transport_state", default=None,
)
_OVERVIEW_HEADER = "X-OpenWorkGraph-Overview-State"
_OVERVIEW_CLIENT_HEADER = "X-OpenWorkGraph-Overview-Client"


def _overview_rejected(state: _OverviewTransportState) -> None:
    state.failed = True
    raise ToolError("OpenWorkGraph could not confirm a consistent overview policy. No assembled overview was released. Retry or update the local service.")


def overview_transport_fence(function):
    """Keep a single policy marker local to one overview invocation.

    A missing or mismatched response marker poisons the invocation even if an
    optional lookup catches its exception. Never leak a marker to tool output.
    """
    @wraps(function)
    def wrapped(*args, **kwargs):
        state = _OverviewTransportState(_client_id())
        token = _OVERVIEW_STATE.set(state)
        try:
            result = function(*args, **kwargs)
            if state.failed:
                _overview_rejected(state)
            return result
        finally:
            _OVERVIEW_STATE.reset(token)
    return wrapped


class RequestRefused(ToolError):
    """The local service said what was wrong with the request; pass that on.

    Any other exception reaches the AI app as "Error executing tool", which it
    cannot act on. ``response`` stays available to callers that inspect it.
    """

    def __init__(self, message: str, response: httpx.Response) -> None:
        super().__init__(message)
        self.response = response


# Faults in the request itself. A 401 or 403 is about access and keeps its own handling.
_REQUEST_FAULTS = frozenset({400, 404, 409, 413, 422})
NOT_RUNNING = ("OpenWorkGraph is not answering on this computer. Ask the person to open the OpenWorkGraph app, then "
               "try again. This says nothing about their past work.")


def _raise_for_refusal(response: httpx.Response) -> None:
    if response.status_code in _REQUEST_FAULTS:
        try:
            body = response.json()
        except ValueError:
            body = None
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, list) and detail and isinstance(detail[0], dict):  # field validation; never holds the input
            field = (detail[0].get("loc") or [""])[-1]
            detail = f"{field}: {detail[0].get('msg') or 'invalid value'}"
        if isinstance(detail, str) and detail.strip():
            raise RequestRefused(" ".join(detail.split())[:400], response)
    response.raise_for_status()


@lru_cache(maxsize=1)
def _tls_context() -> ssl.SSLContext:
    """httpx's normal certificate checks, loaded once instead of for every read of a multi-page answer."""
    return httpx.create_ssl_context()


def secure_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        headers = _headers()
        state = _OVERVIEW_STATE.get()
        guarded = state is not None and (state.marker is not None or path != "/v1/ai-access")
        if guarded:
            if state.failed or (state.marker is None and path != "/v1/history/ai-access"):
                _overview_rejected(state)
            headers[_OVERVIEW_HEADER] = state.marker or "begin"
            headers[_OVERVIEW_CLIENT_HEADER] = state.client
        with httpx.Client(timeout=15, headers=headers, verify=_tls_context()) as client:
            response = client.get(f"{API_URL}{path}", params=params)
            if guarded:
                marker = response.headers.get(_OVERVIEW_HEADER)
                detail = response.headers.get("X-OpenWorkGraph-Detail-Level")
                if (not isinstance(marker, str) or not re.fullmatch(r"[0-9a-f]{64}", marker)
                        or detail not in ("full", "redacted")
                        or (state.marker is not None and marker != state.marker)
                        or (state.detail is not None and detail != state.detail)
                        or (state.marker is None and not response.is_success)):
                    _overview_rejected(state)
                state.marker, state.detail = marker, detail
            _raise_for_refusal(response)
            # The unguarded access preflight is not evidence; do not let an
            # earlier detail setting affect the guarded overview's projection.
            if state is None or guarded:
                _record_detail(response)
            payload = response.json()
            if path == "/v1/history/ai-access" and isinstance(payload, dict):
                # Only this authenticated endpoint can supply the equality
                # marker. Never accept a similarly named body field.
                payload["history_state_fingerprint"] = response.headers.get("X-OpenWorkGraph-History-State")
            return payload
    except httpx.ConnectError as exc:
        raise ToolError(NOT_RUNNING) from exc
    except httpx.TimeoutException as exc:
        # Do not reflect arbitrary query text, URLs, credentials or titles.
        # The endpoint alone is enough to explain this recoverable failure.
        raise ToolError(
            "OpenWorkGraph local evidence lookup exceeded 15 seconds "
            f"({path}). Narrow the date range or requested evidence window "
            "and retry. No absence of work was established."
        ) from exc


def _secure_get_response(
    path: str, params: dict[str, Any] | None = None, *, proposal_visibility: bool = False,
) -> httpx.Response:
    headers = _headers()
    if proposal_visibility:
        headers["X-OpenWorkGraph-Proposal-Visibility"] = "check"
        headers["Accept-Encoding"] = "identity"
    try:
        with httpx.Client(timeout=15, headers=headers) as client:
            if proposal_visibility:
                with client.stream("GET", f"{API_URL}{path}", params=params) as streamed:
                    streamed.raise_for_status()
                    body = bytearray()
                    for chunk in streamed.iter_bytes(chunk_size=64 * 1024):
                        append_response_chunk(body, chunk)
                    # iter_bytes returns decoded bytes. Do not retain wire
                    # encoding/length headers on the reconstructed response.
                    response = httpx.Response(
                        streamed.status_code, content=bytes(body), request=streamed.request,
                        headers={k: v for k, v in streamed.headers.items()
                                 if k.lower() not in {"content-encoding", "content-length", "transfer-encoding"}},
                    )
            else:
                response = client.get(f"{API_URL}{path}", params=params)
                response.raise_for_status()
            _record_detail(response)
            return response
    except httpx.TimeoutException as exc:
        # Do not reflect arbitrary query text, URLs, credentials or titles.
        # The endpoint alone is enough to explain this recoverable failure.
        raise ToolError(
            "OpenWorkGraph local evidence lookup exceeded 15 seconds "
            f"({path}). Narrow the date range or requested evidence window "
            "and retry. No absence of work was established."
        ) from exc


def secure_get_proposal(
    path: str, params: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    """Read exact response metadata and the query actually sent to the API."""
    overview = _OVERVIEW_STATE.get()
    if overview is not None:
        _overview_rejected(overview)
    if path not in {"/v1/workflow-evidence", "/v1/ai-access"}:
        raise ValueError("Unsupported proposal visibility endpoint")
    try:
        response = _secure_get_response(path, params, proposal_visibility=True)
    except ProposalResponseTooLarge:
        raise ToolError("Local proposal response exceeds byte budget; narrow the evidence selection.") from None
    except httpx.HTTPStatusError as exc:
        # Never pass the request URL (which may contain evidence selectors)
        # or an untrusted response body through a model-facing error.
        if exc.response.status_code == 409:
            raise ToolError("AI context policy changed during proposal read; prepare again.") from None
        if exc.response.status_code == 413:
            raise ToolError("Local proposal response exceeds byte budget; narrow the evidence selection.") from None
        if exc.response.status_code == 422:
            # A run is identified by its events, so deleting or revoking some of them removes the run as well.
            raise ToolError("Local proposal evidence request refused: the selected runs or bounds do not match the "
                            "evidence this AI may read now. If you prepared it earlier, pass every review_parameters "
                            "value unchanged; if evidence was deleted, expired or revoked since, prepare again.") from None
        raise ToolError("Local proposal evidence request refused; check access or narrow the selection.") from None
    except httpx.RequestError:
        # Connection, protocol and decoding exceptions may contain a private
        # endpoint URL or selector. Keep those details outside model output.
        raise ToolError("Local proposal transport failed; check the local service and retry.") from None
    level = response.headers.get("X-OpenWorkGraph-Detail-Level", "")
    marker = response.headers.get("X-OpenWorkGraph-Proposal-Visibility", "")
    if level not in {"redacted", "full"} or not re.fullmatch(r"[a-f0-9]{64}", marker):
        raise ToolError("Local proposal privacy check unavailable; update the local OWG service and retry.")
    try:
        payload = decode_strict_json_object(response.content)
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise ToolError("Local proposal response was not a valid JSON object; retry.") from None
    return payload, level, marker, dict(params or {})


def secure_post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        with httpx.Client(timeout=15, headers=_headers(), verify=_tls_context()) as client:
            response = client.post(f"{API_URL}{path}", json=payload)
            _raise_for_refusal(response)
            if _OVERVIEW_STATE.get() is None:
                _record_detail(response)
            return response.json()
    except httpx.ConnectError as exc:
        raise ToolError(NOT_RUNNING) from exc


def _activity_summary(result: dict[str, Any]) -> dict[str, Any]:
    timestamps: list[str] = []
    row_count = 0

    def walk(value: Any) -> None:
        nonlocal row_count
        if isinstance(value, dict):
            observed = value.get("observed_at")
            if isinstance(observed, str) and observed:
                timestamps.append(observed)
            for key, child in value.items():
                if key in {"rows", "events", "tasks", "examples", "candidates"} and isinstance(child, list):
                    row_count += len(child)
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(result)
    try:
        size = len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    except Exception:
        size = 0
    timestamps.sort()
    return {
        "rows": row_count,
        "bytes": size,
        "range_start": timestamps[0] if timestamps else "",
        "range_end": timestamps[-1] if timestamps else "",
    }


def _snapshot_sha256(value: dict[str, Any]) -> str:
    """Hash one JSON object using the same canonicalization as task preflight."""
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_task_knowledge(refs):
    try:
        return task_knowledge_companion.validate(refs)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def read_task_knowledge(refs):
    try:
        return task_knowledge_companion.read(refs, secure_get)
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        raise ToolError("Selected reviewed knowledge could not be retrieved at the exact references. Reload the shortlist or select fewer records.") from exc


def validate_task_case(ref):
    try:
        selected = task_case_companion.validate(ref)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    if selected:
        from server.open_work_mcp_settings import experimental_tools_enabled
        if not experimental_tools_enabled():
            raise ToolError("Open Work experimental tools are switched off.")
    return selected


def read_task_case(ref):
    selected = validate_task_case(ref)
    try:
        result = task_case_companion.read(selected, secure_get)
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        raise ToolError("Selected case observations could not be retrieved at the exact reference.") from exc
    validate_task_case(selected)
    return result


def _finish_task_context(tool_name: str, source_result: dict[str, Any], *, knowledge: dict[str, Any] | None = None,
                         case: dict[str, Any] | None = None) -> dict[str, Any]:
    """Protect task context, fingerprint both representations, then audit exactly what is returned.

    The source fingerprint identifies the exact local `/v1/task-context` response
    before the MCP trust-boundary transform. The MCP fingerprint identifies all
    protected result fields *before* this trusted provenance object is appended.
    Neither fingerprint attests that a model consumed or used the context.
    """
    source_sha256 = _snapshot_sha256(source_result)
    protected = core.protect_observed_payload(source_result)
    if knowledge is not None:
        # Keep reviewed content under its own existing trust boundary. The original
        # task API fingerprint still covers only source_result, never this sidecar.
        protected["reviewed_knowledge_companion"] = core.protect_reviewed_knowledge_payload(knowledge)
    if case is not None:
        protected["observed_case_companion"] = core.protect_observed_payload(case)
    detail = detail_level()
    if detail:
        protected["detail_level"] = detail
    protected_sha256 = _snapshot_sha256(protected)
    protected[_TASK_CONTEXT_PROVENANCE_KEY] = {
        "schema_version": "1.0",
        "source_api_snapshot_sha256": source_sha256,
        "mcp_protected_snapshot_sha256": protected_sha256,
        "mcp_protected_snapshot_fingerprint_scope": (
            "all MCP-visible fields before _openworkgraph_task_context_provenance is appended"
        ),
        "prompt_injection_protection_applied": True,
        "mcp_tool_result_emitted": True,
        "mcp_client_receipt_attested": False,
        "model_context_consumption_attested": False,
        "model_context_use_attested": False,
        "automatic_context_injection": False,
        "source_and_mcp_representation_are_distinct": True,
    }
    core._audit_tool(tool_name, protected)
    return protected


def _client_id() -> str:
    return os.getenv("OWG_MCP_CLIENT", "").strip()


def authorize_tool(tool_name: str, *, proposal_visibility: bool = False) -> tuple[str, str] | None:
    _DETAIL_LEVELS.set(())
    client = _client_id()
    marker = None
    try:
        params = {"client": client} if client else None
        if proposal_visibility:
            state, level, revision, _ = secure_get_proposal("/v1/ai-access", params)
            marker = (level, revision)
        else:
            state = secure_get("/v1/ai-access", params)
    except Exception as exc:
        raise ToolError(
            "OpenWorkGraph could not reach or authenticate its local AI-access check. "
            "This is different from AI access being switched OFF. Make sure the local "
            "OpenWorkGraph service is running and healthy, then retry."
        ) from exc
    if proposal_visibility:
        # A malformed or outdated access response must not be interpreted
        # as consent (e.g. the strings "false" or "off" are truthy).
        if state.get("enabled") is True:
            return marker
    elif state.get("enabled"):
        return marker
    try:
        secure_post("/v1/mcp-activity", {"tool": tool_name, "status": "denied", "rows": 0, "bytes": 0, "client": client})
    except Exception:
        pass
    if state.get("global_enabled", True) and state.get("client_enabled") is False:
        raise ToolError("OpenWorkGraph context is switched OFF for this app. Turn it on in the OpenWorkGraph dashboard (Connect tab).")
    if state.get("global_enabled") and state.get("unscoped_blocked"):
        apps = ", ".join(str(app) for app in state["unscoped_blocked"])
        raise ToolError(
            f"OpenWorkGraph context is switched OFF for {apps}, and this connection does not say which app "
            "it belongs to, so it is refused as well. If this is another app, restart it. If its OpenWorkGraph "
            'entry was added by hand, first add "--client", "<app name>" after launcher.py in that entry. '
            "To allow the app that was switched off, turn it on in the OpenWorkGraph dashboard (Connect tab)."
        )
    raise ToolError(
        "OpenWorkGraph AI access is OFF. If ask_to_learn_how_i_work is listed, tell the person that one question will open "
        "in their browser, then call it. Otherwise ask them to turn on AI access in the OpenWorkGraph dashboard (Connect tab). "
        "Only the person may turn it on."
    )


def authorize_proposal_release(tool_name: str, level: str, marker: str, effective_params: dict[str, Any]) -> None:
    current = authorize_tool(tool_name, proposal_visibility=True)
    if current != (level, marker):
        raise ToolError("AI context policy changed during proposal read; prepare again.")


def audit_tool(tool_name: str, result: dict[str, Any]) -> None:
    try:
        summary = _activity_summary(result)
        secure_post("/v1/mcp-activity", {"tool": tool_name, "status": "ok", **summary, "client": _client_id()})
    except Exception:
        # Observability must never turn a successful evidence read into a failure.
        pass


# Existing MCP tools resolve these globals at call time. Swap only the local API
# transport/access hooks; tool definitions and prompt-injection filtering stay in
# mcp_server.main.
core._get = secure_get
core._authorize_tool = authorize_tool
core._audit_tool = audit_tool
core._detail_level = detail_level


@core.mcp.tool()
def get_work_profile(scope: str = "current") -> dict[str, Any]:
    """Return locally derived workflow signals for AI analysis.

    The profile contains fragmentation, linked manual transfers, timing/rhythm,
    AI-surface usage, communication-action counts, navigation/hunting candidates,
    and voluntary self-tags. These are regeneratable workflow signals, not
    productivity scores. Use get_workflow_trace when supporting evidence is needed.
    """
    if scope not in {"current", "week", "all"}:
        raise ToolError("scope must be current, week, or all")
    name = "get_work_profile"
    core._begin(name)
    result = secure_get("/v1/work-profile", {"scope": scope})
    result["evidence_tool"] = "get_workflow_trace"
    result["needs_human_interpretation"] = True
    return core._finish(name, result)


@core.mcp.tool()
def get_task_context(
    family_key: str = "",
    task_family: str = "",
    current_steps: str = "",
    after_step: str = "",
    min_support: int = 2,
    max_events: int = 10_000,
    run_limit: int = 3,
    section_limit: int = 3,
    max_steps_per_run: int = 16,
    max_evidence_refs_per_item: int = 2,
    knowledge_refs: list[dict[str, Any]] | None = None,
    case_record_ref: str | None = None,
) -> dict[str, Any]:
    """Return one read-only organizational context bundle for a task.

    Prefer an exact procedural ``family_key`` when known. ``task_family`` accepts
    only canonical human families such as ``email.reply`` or ``github.review``.
    ``current_steps`` may resolve a family only from OpenWorkGraph-generated
    structural tokens; arbitrary natural-language task descriptions are not used
    for fuzzy matching. Declared policy remains normative input while repeated
    behavior remains non-authoritative observed evidence.

    The returned MCP copy preserves the normal prompt-injection protection and
    adds source/protected snapshot fingerprints. These fingerprints establish
    representation provenance only; they do not attest model consumption or use.
    Optional knowledge_refs selects up to three exact reviewed workflow ID,
    revision and content_sha256 references from get_workflow_knowledge. This
    adds separately labeled context, not policy or verified applicability.
    Optional case_record_ref selects one exact previously observed owg:r:
    record for separate retained case observations when experimental Open Work
    tools are enabled. No provider refresh or outcome verification is performed;
    use the existing optional verification tool separately if appropriate.
    """
    name = "get_task_context"
    core._begin(name)
    refs = validate_task_knowledge(knowledge_refs)
    case_ref = validate_task_case(case_record_ref)
    result = secure_get("/v1/task-context", {
        "family_key": family_key,
        "task_family": task_family,
        "current_steps": current_steps,
        "after_step": after_step,
        "min_support": min(max(2, int(min_support)), 100),
        "limit": min(max(1, int(max_events)), 25_000),
        "run_limit": min(max(1, int(run_limit)), 5),
        "section_limit": min(max(1, int(section_limit)), 5),
        "max_steps_per_run": min(max(1, int(max_steps_per_run)), 24),
        "max_evidence_refs_per_item": min(max(0, int(max_evidence_refs_per_item)), 4),
    })
    if case_ref:
        knowledge = read_task_knowledge(refs) if refs else None
        case = read_task_case(case_ref)
        return _finish_task_context(name, result, knowledge=knowledge, case=case)
    if refs:
        companion = read_task_knowledge(refs)
        return _finish_task_context(name, result, knowledge=companion)
    return _finish_task_context(name, result)


@core.mcp.tool()
def get_action_policy_advisory(
    family_key: str,
    proposed_step: str,
    completed_steps: str = "",
) -> dict[str, Any]:
    """Check explicit declared policy relevant to one proposed structural action.

    This tool is advisory only. It does not authorize, execute, block, or approve
    the action, and observed workflow behavior is never used as permission. Pass
    completed OpenWorkGraph structural steps as a comma-separated list.
    """
    name = "get_action_policy_advisory"
    core._begin(name)
    completed = [item.strip() for item in str(completed_steps or "").split(",") if item.strip()]
    result = secure_post("/v1/declared-policies/action-advisory", {
        "family_key": family_key,
        "proposed_step": proposed_step,
        "completed_steps": completed,
    })
    return core._finish(name, result)


mcp = core.mcp
