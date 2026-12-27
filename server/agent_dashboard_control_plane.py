from __future__ import annotations

"""Dashboard control plane for opt-in native agent observation and connections."""

import shlex
import sys
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from adapters.claude_code_hook import settings_fragment as claude_hook_settings
from adapters.claude_code_otel import env_settings as claude_otel_env
from adapters.codex_config import config_snippet
from server import agent_config_writer as writer
from server.agent_auth import ensure_agent_ingest_token
from server.ai_setup import get_ai_setup, post_ai_setup
from server.main import ROOT
from server.secure_app import app


DASHBOARD_SCRIPT = ROOT / "dashboard" / "agent_control_plane.js"
OBSERVABILITY_SCRIPT = ROOT / "dashboard" / "agent_observability_v090.js"
CONNECTIONS_SCRIPT = ROOT / "dashboard" / "connections.js"
LOCAL_AI_SETUP_SCRIPT = ROOT / "dashboard" / "local_ai_setup.js"
_SCRIPT_MARKER = '<script src="/agent-control-plane.js"></script>'
_OBSERVABILITY_MARKER = '<script src="/agent-observability-v090.js"></script>'
_CONNECTIONS_MARKER = '<script src="/connections.js"></script>'
_LOCAL_AI_SETUP_MARKER = '<script src="/local-ai-setup.js"></script>'


def _base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _claude_env(request: Request) -> dict[str, str]:
    return claude_otel_env(token=ensure_agent_ingest_token(), base_url=_base_url(request))


def _claude_settings(request: Request) -> dict[str, Any]:
    settings = dict(claude_hook_settings())
    settings["env"] = _claude_env(request)
    return settings


def agent_setup_payload(request: Request) -> dict[str, Any]:
    from .agent_observe_presets import manual_setup_material

    base_url = _base_url(request)
    token = ensure_agent_ingest_token()
    otel_endpoint = f"{base_url}/agent-ingest/v1/otel"
    event_endpoint = f"{base_url}/agent-ingest/v1/events"
    posix_otel = "\n".join([
        f'export OTEL_EXPORTER_OTLP_TRACES_ENDPOINT="{otel_endpoint}"',
        'export OTEL_EXPORTER_OTLP_TRACES_PROTOCOL="http/json"',
        f'export OTEL_EXPORTER_OTLP_TRACES_HEADERS="Authorization=Bearer {token}"',
    ])
    powershell_otel = "\n".join([
        f'$env:OTEL_EXPORTER_OTLP_TRACES_ENDPOINT="{otel_endpoint}"',
        '$env:OTEL_EXPORTER_OTLP_TRACES_PROTOCOL="http/json"',
        f'$env:OTEL_EXPORTER_OTLP_TRACES_HEADERS="Authorization=Bearer {token}"',
    ])
    return {
        "observer_api": base_url,
        "credential_scope": "agent_ingest_write_only",
        "connection_status_basis": "telemetry_observed_not_configuration_presence",
        "privacy": {
            "prompts_collected": False,
            "model_responses_collected": False,
            "chain_of_thought_collected": False,
            "tool_arguments_collected": False,
            "tool_results_collected": False,
            "transcript_paths_collected": False,
            "arbitrary_otel_attributes_collected": False,
        },
        "integrations": {
            "claude_code": {
                "label": "Claude Code",
                "method": "native_hooks_plus_otel_logs",
                "command": f"cd {shlex.quote(str(ROOT))} && {shlex.quote(sys.executable)} -m adapters.claude_code_hook --print-settings",
                "one_click": True,
                "settings": _claude_settings(request),
                "otel_endpoint": f"{base_url}/agent-ingest/v1/claude-otel",
                "telemetry_depth": "rich_structural",
                "events": [
                    "SessionStart", "SessionEnd", "UserPromptSubmit", "Stop", "PostToolUse", "PostToolUseFailure",
                    "PermissionRequest", "PermissionDenied", "SubagentStart", "SubagentStop",
                    "StopFailure", "claude_code.user_prompt", "claude_code.api_request",
                    "claude_code.api_error", "claude_code.api_refusal", "claude_code.tool_result",
                    "claude_code.tool_decision", "claude_code.api_retries_exhausted",
                    "claude_code.subagent_completed",
                ],
                "instructions": "Use the Observe switch under Connections to add OpenWorkGraph's hooks and logs-only OpenTelemetry settings to ~/.claude/settings.json. Other settings are preserved, conflicting existing telemetry is never overwritten, and a backup is written.",
                "failure_mode": "fail_open_async",
                "content_logging_enabled": False,
            },
            "codex": {
                "label": "Codex",
                "method": "otel_http_json_logs_and_trace_export",
                "command": f"cd {shlex.quote(str(ROOT))} && {shlex.quote(sys.executable)} -m adapters.codex_config --with-token",
                "one_click": True,
                "config": config_snippet(token=token, base_url=base_url),
                "endpoint": f"{base_url}/agent-ingest/v1/codex-otel",
                "instructions": "Use the Observe switch under Connections to add a managed [otel] block that sends structural Codex log events and traces to the local write-only endpoint. User-prompt, agent-response and guardian-rationale content logging remains disabled.",
                "logs_enabled_by_owg": True,
                "structural_logs_enabled_by_owg": True,
                "content_logging_enabled": False,
                "telemetry_depth": "rich_native_events_plus_trace",
            },
            **manual_setup_material(),
            "openai_agents": {
                "label": "OpenAI Agents SDK",
                "method": "additional_tracing_processor",
                "python": "from adapters.openai_agents import install_openai_agents_processor\n\ninstall_openai_agents_processor()",
                "instructions": "Register OpenWorkGraph as an additional tracing processor in the agent application. Existing SDK tracing remains in place. OWG projects model spans, tools, handoffs, hierarchy, usage when the SDK exposes it, timings and errors without serializing span content.",
                "one_click": False,
                "telemetry_depth": "native_trace",
            },
            "otel": {
                "label": "Generic OpenTelemetry",
                "method": "otel_http_json_trace_export",
                "endpoint": otel_endpoint,
                "posix": posix_otel,
                "powershell": powershell_otel,
                "instructions": "Use the signal-specific traces endpoint exactly as shown. OpenWorkGraph currently accepts OTLP/HTTP JSON here, not protobuf or gRPC. Portable GenAI model/tool spans are supported; provider-specific handoff or approval signals require a native adapter.",
                "telemetry_depth": "portable_genai",
            },
            "custom": {
                "label": "Custom structural agent",
                "method": "openworkgraph_agent_events",
                "endpoint": event_endpoint,
                "authorization": f"Bearer {token}",
                "instructions": "POST the canonical privacy-safe structural event envelope to this write-only endpoint. Do not send prompts, response text, tool arguments/results, or reasoning content.",
            },
        },
        "read_access_granted_to_agent": False,
        "configuration_files_modified": False,
    }


