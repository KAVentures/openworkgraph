"""Opaque per-request equality fence for a local multi-read AI overview.

The marker is not a credential and never grants history or client access.
The process-local HMAC hides private redaction rules and invalidates markers
on service restart. Individual routes still authorize their own evidence.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from typing import Any, NamedTuple

from shared import history_policy
from . import ai_access, ai_context, connections

HEADER = "X-OpenWorkGraph-Overview-State"
CLIENT_HEADER = "X-OpenWorkGraph-Overview-Client"
_POLICY_KEY = secrets.token_bytes(32)
_MARKER = re.compile(r"[0-9a-f]{64}")
_CLIENT = re.compile(r"[A-Za-z0-9_-]{0,128}")


class OverviewPolicy(NamedTuple):
    marker: str
    detail: dict[str, Any]


def _config_stamp() -> tuple[int, int, int, int, int] | None:
    try:
        stat = ai_context.config_path().stat()
    except FileNotFoundError:
        return None
    return (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)


def read_overview_policy(client: str) -> OverviewPolicy:
    if not isinstance(client, str) or not _CLIENT.fullmatch(client):
        raise ValueError("invalid overview client")
    enabled, revision = ai_access.ai_access_snapshot()
    client_enabled, client_revision = connections.mcp_access_snapshot(client)
    if not enabled or not client_enabled:
        raise PermissionError("AI overview access disabled")
    grant, generation = history_policy.ai_history_snapshot()
    config_stamp = _config_stamp()
    detail = ai_context.effective_detail()
    if _config_stamp() != config_stamp:
        raise ValueError("AI context settings changed during policy read")
    if detail.get("detail_level") not in (ai_context.DETAIL_FULL, ai_context.DETAIL_REDACTED):
        raise ValueError("invalid effective detail")
    state = {
        "version": 1, "client": client, "global_revision": revision,
        "client_revision": client_revision, "config_stamp": config_stamp,
        "grant": grant, "history_generation": generation,
        "run_started_at": os.getenv("WORKFLOW_OBSERVER_RUN_STARTED_AT"),
        "detail": detail,
    }
    encoded = json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                         allow_nan=False).encode("ascii")
    return OverviewPolicy(hmac.new(_POLICY_KEY, encoded, hashlib.sha256).hexdigest(), detail)


def matches(policy: OverviewPolicy, marker: str) -> bool:
    return isinstance(marker, str) and bool(_MARKER.fullmatch(marker)) and hmac.compare_digest(policy.marker, marker)
