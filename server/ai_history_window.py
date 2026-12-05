"""Request-scoped saved-history fences for local AI evidence routes."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from fastapi import HTTPException, Request

from shared.history_policy import active_ai_history_access, history_generation
from shared.time_utils import normalize_optional_timestamp
from .mcp_trace import _current_recording_boundary


class AIHistoryWindow:
    """Intersect AI reads with the live grant and recheck it before disclosure."""

    def __init__(self, request: Request | None, since: str | None, until: str | None):
        self.ai = bool(request) and str(request.headers.get("X-OpenWorkGraph-Context") or "").strip().lower() == "ai"
        self.since, self.until = since, until
        self.lease: dict[str, Any] | None = None
        self.generation: int | None = None
        self.marker: dict[str, Any] | None = None
        if not self.ai:
            return
        self.lease = deepcopy(active_ai_history_access())
        self.generation = history_generation()
        mode = str(self.lease.get("mode") or "off")
        try:
            requested_since = normalize_optional_timestamp(since)
            requested_until = normalize_optional_timestamp(until)
            if mode == "all_saved":
                self.since, self.until = requested_since, requested_until
            elif mode == "selected_range":
                granted_since = normalize_optional_timestamp(self.lease.get("since"))
                granted_until = normalize_optional_timestamp(self.lease.get("until"))
                if not granted_since or not granted_until or granted_since >= granted_until:
                    raise ValueError("invalid saved-history grant")
                self.since = max(filter(None, [requested_since, granted_since]))
                self.until = min(filter(None, [requested_until, granted_until]))
            else:
                current, self.marker = _current_recording_boundary()
                current = normalize_optional_timestamp(current)
                if not current:
                    raise ValueError("missing current boundary")
                self.since = max(filter(None, [requested_since, current]))
                self.until = requested_until
            if self.since and self.until and self.since >= self.until:
                raise ValueError("empty permitted history window")
        except (ValueError, TypeError, OverflowError):
            raise HTTPException(status_code=403, detail="No valid permitted evidence window is available") from None

    def check(self) -> None:
        if not self.ai:
            return
        from .ai_access import ai_access_enabled
        if not ai_access_enabled():
            raise HTTPException(status_code=403, detail="AI access changed during the read")
        if active_ai_history_access() != self.lease or history_generation() != self.generation:
            raise HTTPException(status_code=403, detail="Saved-history access changed during the read")
        if self.marker is not None:
            try:
                unchanged = _current_recording_boundary()[1] == self.marker
            except ValueError:
                unchanged = False
            if not unchanged:
                raise HTTPException(status_code=403, detail="Recording boundary changed during the read")
