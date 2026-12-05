"""Bounded recent evidence selection after never-capture exclusions."""
from __future__ import annotations

from typing import Any
from shared.evidence import rich_evidence_row


def visible_recent(db: Any, *, organization_id: str, actor_id: str | None,
                   device_id: str | None, since: str | None, limit: int,
                   scan_limit: int = 2000) -> dict[str, Any]:
    requested = max(1, min(int(limit), 200))
    found: list[dict[str, Any]] = []
    scanned = 0
    before_at = before_id = None
    last_batch_full = False
    while scanned < scan_limit and len(found) < requested:
        chunk_size = min(250, scan_limit - scanned)
        batch = db.recent_rows(organization_id=organization_id, actor_id=actor_id,
                               device_id=None, since=since, limit=chunk_size,
                               before_at=before_at, before_event_id=before_id)
        last_batch_full = len(batch) == chunk_size
        for raw in reversed(batch):
            scanned += 1
            safe = rich_evidence_row(raw, include_identity=True)
            if not device_id or str(safe.get('device_id') or '') == device_id:
                found.append(safe)
                if len(found) == requested:
                    break
        if len(found) >= requested or not last_batch_full:
            break
        before_at, before_id = str(batch[0]['observed_at']), str(batch[0]['event_id'])
    found.reverse()
    capped = scanned >= scan_limit and len(found) < requested and last_batch_full
    return {'rows': found, 'coverage': {'candidates_scanned': scanned,
            'candidate_scan_limit': scan_limit, 'candidate_scan_limit_reached': capped,
            'device_filter_applied_after_exclusions': bool(device_id),
            'recent_window_is_complete_history': False,
            'history_tool': '/v1/workflow-trace'}}