def get_agent_setup(request: Request) -> JSONResponse:
    return JSONResponse(agent_setup_payload(request), headers={"Cache-Control": "no-store"})


_ONE_CLICK = {
    "claude_code": {
        "status": lambda request: writer.claude_status(_claude_env(request)),
        "connect": lambda request: writer.claude_connect(claude_hook_settings, _claude_env(request)),
        "disconnect": lambda request: writer.claude_disconnect(_claude_env(request)),
    },
    "codex": {
        "status": lambda request: writer.codex_status(),
        "connect": lambda request: writer.codex_connect(config_snippet(token=ensure_agent_ingest_token(), base_url=_base_url(request))),
        "disconnect": lambda request: writer.codex_disconnect(),
    },
}


def get_agent_config_status(request: Request) -> JSONResponse:
    status = {kind: ops["status"](request) for kind, ops in _ONE_CLICK.items()}
    return JSONResponse({"integrations": status}, headers={"Cache-Control": "no-store"})


async def change_agent_config(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"detail": "invalid request"}, status_code=400)
    kind = str((payload or {}).get("agent") or "")
    action = str((payload or {}).get("action") or "")
    ops = _ONE_CLICK.get(kind)
    if ops is None or action not in {"connect", "disconnect"}:
        return JSONResponse({"detail": "unsupported agent or action"}, status_code=400)
    try:
        result = ops[action](request)
    except writer.ConfigConflict as exc:
        return JSONResponse({"detail": str(exc), "manual_setup_required": True}, status_code=409)
    except OSError:
        return JSONResponse({"detail": "Could not write the agent configuration file.", "manual_setup_required": True}, status_code=500)
    return JSONResponse({"agent": kind, **result}, headers={"Cache-Control": "no-store"})


def get_connections() -> JSONResponse:
    from server.connections import list_connections
    return JSONResponse(list_connections(), headers={"Cache-Control": "no-store"})


