from __future__ import annotations

import gc
import json
import logging
import math
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from shared.core.private_browsing import excluded_evidence_record, browser_or_explicit_exclusion_reason
from shared.core.sensitive_identifiers import sanitize_event_identifiers
from shared.evidence_deletion import (
    DeletionStateUnavailable,
    _registry_writer,
    event_overlaps_range,
    normalize_range,
)
from shared.history_policy import event_kind


_BLOCKED = "unreadable_local_payload"
_PAGE_SIZE = 256
_RETRY_REASONS = {"server_validation_rejected", "server_payload_too_large"}
_RETRY_SECONDS = 300
# SQLite result codes that mean the file itself is damaged. Busy, locked,
# read-only and permission errors never count: the queue is left as it is.
_DAMAGED_PREFIXES = ("SQLITE_NOTADB", "SQLITE_CORRUPT")

log = logging.getLogger(__name__)


def _is_damaged(exc: sqlite3.DatabaseError) -> bool:
    return str(getattr(exc, "sqlite_errorname", "") or "").startswith(_DAMAGED_PREFIXES)


def _decode_identity(event_id: str | bytes, payload: str | bytes) -> dict[str, Any]:
    if isinstance(event_id, bytes):
        event_id = event_id.decode("utf-8")
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8")
    value = json.loads(payload)
    if not isinstance(value, dict) or not isinstance(value.get("event_id"), str):
        raise ValueError("Unreadable queued event identity")
    if not event_id or value["event_id"] != event_id:
        raise ValueError("Unreadable queued event identity")
    return value


def decode_queued_event(event_id: str | bytes, payload: str | bytes) -> dict[str, Any]:
    """Decode enough of the durable envelope to establish identity and time.

    This does not claim that the full event passes server validation.
    Never include raw payload content in a corruption error.
    """
    try:
        value = _decode_identity(event_id, payload)
        timestamp = value.get("observed_at")
        if not isinstance(timestamp, str):
            raise ValueError
        stamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError
        duration = value.get("duration_seconds", 0)
        if duration is not None and (isinstance(duration, bool) or not math.isfinite(float(duration))):
            raise ValueError
        # Reject unrepresentable intervals before retention arithmetic.
        stamp.astimezone(timezone.utc) + timedelta(seconds=max(0.0, float(duration or 0)))
        return value
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ValueError("Unreadable queued event envelope") from None


def _protect_explicit_exclusion(event: dict[str, Any]) -> dict[str, Any]:
    """Apply the existing explicit policy without changing ordinary envelopes."""
    reason = browser_or_explicit_exclusion_reason(event)
    if reason is None:
        return event
    safe = excluded_evidence_record(event, reason=reason)
    safe["screenshot_path"] = None
    return safe


def _recovered_text(value: Any) -> str | None:
    try:
        return value.decode("utf-8") if isinstance(value, bytes) else None
    except UnicodeDecodeError:
        return None


def _readable_rows(path: Path) -> list[tuple[Any, ...]]:
    """Every queued row a damaged file still yields, in row order.

    Rows are read in small row-id ranges, and one by one inside a range that
    fails, so a damaged page loses only the rows stored on it.
    """
    rows: list[tuple[Any, ...]] = []
    try:
        source = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=1)
    except sqlite3.Error:
        return rows
    try:
        try:
            columns = {row[1] for row in source.execute("PRAGMA table_info(pending_events)")}
        except sqlite3.Error:
            return rows
        # Older queues may not have all retry/block fields. Read the fields
        # that exist without resetting a retained row's original age.
        metadata = (
            ("created_at", "CAST(created_at AS BLOB)"),
            ("attempts", "attempts"),
            ("last_error", "CAST(last_error AS BLOB)"),
            ("blocked_reason", "CAST(blocked_reason AS BLOB)"),
            ("retry_after", "retry_after"),
        )
        fields = ", ".join(sql if name in columns else "NULL" for name, sql in metadata)
        select = ("SELECT CAST(event_id AS BLOB), CAST(payload_json AS BLOB), "
                  "typeof(event_id), " + fields + " FROM pending_events ")
        try:
            last = int(source.execute("SELECT max(rowid) FROM pending_events").fetchone()[0] or 0)
        except sqlite3.Error:
            last = None
        if last is None:
            # Without the row-id range, keep what one scan reads before the damage.
            try:
                for row in source.execute(select):
                    rows.append(row)
            except sqlite3.Error:
                pass
            return rows
        for start in range(1, last + 1, _PAGE_SIZE):
            end = min(start + _PAGE_SIZE - 1, last)
            try:
                rows.extend(source.execute(select + "WHERE rowid BETWEEN ? AND ? ORDER BY rowid",
                                           (start, end)).fetchall())
                continue
            except sqlite3.Error:
                pass
            for rowid in range(start, end + 1):
                try:
                    rows.extend(source.execute(select + "WHERE rowid = ?", (rowid,)).fetchall())
                except sqlite3.Error:
                    continue
    finally:
        source.close()
    return rows


