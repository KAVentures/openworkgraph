from __future__ import annotations

"""Central saved-history permission guard for MCP transports.

Local retention and AI disclosure are independent. The guard wraps the existing
secure local API transport so old and new MCP tools cannot bypass a user's saved-
history choice merely because a particular endpoint predates History settings.
"""

from datetime import datetime
from functools import wraps
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError
from shared.time_utils import normalize_optional_timestamp

from shared.time_utils import complete_query_bound

_FULL_HISTORY_PATHS = {
    "/v1/events",
    "/v1/context-events",
    "/v1/operational-events",
}
_RANGELESS_HISTORICAL_PREFIXES = (
    "/v1/procedural-memory",
    "/v1/run-memory",
    "/v1/playbooks/local",
    "/v1/playbooks/export",
    "/v1/task-context",
)
_SESSION_PREFIXES = (
    "/v1/sessions/",
    "/v1/context-sessions/",
    "/v1/operational-sessions/",
)
_SCOPE_PATHS = {
    "/v1/tasks",
    "/v1/summary",
    "/v1/operational-summary",
    "/v1/semantic-activity",
    "/v1/operational-semantic-activity",
    "/v1/work-profile",
    "/v1/patterns",
}


def _parse(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return parsed
    except Exception:
        return None


def _iso_max(left: str | None, right: str | None) -> str | None:
    a, b = _parse(left), _parse(right)
    if a is None:
        return right
    if b is None:
        return left
    return (a if a >= b else b).isoformat()


def _iso_min(left: str | None, right: str | None) -> str | None:
    a, b = _parse(left), _parse(right)
    if a is None:
        return right
    if b is None:
        return left
    return (a if a <= b else b).isoformat()


def install_history_guard(runtime_module: Any) -> None:
    if getattr(runtime_module, "_owg_history_guard_installed", False):
        return
    original_get = runtime_module.secure_get

    def access() -> dict[str, Any]:
        try:
            payload = original_get("/v1/history/ai-access")
            value = payload.get("access") if isinstance(payload, dict) else None
            return dict(value) if isinstance(value, dict) else {"mode": "off"}
        except Exception:
            return {"mode": "off"}

    def current_start() -> str | None:
        try:
            status = original_get("/v1/capture/status")
            return str(status.get("run_started_at") or "") or None
        except Exception:
            return None

    def require_all_saved(path: str) -> None:
        if str(access().get("mode") or "off") != "all_saved":
            raise ToolError(
                "Saved-history AI access does not cover this aggregate. In OpenWorkGraph History, grant "
                "All saved history, or use list_history/get_workflow_trace/get_agent_runs with an allowed date range."
            )

    def bounded_range(
        params: dict[str, Any], *, use_current_when_off: bool, strict_history: bool = False,
    ) -> dict[str, Any]:
        result = dict(params)
        for key in ("since", "until"):
            if result.get(key):
                # Before any comparison: a zone-less bound cannot be compared with a grant.
                result[key] = complete_query_bound(str(result[key]), end=key == "until")
                if _parse(result[key]) is None:
                    raise ToolError(f"{key} must be a date such as 2026-12-18 or a date with a time "
                                    "such as 2026-12-18T14:30:00Z. A time of day alone, or a title, is not a date. For a day, "
                                    "send it in words as both since and until, such as 'Wednesday'. To find what "
                                    "happened around a title, call get_goal_context with the whole question and "
                                    "no dates.")
        if result.get("since") and result.get("until") and _parse(result["since"]) > _parse(result["until"]):
            raise ToolError("since is later than until, so nothing can match. Swap them or correct the dates.")
        lease = access()
        mode = str(lease.get("mode") or "off")
        if mode == "all_saved":
            return result
        if strict_history:
            if mode not in {"off", "selected_range", "all_saved"}:
                raise ValueError("unrecognized saved-history mode")
            if mode == "selected_range":
                start = normalize_optional_timestamp(lease.get("since"))
                end = normalize_optional_timestamp(lease.get("until"))
                if not start or not end or start >= end:
                    raise ValueError("invalid selected history grant")
                lease = {**lease, "since": start, "until": end}
        if mode == "selected_range":
            result["since"] = _iso_max(str(result.get("since") or "") or None, str(lease.get("since") or "") or None)
            result["until"] = _iso_min(str(result.get("until") or "") or None, str(lease.get("until") or "") or None)
            start, end = _parse(result.get("since")), _parse(result.get("until"))
            if start is not None and end is not None and end <= start:
                raise ToolError("The requested history range is outside the saved-history range you allowed.")
            return result
        if not use_current_when_off:
            raise ToolError("Saved-history AI access is OFF. Tell the person, then call ask_to_learn_how_i_work if it is listed, "
                            "or ask them to allow it in OpenWorkGraph History.")
        start = current_start()
        if not start:
            raise ToolError("OpenWorkGraph could not establish the current recording boundary; saved-history access remains off.")
        if strict_history:
            start = normalize_optional_timestamp(start)
            if not start:
                raise ValueError("invalid current recording boundary")
        result["since"] = _iso_max(str(result.get("since") or "") or None, start)
        return result

    def guarded_query(
        path: str, params: dict[str, Any] | None = None, *, strict_history: bool = False,
    ) -> dict[str, Any]:
        route = str(path or "")
        query = dict(params or {})

        if route == "/v1/history":
            query = bounded_range(query, use_current_when_off=False)
        elif route == "/v1/workflow-trace":
            # Cursor state must never restore dates from a broader prior grant.
            query = bounded_range(query, use_current_when_off=True)
        elif route == "/v1/agent-execution-traces":
            query = bounded_range(query, use_current_when_off=True)
        elif route in {"/v1/record-graph", "/v1/case-context", "/v1/record-graph/operation-receipt"}:
            # Record and case context evidence share the same saved-history bound.
            query = bounded_range(query, use_current_when_off=True)
        elif route.startswith("/v1/workflow-evidence"):
            # Skill/procedure evidence may use the current run without saved-history
            # access. Older evidence is bounded to exactly the range the person
            # granted, including derived-family discovery.
            query = bounded_range(query, use_current_when_off=True, strict_history=strict_history)
        elif route in _SCOPE_PATHS:
            scope = str(query.get("scope") or "current")
            if scope != "current":
                require_all_saved(route)
        elif route in _FULL_HISTORY_PATHS or route.startswith(_RANGELESS_HISTORICAL_PREFIXES) or route.startswith(_SESSION_PREFIXES):
            require_all_saved(route)

        return query

    def guarded_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        query = guarded_query(path, params)
        return original_get(path, query if query else None)

    # Response-level privacy metadata does not exempt proposal reads from
    # the existing saved-history permission boundary.
    original_proposal_get = getattr(runtime_module, "secure_get_proposal", None)
    original_proposal_release = getattr(runtime_module, "authorize_proposal_release", None)
    if original_proposal_get is not None and original_proposal_release is not None:
        def proposal_query(params: dict[str, Any] | None) -> dict[str, Any]:
            try:
                query = guarded_query("/v1/workflow-evidence", params, strict_history=True)
                for key in ("since", "until"):
                    if key in query:
                        normalized = normalize_optional_timestamp(query[key])
                        if normalized is None:
                            query.pop(key)
                        else:
                            query[key] = normalized
                if query.get("since") and query.get("until") and query["since"] >= query["until"]:
                    raise ValueError("invalid effective interval")
                return query
            except (TypeError, ValueError, OverflowError):
                raise ToolError("Invalid saved-history boundary; refresh access and prepare again.") from None

        @wraps(original_proposal_get)
        def guarded_proposal_get(path: str, params: dict[str, Any] | None = None):
            query = proposal_query(params) if path == "/v1/workflow-evidence" else guarded_query(path, params)
            return original_proposal_get(path, query if query else None)

        @wraps(original_proposal_release)
        def guarded_proposal_release(tool_name: str, level: str, marker: str, effective_params: dict[str, Any]):
            original_proposal_release(tool_name, level, marker, effective_params)
            # If the lease expires or narrows while evidence is being prepared,
            # do not release an earlier, more permissive result.
            current = proposal_query(effective_params)
            if any(current.get(key) != normalize_optional_timestamp(effective_params.get(key))
                   for key in ("since", "until")):
                raise ToolError("Saved-history AI access changed during proposal read; prepare again.")

        # As functools.wraps does, so the transport beneath the guard can be tested by itself.
        guarded_proposal_get.__wrapped__ = original_proposal_get
        guarded_proposal_release.__wrapped__ = original_proposal_release
        runtime_module.secure_get_proposal = guarded_proposal_get
        runtime_module.authorize_proposal_release = guarded_proposal_release

    runtime_module.secure_get = guarded_get
    # Legacy tools call the transport through mcp_server.main's injected hook.
    if hasattr(runtime_module, "core"):
        runtime_module.core._get = guarded_get
    runtime_module._owg_history_guard_installed = True


__all__ = ["install_history_guard"]
