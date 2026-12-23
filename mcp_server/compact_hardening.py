from __future__ import annotations

"""Compatibility-safe refinements for the compact MCP surface.

The legacy MCP server and procedural-memory REST endpoints stay unchanged. This
module only adjusts the compact entrypoints used by new connections.
"""

import re
from types import ModuleType
from typing import Any

from .continuity import extract_resource_pointers


_LEGACY_STEP_RE = re.compile(
    r"^\s*[a-z0-9._-]+:[a-z0-9._-]+(?:\s*,\s*[a-z0-9._-]+:[a-z0-9._-]+)*\s*$",
    re.I,
)


def _readable_step_input(value: str) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    return _LEGACY_STEP_RE.fullmatch(text) is None


def _bounded_text(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


# Zero whenever a recorder did not measure them. Left out, a full page shrinks by a third.
_ZERO_COUNTERS = frozenset({"foreground_seconds", "engaged_seconds", "keypress_count", "click_count", "scroll_count"})


def _compact_trace_row(item: dict[str, Any]) -> dict[str, Any]:
    """Keep enough protected identity to interpret browser-heavy compact traces.

    The secure runtime has already applied the configured redaction/detail policy.
    We deliberately do not return rich metadata here; a short title and work-surface
    hint prevent a Gmail -> CRM -> Sheets sequence from collapsing to Chrome x N.
    """
    result = {
        key: item.get(key)
        for key in (
            "event_id",
            "observed_at",
            "app",
            "event_type",
            "duration_seconds",
            "until",
            "rows_merged",
            "source",
            "action",
            "target_label",
            "target_role",
            "foreground_seconds",
            "engaged_seconds",
            "keypress_count",
            "click_count",
            "scroll_count",
            "page_host",
            "browser_hostname",
        )
        if item.get(key) not in (None, "", [], {}) and not (key in _ZERO_COUNTERS and not item.get(key))
    }

    surface = _bounded_text(item.get("work_surface"), 120)
    metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    page = metadata.get("page") if isinstance(metadata.get("page"), dict) else {}
    if not surface:
        surface = _bounded_text(page.get("surface") or page.get("hostname"), 120)
    if surface:
        result["work_surface"] = surface

    title = _bounded_text(item.get("window_title"), 240)
    if title:
        result["window_title"] = title

    if item.get("source") == "agent" and re.fullmatch(r"[a-z_]{2,20}", str(metadata.get("status") or "")):
        result["status"] = metadata["status"]  # often the only sign that an agent step failed

    pointers = extract_resource_pointers(item)
    if pointers:
        result["resource_pointers"] = pointers
    return result


class _CompactRuntimeProxy:
    def __init__(self, runtime: ModuleType) -> None:
        self._runtime = runtime

    def __getattr__(self, name: str) -> Any:
        return getattr(self._runtime, name)

    def secure_get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if path == "/v1/procedural-memory/context-pack":
            p = dict(params or {})
            return {
                "family_key": p.get("family_key"),
                "step_vocabulary": "privacy_safe_semantic_in_compact_mcp",
                "structural_context_omitted": True,
                "detail": (
                    "Compact MCP omits the legacy structural context pack. Use "
                    "similar_prior_runs, readable_human_feedback and trace_lookup "
                    "for agent-facing evidence; the legacy REST view remains available."
                ),
                "derived": True,
                "authoritative": False,
                "prescriptive": False,
            }
        return self._runtime.secure_get(path, params or {})


def apply_compact_hardening(compact_module: ModuleType) -> None:
    if getattr(compact_module, "_V0873_HARDENING_APPLIED", False):
        return
    compact_module._is_readable_step_input = _readable_step_input
    compact_module.secure_runtime = _CompactRuntimeProxy(compact_module.secure_runtime)

    @compact_module.mcp.tool(annotations=compact_module.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False))
    def get_context_pulse(
        cursor: str | None = None,
        recent_limit: int = 12,
        finding_limit: int = 10,
        lookback_days: int = 30,
        recent_detail: str = "compact",
        full_findings: bool = False,
    ) -> dict[str, Any]:
        """Return what changed since the last check plus changed factual findings.

        Pass ``next_cursor`` back unchanged on the next call. The recent section is
        canonical-origin evidence that arrived since this caller's bookmark.
        Findings are deterministic evidence-backed aggregates, never advice. A
        repeated-workflow finding may use task inference, and says so explicitly.
        Findings reserve one slot per available category (workflow, transfer,
        agent, transition, engagement) before remaining slots are filled by normal
        rank. Defaults deliberately fit a small context budget; raise the limits,
        use ``recent_detail='rich'``, or call get_workflow_trace when more is needed.
        """
        name = "get_context_pulse"
        compact_module.core._begin(name)
        params: dict[str, Any] = {
            "recent_limit": min(max(1, int(recent_limit)), 500),
            "finding_limit": min(max(0, int(finding_limit)), 50),
            "lookback_days": min(max(7, int(lookback_days)), 90),
            "recent_detail": "rich" if str(recent_detail).lower() == "rich" else "compact",
            # Keep the old exhaustive mode opt-in. The default agent pulse
            # is a recent, explicit partial-coverage update and must not
            # attempt quadratic 100k-event clustering under a 15s MCP budget.
            "source_event_budget": 100_000 if full_findings else 8_000,
        }
        if cursor not in (None, ""):
            params["cursor"] = cursor
        pulse = compact_module.secure_runtime.secure_get("/v1/context-pulse", params)
        if isinstance(pulse, dict):
            # An empty "since last check" is only meaningful while the recorders are on.
            pulse["capture_status"] = compact_module._capture_status()
        return compact_module.core._finish(name, pulse)

    compact_module.get_context_pulse = get_context_pulse
    compact_module._V0873_HARDENING_APPLIED = True


__all__ = ["apply_compact_hardening"]