class EventOutbox:
    """Small durable queue between local capture and the local API.

    Events are keyed by event_id, so retries are idempotent against the server's
    UNIQUE(event_id) constraint. The queue survives collector/API restarts and is
    removed only after a successful HTTP acknowledgement.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        #: Rows copied out of a damaged queue file at startup, else None.
        self.recovered: int | None = None
        try:
            self._create_schema()
            self._sanitize_existing_pending()
        except sqlite3.DatabaseError as exc:
            if not _is_damaged(exc):
                raise
            # A damaged file would otherwise stop capture at every start. The
            # traceback keeps the failed pass's connection open, and Windows
            # cannot move a file while any handle to it is open.
            self.recovered = self._replace_damaged_file(exc.with_traceback(None))
            self._create_schema()
            self._sanitize_existing_pending()

    def _replace_damaged_file(self, exc: sqlite3.DatabaseError) -> int:
        # The collector and the local server can both open a damaged queue at
        # once; only one may move it aside, and the other uses the result.
        try:
            with _registry_writer(self.path, timeout=30.0):
                gc.collect()
                if self._file_is_healthy():
                    return 0
                return self._move_aside_and_salvage(exc)
        except DeletionStateUnavailable:
            # Another process held the recovery lock for too long.
            raise exc from None

    def _move_aside_and_salvage(self, exc: sqlite3.DatabaseError) -> int:
        """Start a fresh queue, keeping every row SQLite can still read.

        The damaged file is moved aside, read, and deleted: a copy kept on disk
        would escape deletion requests and history retention. Copied rows are
        re-validated by the normal startup pass, so unreadable ones stay blocked.
        """
        aside = self.path.with_name(f"{self.path.name}.damaged-{os.getpid()}-{time.time_ns()}")
        for _attempt in range(40):
            try:
                os.replace(self.path, aside)
                break
            except FileNotFoundError:
                # Another process replaced it first; open the fresh file it made.
                return 0
            except OSError:
                # Windows refuses while a handle is open, such as one of ours
                # still awaiting collection or another process's reader.
                gc.collect()
                time.sleep(0.05)
        else:
            raise exc from None
        for suffix in ("-wal", "-shm"):
            try:
                os.replace(f"{self.path}{suffix}", f"{aside}{suffix}")
            except OSError:
                pass
        rows = _readable_rows(aside)
        self._create_schema()
        copied = 0
        conn = self._connect()
        try:
            with conn:
                for event_id, payload, key_type, queued_at, attempts, error, blocked, retry in rows:
                    if not event_id or payload is None:
                        continue
                    key = _recovered_text(event_id) if key_type == "text" else None
                    text = _recovered_text(payload)
                    reason = _recovered_text(blocked)
                    # Never normalize an invalid storage key into a deliverable
                    # text identity; do not clear a prior block or retry.
                    if key is None or text is None or (blocked is not None and not reason):
                        reason, retry = _BLOCKED, None
                    elif reason:
                        # The ordinary startup pass skips blocked rows. An
                        # unreadable recovered envelope must remain eligible
                        # for age-based deletion rather than just retry.
                        try:
                            value = decode_queued_event(key, text)
                            json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
                        except (ValueError, TypeError, OverflowError, RecursionError):
                            reason, retry = _BLOCKED, None
                    key_value = event_id if key is None else key
                    payload_value = payload if text is None else text
                    queued = _recovered_text(queued_at)
                    try:
                        # The schema writes UTC SQLite timestamps. Only a
                        # canonical readable age can be carried forward.
                        if queued is None or datetime.strptime(
                            queued, "%Y-%m-%d %H:%M:%S"
                        ).strftime("%Y-%m-%d %H:%M:%S") != queued:
                            queued = None
                    except ValueError:
                        queued = None
                    error_text = _recovered_text(error)
                    copied += conn.execute(
                        """INSERT OR IGNORE INTO pending_events
                        (event_id, payload_json, created_at, attempts, last_error, blocked_reason, retry_after)
                        VALUES (?, ?, COALESCE(?, CURRENT_TIMESTAMP), ?, ?, ?, ?)""",
                        (key_value, payload_value, queued,
                         attempts if type(attempts) is int and attempts >= 0 else 0,
                         error_text[:500] if error_text is not None else None, reason,
                         retry if type(retry) is int and retry >= 0 else None),
                    ).rowcount
        finally:
            conn.close()
        for leftover in (aside, Path(f"{aside}-wal"), Path(f"{aside}-shm")):
            try:
                leftover.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                log.warning("Could not delete a damaged recorder queue file: %s", leftover.name)
        log.warning("The recorder's offline queue was damaged (%s); %d queued events were recovered.",
                    getattr(exc, "sqlite_errorname", "damaged"), copied)
        return copied

    def _file_is_healthy(self) -> bool:
        try:
            conn = sqlite3.connect(self.path, timeout=1)
        except sqlite3.Error:
            return False
        try:
            return conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        except sqlite3.Error:
            return False
        finally:
            conn.close()

    def _create_schema(self) -> None:
        conn = self._connect()
        try:
            with conn:
                conn.executescript(
                    """
                    PRAGMA journal_mode=WAL;
                    CREATE TABLE IF NOT EXISTS pending_events (
                      event_id TEXT PRIMARY KEY,
                      payload_json TEXT NOT NULL,
                      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      attempts INTEGER NOT NULL DEFAULT 0,
                      last_error TEXT,
                      blocked_reason TEXT,
                      retry_after INTEGER
                    );
                    CREATE INDEX IF NOT EXISTS idx_pending_created
                      ON pending_events(created_at);
                    """
                )
                # Existing outboxes are migrated in place. Serialize the schema
                # check with other collector/server processes opening this store.
                conn.execute("BEGIN IMMEDIATE")
                columns = {row["name"] for row in conn.execute("PRAGMA table_info(pending_events)")}
                if "blocked_reason" not in columns:
                    conn.execute("ALTER TABLE pending_events ADD COLUMN blocked_reason TEXT")
                if "retry_after" not in columns:
                    conn.execute("ALTER TABLE pending_events ADD COLUMN retry_after INTEGER")
                conn.execute("""CREATE INDEX IF NOT EXISTS idx_pending_retry
                    ON pending_events(retry_after) WHERE retry_after IS NOT NULL""")
                conn.execute("""CREATE INDEX IF NOT EXISTS idx_pending_deliverable
                    ON pending_events(created_at) WHERE blocked_reason IS NULL""")
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA secure_delete=ON")  # delivered and deleted rows leave no readable text
        return conn

    def _sanitize_existing_pending(self) -> None:
        """Upgrade legacy rows in bounded pages without resurrecting deleted rows."""
        last = 0
        while True:
            with self._lock, self._connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                rows = conn.execute(
                    "SELECT rowid, typeof(event_id) AS event_id_type, CAST(event_id AS BLOB) AS event_id, "
                    "CAST(payload_json AS BLOB) AS payload_json FROM pending_events "
                    "WHERE rowid > ? AND blocked_reason IS NULL ORDER BY rowid LIMIT ?",
                    (last, _PAGE_SIZE),
                ).fetchall()
                if not rows:
                    return
                for row in rows:
                    try:
                        if row["event_id_type"] != "text":
                            raise ValueError("Invalid queued event key storage")
                        event = decode_queued_event(row["event_id"], row["payload_json"])
                        safe = sanitize_event_identifiers(_protect_explicit_exclusion(event))
                        payload = json.dumps(safe, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                        decode_queued_event(row["event_id"], payload)
                        encoded = payload.encode("utf-8")
                    except (ValueError, TypeError, OverflowError, RecursionError):
                        conn.execute("UPDATE pending_events SET blocked_reason = ? WHERE rowid = ?",
                                     (_BLOCKED, row["rowid"]))
                        continue
                    if encoded != row["payload_json"]:
                        conn.execute("UPDATE pending_events SET payload_json = ? WHERE rowid = ?",
                                     (payload, row["rowid"]))
                last = rows[-1]["rowid"]

    def enqueue(self, event: dict[str, Any]) -> None:
        safe = sanitize_event_identifiers(_protect_explicit_exclusion(event))
        event_id = str(safe.get("event_id") or "")
        if not event_id:
            raise ValueError("outbox event requires event_id")
        # Preserve the historical enqueue contract: an otherwise
        # serializable observation with an invalid envelope is retained
        # locally, not allowed to poison the delivery worker or make the
        # foreground recorder stop.
        payload = json.dumps(safe, ensure_ascii=False, separators=(",", ":"))
        blocked = None
        try:
            decode_queued_event(event_id, payload)
            json.dumps(safe, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError, OverflowError, RecursionError):
            blocked = _BLOCKED
            # SQLite TEXT requires encodable Unicode. Escaping also keeps
            # otherwise unreadable Unicode values available for diagnosis.
            payload = json.dumps(safe, ensure_ascii=True, separators=(",", ":"))
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO pending_events(event_id, payload_json, blocked_reason) VALUES (?, ?, ?)",
                (event_id, payload, blocked),
            )

    def pending(self, limit: int = 100) -> list[dict[str, Any]]:
        wanted = max(1, min(int(limit), 1000))
        result = []
        # Revalidate rows at delivery, including rows introduced after
        # startup. A bad envelope remains on disk but cannot starve the
        # valid queue. Cap work per call even for a massively corrupt store.
        with self._lock, self._connect() as conn:
            # Reconsider at most one previously rejected observation per poll.
            # It may become valid after a clock correction or server upgrade.
            now = int(time.time())
            # A large backward wall-clock correction must not strand a
            # five-minute retry for days. Such a timestamp cannot have
            # been scheduled by this policy at the current clock.
            eligible = "(retry_after <= ? OR retry_after > ?)"
            bounds = (now, now + _RETRY_SECONDS + 1)
            if conn.execute(f"SELECT 1 FROM pending_events WHERE {eligible} "
                            "AND blocked_reason IN (?, ?) LIMIT 1",
                            (*bounds, "server_validation_rejected", "server_payload_too_large")).fetchone():
                conn.execute(f"""UPDATE pending_events SET blocked_reason = NULL, retry_after = NULL
                    WHERE rowid IN (SELECT rowid FROM pending_events
                    WHERE {eligible} AND blocked_reason IN (?, ?)
                    ORDER BY retry_after, rowid LIMIT 1)""",
                    (*bounds, "server_validation_rejected", "server_payload_too_large"))
                conn.commit()
            cursor = conn.execute(
                "SELECT rowid, typeof(event_id) AS event_id_type, CAST(event_id AS BLOB) AS event_id, "
                "CAST(payload_json AS BLOB) AS payload_json FROM pending_events "
                "WHERE blocked_reason IS NULL ORDER BY created_at, rowid LIMIT ?",
                (wanted + _PAGE_SIZE,),
            )
            blocked = []
            rewrites = []
            try:
                for row in cursor:
                    try:
                        if row["event_id_type"] != "text":
                            raise ValueError("Invalid queued event key storage")
                        event = decode_queued_event(row["event_id"], row["payload_json"])
                        # Nonstandard JSON constants must not enter an HTTP batch.
                        json.dumps(event, ensure_ascii=False, allow_nan=False).encode("utf-8")
                        safe = _protect_explicit_exclusion(event)
                        if safe != event:
                            safe = sanitize_event_identifiers(safe)
                            payload = json.dumps(safe, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                            payload.encode("utf-8")
                            decode_queued_event(row["event_id"], payload)
                            rewrites.append((len(result), payload, row["rowid"],
                                             row["event_id_type"], row["event_id"], row["payload_json"]))
                        event = safe
                    except (ValueError, TypeError, OverflowError, RecursionError):
                        blocked.append((_BLOCKED, row["rowid"], row["event_id_type"], row["event_id"], row["payload_json"]))
                        continue
                    result.append(event)
                    if len(result) >= wanted:
                        break
            finally:
                # Do not materialize the extra candidate payloads on the
                # healthy path, and release the read before any mutation.
                cursor.close()
            if blocked:
                # The healthy fast path is read-only. Compare the exact
                # inspected row when marking corruption, because another
                # process may have deleted or replaced it since the read.
                conn.executemany(
                    "UPDATE pending_events SET blocked_reason = ?, retry_after = NULL "
                    "WHERE rowid = ? AND typeof(event_id) = ? AND CAST(event_id AS BLOB) IS ? AND CAST(payload_json AS BLOB) IS ? "
                    "AND blocked_reason IS NULL",
                    blocked,
                )
            if rewrites:
                # Match the exact inspected row, not just its ID. Never send
                # a sanitized snapshot whose stored envelope was concurrently
                # replaced/deleted, and keep acknowledgement matching exact.
                stale = set()
                for index, *params in rewrites:
                    updated = conn.execute(
                        "UPDATE pending_events SET payload_json = ? "
                        "WHERE rowid = ? AND typeof(event_id) = ? "
                        "AND CAST(event_id AS BLOB) IS ? AND CAST(payload_json AS BLOB) IS ? "
                        "AND blocked_reason IS NULL",
                        params,
                    ).rowcount
                    if updated != 1:
                        stale.add(index)
                result = [event for index, event in enumerate(result) if index not in stale]
        return result

    @staticmethod
    def _matching_sent_ids(conn: sqlite3.Connection, events: list[dict[str, Any]]) -> list[str]:
        """Match exact current deliverable envelopes without trusting stale IDs."""
        def canonical(value):
            return json.dumps(value, sort_keys=True, ensure_ascii=True,
                              separators=(",", ":"), allow_nan=False)

        expected = {}
        for event in events:
            identity = event.get("event_id")
            if isinstance(identity, str) and identity:
                expected[identity] = canonical(event)
        matched = set()
        identities = list(expected)
        for offset in range(0, len(identities), 500):
            chunk = identities[offset : offset + 500]
            placeholders = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"SELECT CAST(event_id AS BLOB) AS event_id, CAST(payload_json AS BLOB) AS payload_json "
                f"FROM pending_events WHERE blocked_reason IS NULL AND event_id IN ({placeholders})",
                chunk,
            )
            for row in rows:
                try:
                    identity = row["event_id"].decode("utf-8")
                    current = decode_queued_event(identity, row["payload_json"])
                    # Canonical JSON distinguishes booleans from integers
                    # and ignores only serialization formatting.
                    if canonical(current) == expected[identity]:
                        matched.add(identity)
                except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
                    continue
        return [identity for identity in identities if identity in matched]

    def still_deliverable(self, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Recheck snapshots before follow-up requests after a rejection/split."""
        with self._lock, self._connect() as conn:
            matched = set(self._matching_sent_ids(conn, events))
        return [event for event in events if event.get("event_id") in matched]

    def acknowledge_sent(self, events: list[dict[str, Any]]) -> int:
        """Acknowledge only exact envelopes still present after the HTTP call."""
        with self._lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            return self._delete_ids(conn, self._matching_sent_ids(conn, events), deliverable_only=True)

    def defer_rejected(self, events: list[dict[str, Any]], reason: str) -> int:
        """Temporarily withhold exact rejected envelopes, never delete them.

        A server rejection is not local corruption. Compare the current
        payload to the sent envelope under the write lock; a repair or
        deletion during the request must not be overwritten. Store only a
        fixed reason, not the server's potentially sensitive error body.
        """
        if reason not in _RETRY_REASONS:
            raise ValueError("Unsupported delivery rejection reason")
        deferred = 0
        with self._lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            identities = self._matching_sent_ids(conn, events)
            retry_after = int(time.time()) + _RETRY_SECONDS
            for identity in identities:
                deferred += conn.execute(
                    "UPDATE pending_events SET blocked_reason = ?, retry_after = ?, "
                    "attempts = attempts + 1, last_error = ? WHERE event_id = ? "
                    "AND blocked_reason IS NULL",
                    (reason, retry_after, reason, identity),
                ).rowcount
        return deferred

    def status_counts(self, *, include_breakdown: bool = False) -> dict[str, int]:
        """Content-free queue counts from a single SQLite snapshot.

        Preserve the original three fields for existing callers. Heartbeats
        additionally distinguish temporary rejection from other blocked rows.
        """
        sql = ("SELECT (SELECT COUNT(*) FROM pending_events), "
               "(SELECT COUNT(*) FROM pending_events WHERE blocked_reason IS NULL)")
        if include_breakdown:
            sql += (", (SELECT COUNT(*) FROM pending_events WHERE retry_after IS NOT NULL "
                    "AND blocked_reason IN ('server_validation_rejected','server_payload_too_large'))")
        with self._lock, self._connect() as conn:
            row = conn.execute(sql).fetchone()
        total, deliverable = int(row[0]), int(row[1])
        result = {"total": total, "deliverable": deliverable, "blocked": total - deliverable}
        if include_breakdown:
            result["retry_deferred"] = int(row[2])
            result["blocked_without_retry"] = result["blocked"] - result["retry_deferred"]
        return result

    def blocked_count(self) -> int:
        """Rows retained locally but withheld from delivery."""
        return self.status_counts()["blocked"]

    def acknowledge(self, event_ids: list[str]) -> None:
        ids = [str(x) for x in event_ids if x]
        if not ids:
            return
        with self._lock, self._connect() as conn:
            self._delete_ids(conn, ids, deliverable_only=True)

    def _delete_ids(self, conn: sqlite3.Connection, delete_ids: list[str], *, deliverable_only: bool = False) -> int:
        if not delete_ids:
            return 0
        removed = 0
        for offset in range(0, len(delete_ids), 500):
            chunk = delete_ids[offset : offset + 500]
            placeholders = ",".join("?" for _ in chunk)
            suffix = " AND blocked_reason IS NULL" if deliverable_only else ""
            removed += conn.execute(
                f"DELETE FROM pending_events WHERE event_id IN ({placeholders}){suffix}",
                tuple(chunk),
            ).rowcount
        return removed

    def _prune_matching(self, predicate, *, envelope: bool, removed_events: list[dict[str, Any]] | None = None) -> int:
        """Delete classifiable rows by SQLite row identity under one writer slot.

        Legacy malformed key storage can contain an otherwise classifiable
        event. Deleting by its decoded text ID would miss a BLOB key (or
        accidentally delete another text-keyed event). A paged scan keeps
        candidate memory bounded and prevents races with concurrent repair.
        """
        removed = 0
        with self._lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            last = None
            while True:
                where = "" if last is None else "WHERE rowid > ?"
                params = (_PAGE_SIZE,) if last is None else (last, _PAGE_SIZE)
                rows = conn.execute(
                    "SELECT rowid, CAST(event_id AS BLOB) AS event_id, "
                    "CAST(payload_json AS BLOB) AS payload_json FROM pending_events "
                    f"{where} ORDER BY rowid LIMIT ?", params,
                ).fetchall()
                if not rows:
                    break
                doomed = []
                for row in rows:
                    try:
                        decoder = decode_queued_event if envelope else _decode_identity
                        event = decoder(row["event_id"], row["payload_json"])
                        if predicate(event):
                            doomed.append(row["rowid"])
                            if removed_events is not None:
                                removed_events.append(event)
                    except (ValueError, TypeError, OverflowError, RecursionError):
                        continue
                if doomed:
                    placeholders = ",".join("?" for _ in doomed)
                    removed += conn.execute(
                        f"DELETE FROM pending_events WHERE rowid IN ({placeholders})", doomed,
                    ).rowcount
                last = rows[-1]["rowid"]
            conn.commit()
            if removed:
                try:  # the file itself still shows the old rows until this runs
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
                except sqlite3.Error:
                    pass  # another reader is busy; the rows themselves are deleted
        return removed

    def prune_range(self, since: str, until: str, *, removed_events: list[dict[str, Any]] | None = None) -> int:
        """Remove queued evidence that overlaps a durable local deletion range.

        ``removed_events`` collects the pruned events, so a caller can delete
        the local screen captures of evidence that never reached the database.
        """
        since, until = normalize_range(since, until)
        return self._prune_matching(lambda event: event_overlaps_range(event, since, until), envelope=True,
                                    removed_events=removed_events)

    def prune_sessions(self, kind: str, session_ids: list[str], *,
                       removed_events: list[dict[str, Any]] | None = None) -> int:
        """Remove queued rows belonging to expired human or agent sessions."""
        selected_kind = "agent" if str(kind).lower() == "agent" else "human"
        wanted = {str(value) for value in session_ids if str(value)}
        if not wanted:
            return 0
        return self._prune_matching(
            lambda event: str(event.get("session_id") or "") in wanted and event_kind(event) == selected_kind,
            envelope=False,
            removed_events=removed_events,
        )

    def mark_failed(self, event_ids: list[str], error: str) -> None:
        ids = [str(x) for x in event_ids if x]
        if not ids:
            return
        message = str(error)[:500]
        with self._lock, self._connect() as conn:
            for offset in range(0, len(ids), 500):
                chunk = ids[offset : offset + 500]
                placeholders = ",".join("?" for _ in chunk)
                conn.execute(
                    f"UPDATE pending_events SET attempts = attempts + 1, last_error = ? "
                    f"WHERE event_id IN ({placeholders}) AND blocked_reason IS NULL",
                    (message, *chunk),
                )

    def count(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM pending_events").fetchone()
        return int(row["n"] if row else 0)

    def prune_expired(self, cutoffs: dict[str, datetime], *,
                      keep_session_ids: frozenset[str] = frozenset()) -> int:
        """Remove queued rows that history retention has expired, delivered or not.

        ``cutoffs`` maps ``human``/``agent`` to the oldest observation time
        still kept. Blocked and retry-deferred rows never reach the local
        database, so they would otherwise outlive retention. A row whose
        envelope cannot be read is removed only when it was queued before
        both cutoffs, since its kind is unknown. Readable rows of a session
        in ``keep_session_ids`` are always kept.
        """
        wanted = {kind: value for kind, value in cutoffs.items() if kind in {"human", "agent"}}
        if not wanted:
            return 0

        def expired(event: dict[str, Any]) -> bool:
            if keep_session_ids and str(event.get("session_id") or "") in keep_session_ids:
                return False
            cutoff = wanted.get(event_kind(event))
            observed = datetime.fromisoformat(str(event["observed_at"]).replace("Z", "+00:00"))
            return cutoff is not None and observed.astimezone(timezone.utc) < cutoff

        removed = self._prune_matching(expired, envelope=True)
        if set(wanted) == {"human", "agent"}:
            queued_before = min(wanted.values()).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            with self._lock, self._connect() as conn:
                removed += conn.execute(
                    "DELETE FROM pending_events WHERE blocked_reason = ? AND created_at < ?",
                    (_BLOCKED, queued_before),
                ).rowcount
        return removed
