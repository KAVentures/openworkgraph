"""Synthetic readiness probe for an explicitly selected local model endpoint.

Sends one fixed, evidence-free chat request to IPv4 loopback. No model download,
installation, MCP tool dispatch, evidence access or fallback.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import shutil
import sys

from . import ai_implementation_local_model as adapter
from . import local_ai_config

SYSTEM = "Return only the JSON object {\"owg_probe\":\"ready\"}. Do not call tools."
USER = "Synthetic OpenWorkGraph compatibility check. No real work data."


def probe(*, model: str, port: int = 11434, timeout: int = 30,
          confirm_synthetic_probe: bool = False, runtime: str | None = None) -> dict:
    adapter._check(confirm_synthetic_probe is True, "explicit synthetic probe confirmation required")
    adapter._check(isinstance(model, str) and adapter.MODEL.fullmatch(model), "invalid model identifier")
    adapter._bounded_integer(port, 1, 65535, "port")
    adapter._bounded_integer(timeout, 1, 300, "timeout")
    payload = {"model": model, "messages": [
        {"role": "system", "content": SYSTEM}, {"role": "user", "content": USER}],
        "temperature": 0, "max_tokens": 128, "stream": False}
    # Ollama defaults to thinking for Qwen3. Keep the bounded synthetic
    # completion for the JSON answer without increasing the token budget.
    if runtime == "ollama":
        payload["reasoning_effort"] = "none"
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    reply, elapsed_ms, response_bytes = adapter._post_completion(raw, port=port, timeout=timeout)
    adapter._check(isinstance(reply, dict) and reply.get("model") == model, "model identity mismatch")
    choices = reply.get("choices")
    adapter._check(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict),
                   "expected one completion")
    choice = choices[0]
    adapter._check(choice.get("finish_reason") == "stop", "incomplete synthetic response")
    message = choice.get("message")
    adapter._check(isinstance(message, dict) and message.get("role") == "assistant"
                   and not message.get("tool_calls") and not message.get("function_call")
                   and not message.get("refusal"), "unexpected action or refusal")
    content = message.get("content")
    adapter._check(isinstance(content, str), "expected JSON text")
    adapter._check(adapter._decode(content) == {"owg_probe": "ready"}, "synthetic response mismatch")
    return {"format": "owg.local-model-readiness.v1", "status": "synthetic_completion_passed",
            "model": model, "port": port, "elapsed_ms": elapsed_ms, "response_bytes": response_bytes,
            "usage": adapter._usage(reply), "captured_evidence_sent": False,
            "inference_location_verified": False, "model_identity_independently_verified": False,
            "mcp_tool_calling_verified": False, "workflow_quality_verified": False,
            "execution_authorized": False}


def discover(*, port: int, timeout: int) -> list[str]:
    """Read only model IDs. A catalog never establishes inference readiness."""
    adapter._bounded_integer(port, 1, 65535, "port")
    adapter._bounded_integer(timeout, 1, 300, "timeout")
    reply, _, _ = adapter._local_request(None, port=port, timeout=timeout)
    items = reply.get("data") if isinstance(reply, dict) else None
    if items is None and isinstance(reply, dict) and reply.get("object") == "list":
        # Ollama before v0.40.25 encodes an empty model list as null.
        items = []
    adapter._check(isinstance(items, list) and len(items) <= 1024, "invalid catalog")
    models = set()
    for item in items:
        model = item.get("id") if isinstance(item, dict) else None
        if isinstance(model, str) and adapter.MODEL.fullmatch(model):
            models.add(model)
    if items and not models:
        raise ValueError("no compatible model identifiers")
    return sorted(models)


PORTS = {"ollama": 11434, "llama.cpp": 8080}
_COMMANDS = {"ollama": ("ollama",), "llama.cpp": ("llama-server",)}
_LOCALAPPDATA = os.environ.get("LOCALAPPDATA") or ""
_KNOWN_LOCATIONS = {
    "ollama": ("/Applications/Ollama.app", "/usr/local/bin/ollama", "/opt/homebrew/bin/ollama",
               "/usr/bin/ollama", *((os.path.join(_LOCALAPPDATA, "Programs", "Ollama", "ollama.exe"),)
                                    if _LOCALAPPDATA else ())),
    "llama.cpp": ("/usr/local/bin/llama-server", "/opt/homebrew/bin/llama-server", "/usr/bin/llama-server"),
}


def runtime_found(runtime: str) -> bool:
    """Best-effort hint for a server that does not answer; never launches anything.

    The OpenWorkGraph service can have a shorter PATH than the person's shell,
    so False means "not found here", not proof that the runtime is absent.
    """
    return (any(shutil.which(name) for name in _COMMANDS[runtime])
            or any(os.path.exists(path) for path in _KNOWN_LOCATIONS.get(runtime, ())))


def check(*, runtime: str, model: str | None = None, port: int | None = None,
          timeout: int = 30, confirm_synthetic_probe: bool = False) -> dict:
    """Shared catalog and explicit synthetic check for CLI and local dashboard."""
    if not isinstance(runtime, str) or runtime not in PORTS:
        raise ValueError("unsupported runtime")
    if confirm_synthetic_probe is not (model is not None):
        raise ValueError("model selection and confirmation must match")
    if model is not None and (not isinstance(model, str) or not adapter.MODEL.fullmatch(model)):
        raise ValueError("invalid model identifier")
    port = PORTS[runtime] if port is None else port
    result = {"runtime": runtime, "port": port, "captured_evidence_sent": False,
              "access_changed": False, "execution_authorized": False}
    stage = "catalog"
    try:
        models = discover(port=port, timeout=timeout)
        result.update(models=models, status="catalog_available" if models else "no_models")
        if model is not None:
            if model not in models:
                result["status"] = "model_unavailable"
            else:
                stage = "probe"
                result.update(probe(model=model, port=port, timeout=timeout, runtime=runtime,
                                    confirm_synthetic_probe=confirm_synthetic_probe))
    except adapter.EndpointBusy:
        result["status"] = stage + "_loading"
    except TimeoutError:
        result["status"] = stage + "_timeout"
    except (OSError, http.client.HTTPException):
        result["status"] = stage + "_unreachable"
        if stage == "catalog":
            result["runtime_found"] = runtime_found(runtime)
    except (ValueError, RecursionError):
        result["status"] = stage + "_incompatible"
    return result


def setup(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="owg_connect.py local-model",
        description="List compatible loopback model IDs or explicitly test one with synthetic data.")
    parser.add_argument("--runtime", choices=list(PORTS),
                        help="Default: the runtime saved by Connections → Set up local AI")
    parser.add_argument("--port", type=int, help="Override the local server port")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--model", help="Exact ID from the local catalog (default with "
                        "--confirm-synthetic-probe: the saved model)")
    parser.add_argument("--confirm-synthetic-probe", action="store_true")
    args = parser.parse_args(argv)
    # Explicit flags win. Without --runtime, the saved local AI setting supplies
    # the runtime and port, and with --confirm-synthetic-probe also the model.
    saved = local_ai_config.load() if args.runtime is None else None
    if args.runtime is None and saved is None:
        parser.error("--runtime is required (no local AI setting is saved yet)")
    runtime = args.runtime or saved["runtime"]
    port = args.port if args.port is not None else (saved["port"] if saved else None)
    model = args.model if args.model is not None else (
        saved["model"] if saved and args.confirm_synthetic_probe else None)
    if (model is not None) != args.confirm_synthetic_probe:
        parser.error("--model and --confirm-synthetic-probe must be supplied together")
    if model is not None and not adapter.MODEL.fullmatch(model):
        parser.error("invalid model identifier")
    result = check(runtime=runtime, model=model, port=port, timeout=args.timeout,
                   confirm_synthetic_probe=args.confirm_synthetic_probe)
    if saved is not None:
        result["config_source"] = "saved"
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] in {"catalog_available", "synthetic_completion_passed"} else 2


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", choices=list(PORTS))
    parser.add_argument("--model", required=True)
    parser.add_argument("--port", type=int)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--confirm-synthetic-probe", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = probe(model=args.model, runtime=args.runtime, timeout=args.timeout,
                       port=args.port if args.port is not None else PORTS.get(args.runtime, 11434),
                       confirm_synthetic_probe=args.confirm_synthetic_probe)
    except (ValueError, OSError, UnicodeError, RecursionError, http.client.HTTPException):
        print("OWG synthetic readiness probe refused or failed; no captured evidence sent.", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
