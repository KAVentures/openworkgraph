from __future__ import annotations

"""HTTP wiring for AI context detail (see server.ai_context).

* Middleware: requests marked ``X-OpenWorkGraph-Context: ai`` (the MCP server)
  get their whole JSON response transformed once according to the effective
  detail level, and a ``X-OpenWorkGraph-Detail-Level`` response header. It
  fails closed: a response that cannot be parsed is not passed through raw.
* ``GET/POST /v1/ai-context``: the dashboard setting. AI-context requests may
  read it but never change it, so a connected app cannot widen its own access.
"""

import hashlib
import hmac
import json
import secrets
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from shared import evidence_deletion, history_policy
from shared.local_proposal_identity import proposal_evidence_identity
from shared.local_proposal_json import decode_strict_json_object
from shared.local_proposal_limits import (
    ProposalResponseTooLarge, append_response_chunk, check_response_size,
)

from . import ai_context
from .contextual_redaction import lexicon_stats
from .contextual_redaction_extensions import install as install_redaction_extensions
from . import overview_policy


# Add conservative edge-case coverage without changing the canonical evidence
# store or the core detector's existing contract.
install_redaction_extensions(ai_context)


# An ephemeral server-local key prevents callers from deriving private
# redaction phrase lists from a bare digest. Restart invalidates in-flight
# checks, not already issued evidence pins.
_PROPOSAL_VISIBILITY_KEY = secrets.token_bytes(32)
_PROPOSAL_VISIBILITY_HEADER = "X-OpenWorkGraph-Proposal-Visibility"


def _proposal_history_state() -> dict[str, Any]:
    """Reuse the local history/deletion boundaries without disclosing them.

    Range tombstones are persisted before the physical deletion. Sampling
    both the registry and generation also detects a newly started purge,
    including one that does not reach the generation bump.
    """
    policy = history_policy.read_policy()
    return {
        "generation": policy["history_generation"],
        "human_retention": policy["human_retention"],
        "agent_retention": policy["agent_retention"],
        "range_deletions": evidence_deletion.read_state(),
    }


def _proposal_visibility_marker(detail: dict[str, Any], history: dict[str, Any]) -> str:
    material = json.dumps({"detail": detail, "history": history}, sort_keys=True, ensure_ascii=True,
                          separators=(",", ":"), allow_nan=False).encode("ascii")
    return hmac.new(_PROPOSAL_VISIBILITY_KEY, material, hashlib.sha256).hexdigest()


def _proposal_response_too_large() -> JSONResponse:
    return JSONResponse(
        {"detail": "Local proposal response exceeds byte budget; narrow the evidence selection."},
        status_code=413, headers={"Cache-Control": "no-store"},
    )


def _is_ai_request(request: Request) -> bool:
    return str(request.headers.get(ai_context.AI_CONTEXT_HEADER) or "").strip().lower() == "ai"


def _overview_rejected() -> JSONResponse:
    return JSONResponse(
        {"detail": "OpenWorkGraph overview policy changed or could not be confirmed."},
        status_code=403, headers={"Cache-Control": "no-store"},
    )


