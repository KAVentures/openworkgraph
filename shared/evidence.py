from __future__ import annotations

import json
from typing import Any


def is_agent_evidence(event: dict[str, Any]) -> bool:
    """Whether a canonical event is agent telemetry rather than a human action."""
    return (str(event.get("source") or "") == "agent"
            or str(event.get("event_type") or "").startswith(("agent_", "browser_agent_")))


def literal_like_pattern(value: str) -> str:
    """SQL LIKE substring pattern with user wildcard characters escaped."""
    return '%' + value.replace('!', '!!').replace('%', '!%').replace('_', '!_') + '%'


def casefold_evidence(value: str | None) -> str:
    """Apply Unicode case folding to a nullable SQLite text value."""
    return value.casefold() if isinstance(value, str) else ''


def trace_pagination_contract(*, append_watermark: bool = False) -> dict[str, bool]:
    """Describe the time-bounded keyset cursor without promising a DB snapshot."""
    return {
        "observed_time_upper_bound": True,
        "later_appends_excluded_when_cursor_unchanged": append_watermark,
        "database_snapshot": False,
        "late_arrivals_before_cursor_may_be_missed": True,
        "retention_or_access_changes_may_change_results": True,
        "deletions_or_updates_may_change_results": True,
    }


def _metadata(row: dict[str, Any]) -> dict[str, Any]:
    value = row.get("metadata")
    if isinstance(value, dict):
        return dict(value)
    raw = row.get("metadata_json")
    if isinstance(raw, str):
        try:
            decoded = json.loads(raw or "{}")
            return decoded if isinstance(decoded, dict) else {}
        except Exception:
            return {}
    return {}


def _nested_number(meta: dict[str, Any], key: str) -> float | int:
    candidates: list[dict[str, Any]] = [meta]
    for name in ("activity", "effort", "timing", "input"):
        value = meta.get(name)
        if isinstance(value, dict):
            candidates.append(value)
    for source in candidates:
        value = source.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
    return 0


