from __future__ import annotations

import threading
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from collector.outbox import EventOutbox
from connector.runtime import start_sync_worker, status as worker_status, stop_sync_worker
from connector.state import SyncState
from shared.evidence_deletion import add_tombstone, audit_deletion, normalize_range
from shared.history_policy import bump_history_generation
from . import analytics
from .db import DATA_DIR
from .evidence_delete import (
    delete_agent_conversations_range, delete_database_range, event_capture_paths, remove_local_screenshots,
    rewrite_jsonl_range,
)
from shared.conversation_deletion import add_tombstone as add_conversation_tombstone
from .history_retention import clear_history_catalogue
from .evidence_deletion_receipt import verify_range
from .evidence_deletion_receipt import receipt as deletion_receipt
from .main import CONFIG_PATH, ROOT
from .captured_content import delete_range as delete_captured_content_range
from .work_text_capture import delete_range as delete_work_text_range
from .offline_work_store import delete_range as delete_offline_work_range
from .secure_app import app

_DELETE_LOCK = threading.RLock()


class EvidenceDeleteRequest(BaseModel):
    since: str
    until: str
    # Opt-in: also delete AI conversation messages and agent working detail.
    include_agent_conversations: bool = False


@app.post("/v1/evidence/delete")
def delete_local_evidence(request: EvidenceDeleteRequest) -> dict[str, Any]:
    """Delete a local evidence time range without weakening existing auth.

    secure_app's capability/session middleware protects this route exactly like
    the other local dashboard mutation endpoints. The Gateway worker is stopped
    during deletion so an unsent row cannot race the local skip-range update.
    Already synchronized Gateway copies are intentionally not claimed as recalled.
    """
    try:
        since, until = normalize_range(request.since, request.until)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return delete_evidence_range(since, until, include_agent_conversations=request.include_agent_conversations)


