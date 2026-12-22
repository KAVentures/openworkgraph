from __future__ import annotations

"""User-controlled local history catalogue and retention cleanup."""

import json
import os
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from collector.outbox import EventOutbox
from connector.state import SyncState
from shared.evidence_deletion import local_evidence_write_lock
from shared.history_policy import (
    add_session_tombstones,
    initialize_policy,
    policy_damage,
    read_policy,
    retention_for_kind,
)
from . import analytics, run_memory
from .agent_execution_traces import agent_execution_traces
from .context_layers import factual_context_timeline
from .db import DATA_DIR, connect
from .evidence_delete import remove_local_screenshots
from .local_reference_lookup import LOCAL_REFERENCE_RE, forget_references, unreferenced_tokens

_ACTIVITY_BREAK_SECONDS = 30 * 60


def event_capture_paths(screenshot_path: Any, metadata: Any) -> list[str]:
    from .evidence_delete import event_capture_paths as paths

    return paths(screenshot_path, metadata)


def _parse(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


def _event(row: Any) -> dict[str, Any]:
    value = dict(row)
    value.pop("id", None)
    raw = value.pop("metadata_json", "{}")
    try:
        value["metadata"] = json.loads(raw or "{}") if isinstance(raw, str) else (raw or {})
    except Exception:
        value["metadata"] = {}
    return value


def _is_agent(row: dict[str, Any]) -> bool:
    if str(row.get("source") or "").lower() == "agent":
        return True
    meta = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    return str(meta.get("actor_kind") or "").lower() == "agent"


def _all_rows() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM events ORDER BY observed_at ASC, id ASC").fetchall()
    return [_event(row) for row in rows]


def _kind_rows(kind: str, rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    source = rows if rows is not None else _all_rows()
    agent = str(kind).lower() == "agent"
    return [row for row in source if _is_agent(row) == agent]


def _session_ids(kind: str, rows: list[dict[str, Any]] | None = None) -> list[str]:
    return sorted({str(row.get("session_id") or "") for row in _kind_rows(kind, rows) if row.get("session_id")})


def _delete_ids(conn, table: str, event_ids: list[str]) -> None:
    for offset in range(0, len(event_ids), 500):
        chunk = event_ids[offset : offset + 500]
        if not chunk:
            continue
        placeholders = ",".join("?" for _ in chunk)
        conn.execute(f"DELETE FROM {table} WHERE event_id IN ({placeholders})", tuple(chunk))


def _rewrite_jsonl_sessions(kind: str, session_ids: set[str]) -> int:
    removed = 0
    if not session_ids:
        return 0
    for path in (DATA_DIR / "events.jsonl", DATA_DIR / "events.jsonl.1"):
        if not path.exists() or not path.is_file():
            continue
        fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".history-", suffix=".tmp", dir=str(path.parent))
        try:
            with path.open("r", encoding="utf-8", errors="replace") as source, os.fdopen(fd, "w", encoding="utf-8") as target:
                for line in source:
                    try:
                        event = json.loads(line)
                    except Exception:
                        target.write(line)
                        continue
                    if isinstance(event, dict):
                        row_kind = "agent" if _is_agent(event) else "human"
                        if row_kind == kind and str(event.get("session_id") or "") in session_ids:
                            removed += 1
                            continue
                    target.write(line)
                target.flush()
                os.fsync(target.fileno())
            os.replace(tmp_name, path)
            try:
                os.chmod(path, 0o600)
            except Exception:
                pass
        finally:
            try:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
            except Exception:
                pass
    return removed


def delete_sessions(kind: str, session_ids: list[str], *, reason: str) -> dict[str, Any]:
    selected = "agent" if str(kind).lower() == "agent" else "human"
    ids = {str(value) for value in session_ids if str(value)}
    if not ids:
        return {"kind": selected, "sessions_deleted": 0, "events_deleted": 0, "local_ids": []}

    # Tombstone first so late native/browser/outbox delivery cannot recreate a
    # session while cleanup is in progress or after a crash between cleanup steps.
    add_session_tombstones(selected, sorted(ids), reason=reason)
    user_deleted = reason.startswith("user_")

    with connect() as conn:
        # Match only the requested sessions using the existing session index.
        # A 300k-event database must not materialize all rows for one expiry.
        rows = []
        ordered = sorted(ids)
        for offset in range(0, len(ordered), 400):
            chunk = ordered[offset:offset + 400]
            placeholders = ",".join("?" for _ in chunk)
            rows.extend(conn.execute(
                f"SELECT * FROM events WHERE session_id IN ({placeholders}) ORDER BY id ASC",
                tuple(chunk),
            ).fetchall())
        chosen = []
        for raw in rows:
            item = _event(raw)
            if str(item.get("session_id") or "") not in ids:
                continue
            if ("agent" if _is_agent(item) else "human") != selected:
                continue
            chosen.append(raw)
        chosen_events = [_event(row) for row in chosen]
        event_ids = [str(row["event_id"]) for row in chosen]
        local_ids = [int(row["id"]) for row in chosen]
        screenshots = [
            path for row in chosen
            for path in event_capture_paths(row["screenshot_path"], row["metadata_json"])
        ]
        candidate_references: set[str] = set()
        for row in chosen:
            candidate_references.update(
                LOCAL_REFERENCE_RE.findall(str(row["metadata_json"] or ""))
            )
    # Retention keeps a content-free record of each run (run memory) before the
    # raw evidence goes; a person deleting the session deletes that memory too.
    memory_kept = memory_deleted = 0
    try:
        if user_deleted:
            memory_deleted = run_memory.forget_sessions(ids)
        elif chosen_events:
            memory_kept = run_memory.remember(chosen_events)
    except Exception:
        memory_kept = 0
    with connect() as conn:
        if event_ids:
            _delete_ids(conn, "context_events", event_ids)
            _delete_ids(conn, "normalized_events", event_ids)
            _delete_ids(conn, "events", event_ids)
        removable_references = unreferenced_tokens(conn, candidate_references)
    deleted_reference_entries = forget_references(removable_references)

    jsonl_removed = _rewrite_jsonl_sessions(selected, ids)
    outbox = EventOutbox(DATA_DIR / "collector_outbox.db")
    queued: list[dict[str, Any]] = []
    outbox_removed = outbox.prune_sessions(selected, sorted(ids), removed_events=queued)
    screenshots.extend(path for event in queued
                       for path in event_capture_paths(event.get("screenshot_path"), event.get("metadata")))
    state = SyncState(DATA_DIR / "gateway_sync_state.db")
    skipped_gateway = state.add_skip_ids(local_ids, f"history_{reason}") if local_ids else 0
    screenshots_removed = remove_local_screenshots(screenshots)
    analytics.clear_summary_cache()
    return {
        "kind": selected,
        "sessions_deleted": len(ids),
        "events_deleted": len(event_ids),
        "local_ids": local_ids,
        "jsonl_events_removed": jsonl_removed,
        "collector_outbox_events_removed": outbox_removed,
        "gateway_local_rows_marked_never_share": skipped_gateway,
        "screenshots_removed": screenshots_removed,
        "local_reference_entries_removed": deleted_reference_entries,
        "late_delivery_suppressed": True,
        "run_memory_kept": memory_kept,
        "run_memory_deleted": memory_deleted,
    }


def initialize_history_retention() -> dict[str, Any]:
    with connect() as conn:
        has_existing = bool(conn.execute("SELECT 1 FROM events LIMIT 1").fetchone())
    policy = initialize_policy(has_existing_evidence=has_existing)
    cleanup_expired_history(startup=True)
    return policy


def _jsonl_line_expired(line: bytes, cutoffs: dict[str, datetime]) -> bool:
    try:
        event = json.loads(line.decode("utf-8"))
    except (ValueError, TypeError, RecursionError):
        return False  # unclassifiable bytes stay exactly as they are
    if not isinstance(event, dict):
        return False
    kind = "agent" if _is_agent(event) else "human"
    at = _parse(event.get("observed_at"))
    return at is not None and kind in cutoffs and at < cutoffs[kind]


def _rewrite_jsonl_expired(cutoffs: dict[str, datetime]) -> int:
    """Drop expired lines from the recorder's raw copies, whatever the database holds.

    A line can be the only local copy of an observation that never reached
    the database (rejected, still queued, or deleted by an earlier run that
    stopped before this step), so the files are checked on every cleanup.
    A read-only pass finds out whether anything expired; only then is a
    file rewritten, under the recorder's append/rotation lock.
    """
    removed = 0
    for path in (DATA_DIR / "events.jsonl", DATA_DIR / "events.jsonl.1"):
        if not path.is_file():
            continue
        with path.open("rb") as source:
            if not any(_jsonl_line_expired(line, cutoffs) for line in source):
                continue
        with local_evidence_write_lock(DATA_DIR):
            if not path.is_file():
                continue
            fd, temporary = tempfile.mkstemp(
                prefix=path.name + ".retention-", suffix=".tmp", dir=path.parent
            )
            try:
                with path.open("rb") as source, os.fdopen(fd, "wb") as target:
                    for line in source:
                        if _jsonl_line_expired(line, cutoffs):
                            removed += 1
                            continue
                        target.write(line)
                    target.flush()
                    os.fsync(target.fileno())
                os.replace(temporary, path)
                try:
                    os.chmod(path, 0o600)
                except OSError:
                    pass
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
    return removed


def _prune_expired_auxiliary(cutoffs: dict[str, datetime]) -> dict[str, Any] | None:
    """Expire the recorder's raw JSONL copies and queue independently of the database.

    Both can hold observations the database never received, so pruning
    them only alongside deleted database rows would keep those forever.
    """
    jsonl_removed = _rewrite_jsonl_expired(cutoffs)
    outbox_removed = EventOutbox(DATA_DIR / "collector_outbox.db").prune_expired(cutoffs)
    if not (jsonl_removed or outbox_removed):
        return None
    return {"kind": "mixed", "reason": "retention_expired", "jsonl_events_removed": jsonl_removed,
            "collector_outbox_events_removed": outbox_removed}


def _cleanup_expired_rows(cutoffs: dict[str, datetime]) -> dict[str, Any]:
    """Delete expired *individual* events even while their session stays active.

    Stream indexed/id-bounded SQLite batches so neither startup nor hourly
    cleanup materializes hundreds of thousands of evidence rows in Python.
    Do not tombstone an active session, whose newer events must survive.
    """
    if not cutoffs:
        return {"events_deleted": 0}
    greatest = max(cutoffs.values()).isoformat()
    after_id = 0
    deleted = 0
    screenshots: list[str] = []
    references: set[str] = set()
    outbox = EventOutbox(DATA_DIR / "collector_outbox.db")
    state = SyncState(DATA_DIR / "gateway_sync_state.db")
    while True:
        with connect() as conn:
            batch = conn.execute(
                "SELECT id, event_id, observed_at, session_id, source, "
                "metadata_json, screenshot_path FROM events "
                "WHERE id > ? AND julianday(observed_at) < julianday(?) "
                "ORDER BY id ASC LIMIT 500",
                (after_id, greatest),
            ).fetchall()
            if not batch:
                break
            after_id = int(batch[-1]["id"])
            selected = []
            for raw in batch:
                event = _event(raw)
                kind = "agent" if _is_agent(event) else "human"
                at = _parse(event.get("observed_at"))
                if at is not None and kind in cutoffs and at < cutoffs[kind]:
                    selected.append(raw)
            if selected:
                ids = [str(r["event_id"]) for r in selected]
                for table in ("context_events", "normalized_events", "events"):
                    _delete_ids(conn, table, ids)
                for row in selected:
                    references.update(LOCAL_REFERENCE_RE.findall(str(row["metadata_json"] or "")))
                    if row["screenshot_path"]:
                        screenshots.append(str(row["screenshot_path"]))
                local_ids = [int(r["id"]) for r in selected]
                # Interval captures are listed only in the span's metadata.
                screenshots.extend(path for row in selected
                                   for path in event_capture_paths(row["screenshot_path"], row["metadata_json"]))
        if selected:
            # Do not upload any deleted local row if the user enrolled a
            # Gateway and synchronization has not caught up yet.
            state.add_skip_ids(local_ids, "retention_expired")
            outbox.acknowledge(ids)
            deleted += len(selected)

    removable = set()
    if references:
        with connect() as conn:
            removable = unreferenced_tokens(conn, references)
    if removable:
        forget_references(removable)
    if screenshots:
        remove_local_screenshots(screenshots)
    if deleted:
        analytics.clear_summary_cache()
    return {"events_deleted": deleted, "active_sessions_preserved": True}


def _remove_expired_capture_files(now: datetime, cutoff: datetime | None, ephemeral: bool) -> int:
    """Screen captures on disk never outlive the person's history retention.

    Rows and the captures they list are deleted above. This also removes
    capture files that no row lists, for example ones an earlier version
    left behind. Captures are human activity, so the human retention applies.
    An hour's margin keeps captures of events that are still within
    retention; under ephemeral history, captures from the last ten minutes
    are kept because a running collector may not have delivered their
    events yet.
    """
    if cutoff is not None:
        before = cutoff - timedelta(hours=1)
    elif ephemeral:
        before = now - timedelta(minutes=10)
    else:
        return 0
    from shared.capture_files import remove_captures_before
    try:
        return remove_captures_before(DATA_DIR / "screenshots", before)
    except Exception:
        return 0


def _sessions_recorded_after(since: str, session_ids: set[str] | None = None) -> dict[str, list[str]]:
    """Sessions whose every event was observed at or after ``since``, by kind."""
    with connect() as conn:
        found = [str(row[0]) for row in conn.execute(
            "SELECT session_id FROM events WHERE COALESCE(session_id, '') != '' "
            "GROUP BY session_id HAVING COUNT(*) = COUNT(julianday(observed_at)) "
            "AND MIN(julianday(observed_at)) >= julianday(?)", (since,),
        ).fetchall()]
        chosen = sorted(sid for sid in found if session_ids is None or sid in session_ids)
        kinds: dict[str, set[str]] = {"human": set(), "agent": set()}
        for offset in range(0, len(chosen), 400):
            chunk = chosen[offset:offset + 400]
            placeholders = ",".join("?" for _ in chunk)
            for row in conn.execute(
                f"SELECT session_id, source, metadata_json FROM events WHERE session_id IN ({placeholders})",
                tuple(chunk),
            ).fetchall():
                kinds["agent" if _is_agent(_event(row)) else "human"].add(str(row["session_id"]))
    return {kind: sorted(ids) for kind, ids in kinds.items()}


def _skip_cleanup_while_policy_damaged(startup: bool, damage: dict[str, Any]) -> dict[str, Any]:
    """Delete nothing saved under the unknown choice while the policy is damaged.

    The protective fallback is "don't keep after session". Applied to older
    history it would delete every saved session at startup, which cannot be
    undone, so expiry of older history, run memory and offline days waits until
    the person saves retention again. Sessions recorded entirely after the
    damage was found follow the fallback, as they would after a normal session.
    Stores with their own separate consent still expire on their own schedule.
    """
    results: list[dict[str, Any]] = []
    detected = str(damage.get("detected_at") or "")
    if startup and detected:
        for kind, ids in _sessions_recorded_after(detected).items():
            if ids:
                results.append(delete_sessions(kind, ids, reason="retention_expired"))
    try:
        from .process_log_store import ProcessLogStore
        process_logs_pruned = ProcessLogStore().prune()
    except Exception:
        process_logs_pruned = 0
    try:
        from .communications_review import prune_expired
        prune_expired()
        communications_retention_checked = True
    except Exception:
        communications_retention_checked = False
    return {"startup": startup, "cleanups": results, "skipped": "history_policy_damaged",
            "policy_damaged": damage, "process_logs_pruned": process_logs_pruned,
            "communications_retention_checked": communications_retention_checked}


def cleanup_expired_history(*, startup: bool = False) -> dict[str, Any]:
    damage = policy_damage()
    if damage is not None:
        return _skip_cleanup_while_policy_damaged(startup, damage)
    now = datetime.now(timezone.utc)
    results: list[dict[str, Any]] = []
    cutoffs: dict[str, datetime] = {}
    ephemeral: list[str] = []
    for kind in ("human", "agent"):
        retention = retention_for_kind(kind)
        if retention.get("mode") == "days":
            cutoffs[kind] = now - timedelta(days=int(retention.get("days") or 1))
        elif retention.get("mode") == "ephemeral" and startup:
            ephemeral.append(kind)

    # Startup-only ephemeral cleanup retains its existing session tombstones.
    # Do not scan any history at all for 'forever' retention.
    if ephemeral:
        rows = _all_rows()
        for kind in ephemeral:
            ids = _session_ids(kind, rows)
            if ids:
                results.append(delete_sessions(kind, ids, reason="retention_expired"))

    if cutoffs:
        auxiliary = _prune_expired_auxiliary(cutoffs)
        if auxiliary:
            results.append(auxiliary)
        changed = _cleanup_expired_rows(cutoffs)
        if changed["events_deleted"]:
            results.append({"kind": "mixed", **changed})
    captures_removed = _remove_expired_capture_files(now, cutoffs.get("human"), "human" in ephemeral)
    if captures_removed:
        results.append({"kind": "human", "reason": "retention_expired", "captures_removed": captures_removed})
    try:
        memory_pruned = run_memory.prune(now=now)
    except Exception:
        memory_pruned = 0
    try:
        from .process_log_store import ProcessLogStore
        process_logs_pruned = ProcessLogStore().prune()
    except Exception:
        process_logs_pruned = 0
    # The separately consented communications review store must expire even
    # when its UI is never opened. Keep failure independent of other stores.
    try:
        from .communications_review import prune_expired
        prune_expired()
        communications_retention_checked = True
    except Exception:
        communications_retention_checked = False
    from .offline_work_store import prune as prune_offline_work
    offline_days_pruned = prune_offline_work()
    # Opted-in browser page text has its own, shorter-by-default retention,
    # but never outlives the person's history retention.
    from .work_text_capture import delete_observed_before as prune_work_text
    work_text_pruned = 0
    if "human" in ephemeral:
        work_text_pruned = prune_work_text(None)
    elif "human" in cutoffs:
        work_text_pruned = prune_work_text(cutoffs["human"])
    return {"startup": startup, "cleanups": results, "run_memory_pruned": memory_pruned,
            "process_logs_pruned": process_logs_pruned, "offline_days_pruned": offline_days_pruned,
            "work_text_pruned": work_text_pruned,
            "communications_retention_checked": communications_retention_checked}


def cleanup_ephemeral_session(kind: str, session_id: str) -> dict[str, Any]:
    damage = policy_damage()
    if damage is not None and str(session_id or ""):
        # "Don't keep" is only the damaged-policy fallback here, not a choice:
        # it applies to a session recorded after the damage was found, never
        # to one that also holds history kept under the person's own choice.
        selected = "agent" if str(kind).lower() == "agent" else "human"
        newer = _sessions_recorded_after(str(damage.get("detected_at") or ""), {str(session_id)})
        if str(session_id) not in newer[selected]:
            return {"kind": kind, "sessions_deleted": 0, "events_deleted": 0,
                    "skipped": "history_policy_damaged"}
    retention = retention_for_kind(kind)
    if retention.get("mode") != "ephemeral" or not str(session_id or ""):
        return {"kind": kind, "sessions_deleted": 0, "events_deleted": 0}
    result = delete_sessions(kind, [session_id], reason="ephemeral_session_closed")
    if kind == "human":
        # Ephemeral history keeps nothing past the session, page text included.
        from .work_text_capture import delete_observed_before
        result["work_text_pruned"] = delete_observed_before(None)
    return result


def _activity_blocks(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(rows, key=lambda row: str(row.get("observed_at") or ""))
    blocks: list[dict[str, Any]] = []
    for row in ordered:
        start = _parse(row.get("observed_at"))
        if start is None:
            continue
        duration = max(0.0, float(row.get("duration_seconds") or 0.0))
        end = start + timedelta(seconds=duration)
        if not blocks:
            blocks.append({"started_at": start.isoformat(), "ended_at": end.isoformat()})
            continue
        previous_end = _parse(blocks[-1]["ended_at"]) or start
        if (start - previous_end).total_seconds() > _ACTIVITY_BREAK_SECONDS:
            blocks.append({"started_at": start.isoformat(), "ended_at": end.isoformat()})
        elif end > previous_end:
            blocks[-1]["ended_at"] = end.isoformat()
    return blocks


def _human_sessions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in _kind_rows("human", rows):
        sid = str(row.get("session_id") or "")
        if sid:
            grouped[sid].append(row)

    # Reuse the factual focus projection for engaged time/surfaces while keeping
    # session identity and raw event counts grounded in canonical rows.
    timeline = factual_context_timeline(_raw_events=_kind_rows("human", rows))
    spans_by_session: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for span in timeline:
        spans_by_session[str(span.get("session_id") or "")].append(span)

    output: list[dict[str, Any]] = []
    retention = retention_for_kind("human")
    for sid, members in grouped.items():
        starts = [_parse(row.get("observed_at")) for row in members]
        starts = [value for value in starts if value is not None]
        if not starts:
            continue
        ended = []
        for row in members:
            start = _parse(row.get("observed_at"))
            if start is not None:
                ended.append(start + timedelta(seconds=max(0.0, float(row.get("duration_seconds") or 0.0))))
        spans = spans_by_session.get(sid, [])
        surfaces = sorted({str(span.get("work_surface") or span.get("container_app") or "") for span in spans if span.get("work_surface") or span.get("container_app")})
        expires_at = None
        if retention.get("mode") == "days":
            expires_at = (max(ended or starts) + timedelta(days=int(retention.get("days") or 1))).isoformat()
        output.append({
            "history_session_id": f"human:{sid}",
            "kind": "human",
            "started_at": min(starts).isoformat(),
            "ended_at": max(ended or starts).isoformat(),
            "activity_blocks": _activity_blocks(members),
            "event_count": len(members),
            "engaged_seconds": round(sum(float(span.get("engaged_seconds") or 0.0) for span in spans), 3),
            "surfaces": surfaces[:20],
            "retention_mode": retention.get("mode"),
            "expires_at": expires_at,
        })
    return output


def _agent_sessions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    agents = _kind_rows("agent", rows)
    if not agents:
        return []
    payload = agent_execution_traces(agents, limit=1000, max_events_per_execution=1)
    retention = retention_for_kind("agent")
    output = []
    for execution in payload.get("executions") or []:
        if not isinstance(execution, dict):
            continue
        expires_at = None
        end = _parse(execution.get("ended_at") or execution.get("started_at"))
        if retention.get("mode") == "days" and end is not None:
            expires_at = (end + timedelta(days=int(retention.get("days") or 1))).isoformat()
        output.append({
            "history_session_id": str(execution.get("execution_id") or ""),
            "kind": "agent",
            "started_at": execution.get("started_at"),
            "ended_at": execution.get("ended_at"),
            "agent": execution.get("agent"),
            "observation_level": execution.get("observation_level"),
            "outcome_status": execution.get("outcome_status"),
            "event_count": int(execution.get("event_count_total") or 0),
            "retention_mode": retention.get("mode"),
            "expires_at": expires_at,
        })
    return output


def list_history(*, since: str | None = None, until: str | None = None, limit: int = 200) -> dict[str, Any]:
    rows = _all_rows()
    start = _parse(since) if since else None
    end = _parse(until) if until else None
    if since and start is None:
        raise ValueError("invalid history since")
    if until and end is None:
        raise ValueError("invalid history until")
    if start and end and end <= start:
        raise ValueError("history until must be after since")
    if start or end:
        filtered = []
        for row in rows:
            observed = _parse(row.get("observed_at"))
            if observed is None:
                continue
            if start and observed < start:
                continue
            if end and observed >= end:
                continue
            filtered.append(row)
        rows = filtered
    sessions = [*_human_sessions(rows), *_agent_sessions(rows)]
    sessions.sort(key=lambda item: str(item.get("started_at") or ""), reverse=True)
    bounded = max(1, min(int(limit), 1000))
    returned = sessions[:bounded]
    policy = read_policy()
    return {
        "sessions": returned,
        "returned": len(returned),
        "total": len(sessions),
        "has_more": len(sessions) > len(returned),
        "since": start.isoformat() if start else None,
        "until": end.isoformat() if end else None,
        "history_generation": int(policy.get("history_generation") or 1),
        "retention": {
            "human": policy.get("human_retention"),
            "agent": policy.get("agent_retention"),
        },
        "session_semantics": {
            "human": "one recording run; idle gaps over 30 minutes are activity blocks inside the same session",
            "agent": "observed agent execution boundary; surface-only boundaries are best-effort and declare observation_level",
        },
        "derived_task_labels_used": False,
    }


def delete_history_session(history_session_id: str) -> dict[str, Any]:
    raw = str(history_session_id or "").strip()
    if raw.startswith("human:"):
        return delete_sessions("human", [raw[len("human:"):]], reason="user_deleted_session")

    # Agent history exposes OWG execution IDs, not native run/session identifiers.
    rows = _kind_rows("agent")
    payload = agent_execution_traces(rows, execution_id=raw, limit=1, max_events_per_execution=1000)
    executions = list(payload.get("executions") or [])
    if not executions:
        # Raw history already gone: the run may survive only as run memory.
        forgotten = run_memory.forget_execution(raw)
        if forgotten:
            return {"kind": "agent", "sessions_deleted": 0, "events_deleted": 0, "local_ids": [], "run_memory_deleted": forgotten}
        raise ValueError("history session not found")
    event_ids = {str(event.get("event_id") or "") for event in executions[0].get("events") or [] if event.get("event_id")}
    native_sessions = sorted({str(row.get("session_id") or "") for row in rows if str(row.get("event_id") or "") in event_ids and row.get("session_id")})
    if not native_sessions:
        raise ValueError("agent history session has no deletable canonical session")
    return delete_sessions("agent", native_sessions, reason="user_deleted_session")


__all__ = [
    "cleanup_ephemeral_session",
    "cleanup_expired_history",
    "delete_history_session",
    "delete_sessions",
    "initialize_history_retention",
    "list_history",
]
