from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from .agent_execution_traces import agent_execution_traces
from .agent_observability import enrich_agent_execution_payload
from .agent_read_auth import agent_read_authorized
from .agent_tool_labels import readable_tool_name
from .ai_history_window import AIHistoryWindow
from .procedural_memory import load_recent_evidence

router = APIRouter()


def _require_agent_report_read(request: Request) -> None:
    if not agent_read_authorized(request.headers.get("authorization")):
        raise HTTPException(status_code=401, detail="API or dashboard authentication required")


def _row_framework(row: dict[str, Any]) -> str:
    if str(row.get("source") or "") != "agent": return ""
    meta = row.get("metadata")
    if meta is None and row.get("metadata_json"):
        try: meta = json.loads(row["metadata_json"])
        except (TypeError, ValueError): return ""
    agent = meta.get("agent") if isinstance(meta, dict) else None
    return str((agent or {}).get("framework") or "") if isinstance(agent, dict) else ""


def _parse(value: Any) -> datetime | None:
    try: return datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except Exception: return None


def _sanitize_tool_names(payload: dict[str, Any]) -> dict[str, Any]:
    executions = payload.get("executions") if isinstance(payload, dict) else None
    if not isinstance(executions, list): return payload
    for execution in executions:
        if not isinstance(execution, dict): continue
        events = execution.get("events")
        if not isinstance(events, list): continue
        for event in events:
            if not isinstance(event, dict): continue
            tool = event.get("tool")
            if isinstance(tool, dict) and tool.get("name"):
                tool["name"] = readable_tool_name(tool.get("name"))
    return payload


@router.get("/v1/agent-execution-traces")
def get_agent_execution_traces(
    request: Request,
    family_key: str = "",
    execution_id: str = "",
    since: str | None = None,
    until: str | None = None,
    evidence_limit: int = 25_000,
    limit: int = 20,
    max_events_per_execution: int = 100,
    hide_disconnected: bool = False,
) -> dict[str, Any]:
    """Return privacy-safe ordered structural traces for observed agent runs."""
    _require_agent_report_read(request)
    if since and _parse(since) is None: raise HTTPException(status_code=422, detail="invalid since")
    end = _parse(until) if until else None
    if until and end is None: raise HTTPException(status_code=422, detail="invalid until")
    fence = AIHistoryWindow(request, since, until)
    since, until = fence.since, fence.until
    hidden: set[str] = set()
    try:
        source_limit = max(1, min(int(evidence_limit), 100_000))
        raw = load_recent_evidence(
            limit=source_limit,
            since=since, until=until, agent_only=True,
        )
        source_limit_reached = len(raw) >= source_limit
        # Fetch human focus/away spans independently so unrelated desktop rows
        # cannot consume the agent evidence budget. Both reads use the same
        # live history fence; only aggregated categories leave the projector.
        human_raw: list[dict[str, Any]] = []
        human_window: dict[str, Any] | None = None
        from shared.time_utils import trace_instant_microseconds
        instants = [value for row in raw
                    if (value := trace_instant_microseconds(row.get("observed_at"))) is not None]
        human_limit = min(source_limit, 10_000)
        if instants:
            epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
            first = epoch + timedelta(microseconds=min(instants))
            last = epoch + timedelta(microseconds=max(instants))
            start = (first - timedelta(days=1)).isoformat() if first.year > 1 else first.isoformat()
            end_at = (last + timedelta(hours=2)).isoformat() if last.year < 9999 else last.isoformat()
            if since and trace_instant_microseconds(since) > trace_instant_microseconds(start):
                start = since
            if until and trace_instant_microseconds(until) < trace_instant_microseconds(end_at):
                end_at = until
            if trace_instant_microseconds(start) < trace_instant_microseconds(end_at):
                human_raw = load_recent_evidence(limit=human_limit, since=start, until=end_at,
                                                 human_spans_only=True)
                human_window = {"since": start, "until": end_at,
                                "time_bounds": "start_inclusive_end_exclusive"}
        if hide_disconnected:
            from .connections import hidden_frameworks
            switched_off = hidden_frameworks()
            # Report only frameworks whose runs were actually hidden, not every
            # connector that happens to be off or never installed.
            hidden = {fw for fw in switched_off if any(_row_framework(row) == fw for row in raw)}
            if hidden: raw = [row for row in raw if _row_framework(row) not in hidden]
        payload = agent_execution_traces(raw + human_raw, family_key=family_key, execution_id=execution_id, limit=limit, max_events_per_execution=max_events_per_execution)
        payload = enrich_agent_execution_payload(payload, raw)
        payload = _sanitize_tool_names(payload)
    except (TypeError, ValueError, OverflowError) as exc:
        if str(exc) == "ambiguous execution ID; narrow the evidence window":
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise HTTPException(status_code=422, detail="invalid agent-execution-trace query") from exc
    fence.check()
    return {
        **payload,
        "evidence_rows_considered": len(raw),
        "source_event_limit": source_limit,
        "source_limit_reached": source_limit_reached,
        "source_limit_reached_means": "additional in-window evidence may have been omitted" if source_limit_reached else None,
        "human_context_evidence_rows_considered": len(human_raw),
        "human_context_source_event_limit": human_limit,
        "human_context_source_limit_reached": len(human_raw) >= human_limit if human_window else None,
        "human_context_lookup_status": "available" if human_window else "no_valid_permitted_window",
        "human_context_evidence_window": human_window,
        "human_spans_beginning_before_window_may_be_omitted": True,
        "since": since,
        "until": until,
        "hidden_frameworks": sorted(hidden),
        "evidence_is_canonical": True,
        "read_only": True,
        "writes_performed": False,
    }


@router.get("/v1/browser-ai-runs")
def get_local_browser_ai_runs(
    request: Request,
    execution_id: str = "",
    limit: int = 20,
    evidence_limit: int = 25000,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, Any]:
    """Read-only local Web AI runs + opaque same-tab conversation references.

    The browser lifecycle must never assert a verified successful task. This
    view uses the same saved-history grant as native agent runs.
    """
    _require_agent_report_read(request)
    if str(request.headers.get("X-OpenWorkGraph-Context") or "").strip().lower() != "ai":
        raise HTTPException(status_code=403, detail="AI-context access required")
    from copy import deepcopy
    from shared.history_policy import active_ai_history_access, history_generation
    from .ai_access import ai_access_enabled
    from .db import connect
    from .local_browser_ai_runs import local_web_ai_runs
    from .mcp_trace import _current_recording_boundary

    lease = deepcopy(active_ai_history_access())
    generation = history_generation()
    try:
        current_start, marker = _current_recording_boundary()
    except ValueError:
        current_start, marker = None, None
    try:
        with connect() as conn:
            result = local_web_ai_runs(
                conn,
                lease=lease,
                run_started_at=current_start,
                limit=limit, evidence_limit=evidence_limit, execution_id=execution_id,
                since=since, until=until,
            )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="invalid browser agent-run query") from exc
    if not ai_access_enabled() or active_ai_history_access() != lease or history_generation() != generation:
        raise HTTPException(status_code=403, detail="Saved-history access changed during the read")
    if marker is not None:
        try:
            unchanged = _current_recording_boundary()[1] == marker
        except ValueError:
            unchanged = False
        if not unchanged:
            raise HTTPException(status_code=403, detail="Recording boundary changed during the read")
    return result