def delete_evidence_range(since: str, until: str, *, include_agent_conversations: bool = False,
                          reason: str = "manual_range_deletion") -> dict[str, Any]:
    """Every local store a range deletion must reach; shared by other deletion paths."""
    since, until = normalize_range(since, until)
    with _DELETE_LOCK:
        was_running = bool(worker_status().get("worker_running"))
        tombstone_written = False
        completed = False
        sync_restart_failed = False
        sync_state = None

        result: dict[str, Any] | None = None
        pruned_outbox = 0
        skipped_gateway = 0
        screenshots_removed = 0
        jsonl_removed = 0
        deleted_work_text = 0
        deleted_captured_content = 0
        deleted_offline_days = 0
        conversations = {"agent_session_messages": 0, "agent_working_detail": 0}
        gateway_cursor = 0
        history_generation = 0
        verification: dict[str, Any] = {}
        try:
            # Stop the managed uploader before mutating deletion state. Do
            # not restart it automatically on a partial or unverified purge.
            if was_running:
                stop_sync_worker()
            sync_state = SyncState(DATA_DIR / "gateway_sync_state.db")
            add_tombstone(since, until)
            tombstone_written = True
            if include_agent_conversations:
                add_conversation_tombstone(since, until)
            gateway_cursor = sync_state.get_int("last_local_event_id", 0)
            jsonl_removed = rewrite_jsonl_range(since, until)
            outbox = EventOutbox(DATA_DIR / "collector_outbox.db")
            queued: list[dict[str, Any]] = []
            pruned_outbox = outbox.prune_range(since, until, removed_events=queued)

            result = delete_database_range(since, until)
            local_ids = [int(value) for value in result.get("local_ids") or []]
            skipped_gateway = sync_state.add_skip_ids(local_ids, "local_evidence_deleted")
            # Evidence still queued for delivery has captures on disk too.
            queued_captures = [path for event in queued
                               for path in event_capture_paths(event.get("screenshot_path"), event.get("metadata"))]
            screenshots_removed = remove_local_screenshots(list(result.get("screenshot_paths") or []) + queued_captures)
            deleted_work_text = delete_work_text_range(since, until)
            deleted_captured_content = delete_captured_content_range(since, until)
            deleted_offline_days = delete_offline_work_range(since, until)
            if include_agent_conversations:
                conversations = delete_agent_conversations_range(since, until)
            analytics.clear_summary_cache()
            clear_history_catalogue()
            history_generation = bump_history_generation(reason=reason)

            audit_deletion(
                since=since,
                until=until,
                deleted_events=int(result.get("deleted_events") or 0),
                pruned_outbox_events=pruned_outbox,
                skipped_gateway_rows=skipped_gateway,
                screenshots_removed=screenshots_removed,
            )
            # Re-read every store before sync restarts; a verifier fault never undoes the deletion.
            try:
                verification = verify_range(
                    since, until, include_agent_conversations=include_agent_conversations)
            except Exception as exc:  # pragma: no cover - defensive
                verification = {"verified_clean": False, "verification_error": type(exc).__name__}
            completed = bool(verification.get("verified_clean"))
            if not completed:
                # A receipt with unresolved stores is not permission to
                # automatically share them. Retain the user's ability to
                # explicitly resume after inspecting/retrying deletion.
                sync_state.set_bool("sharing_paused", True)
        except Exception as exc:
            analytics.clear_summary_cache()
            clear_history_catalogue()
            try:
                if sync_state is None:
                    sync_state = SyncState(DATA_DIR / "gateway_sync_state.db")
                sync_state.set_bool("sharing_paused", True)
            except Exception:
                pass  # do not mask the original failure or restart the worker
            detail = (
                "Local deletion was only partially completed. "
                "The requested evidence range remains tombstoned. "
                "Retry the deletion before resuming sharing."
                if tombstone_written else
                "The deletion boundary could not be established. "
                "No successful deletion is claimed. Check local deletion state before resuming sharing."
            )
            # Do not expose raw exception messages or paths from private stores.
            raise HTTPException(status_code=500, detail=detail) from exc
        finally:
            if was_running and completed:
                try:
                    start_sync_worker(CONFIG_PATH)
                except Exception:
                    # The verified local purge succeeded. A separate
                    # worker-launch failure must not misreport deletion.
                    sync_restart_failed = True

        local_ids = [int(value) for value in (result or {}).get("local_ids") or []]
        at_or_before_cursor = sum(1 for value in local_ids if value <= gateway_cursor)
        response = {
            "status": "deleted",
            "since": since,
            "until": until,
            "deleted_events": int((result or {}).get("deleted_events") or 0),
            "deleted_work_text_snapshots": int(deleted_work_text),
            "deleted_captured_content_items": int(deleted_captured_content),
            "deleted_offline_work_days": int(deleted_offline_days),
            "jsonl_events_removed": int(jsonl_removed),
            "collector_outbox_events_removed": int(pruned_outbox),
            "gateway_local_rows_marked_never_share": int(skipped_gateway),
            "screenshots_removed": int(screenshots_removed),
            "agent_conversations_included": bool(include_agent_conversations),
            "agent_conversation_messages_deleted": int(conversations["agent_session_messages"]),
            "agent_working_detail_deleted": int(conversations["agent_working_detail"]),
            "late_delivery_suppressed": True,
            "sharing_paused_after_unverified_deletion": not completed,
            "sync_restart_failed": sync_restart_failed,
            "history_generation": int(history_generation),
            "context_pulse_cursors_invalidated": True,
            "gateway_recall_performed": False,
            "rows_at_or_before_gateway_cursor": int(at_or_before_cursor),
            "notice": (
                "This deletes the selected evidence (including opted-in browser work-text snapshots, saved clipboard text and transcripts, and whole overlapping offline work declarations) "
                "from this computer and prevents unsent/late local copies "
                "from being shared later. Evidence already synchronized to an organization Gateway is not "
                "automatically recalled."
            ),
        }
        response["verification"] = verification
        response["receipt"] = deletion_receipt(response, verification)
        return response


@app.get("/evidence-delete.js")
def evidence_delete_script() -> Response:
    path = ROOT / "dashboard" / "evidence_delete.js"
    return Response(path.read_text(encoding="utf-8"), media_type="application/javascript")


@app.middleware("http")
async def inject_evidence_delete_controls(request: Request, call_next):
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
    marker = '<script src="/evidence-delete.js"></script>'
    if marker not in text:
        text = text.replace("</body>", marker + "\n</body>")
    headers = dict(response.headers)
    headers.pop("content-length", None)
    return HTMLResponse(text, status_code=response.status_code, headers=headers)