async def _proposal_context_middleware(request: Request, call_next):
    if not _is_ai_request(request) or not request.url.path.startswith("/v1/"):
        return await call_next(request)

    proposal_check = (
        request.method == "GET"
        and request.url.path in {"/v1/workflow-evidence", "/v1/ai-access"}
        and request.headers.get(_PROPOSAL_VISIBILITY_HEADER) == "check"
    )
    history_before = None
    if proposal_check:
        try:
            # Take this sample before reconstruction, not just before
            # serializing the result: deletion may race the source read.
            history_before = _proposal_history_state()
        except Exception:
            return JSONResponse(
                {"detail": "Local proposal history boundary unavailable; retry."},
                status_code=409, headers={"Cache-Control": "no-store"},
            )
    token = ai_context.enter_ai_request()
    try:
        response = await call_next(request)
    finally:
        ai_context.exit_ai_request(token)

    content_type = str(response.headers.get("content-type") or "")
    # Only successful responses can attest to the proposal privacy boundary.
    # Do not reflect a route's error body (which may contain evidence-derived
    # values), consume it, redact it, or attach a success marker.
    if proposal_check and not 200 <= response.status_code < 300:
        return JSONResponse(
            {"detail": "Local proposal request refused; check access or narrow the selection."},
            status_code=response.status_code if response.status_code >= 400 else 502,
            headers={"Cache-Control": "no-store"},
        )
    detail_before = ai_context.effective_detail()
    level = detail_before["detail_level"]
    if "application/json" not in content_type:
        if proposal_check:
            return JSONResponse(
                {"detail": "Local proposal requires a protected JSON response."},
                status_code=response.status_code if response.status_code >= 400 else 406,
                headers={"Cache-Control": "no-store"},
            )
        # Full is an explicit local user choice, so existing binary/text routes
        # remain usable there. Redacted must never pass an uninspected body
        # through -- including 4xx/5xx error pages that may echo sensitive text.
        if level == ai_context.DETAIL_FULL:
            response.headers[ai_context.DETAIL_HEADER] = level
            return response
        status_code = response.status_code if response.status_code >= 400 else 406
        return JSONResponse(
            {"detail": "OpenWorkGraph withheld a non-JSON AI context response because it could not be redacted safely."},
            status_code=status_code,
            headers={ai_context.DETAIL_HEADER: ai_context.DETAIL_REDACTED},
        )

    try:
        if proposal_check:
            body = bytearray()
            async for chunk in response.body_iterator:
                append_response_chunk(body, chunk.encode("utf-8") if isinstance(chunk, str) else bytes(chunk))
        else:
            chunks = [chunk async for chunk in response.body_iterator]
            body = b"".join(c if isinstance(c, bytes) else str(c).encode("utf-8") for c in chunks)
        payload: Any = (decode_strict_json_object(body) if proposal_check
                        else json.loads(body.decode("utf-8")) if body else None)
        source_identity = None
        if proposal_check and request.url.path == "/v1/workflow-evidence" and 200 <= response.status_code < 300:
            source_identity = proposal_evidence_identity(payload)
        # Use the exact snapshot represented by the marker, not a second
        # implicit settings read that may see a transiently different policy.
        safe, level = (ai_context.redact_for_ai(payload, detail=detail_before)
                       if proposal_check else ai_context.redact_for_ai(payload))
        marker = None
        if source_identity is not None:
            try:
                unchanged = hmac.compare_digest(source_identity, proposal_evidence_identity(safe))
            except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
                unchanged = False
            if not unchanged:
                return JSONResponse(
                    {"detail": "Privacy projection changed proposal citation identity or coverage; prepare again."},
                    status_code=409, headers={"Cache-Control": "no-store"},
                )
        if proposal_check:
            detail_after = ai_context.effective_detail()
            if detail_before != detail_after or level != detail_after["detail_level"]:
                return JSONResponse(
                    {"detail": "AI context policy changed during proposal read; prepare again."},
                    status_code=409, headers={"Cache-Control": "no-store"},
                )
            history_after = _proposal_history_state()
            if history_before != history_after:
                return JSONResponse(
                    {"detail": "Local proposal history boundary changed; prepare again."},
                    status_code=409, headers={"Cache-Control": "no-store"},
                )
            marker = _proposal_visibility_marker(detail_after, history_after)
    except ProposalResponseTooLarge:
        return _proposal_response_too_large()
    except Exception:
        return JSONResponse(
            {"detail": "OpenWorkGraph could not prepare this AI context safely."},
            status_code=500,
            headers={ai_context.DETAIL_HEADER: ai_context.DETAIL_REDACTED},
        )
    headers = {
        k: v for k, v in response.headers.items()
        if k.lower() not in {"content-length", "content-type"}
    }
    headers[ai_context.DETAIL_HEADER] = level
    if marker is not None:
        headers[_PROPOSAL_VISIBILITY_HEADER] = marker
        headers["Cache-Control"] = "no-store"
    if proposal_check:
        # Redaction can expand strings. Check the actual serialized response
        # before returning its marker; never silently truncate the evidence.
        try:
            projected = JSONResponse(safe, status_code=response.status_code, headers=headers)
            check_response_size(len(projected.body))
        except ProposalResponseTooLarge:
            return _proposal_response_too_large()
        except (ValueError, TypeError, RecursionError, OverflowError):
            return JSONResponse(
                {"detail": "OpenWorkGraph could not serialize this proposal safely."},
                status_code=500, headers={"Cache-Control": "no-store"},
            )
        return projected
    return JSONResponse(safe, status_code=response.status_code, headers=headers)


