from __future__ import annotations

"""HTTP wiring for AI context detail (see server.ai_context).

* Middleware: requests marked ``X-OpenWorkGraph-Context: ai`` (the MCP server)
  get their whole JSON response transformed once according to the effective
  detail level, and a ``X-OpenWorkGraph-Detail-Level`` response header. It
  fails closed: a response that cannot be parsed is not passed through raw.
* ``GET/POST /v1/ai-context``: the dashboard setting. AI-context requests may
  read it but never change it, so a connected app cannot widen its own access.
"""

import json
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from . import ai_context
from .contextual_redaction import lexicon_stats
from .contextual_redaction_extensions import install as install_redaction_extensions
from . import overview_policy


# Add conservative edge-case coverage without changing the canonical evidence
# store or the core detector's existing contract.
install_redaction_extensions(ai_context)


def _is_ai_request(request: Request) -> bool:
    return str(request.headers.get(ai_context.AI_CONTEXT_HEADER) or "").strip().lower() == "ai"


def _overview_rejected() -> JSONResponse:
    return JSONResponse(
        {"detail": "OpenWorkGraph overview policy changed or could not be confirmed."},
        status_code=403, headers={"Cache-Control": "no-store"},
    )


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
    result = ai_context.save_user_settings(detail=detail, **lists)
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