async def check_local_model(request: Request) -> JSONResponse:
    """Only the dashboard may inspect local catalogs or request a fixed probe."""
    from starlette.concurrency import run_in_threadpool
    from shared.ai_implementation_local_model import _decode
    from shared.local_model_readiness import check
    from server.secure_app import _dashboard_authenticated

    if not _dashboard_authenticated(request):
        return JSONResponse({"detail": "Dashboard session required"}, status_code=403)
    try:
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 1024:
                raise ValueError
            body.extend(chunk)
        payload = _decode(bytes(body))
        if not isinstance(payload, dict) or set(payload) - {"port"} not in (
                {"runtime"}, {"runtime", "model", "confirm_synthetic_probe"}):
            raise ValueError
        if "model" in payload and payload["confirm_synthetic_probe"] is not True:
            raise ValueError
        # A server on a non-default port is still checked on IPv4 loopback only.
        if "port" in payload and not (type(payload["port"]) is int and 1 <= payload["port"] <= 65535):
            raise ValueError
        result = await run_in_threadpool(check, timeout=30 if "model" in payload else 3, **payload)
    except (ValueError, RecursionError):
        return JSONResponse({"detail": "Invalid local model request"}, status_code=400)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


async def _bounded_json(request: Request, limit: int = 1024) -> Any:
    from shared.ai_implementation_local_model import _decode

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise ValueError
        body.extend(chunk)
    return _decode(bytes(body)) if body else {}


def _valid_port(value: Any) -> bool:
    return type(value) is int and 1 <= value <= 65535


def _local_ai_reply(payload: dict[str, Any], status_code: int = 200) -> JSONResponse:
    from server.ai_access import ai_access_enabled
    from server import local_ai_setup

    # Setup never changes AI access; report it so the dashboard can say so.
    payload.update(ai_access_enabled=ai_access_enabled(), ai_access_changed=False,
                   saved=local_ai_setup.saved_config(), recommended_model=local_ai_setup.RECOMMENDED_MODEL,
                   recommended_model_size=local_ai_setup.RECOMMENDED_MODEL_SIZE)
    return JSONResponse(payload, status_code=status_code, headers={"Cache-Control": "no-store"})


async def get_local_ai_setup(request: Request) -> JSONResponse:
    """Detect the local runtime and report the current setup job (dashboard only)."""
    from starlette.concurrency import run_in_threadpool
    from server import local_ai_setup
    from server.secure_app import _dashboard_authenticated

    if not _dashboard_authenticated(request):
        return JSONResponse({"detail": "Dashboard session required"}, status_code=403)
    runtime = request.query_params.get("runtime") or "ollama"
    raw_port = request.query_params.get("port")
    if runtime not in local_ai_setup.PORTS or set(request.query_params) - {"runtime", "port", "detect"}:
        return JSONResponse({"detail": "Invalid local AI request"}, status_code=400)
    port = None
    if raw_port is not None:
        if not raw_port.isdigit() or not _valid_port(int(raw_port)):
            return JSONResponse({"detail": "Invalid local AI request"}, status_code=400)
        port = int(raw_port)
    payload: dict[str, Any] = {"job": local_ai_setup.current()}
    if request.query_params.get("detect") != "0":
        payload["detected"] = await run_in_threadpool(local_ai_setup.detect, runtime, port)
    return _local_ai_reply(payload)


async def start_local_ai_setup(request: Request) -> JSONResponse:
    """Start setup after the person confirmed it in the dashboard."""
    from server import local_ai_setup
    from server.secure_app import _dashboard_authenticated

    if not _dashboard_authenticated(request):
        return JSONResponse({"detail": "Dashboard session required"}, status_code=403)
    try:
        payload = await _bounded_json(request)
        allowed = {"runtime", "port", "model", "confirm", "install_command"}
        if (not isinstance(payload, dict) or set(payload) - allowed
                or not {"runtime", "model", "confirm"} <= set(payload) or payload["confirm"] is not True):
            raise ValueError
        if "port" in payload and not _valid_port(payload["port"]):
            raise ValueError
        command = payload.get("install_command")
        if command is not None and not isinstance(command, str):
            raise ValueError
        job = local_ai_setup.start(runtime=payload["runtime"], port=payload.get("port"),
                                   model=payload["model"], install_command=command)
    except local_ai_setup.SetupBusy:
        return _local_ai_reply({"detail": "Setup is already running", "job": local_ai_setup.current()}, 409)
    except (ValueError, TypeError, RecursionError):
        return JSONResponse({"detail": "Invalid local AI request"}, status_code=400)
    return _local_ai_reply({"job": job}, 202)


async def cancel_local_ai_setup(request: Request) -> JSONResponse:
    from server import local_ai_setup
    from server.secure_app import _dashboard_authenticated

    if not _dashboard_authenticated(request):
        return JSONResponse({"detail": "Dashboard session required"}, status_code=403)
    return _local_ai_reply({"job": local_ai_setup.cancel()})