def rich_evidence_row(row: dict[str, Any], *, include_identity: bool = False) -> dict[str, Any]:
    """Return one AI-facing evidence event without discarding rich metadata.

    The stored evidence event is canonical. Flat fields are convenience indexes
    only; consumers should inspect ``metadata`` whenever they need the complete
    captured context. Local screenshot paths are intentionally never exposed.
    """
    from shared.core.private_browsing import suppress_private_browsing
    from shared.core.personal_chat_privacy import suppress_personal_chat_evidence
    row = suppress_private_browsing(row)
    meta = _metadata(row)
    row = suppress_personal_chat_evidence({**row, 'metadata': meta})
    if row.get('excluded_by') == 'personal_chat_default':
        row['metadata'] = {'excluded': True, 'excluded_by': 'personal_chat_default'}
    meta = _metadata(row)
    page = meta.get("page") if isinstance(meta.get("page"), dict) else {}
    target = meta.get("target") if isinstance(meta.get("target"), dict) else {}

    target_label = (
        target.get("label")
        or target.get("title")
        or target.get("description")
        or target.get("help")
        or ""
    )
    target_role = (
        target.get("role")
        or target.get("localized_role")
        or target.get("tag")
        or ""
    )

    result: dict[str, Any] = {
        "event_id": row.get("event_id"),
        "observed_at": row.get("observed_at"),
        "app": row.get("app"),
        "window_title": row.get("window_title"),
        "event_type": row.get("event_type"),
        "duration_seconds": row.get("duration_seconds", 0) or 0,
        "source": row.get("source", ""),
        "session_id": row.get("session_id", ""),
        "metadata": meta,
        "has_local_screenshot": bool(row.get("screenshot_path")),
        # Convenience fields. These never replace the evidence above.
        "action": meta.get("action", ""),
        "target_label": target_label,
        "target_role": target_role,
        "page_host": page.get("hostname", ""),
        "page_path": page.get("pathname", ""),
        "browser_hostname": page.get("hostname", ""),
        "tab_id": meta.get("tab_id"),
        "tab_context_id": meta.get("tab_context_id"),
        "browser_session_id": meta.get("browser_session_id"),
        "semantic_action": meta.get("semantic_action"),
        "semantic_action_confidence": meta.get("semantic_action_confidence"),
        "clipboard_transfer_id": meta.get("clipboard_transfer_id"),
        "linked_copy_event_id": meta.get("linked_copy_event_id"),
        "clipboard_source_tab_context_id": meta.get("clipboard_source_tab_context_id"),
        "clipboard_link_age_seconds": meta.get("clipboard_link_age_seconds"),
        "foreground_seconds": _nested_number(meta, "foreground_seconds"),
        "engaged_seconds": _nested_number(meta, "engaged_seconds"),
        "active_input_seconds": _nested_number(meta, "active_input_seconds"),
        "idle_seconds": _nested_number(meta, "idle_seconds"),
        "keypress_count": _nested_number(meta, "keypress_count"),
        "click_count": _nested_number(meta, "click_count"),
        "scroll_count": _nested_number(meta, "scroll_count"),
    }
    if include_identity:
        result.update({
            "schema_version": row.get("schema_version") or "1.0",
            "organization_id": row.get("organization_id") or "",
            "actor_id": row.get("actor_id") or "",
            "device_id": row.get("device_id") or "",
            "sensor_id": row.get("sensor_id") or "",
        })

    detail = interaction_detail_label(row.get("event_type"), meta)
    if detail:
        result["interaction_detail"] = detail

    # Avoid noisy null convenience keys while keeping canonical metadata intact.
    for key in (
        "browser_hostname", "tab_id", "tab_context_id", "browser_session_id", "semantic_action",
        "semantic_action_confidence", "clipboard_transfer_id", "linked_copy_event_id",
        "clipboard_source_tab_context_id", "clipboard_link_age_seconds",
    ):
        if result.get(key) in (None, ""):
            result.pop(key, None)
    return result


# Opt-in high-fidelity interaction events (#634), browser and desktop, and the signal each belongs to.
_INTERACTION_SIGNALS = {
    "browser_control_hover_dwell": "hover_dwell", "screen_hover_dwell": "hover_dwell",
    "browser_drag_start": "drag_drop", "browser_drag_drop": "drag_drop", "browser_drag_end": "drag_drop",
    "screen_drag": "drag_drop",
    "browser_pointer_trajectory": "pointer_trajectory", "screen_pointer_trajectory": "pointer_trajectory",
}


def interaction_detail_label(event_type: Any, meta: dict[str, Any]) -> dict[str, Any] | None:
    """Say plainly what a hover, drag or pointer event is evidence of: an observed interaction, used as
    context only, never a workflow step, a merge between cases or a reason to act."""
    signal = _INTERACTION_SIGNALS.get(str(event_type or ""))
    if signal is None:
        return None
    label: dict[str, Any] = {"signal": signal, "basis": "observed", "inferred": False, "context_only": True,
                             "workflow_step": False, "merge_evidence": False}
    if signal == "drag_drop":
        completion = meta.get("completion")
        label["completion"] = completion if completion in ("complete", "incomplete") else "unknown"
        label["completion_basis"] = "observed_drop_or_drop_effect" if completion in ("complete", "incomplete") else "not_observed"
    if signal == "hover_dwell" and meta.get("control_rerendered") is True:
        label["control_rerendered"] = True
    return label


RAW_RICH_EVIDENCE_CONTRACT = {
    "canonical": "stored privacy-hardened evidence event",
    "metadata_preserved": True,
    "derived_fields": "convenience indexes only; never ground truth",
    "typed_text_captured": False,
    "clipboard_contents_captured": False,
    "screenshot_bytes_in_api": False,
    "interaction_detail": "hover, drag and pointer events are observed context only, never steps or merge evidence",
}
