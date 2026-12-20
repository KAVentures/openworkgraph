"""Fail-closed equality fence for a multi-request local evidence overview."""
from __future__ import annotations

import re
from typing import Any, Callable, NamedTuple

from mcp.server.mcpserver.exceptions import ToolError

_FINGERPRINT = re.compile(r"[0-9a-f]{64}")
_UNCONFIRMED = (
    "OpenWorkGraph could not confirm a consistent history authorization state. "
    "No assembled overview was released. Reconnect or update the local service, then retry."
)
_CHANGED = (
    "OpenWorkGraph history access or recording state changed while preparing this overview. "
    "No assembled overview was released. Retry to retrieve currently authorized evidence."
)


class OverviewHistoryFence(NamedTuple):
    fingerprint: str
    access: dict[str, Any]


def read_overview_history_fence(get: Callable[..., Any]) -> OverviewHistoryFence:
    """Read an authenticated policy marker; no default or older-server bypass."""
    try:
        payload = get("/v1/history/ai-access")
        if not isinstance(payload, dict):
            raise ValueError("invalid policy response")
        fingerprint = payload.get("history_state_fingerprint")
        grant = payload.get("access")
        if (not isinstance(fingerprint, str) or not _FINGERPRINT.fullmatch(fingerprint)
                or not isinstance(grant, dict) or grant.get("mode") not in
                ("off", "selected_range", "all_saved")):
            raise ValueError("missing or malformed history marker")
        return OverviewHistoryFence(fingerprint, dict(grant))
    except Exception:
        # Never reflect response contents, access timestamps or transport URLs.
        raise ToolError(_UNCONFIRMED) from None


def require_unchanged_overview_history(
    original: OverviewHistoryFence, get: Callable[..., Any],
) -> None:
    # The original marker was confirmed. A recheck the service now rejects or
    # cannot answer means the state moved on (for example the first start after
    # an upgrade finishing its evidence re-protection), so tell the caller to
    # retry instead of suggesting the service needs updating.
    try:
        current = read_overview_history_fence(get)
    except ToolError:
        raise ToolError(_CHANGED) from None
    if current != original:
        raise ToolError(_CHANGED)