def _api_authenticated(request: Request) -> bool:
    # Compatibility for callers invoking the middleware directly. The
    # production installer supplies its exact existing authentication guard.
    from .secure_app import _api_authenticated as authenticate
    return authenticate(request)


async def _ai_context_middleware(request: Request, call_next, *, authenticate=None):
    if authenticate is None:
        authenticate = _api_authenticated
    if not _is_ai_request(request) or not request.url.path.startswith("/v1/"):
        return await call_next(request)

    # Each fence attests to a different evidence contract. Never return a
    # proposal marker for an overview-fenced request (or vice versa).
    if (request.method == "GET"
            and request.url.path in {"/v1/workflow-evidence", "/v1/ai-access"}
            and request.headers.get(_PROPOSAL_VISIBILITY_HEADER) == "check"):
        if request.headers.get(overview_policy.HEADER) is not None:
            return _overview_rejected()
        return await _proposal_context_middleware(request, call_next)

    expected = request.headers.get(overview_policy.HEADER)
    policy = None
    client = ""
    if expected is not None:
        # The opt-in fence is read-only and available only to an already
        # authenticated local caller. It is not a replacement for route auth.
        if request.method != "GET" or not authenticate(request):
            return _overview_rejected()
        client = request.headers.get(overview_policy.CLIENT_HEADER, "")
        try:
            policy = overview_policy.read_overview_policy(client)
            if expected == "begin":
                if request.url.path != "/v1/history/ai-access":
                    return _overview_rejected()
            elif not overview_policy.matches(policy, expected):
                return _overview_rejected()
        except Exception:
            return _overview_rejected()

    token = ai_context.enter_ai_request()
    try:
        response = await call_next(request)
    finally:
        ai_context.exit_ai_request(token)

    content_type = str(response.headers.get("content-type") or "")
    level = policy.detail["detail_level"] if policy is not None else ai_context.effective_detail()["detail_level"]
    if "application/json" not in content_type:
        if policy is not None:
            return _overview_rejected()
        # Full is an explicit local user choice, so existing binary/text routes
        # remain usable there. Redacted must never pass an uninspected body
        # through -- including 4xx/5xx error pages that may echo sensitive text.
        if level == ai_context.DETAIL_FULL:
            response.headers[ai_context.DETAIL_HEADER] = level
            return response
        status_code = response.status_code if response.status_code >= 400 else 406
        return JSONResponse(
            {"detail": "OpenWorkGraph withheld a non-JSON AI context response because it could not be redacted safely."},
            status_code=status_code,
            headers={ai_context.DETAIL_HEADER: ai_context.DETAIL_REDACTED},
        )

    try:
        chunks = [chunk async for chunk in response.body_iterator]
        body = b"".join(c if isinstance(c, bytes) else str(c).encode("utf-8") for c in chunks)
        payload: Any = json.loads(body.decode("utf-8")) if body else None
        if policy is None:
            safe, level = ai_context.redact_for_ai(payload)
        else:
            # Render with the exact captured policy, not a separately
            # refreshed setting that might temporarily differ.
            safe, level = ai_context.redact_for_ai(payload, detail=policy.detail)
    except Exception:
        return JSONResponse(
            {"detail": "OpenWorkGraph could not prepare this AI context safely."},
            status_code=500,
            headers={ai_context.DETAIL_HEADER: ai_context.DETAIL_REDACTED},
        )
    headers = {
        k: v for k, v in response.headers.items()
        if k.lower() not in {"content-length", "content-type"}
    }
    headers[ai_context.DETAIL_HEADER] = level
    prepared = JSONResponse(safe, status_code=response.status_code, headers=headers)
    if policy is not None:
        try:
            current = overview_policy.read_overview_policy(client)
            if not overview_policy.matches(current, policy.marker) or level != policy.detail["detail_level"]:
                return _overview_rejected()
        except Exception:
            return _overview_rejected()
        prepared.headers[overview_policy.HEADER] = policy.marker
        prepared.headers["Cache-Control"] = "no-store"
    return prepared


