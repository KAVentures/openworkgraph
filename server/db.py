from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from shared.core.browser_privacy import BROWSER_HARDENING_REVISION, harden_browser_event, reharden_synced_browser_event
from shared.core.browser_title_privacy import protect_titles_at_rest
from shared.core.contextualizer import contextualize_event
from shared.core.normalizer import normalize_event
from shared.core.private_browsing import excluded_evidence_record, browser_or_explicit_exclusion_reason, suppress_private_browsing
from shared.core.sensitive_identifiers import sanitize_event_identifiers

from .recent_resource_references import POINTER_FILTER

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("WORKFLOW_OBSERVER_DATA", ROOT / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "workflow_observer.db"

IDENTITY_COLUMNS = """
  schema_version TEXT NOT NULL DEFAULT '1.0',
  organization_id TEXT NOT NULL DEFAULT '',
  actor_id TEXT NOT NULL DEFAULT '',
  sensor_id TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'desktop',
"""

SCHEMA = f"""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,
  observed_at TEXT NOT NULL,
  {IDENTITY_COLUMNS}
  device_id TEXT NOT NULL,
  session_id TEXT NOT NULL,
  app TEXT,
  window_title TEXT,
  event_type TEXT NOT NULL,
  duration_seconds REAL DEFAULT 0,
  screenshot_path TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{{}}'
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(observed_at);
CREATE INDEX IF NOT EXISTS idx_events_instant ON events(julianday(observed_at), event_id);
CREATE INDEX IF NOT EXISTS idx_events_reference_instant
  ON events(julianday(observed_at) DESC, id DESC) WHERE {POINTER_FILTER};
CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_events_app ON events(app);

CREATE TABLE IF NOT EXISTS normalized_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,
  observed_at TEXT NOT NULL,
  {IDENTITY_COLUMNS}
  device_id TEXT NOT NULL,
  session_id TEXT NOT NULL,
  app TEXT,
  window_title TEXT,
  event_type TEXT NOT NULL,
  duration_seconds REAL DEFAULT 0,
  screenshot_path TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{{}}'
);
CREATE INDEX IF NOT EXISTS idx_norm_time ON normalized_events(observed_at);
CREATE INDEX IF NOT EXISTS idx_norm_session ON normalized_events(session_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_norm_app ON normalized_events(app);

CREATE TABLE IF NOT EXISTS context_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,
  observed_at TEXT NOT NULL,
  schema_version TEXT NOT NULL DEFAULT '1.0',
  organization_id TEXT NOT NULL DEFAULT '',
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL DEFAULT '',
  sensor_id TEXT NOT NULL DEFAULT '',
  session_id TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'desktop',
  surface TEXT NOT NULL DEFAULT '',
  action TEXT NOT NULL DEFAULT '',
  resource_title TEXT NOT NULL DEFAULT '',
  resource_locator TEXT NOT NULL DEFAULT '',
  target_label TEXT NOT NULL DEFAULT '',
  context_text TEXT NOT NULL DEFAULT '',
  metadata_json TEXT NOT NULL DEFAULT '{{}}'
);
CREATE INDEX IF NOT EXISTS idx_context_time ON context_events(observed_at);
CREATE INDEX IF NOT EXISTS idx_context_session ON context_events(session_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_context_surface ON context_events(surface, observed_at);
CREATE INDEX IF NOT EXISTS idx_context_actor ON context_events(actor_id, observed_at);

CREATE TABLE IF NOT EXISTS privacy_migrations (
  migration_key TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Appends change MAX(id); in-place rewrites and non-tail deletions do not.
-- A persistent generation makes those mutations visible across connections,
-- and rolls back together with the evidence mutation on failure.
CREATE TABLE IF NOT EXISTS evidence_cache_revision (
  singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
  generation INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO evidence_cache_revision(singleton, generation) VALUES (1, 0);
CREATE TRIGGER IF NOT EXISTS trg_events_cache_update AFTER UPDATE ON events
BEGIN
  UPDATE evidence_cache_revision SET generation = generation + 1 WHERE singleton = 1;
END;
CREATE TRIGGER IF NOT EXISTS trg_events_cache_delete AFTER DELETE ON events
BEGIN
  UPDATE evidence_cache_revision SET generation = generation + 1 WHERE singleton = 1;
END;
CREATE TRIGGER IF NOT EXISTS trg_normalized_cache_update AFTER UPDATE ON normalized_events
BEGIN
  UPDATE evidence_cache_revision SET generation = generation + 1 WHERE singleton = 1;
END;
CREATE TRIGGER IF NOT EXISTS trg_normalized_cache_delete AFTER DELETE ON normalized_events
BEGIN
  UPDATE evidence_cache_revision SET generation = generation + 1 WHERE singleton = 1;
END;
"""


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    # sqlite3 otherwise creates the database using the caller's umask,
    # often 0644, exposing a user's private observations to other local
    # accounts. Restrict the database and WAL/SHM sidecars on POSIX.
    if os.name == "posix":
        for candidate in (DB_PATH, Path(str(DB_PATH) + "-wal"), Path(str(DB_PATH) + "-shm")):
            try:
                if candidate.exists():
                    os.chmod(candidate, 0o600)
            except OSError:
                pass
    conn.row_factory = sqlite3.Row
    # Overwrite deleted rows; otherwise their text stays readable in the file.
    conn.execute("PRAGMA secure_delete=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _ensure_identity_columns(conn: sqlite3.Connection, table: str) -> None:
    existing = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    wanted = {
        "schema_version": "TEXT NOT NULL DEFAULT '1.0'",
        "organization_id": "TEXT NOT NULL DEFAULT ''",
        "actor_id": "TEXT NOT NULL DEFAULT ''",
        "sensor_id": "TEXT NOT NULL DEFAULT ''",
        "source": "TEXT NOT NULL DEFAULT 'desktop'",
    }
    for name, definition in wanted.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")


def _decoded_metadata(value: Any) -> dict[str, Any]:
    """Decode legacy metadata defensively without mutating stored raw evidence."""
    try:
        parsed = json.loads(value or "{}") if isinstance(value, str) else value
    except Exception:
        parsed = {}
    if not isinstance(parsed, dict):
        return {}
    metadata = dict(parsed)
    # Older/custom producers can supply scalar values here. Analytics expects
    # mapping-shaped page/target objects, so invalid shapes degrade to no detail.
    for key in ("page", "target"):
        if key in metadata and not isinstance(metadata.get(key), dict):
            metadata[key] = {}
    return metadata


def _decode_event_row(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    """Decode stored evidence without transforming it; migrations compare this copy."""
    d = dict(row)
    if "metadata_json" in d:
        d["metadata"] = _decoded_metadata(d.pop("metadata_json"))
    return d


def _protect_read_row(value: dict[str, Any], *, source_reason: str | None = None) -> dict[str, Any]:
    """Protect identifiable excluded rows without losing SQLite pagination keys."""
    own_reason = browser_or_explicit_exclusion_reason(value)
    reason = source_reason or own_reason
    if reason is None:
        return suppress_private_browsing(value)
    if source_reason is not None and source_reason != own_reason:
        # The canonical source established exclusion; the stale derivative
        # may not have any private marker left. Never rehydrate its text.
        safe = excluded_evidence_record(value, reason=source_reason)
        if "screenshot_path" in value:
            safe["screenshot_path"] = None
    else:
        safe = reharden_synced_browser_event(value)
    # This is the database-generated integer, not a caller-supplied identifier.
    if type(value.get("id")) is int:
        safe["id"] = value["id"]
    # Context queries expect these columns to exist even when their content
    # is withheld. Do not retain arbitrary derived text or locators.
    for field in ("action", "resource_locator", "target_label", "context_text"):
        if field in value:
            safe[field] = ""
    if "context_text" in value and isinstance(value.get("metadata"), dict):
        # The context schema nests event type and duration rather than using
        # top-level columns. Keep only these structural fields for pagination
        # and timing, not arbitrary metadata from a stale derivative.
        meta = value["metadata"]
        event_type = meta.get("event_type")
        if isinstance(event_type, str) and re.fullmatch(r"[a-zA-Z0-9_]{1,120}", event_type):
            safe["metadata"]["event_type"] = event_type
        duration = meta.get("duration_seconds")
        if type(duration) in (int, float) and 0 <= duration < float("inf"):
            safe["metadata"]["duration_seconds"] = duration
    return safe


def _row_to_event(row: sqlite3.Row | dict[str, Any], *, protect: bool = True) -> dict[str, Any]:
    d = _decode_event_row(row)
    d.pop("id", None)
    return _protect_read_row(d) if protect else d


def _identity_value(e: dict[str, Any], key: str, default: str = "") -> str:
    meta = e.get("metadata") or {}
    if not isinstance(meta, dict):
        meta = {}
    if key == "source":
        return str(e.get(key) or meta.get("source") or default or "desktop")
    return str(e.get(key) or default)


def _insert_event(conn: sqlite3.Connection, table: str, e: dict[str, Any]) -> int:
    cur = conn.execute(
        f"""
        INSERT OR IGNORE INTO {table}(
          event_id, observed_at, schema_version, organization_id, actor_id,
          sensor_id, source, device_id, session_id, app, window_title,
          event_type, duration_seconds, screenshot_path, metadata_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            e["event_id"], e["observed_at"], str(e.get("schema_version") or "1.0"),
            _identity_value(e, "organization_id"), _identity_value(e, "actor_id"),
            _identity_value(e, "sensor_id"), _identity_value(e, "source", "desktop"),
            str(e.get("device_id") or ""), str(e.get("session_id") or ""),
            e.get("app"), e.get("window_title"), e["event_type"],
            float(e.get("duration_seconds", 0) or 0), e.get("screenshot_path"),
            json.dumps(e.get("metadata") or {}, ensure_ascii=False),
        ),
    )
    return int(cur.rowcount)


def _insert_context(conn: sqlite3.Connection, c: dict[str, Any]) -> int:
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO context_events(
          event_id, observed_at, schema_version, organization_id, actor_id,
          device_id, sensor_id, session_id, source, surface, action,
          resource_title, resource_locator, target_label, context_text, metadata_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            c["event_id"], c["observed_at"], c.get("schema_version", "1.0"),
            c.get("organization_id", ""), c.get("actor_id", ""), c.get("device_id", ""),
            c.get("sensor_id", ""), c.get("session_id", ""), c.get("source", "desktop"),
            c.get("surface", ""), c.get("action", ""), c.get("resource_title", ""),
            c.get("resource_locator", ""), c.get("target_label", ""), c.get("context_text", ""),
            json.dumps(c.get("metadata") or {}, ensure_ascii=False),
        ),
    )
    return int(cur.rowcount)


def _backfill_derived(conn: sqlite3.Connection) -> None:
    missing_norm = conn.execute(
        """
        SELECT e.* FROM events e
        LEFT JOIN normalized_events n ON n.event_id = e.event_id
        WHERE n.event_id IS NULL
        ORDER BY e.id ASC
        """
    ).fetchall()
    for row in missing_norm:
        raw = _row_to_event(row)
        _insert_event(conn, "normalized_events", normalize_event(raw))

    missing_context = conn.execute(
        """
        SELECT e.* FROM events e
        LEFT JOIN context_events c ON c.event_id = e.event_id
        WHERE c.event_id IS NULL
        ORDER BY e.id ASC
        """
    ).fetchall()
    for row in missing_context:
        _insert_context(conn, contextualize_event(_row_to_event(row)))


SENSITIVE_IDENTIFIERS_MIGRATION_KEY = "sensitive_identifiers_v45"


def _rewrite_excluded_event(conn: sqlite3.Connection, safe: dict[str, Any]) -> None:
    """Replace canonical and derived evidence together, never a partial exclusion."""
    event_id = safe["event_id"]
    conn.execute(
        "UPDATE events SET app = ?, window_title = ?, screenshot_path = ?, metadata_json = ? WHERE event_id = ?",
        (safe.get("app"), safe.get("window_title"), safe.get("screenshot_path"),
         json.dumps(safe.get("metadata") or {}, ensure_ascii=False), event_id),
    )
    conn.execute("DELETE FROM pointer_trajectory_points WHERE event_id = ?", (event_id,))
    conn.execute("DELETE FROM normalized_events WHERE event_id = ?", (event_id,))
    conn.execute("DELETE FROM context_events WHERE event_id = ?", (event_id,))
    _insert_event(conn, "normalized_events", normalize_event(safe))
    _insert_context(conn, contextualize_event(safe))


def harden_existing_sensitive_identifiers() -> int:
    """One-time migration for identifiers that should never remain literal at rest."""
    changed = 0
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute(
            "SELECT 1 FROM privacy_migrations WHERE migration_key = ?",
            (SENSITIVE_IDENTIFIERS_MIGRATION_KEY,),
        ).fetchone():
            return 0
        existing = conn.execute("SELECT * FROM events ORDER BY id ASC").fetchall()
        for row in existing:
            raw = _row_to_event(row, protect=False)
            if browser_or_explicit_exclusion_reason(raw) is not None:
                safe = reharden_synced_browser_event(raw)
                if safe != raw:
                    _rewrite_excluded_event(conn, safe)
                    changed += 1
                continue
            safe = sanitize_event_identifiers(raw)
            if safe == raw:
                continue
            conn.execute(
                """
                UPDATE events
                SET app = ?, window_title = ?, metadata_json = ?
                WHERE event_id = ?
                """,
                (
                    safe.get("app"),
                    safe.get("window_title"),
                    json.dumps(safe.get("metadata") or {}, ensure_ascii=False),
                    safe.get("event_id"),
                ),
            )
            conn.execute("DELETE FROM normalized_events WHERE event_id = ?", (safe.get("event_id"),))
            conn.execute("DELETE FROM context_events WHERE event_id = ?", (safe.get("event_id"),))
            _insert_event(conn, "normalized_events", normalize_event(safe))
            _insert_context(conn, contextualize_event(safe))
            changed += 1
        conn.execute(
            "INSERT OR IGNORE INTO privacy_migrations(migration_key) VALUES (?)",
            (SENSITIVE_IDENTIFIERS_MIGRATION_KEY,),
        )
    return changed


def table_revision(*, operational: bool = False) -> tuple[int, int]:
    """Cheap cache revision covering appends and transactional evidence rewrites."""
    table = "normalized_events" if operational else "events"
    try:
        with connect() as conn:
            row = conn.execute(
                f"SELECT COALESCE(MAX(id), 0) AS max_id, "
                "(SELECT generation FROM evidence_cache_revision WHERE singleton = 1) AS generation "
                f"FROM {table}"
            ).fetchone()
            if row["generation"] is None:
                return -1, 0  # an incomplete revision is never cacheable
            return int(row["max_id"] or 0), int(row["generation"])
    except sqlite3.OperationalError:
        # Analytics unit tests can supply an in-memory event loader without
        # initializing SQLite. Production startup always initializes the DB.
        return -1, 0


class LocalDatabaseDamaged(RuntimeError):
    """The local evidence store cannot be opened because its file is damaged."""


def _damaged_database_message(exc: sqlite3.DatabaseError) -> str:
    code = str(getattr(exc, "sqlite_errorname", "") or "damaged")
    latest = ""
    try:
        from .local_backup import backup_folder

        folder = backup_folder()
        archives = sorted(folder.glob("owg-backup-*.zip"), reverse=True) if folder.is_dir() else []
        latest = (f" The newest backup in {folder} is {archives[0].name}." if archives
                  else f" No backups were found in {folder}.")
    except Exception:
        pass
    return (
        f"OpenWorkGraph's local database is damaged ({code}: {exc}) and was left unchanged: {DB_PATH}."
        f"{latest} Close OpenWorkGraph, then check and restore a backup offline:"
        " python -m server.local_backup plan <backup.zip> --replace, then"
        " python -m server.local_backup restore <backup.zip> --replace."
        " The damaged data is moved aside, not erased. See docs/LOCAL_BACKUP_PREFLIGHT.md."
    )


def init_db() -> None:
    try:
        _init_db()
    except sqlite3.DatabaseError as exc:
        # Never repair or replace the evidence store automatically: say what
        # happened and how to restore, instead of a bare SQLite traceback.
        if not str(getattr(exc, "sqlite_errorname", "") or "").startswith(("SQLITE_NOTADB", "SQLITE_CORRUPT")):
            raise
        raise LocalDatabaseDamaged(_damaged_database_message(exc)) from exc


def _init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        _ensure_identity_columns(conn, "events")
        _ensure_identity_columns(conn, "normalized_events")
        conn.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_events_actor ON events(actor_id, observed_at);
            CREATE INDEX IF NOT EXISTS idx_events_sensor ON events(sensor_id, observed_at);
            CREATE INDEX IF NOT EXISTS idx_events_agent_instant
                ON events(source, julianday(observed_at), event_id);
            CREATE INDEX IF NOT EXISTS idx_events_event_type ON events(event_type);
            CREATE INDEX IF NOT EXISTS idx_norm_actor ON normalized_events(actor_id, observed_at);
            CREATE INDEX IF NOT EXISTS idx_norm_sensor ON normalized_events(sensor_id, observed_at);
            -- Sampled pointer coordinates (#634) live apart from the event rows, so no event
            -- read, MCP, API or export path can return them; deleting the event deletes them.
            CREATE TABLE IF NOT EXISTS pointer_trajectory_points (
                event_id TEXT PRIMARY KEY,
                points_json TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS trg_events_delete_trajectory_points AFTER DELETE ON events
            BEGIN
                DELETE FROM pointer_trajectory_points WHERE event_id = old.event_id;
            END;
            """
        )
        _backfill_derived(conn)
    harden_existing_sensitive_identifiers()


def _browser_privacy_migration_key(config: dict[str, Any]) -> str:
    relevant = {
        "excluded_apps": config.get("excluded_apps") or [],
        "excluded_title_patterns": config.get("excluded_title_patterns") or [],
        "excluded_browser_host_patterns": config.get("excluded_browser_host_patterns") or [],
    }
    digest = hashlib.sha256(json.dumps(relevant, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
    return f"browser_privacy_v39:{BROWSER_HARDENING_REVISION}:{digest}"


_BROWSER_MIGRATION_KEY = re.compile(
    r"browser_privacy_v39:(?:(\d{4}-\d{2}-\d{2})-r(\d+):)?([0-9a-f]{12})"
)


def _clear_completed_browser_checkpoints(conn: sqlite3.Connection, migration_key: str) -> None:
    """Retire only checkpoints superseded by a complete scan of the same config."""
    current = _BROWSER_MIGRATION_KEY.fullmatch(migration_key)
    if current is None or current[1] is None:
        return
    revision = (current[1], int(current[2]))
    obsolete = []
    for row in conn.execute(
        "SELECT migration_key FROM privacy_migration_progress WHERE migration_key GLOB 'browser_privacy_v39:*'"
    ):
        key = row[0]
        candidate = _BROWSER_MIGRATION_KEY.fullmatch(key)
        if candidate is None or candidate[3] != current[3]:
            # Unknown formats and other privacy configurations may represent
            # unfinished work that this scan does not supersede.
            continue
        if key == migration_key or candidate[1] is None or (
            candidate[1], int(candidate[2])
        ) < revision:
            obsolete.append((key,))
    conn.executemany("DELETE FROM privacy_migration_progress WHERE migration_key = ?", obsolete)


def harden_existing_browser_events(
    config: dict[str, Any], *, time_budget_seconds: float | None = 20.0, batch_size: int = 1000,
) -> int:
    """Sanitize legacy browser rows once for each effective privacy config.

    Runs in short checkpointed batches. At startup it works for at most
    ``time_budget_seconds`` (the launcher's first health probe has a 60 s
    deadline and large histories take longer); any remainder continues on a
    background thread from the same checkpoint. ``None`` means no budget.
    """
    import time as _time

    if type(batch_size) is not int or batch_size <= 0:
        raise ValueError("browser hardening batch_size must be a positive integer")
    from shared.config_file import EXCLUDE_EVERYTHING
    if EXCLUDE_EVERYTHING in (config.get("excluded_title_patterns") or []):
        # Stands in for an unreadable config.json: it protects new evidence
        # but must never permanently blank stored history. Runs once repaired.
        return 0
    changed = 0
    migration_key = _browser_privacy_migration_key(config)
    deadline = None if time_budget_seconds is None else _time.monotonic() + time_budget_seconds
    with connect() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS privacy_migration_progress "
            "(migration_key TEXT PRIMARY KEY, last_id INTEGER NOT NULL)"
        )
    while True:
        with connect() as conn:
            # Read and rewrite each batch under one write lock: the title
            # migration and evidence deletion run concurrently, and a batch
            # computed from rows read outside the lock could overwrite their
            # committed changes or re-insert derived rows for purged events.
            conn.execute("BEGIN IMMEDIATE")
            # A second worker may have finished while this worker waited
            # for the write lock. Never reopen a completed migration.
            if conn.execute(
                "SELECT 1 FROM privacy_migrations WHERE migration_key = ?", (migration_key,)
            ).fetchone():
                _clear_completed_browser_checkpoints(conn, migration_key)
                return changed
            row = conn.execute(
                "SELECT last_id FROM privacy_migration_progress WHERE migration_key = ?", (migration_key,)
            ).fetchone()
            last_id = int(row[0]) if row else 0
            batch = conn.execute(
                "SELECT * FROM events WHERE id > ? ORDER BY id ASC LIMIT ?",
                (last_id, int(batch_size)),
            ).fetchall()
            if not batch:
                conn.execute(
                    "INSERT OR IGNORE INTO privacy_migrations(migration_key) VALUES (?)", (migration_key,)
                )
                _clear_completed_browser_checkpoints(conn, migration_key)
                return changed
            for item in batch:
                # Read-time projection must not hide a change from the
                # migration comparison or leave the original derivatives intact.
                raw = _row_to_event(item, protect=False)
                reason = browser_or_explicit_exclusion_reason(raw)
                browser_event = str(raw.get("event_type") or "").startswith("browser_")
                if browser_event:
                    safe = harden_browser_event(raw, config)
                elif reason is not None:
                    # Do not apply current configurable browser rules
                    # retroactively to unrelated desktop/agent events.
                    safe = reharden_synced_browser_event(raw)
                else:
                    continue
                excluded = (safe.get("metadata") or {}).get("excluded") is True
                if safe == raw and not (excluded and reason is not None):
                    continue
                if excluded:
                    _rewrite_excluded_event(conn, safe)
                    changed += 1
                    continue
                conn.execute(
                    """
                    UPDATE events SET app = ?, window_title = ?, screenshot_path = ?, metadata_json = ?
                    WHERE event_id = ?
                    """,
                    (
                        safe.get("app"), safe.get("window_title"), safe.get("screenshot_path"),
                        json.dumps(safe.get("metadata") or {}, ensure_ascii=False),
                        safe.get("event_id"),
                    ),
                )
                conn.execute("DELETE FROM normalized_events WHERE event_id = ?", (safe.get("event_id"),))
                conn.execute("DELETE FROM context_events WHERE event_id = ?", (safe.get("event_id"),))
                _insert_event(conn, "normalized_events", normalize_event(safe))
                _insert_context(conn, contextualize_event(safe))
                changed += 1
            conn.execute(
                "INSERT INTO privacy_migration_progress(migration_key, last_id) VALUES (?, ?) "
                "ON CONFLICT(migration_key) DO UPDATE SET last_id = excluded.last_id",
                (migration_key, int(batch[-1]["id"])),
            )
        if deadline is not None and _time.monotonic() >= deadline:
            _continue_browser_hardening_in_background(config)
            return changed


_BROWSER_HARDENING_WORKERS: set[str] = set()
_BROWSER_HARDENING_WORKERS_LOCK = threading.Lock()


def _continue_browser_hardening_in_background(config: dict[str, Any]) -> None:
    key = str(DB_PATH)
    with _BROWSER_HARDENING_WORKERS_LOCK:
        if key in _BROWSER_HARDENING_WORKERS:
            return
        _BROWSER_HARDENING_WORKERS.add(key)

    def run() -> None:
        try:
            harden_existing_browser_events(config, time_budget_seconds=None)
        except Exception as exc:
            # Never log row contents; the checkpoint lets the next start resume.
            logging.getLogger(__name__).warning(
                "Browser re-hardening will resume after restart (%s)", type(exc).__name__)
        finally:
            with _BROWSER_HARDENING_WORKERS_LOCK:
                _BROWSER_HARDENING_WORKERS.discard(key)

    threading.Thread(target=run, name="owg-browser-rehardening", daemon=True).start()


# Revisit existing installations too: the first pass could miss qualified
# lowercase person searches. Keep the same checkpointed, idempotent migration.
TITLE_PROTECTION_MIGRATION = "titles_sensitive_details_tokenized_v0108_search_names_v658_rent_and_deposits_v659_leaving_and_registries_v660_lessons_and_training_v661_allergy_and_pickup_forms_v662_payment_app_colon_v663_memberships_v664_permits_and_insurance_v665_transcripts_and_enrollment_v666_dates_and_sleepovers_v667_one_on_ones_and_feedback_v668_prescription_refills_v669_childcare_enrollment_v670_communions_and_naming_v671_interviews_and_offers_v672_eulogies_and_gift_draws_v673_cover_shadowing_and_more_given_names_v674_anniversaries_v675_lowercase_titles_v676_hyphenated_korean_names_v677_street_dr_addresses_v678_family_surnames_v679_children_by_surname_more_given_names_v680_clergy_polish_initials_v681_vietnamese_middles_ethiopian_names_v682_west_african_persian_names_v683_southern_african_names_v684_file_stem_unlisted_surnames_v685_thai_indonesian_malay_names_v686_greek_estonian_names_v687_caucasus_baltic_slavic_names_v688_ghanaian_kenyan_names_v689_south_asian_regional_names_v690_nigerian_filipino_indigenous_names_v691_pacific_islander_names_v692_central_asian_mongolian_names_v693_icelandic_finnish_hungarian_names_v694_maghrebi_haitian_names_v695_kurdish_afghan_names_v696_khmer_lao_names_v697_basque_catalan_galician_names_v698_malagasy_lusophone_names_v699_spacing_and_width_variants_v700_identifier_variants_v701_international_emails_v702_dashed_card_numbers_v703_underscore_names_v704_camel_and_url_encoded_names_v705_lowercase_full_names_v706_lowercase_name_slugs"


def _protected_text_changed(before: dict[str, Any], after: dict[str, Any]) -> bool:
    """True when protection changed any stored text (not just the privacy marker)."""
    def texts(event: dict[str, Any]) -> tuple:
        meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
        page = meta.get("page") if isinstance(meta.get("page"), dict) else {}
        target = meta.get("target") if isinstance(meta.get("target"), dict) else {}
        # Every other metadata field too (link and frame URLs), except the
        # markers protection itself adds.
        rest = {k: v for k, v in meta.items() if k not in {"page", "target", "privacy"}}
        return (event.get("window_title"), page.get("title"), page.get("pathname"),
                tuple(sorted((k, v) for k, v in target.items() if isinstance(v, str))),
                json.dumps(rest, sort_keys=True, default=str),
                json.dumps({k: v for k, v in target.items() if not isinstance(v, str)}, sort_keys=True, default=str))
    return texts(before) != texts(after)


_TITLE_PROTECTION_DONE: set[str] = set()
_TITLE_PROTECTION_WORKERS: set[str] = set()
_TITLE_PROTECTION_WORKERS_LOCK = threading.Lock()


def title_protection_complete() -> bool:
    """True only after the entire checkpointed historical re-protection finishes.

    Until then Full AI context and unredacted exports must fail closed to the
    redacted representation, including while a background worker is sleeping.
    """
    key = str(DB_PATH)
    if key in _TITLE_PROTECTION_DONE:
        return True
    try:
        with connect() as conn:
            done = bool(conn.execute(
                "SELECT 1 FROM privacy_migrations WHERE migration_key = ?",
                (TITLE_PROTECTION_MIGRATION,),
            ).fetchone())
    except Exception:
        return False
    if done:
        _TITLE_PROTECTION_DONE.add(key)
    return done


def browser_hardening_pending() -> bool:
    """True while a checkpointed browser re-hardening has rows left to process.

    Startup works within a time budget and a background thread finishes; until
    then older rows may still hold paths or titles hardened by earlier rules.
    """
    try:
        with connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS privacy_migration_progress "
                "(migration_key TEXT PRIMARY KEY, last_id INTEGER NOT NULL)"
            )
            return bool(conn.execute(
                "SELECT 1 FROM privacy_migration_progress WHERE migration_key LIKE 'browser_privacy_v39:%' LIMIT 1"
            ).fetchone())
    except Exception:
        return True  # fail closed


def evidence_protection_complete() -> bool:
    """Both historical migrations are done: Full AI context and raw export may proceed."""
    return title_protection_complete() and not browser_hardening_pending()


def mark_title_protection_complete_if_empty() -> bool:
    """Constant-time fresh-install fast path; never scan retained work at startup.

    A genuinely empty canonical store contains nothing to re-protect. Newly
    collected events still go through the current capture-time title policy.
    Existing histories, even a single row, are always deferred so no upgrade
    workload can block the launcher health probe.
    """
    if title_protection_complete():
        return True
    with connect() as conn:
        if conn.execute("SELECT 1 FROM events LIMIT 1").fetchone():
            return False
        conn.execute(
            "INSERT OR IGNORE INTO privacy_migrations(migration_key) VALUES (?)",
            (TITLE_PROTECTION_MIGRATION,),
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS privacy_migration_progress "
            "(migration_key TEXT PRIMARY KEY, last_id INTEGER NOT NULL)",
        )
        conn.execute(
            "DELETE FROM privacy_migration_progress WHERE migration_key = ?",
            (TITLE_PROTECTION_MIGRATION,),
        )
    _TITLE_PROTECTION_DONE.add(str(DB_PATH))
    return True


def protect_existing_titles_in_background() -> None:
    """Spawn a strictly asynchronous, throttled, checkpointed upgrade worker.

    Called *after* the ASGI lifespan has yielded and the app has had time to
    start serving health checks. Even a 5k-row history is not migrated on the
    request/event-loop thread. One worker per DB per process prevents races.
    """
    key = str(DB_PATH)
    with _TITLE_PROTECTION_WORKERS_LOCK:
        if key in _TITLE_PROTECTION_WORKERS:
            return
        _TITLE_PROTECTION_WORKERS.add(key)

    def run() -> None:
        try:
            if not title_protection_complete():
                # Short transactions + a pause after each committed checkpoint
                # leave I/O and CPU headroom for health checks and live capture.
                protect_existing_titles(batch_size=200, pause_seconds=0.02)
        except Exception as exc:
            # Never print exception values or historical row contents.
            logging.getLogger(__name__).warning(
                "Deferred title-protection migration will resume after restart (%s)",
                type(exc).__name__,
            )
        finally:
            with _TITLE_PROTECTION_WORKERS_LOCK:
                _TITLE_PROTECTION_WORKERS.discard(key)

    try:
        threading.Thread(
            target=run, name="owg-title-protection-migration", daemon=True,
        ).start()
    except BaseException:
        with _TITLE_PROTECTION_WORKERS_LOCK:
            _TITLE_PROTECTION_WORKERS.discard(key)
        raise


def protect_existing_titles(*, batch_size: int = 1000, pause_seconds: float = 0.0) -> int:
    """Apply the v0.108 title rule once to evidence stored before it.

    Earlier versions stored desktop-app titles, control labels and URL paths with
    names and contact details in them (browser titles were cut to the site
    name). This tokenizes detected personal details in place, keeping every
    other word, and rebuilds the derived rows.

    It works in batches of ``batch_size`` rows, each committed with a checkpoint,
    so a large history neither holds one huge transaction nor starts over if
    OpenWorkGraph is closed midway. It is idempotent (already-protected text is
    left unchanged) and is marked done once finished. It only ever removes
    personal details; it cannot restore browser titles older versions reduced.
    """
    if type(batch_size) is not int or batch_size <= 0:
        raise ValueError("title protection batch_size must be a positive integer")
    changed = 0
    cache: dict[str, str] = {}  # histories repeat the same titles; protect each once
    with connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS privacy_migration_progress (migration_key TEXT PRIMARY KEY, last_id INTEGER NOT NULL)")
    while True:
        with connect() as conn:
            # Read the shared checkpoint only after acquiring the writer lock.
            # Multiple processes may run the same upgrade; a stale local
            # cursor must not repeat work or reopen a completed migration.
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM privacy_migrations WHERE migration_key = ?", (TITLE_PROTECTION_MIGRATION,)).fetchone():
                return changed
            row = conn.execute("SELECT last_id FROM privacy_migration_progress WHERE migration_key = ?", (TITLE_PROTECTION_MIGRATION,)).fetchone()
            last_id = int(row[0]) if row else 0
            rows = conn.execute(
                "SELECT * FROM events WHERE id > ? AND source != 'agent' ORDER BY id ASC LIMIT ?", (last_id, int(batch_size))
            ).fetchall()
            if not rows:
                conn.execute("INSERT OR IGNORE INTO privacy_migrations(migration_key) VALUES (?)", (TITLE_PROTECTION_MIGRATION,))
                conn.execute("DELETE FROM privacy_migration_progress WHERE migration_key = ?", (TITLE_PROTECTION_MIGRATION,))
                return changed
            for row in rows:
                raw = _row_to_event(row, protect=False)
                if browser_or_explicit_exclusion_reason(raw) is not None:
                    safe = reharden_synced_browser_event(raw)
                    if safe != raw:
                        _rewrite_excluded_event(conn, safe)
                        changed += 1
                    continue
                safe = protect_titles_at_rest(raw, cache=cache)
                if not _protected_text_changed(raw, safe):
                    continue  # nothing personal found: leave the row exactly as it was
                conn.execute(
                    "UPDATE events SET window_title = ?, metadata_json = ? WHERE event_id = ?",
                    (safe.get("window_title"), json.dumps(safe.get("metadata") or {}, ensure_ascii=False), safe.get("event_id")),
                )
                conn.execute("DELETE FROM normalized_events WHERE event_id = ?", (safe.get("event_id"),))
                conn.execute("DELETE FROM context_events WHERE event_id = ?", (safe.get("event_id"),))
                _insert_event(conn, "normalized_events", normalize_event(safe))
                _insert_context(conn, contextualize_event(safe))
                changed += 1
            last_id = int(rows[-1]["id"])
            conn.execute(
                "INSERT OR REPLACE INTO privacy_migration_progress(migration_key, last_id) VALUES (?, ?)",
                (TITLE_PROTECTION_MIGRATION, last_id),
            )
        # Outside the SQLite transaction: readers, writes from the capture
        # worker, and the single-threaded API remain responsive during an
        # upgrade of hundreds of thousands of historical rows.
        if pause_seconds > 0:
            time.sleep(min(float(pause_seconds), 0.2))


def _split_pointer_trajectory(e: dict[str, Any]) -> tuple[dict[str, Any], list[Any] | None]:
    """Move sampled pointer coordinates out of the event, leaving a count and duration (#634)."""
    meta = e.get("metadata")
    if not isinstance(meta, dict) or not (
            str(e.get("event_type") or "").endswith("pointer_trajectory") or meta.get("action") == "pointer_trajectory"):
        return e, None
    if "points" not in meta:
        return e, None
    from .capture_depth import valid_trajectory_points

    points = meta["points"]
    summary = {k: v for k, v in meta.items() if k != "points"}
    if (e.get("app") == "Excluded" or meta.get("excluded")
            or browser_or_explicit_exclusion_reason(e) is not None
            or not valid_trajectory_points(str(e.get("event_type") or ""), points)):
        # Keep the structural observation, but do not claim a stored point set
        # or promote an invalid count/duration into downstream evidence.
        summary.update(point_count=0, duration_ms=None,
                       raw_points_stored_locally=False, raw_points_shared=False)
        return {**e, "metadata": summary}, None
    summary.update(point_count=len(points), duration_ms=max(point[0] for point in points),
                   raw_points_stored_locally=True, raw_points_shared=False)
    return {**e, "metadata": summary}, points


def local_interaction_metadata(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any] | None:
    """Return canonical metadata only for an eligible local interaction review.

    The caller selects identity and interaction data in the same SQL snapshot.
    A legacy exclusion or an unreadable metadata envelope cannot grant access
    to high-fidelity evidence. This does not change ordinary capture policy.
    """
    event = dict(row)
    try:
        meta = json.loads(event.pop("metadata_json"))
    except (KeyError, TypeError, ValueError, RecursionError):
        return None
    if not isinstance(meta, dict):
        return None
    event["metadata"] = meta
    if (event.get("app") == "Excluded" or meta.get("excluded")
            or browser_or_explicit_exclusion_reason(event) is not None):
        return None
    return meta


def pointer_trajectory_points(event_id: str) -> list[Any] | None:
    """Locally stored coordinates of a non-excluded trajectory, for on-device use."""
    with connect() as conn:
        row = conn.execute(
            "SELECT e.app, e.window_title, e.event_type, e.source, e.metadata_json, p.points_json "
            "FROM pointer_trajectory_points p JOIN events e ON e.event_id = p.event_id "
            "WHERE p.event_id = ?", (event_id,),
        ).fetchone()
    if row is None or local_interaction_metadata(row) is None:
        return None
    try:
        value = json.loads(row["points_json"])
    except (TypeError, ValueError, RecursionError):
        return None
    from .capture_depth import valid_trajectory_points

    return value if valid_trajectory_points(row["event_type"], value) else None


def insert_events(events: Iterable[dict[str, Any]]) -> int:
    """Persist rich evidence plus operational and context derivatives atomically.

    Discovery Mode, when explicitly enabled, applies a positive scope allowlist
    here at the final pre-persistence boundary. With Discovery Mode inactive this
    is a no-op, preserving ordinary OpenWorkGraph behavior.
    """
    inserted = 0
    from shared.discovery_scope import (
        prepare_recordable_event as prepare_discovery_event,
        read_state as read_discovery_state,
    )

    # Cap untrusted titles *before* identity learning and database processing,
    # not just in the final privacy projection. An enormous web title must not
    # stall all capture or become a persisted identity-learning input.
    from shared.core.browser_title_privacy import cap_event_title_surfaces

    # Read once per insert batch. Normal capture must not turn Discovery's local
    # state file into per-event I/O when the feature is inactive.
    discovery_state = read_discovery_state()
    prepared_events: list[dict[str, Any]] = []
    for raw in events:
        prepared = prepare_discovery_event(dict(raw), state=discovery_state)
        if prepared is not None:
            # Classify before capping titles or learning identities. Existing
            # discovery and deletion gates remain authoritative for retention.
            if browser_or_explicit_exclusion_reason(prepared) is not None:
                prepared = reharden_synced_browser_event(prepared)
            prepared_events.append(cap_event_title_surfaces(prepared))
    if not prepared_events:
        return 0
    from shared.evidence_deletion import (
        prepare_recordable_event as prepare_not_deleted,
        read_state as read_deletion_state,
    )
    with connect() as conn:
        # Serialize the final deletion check with range deletion's write
        # transaction. A request may have passed the earlier capture-control
        # filter before the user deleted its evidence. Check again only after
        # acquiring the SQLite writer slot, before identity learning or any
        # canonical/derived insertion.
        conn.execute("BEGIN IMMEDIATE")
        deletion_state = read_deletion_state()
        events = prepared_events
        if deletion_state["intervals"]:
            events = []
            for prepared in prepared_events:
                retained = prepare_not_deleted(prepared, state=deletion_state)
                if retained is not None:
                    events.append(retained)
        if not events:
            return 0
        try:
            # Learn "Name <email>" links first, so every event (including the one
            # that revealed the link) gets the same person token.
            from .privacy_pipeline import learn_persistent_identities

            learn_persistent_identities(events)
        except Exception:
            pass
        for raw in events:
            e = sanitize_event_identifiers(dict(raw))
            e = protect_titles_at_rest(e)
            e, trajectory = _split_pointer_trajectory(e)
            added = _insert_event(conn, "events", e)
            inserted += added
            if added and trajectory is not None:
                conn.execute("INSERT OR REPLACE INTO pointer_trajectory_points (event_id, points_json) VALUES (?, ?)",
                             (e["event_id"], json.dumps(trajectory, separators=(",", ":"))))
            normalized = normalize_event(e)
            if not _insert_event(conn, "normalized_events", normalized) and not added:
                _merge_agent_structure(conn, "normalized_events", normalized)
            if not added:
                _merge_agent_structure(conn, "events", e)
            _insert_context(conn, contextualize_event(e))
    return inserted


def _merge_agent_structure(conn: sqlite3.Connection, table: str, e: dict[str, Any]) -> None:
    """Fill structural fields a duplicate copy of an agent event lacked.

    Some exporters send the same event twice (Codex: once as a log record with
    tool detail and token usage, once as a trace span event without them), and
    either copy may arrive first. The first write wins the row, so a later copy
    may only add ``tool.detail`` or ``usage`` where the stored row has none. It
    never overwrites a value, and only merges into the same agent operation of
    the same session.
    """
    meta = e.get("metadata") if isinstance(e.get("metadata"), dict) else {}
    if str(meta.get("source") or "") != "agent":
        return
    tool = meta.get("tool") if isinstance(meta.get("tool"), dict) else {}
    detail = tool.get("detail") if isinstance(tool.get("detail"), dict) else None
    usage = meta.get("usage") if isinstance(meta.get("usage"), dict) else None
    if not detail and not usage:
        return
    row = conn.execute(
        f"SELECT event_type, session_id, metadata_json FROM {table} WHERE event_id = ?",
        (e["event_id"],),
    ).fetchone()
    if row is None or row[0] != e["event_type"] or row[1] != str(e.get("session_id") or ""):
        return
    try:
        stored = json.loads(row[2] or "{}")
    except Exception:
        return
    if not isinstance(stored, dict) or stored.get("source") != "agent" or stored.get("operation") != meta.get("operation"):
        return
    changed = False
    stored_tool = stored.get("tool") if isinstance(stored.get("tool"), dict) else {}
    if detail and not stored_tool.get("detail") and stored_tool.get("name") == tool.get("name"):
        stored_tool["detail"] = detail
        stored["tool"] = stored_tool
        changed = True
    if usage and not stored.get("usage"):
        stored["usage"] = usage
        changed = True
    if changed:
        conn.execute(
            f"UPDATE {table} SET metadata_json = ? WHERE event_id = ?",
            (json.dumps(stored, ensure_ascii=False), e["event_id"]),
        )


_DERIVED_READ = re.compile(r"\b(?:normalized_events|context_events)\b", re.IGNORECASE)
_SOURCE_LOOKUP_BATCH = 500


def _canonical_exclusion_reasons(
    conn: sqlite3.Connection, values: list[dict[str, Any]],
) -> dict[str, str]:
    """During upgrade, check exact source identity for returned derived rows.

    The caller holds a consistent read snapshot. After a successful current
    revision migration, new and rebuilt derivatives already have protection,
    so no extra canonical row lookup is needed on the normal read path.
    """
    if conn.execute(
        "SELECT 1 FROM privacy_migrations WHERE migration_key GLOB ? LIMIT 1",
        (f"browser_privacy_v39:{BROWSER_HARDENING_REVISION}:*",),
    ).fetchone():
        return {}
    event_ids = list(dict.fromkeys(
        value["event_id"] for value in values
        if isinstance(value.get("event_id"), str) and value["event_id"]
    ))
    reasons: dict[str, str] = {}
    for start in range(0, len(event_ids), _SOURCE_LOOKUP_BATCH):
        batch = event_ids[start:start + _SOURCE_LOOKUP_BATCH]
        placeholders = ",".join("?" for _ in batch)
        for row in conn.execute(
            "SELECT event_id, app, window_title, event_type, source, metadata_json FROM events "
            f"WHERE event_id IN ({placeholders})", batch,
        ):
            canonical = _decode_event_row(row)
            reason = browser_or_explicit_exclusion_reason(canonical)
            if reason is not None:
                reasons[canonical["event_id"]] = reason
    return reasons


def rows(query: str, params: tuple[Any, ...] = (), *, exact_observation_time: bool = False) -> list[dict[str, Any]]:
    with connect() as conn:
        if exact_observation_time:
            from shared.local_proposal_source import sqlite_proposal_instant_us
            conn.create_function("owg_proposal_instant_us", 1, sqlite_proposal_instant_us, deterministic=True)
        derived = bool(_DERIVED_READ.search(query))
        if derived:
            # Fetch the derivative and its source under the same snapshot,
            # even if a concurrent migration replaces a derived row.
            conn.execute("BEGIN")
        values = [_decode_event_row(row) for row in conn.execute(query, params)]
        reasons = _canonical_exclusion_reasons(conn, values) if derived and values else {}
        return [
            _protect_read_row(value, source_reason=reasons.get(value.get("event_id")))
            for value in values
        ]


def normalized_rows(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if "normalized_events" not in query.lower():
        raise ValueError("normalized_rows queries must target normalized_events")
    return rows(query, params)


def context_rows(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if "context_events" not in query.lower():
        raise ValueError("context_rows queries must target context_events")
    return rows(query, params)