async def change_connection(request: Request) -> JSONResponse:
    from server import connections
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"detail": "invalid request"}, status_code=400)
    payload = payload if isinstance(payload, dict) else {}
    kind = str(payload.get("kind") or "both")
    kinds = connections.KINDS if kind == "both" else (kind,)
    try:
        result = connections.change(str(payload.get("client") or ""), str(payload.get("action") or ""), kinds)
    except KeyError:
        return JSONResponse({"detail": "unknown client"}, status_code=400)
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)
    except writer.ConfigConflict as exc:
        return JSONResponse({"detail": str(exc), "manual_setup_required": True}, status_code=409)
    except OSError:
        return JSONResponse({"detail": "Could not write the client configuration file.", "manual_setup_required": True}, status_code=500)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


def local_ai_setup_script() -> Response:
    return Response(LOCAL_AI_SETUP_SCRIPT.read_text(encoding="utf-8"), media_type="application/javascript")


def agent_control_plane_script() -> Response:
    return Response(DASHBOARD_SCRIPT.read_text(encoding="utf-8"), media_type="application/javascript")


def agent_observability_script() -> Response:
    return Response(OBSERVABILITY_SCRIPT.read_text(encoding="utf-8"), media_type="application/javascript")


def connections_script() -> Response:
    return Response(CONNECTIONS_SCRIPT.read_text(encoding="utf-8"), media_type="application/javascript")


async def _inject_agent_control_plane(request: Request, call_next):
    response = await call_next(request)
    if request.method.upper() != "GET" or request.url.path != "/" or response.status_code != 200:
        return response
    if "text/html" not in str(response.headers.get("content-type") or ""):
        return response
    try:
        if hasattr(response, "body_iterator"):
            chunks = [chunk async for chunk in response.body_iterator]
            body = b"".join(chunk if isinstance(chunk, bytes) else str(chunk).encode("utf-8") for chunk in chunks)
        else:
            body = bytes(getattr(response, "body", b""))
        text = body.decode("utf-8")
    except Exception:
        return response
    if _SCRIPT_MARKER not in text:
        text = text.replace("</body>", _SCRIPT_MARKER + "\n</body>")
    if _OBSERVABILITY_MARKER not in text:
        text = text.replace("</body>", _OBSERVABILITY_MARKER + "\n</body>")
    if _CONNECTIONS_MARKER not in text:
        text = text.replace("</body>", _CONNECTIONS_MARKER + "\n</body>")
    if _LOCAL_AI_SETUP_MARKER not in text:
        text = text.replace("</body>", _LOCAL_AI_SETUP_MARKER + "\n</body>")
    headers = dict(response.headers)
    headers.pop("content-length", None)
    return HTMLResponse(text, status_code=response.status_code, headers=headers)


def _install() -> None:
    app.add_api_route("/v1/agent-setup", get_agent_setup, methods=["GET"])
    app.add_api_route("/v1/agent-config", get_agent_config_status, methods=["GET"])
    app.add_api_route("/v1/agent-config", change_agent_config, methods=["POST"])
    app.add_api_route("/agent-control-plane.js", agent_control_plane_script, methods=["GET"])
    app.add_api_route("/agent-observability-v090.js", agent_observability_script, methods=["GET"])
    app.add_api_route("/v1/connections/local-model", check_local_model, methods=["POST"])
    app.add_api_route("/v1/local-ai/setup", get_local_ai_setup, methods=["GET"])
    app.add_api_route("/v1/local-ai/setup", start_local_ai_setup, methods=["POST"])
    app.add_api_route("/v1/local-ai/setup/cancel", cancel_local_ai_setup, methods=["POST"])
    app.add_api_route("/local-ai-setup.js", local_ai_setup_script, methods=["GET"])
    app.add_api_route("/v1/ai-setup", get_ai_setup, methods=["GET"])
    app.add_api_route("/v1/ai-setup", post_ai_setup, methods=["POST"])
    app.add_api_route("/v1/connections", get_connections, methods=["GET"])
    app.add_api_route("/v1/connections", change_connection, methods=["POST"])
    app.add_api_route("/connections.js", connections_script, methods=["GET"])
    app.middleware("http")(_inject_agent_control_plane)


if not getattr(app.state, "owg_agent_dashboard_control_plane_installed", False):
    _install()
    app.state.owg_agent_dashboard_control_plane_installed = True


__all__ = ["agent_setup_payload"]