def get_ai_context() -> JSONResponse:
    return JSONResponse(
        {**ai_context.effective_detail(), "lexicon": lexicon_stats()},
        headers={"Cache-Control": "no-store"},
    )


async def update_ai_context(request: Request) -> Response:
    if _is_ai_request(request):
        return JSONResponse(
            {"detail": "AI context settings can only be changed in the OpenWorkGraph dashboard."},
            status_code=403,
        )
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"detail": "invalid request"}, status_code=400)
    payload = payload if isinstance(payload, dict) else {}
    detail = payload.get("detail")
    if detail is not None:
        detail = str(detail).strip().lower()
        if detail not in ai_context.DETAILS:
            return JSONResponse({"detail": "detail must be 'redacted' or 'full'"}, status_code=400)
        if detail == ai_context.DETAIL_FULL and ai_context.organization_lock():
            return JSONResponse(
                {"detail": "Your organization requires Redacted AI context.", "locked_by_organization": True},
                status_code=409,
            )
    lists = {}
    for key in ("never_redact", "always_redact"):
        if key in payload:
            value = payload[key]
            if isinstance(value, str):
                value = [line for line in value.splitlines()]
            if not isinstance(value, list):
                return JSONResponse({"detail": f"{key} must be a list"}, status_code=400)
            lists[key] = [str(item) for item in value]
    from shared.config_file import ConfigFileUnreadable

    try:
        result = ai_context.save_user_settings(detail=detail, **lists)
    except ConfigFileUnreadable as exc:
        return JSONResponse({"detail": str(exc)}, status_code=409, headers={"Cache-Control": "no-store"})
    return JSONResponse({**result, "lexicon": lexicon_stats()}, headers={"Cache-Control": "no-store"})


router = APIRouter()
router.add_api_route("/v1/ai-context", get_ai_context, methods=["GET"])
router.add_api_route("/v1/ai-context", update_ai_context, methods=["POST"])


def install_ai_context(app, authenticate) -> None:
    """Install the mandatory AI boundary last, exactly once per application."""
    if getattr(app.state, "owg_ai_context_installed", False):
        return
    from .core_module_registry import AI_CONTEXT_MODULES, include_core_routers

    include_core_routers(app, AI_CONTEXT_MODULES, (("ai-context-settings", router),))

    async def middleware(request: Request, call_next):
        return await _ai_context_middleware(request, call_next, authenticate=authenticate)

    app.middleware("http")(middleware)
    app.state.owg_ai_context_installed = True


def _install() -> None:
    """Legacy explicit installation entry point."""
    from .secure_app import app, _api_authenticated as authenticate
    install_ai_context(app, authenticate)


def __getattr__(name):
    if name == "app":
        from .secure_app import app
        return app
    raise AttributeError(name)
