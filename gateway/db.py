from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shared.core.browser_privacy import BROWSER_HARDENING_REVISION, reharden_synced_browser_event
from shared.core.personal_chat_privacy import PERSONAL_CHAT_APP_NAMES
from shared.core.private_browsing import browser_or_explicit_exclusion_reason

from .auth import Principal, token_hash
from .policy import DEFAULT_ORGANIZATION_POLICY, enforce_structural_upload, normalize_policy


# The date prefix keeps SQLite's special dynamic input ("now") out of
# deterministic expression indexes, including on legacy malformed rows.
# Valid ISO timestamps retain the existing SQLite instant semantics.
SQLITE_OBSERVED_INSTANT = (
    "CASE WHEN observed_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
    "THEN julianday(observed_at) END"
)


# Match the existing native agent grouping and browser lifecycle/reference
# recall contract. Use exact prefixes, not SQL LIKE's wildcard underscore.
AGENT_RECALL_PREDICATE = (
    "(source = 'agent' OR substr(event_type, 1, 6) = 'agent_' "
    "OR (source = 'browser_extension' AND "
    "(substr(event_type, 1, 14) = 'browser_agent_' "
    "OR event_type = 'browser_resource_reference_observed')))"
)


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS organization_evidence_rehardening (
  organization_id TEXT PRIMARY KEY,
  generation BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS gateway_migrations (
  migration_key TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gateway_migration_progress (
  migration_key TEXT PRIMARY KEY,
  last_organization_id TEXT NOT NULL,
  last_event_id TEXT NOT NULL
);
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS evidence_events (
  event_id TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  schema_version TEXT NOT NULL DEFAULT '1.0',
  organization_id TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL DEFAULT '',
  sensor_id TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'desktop',
  session_id TEXT NOT NULL DEFAULT '',
  app TEXT,
  window_title TEXT,
  event_type TEXT NOT NULL,
  duration_seconds REAL NOT NULL DEFAULT 0,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  ingested_at TEXT NOT NULL,
  PRIMARY KEY (organization_id, event_id)
);
CREATE INDEX IF NOT EXISTS idx_gateway_org_time ON evidence_events(organization_id, observed_at, event_id);
CREATE INDEX IF NOT EXISTS idx_gateway_org_actor_time ON evidence_events(organization_id, actor_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_gateway_org_session_time ON evidence_events(organization_id, session_id, observed_at);

CREATE TABLE IF NOT EXISTS agent_session_messages (
  organization_id TEXT NOT NULL,
  message_ref TEXT NOT NULL,
  session_ref TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL,
  workspace_ref TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  ingested_at TEXT NOT NULL,
  PRIMARY KEY (organization_id, message_ref)
);
CREATE INDEX IF NOT EXISTS idx_gateway_agent_session_time ON agent_session_messages(organization_id, observed_at, message_ref);
CREATE INDEX IF NOT EXISTS idx_gateway_agent_session_ref ON agent_session_messages(organization_id, session_ref, observed_at);
CREATE INDEX IF NOT EXISTS idx_gateway_agent_session_workspace ON agent_session_messages(organization_id, workspace_ref, observed_at);
CREATE TABLE IF NOT EXISTS recorder_heartbeats (
  organization_id TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL,
  received_at TEXT NOT NULL,
  collector_state TEXT NOT NULL,
  capture_policy TEXT NOT NULL,
  collector_age_seconds INTEGER,
  device_token_id TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (organization_id, actor_id, device_id)
);
CREATE INDEX IF NOT EXISTS idx_recorder_heartbeat_actor
  ON recorder_heartbeats(organization_id, actor_id, received_at);
CREATE TABLE IF NOT EXISTS device_sync_health (
  organization_id TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL,
  device_token_id TEXT NOT NULL,
  received_at TEXT NOT NULL,
  sync_state TEXT NOT NULL,
  unprocessed_local_events INTEGER NOT NULL,
  quarantined_events INTEGER NOT NULL,
  last_success_age_seconds INTEGER,
  sync_error_present INTEGER NOT NULL,
  PRIMARY KEY (organization_id, actor_id, device_id)
);
CREATE TABLE IF NOT EXISTS access_tokens (
  token_id TEXT PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  token_type TEXT NOT NULL,
  organization_id TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL DEFAULT '',
  scopes_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_gateway_tokens_org ON access_tokens(organization_id, token_type);
CREATE TABLE IF NOT EXISTS organization_policies (
  organization_id TEXT PRIMARY KEY,
  policy_json TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  observed_at TEXT NOT NULL,
  organization_id TEXT NOT NULL,
  principal_id TEXT NOT NULL,
  action TEXT NOT NULL,
  details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_gateway_audit_org_time ON audit_log(organization_id, observed_at);
"""

# Keep the expression byte-for-byte identical to the trace/recent query.
# Both indexes support forward and reverse scans without rewriting evidence.
SQLITE_SCHEMA += f"""
CREATE INDEX IF NOT EXISTS idx_gateway_org_instant
    ON evidence_events(organization_id, ({SQLITE_OBSERVED_INSTANT}), event_id);
CREATE INDEX IF NOT EXISTS idx_gateway_org_actor_instant
    ON evidence_events(organization_id, actor_id, ({SQLITE_OBSERVED_INSTANT}), event_id);
CREATE INDEX IF NOT EXISTS idx_gateway_org_actor_agent_instant
    ON evidence_events(organization_id, actor_id, ({SQLITE_OBSERVED_INSTANT}), event_id)
    WHERE {AGENT_RECALL_PREDICATE};
"""


POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS organization_evidence_rehardening (
  organization_id TEXT PRIMARY KEY,
  generation BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS gateway_migrations (
  migration_key TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gateway_migration_progress (
  migration_key TEXT PRIMARY KEY,
  last_organization_id TEXT NOT NULL,
  last_event_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence_events (
  event_id TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  schema_version TEXT NOT NULL DEFAULT '1.0',
  organization_id TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL DEFAULT '',
  sensor_id TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'desktop',
  session_id TEXT NOT NULL DEFAULT '',
  app TEXT,
  window_title TEXT,
  event_type TEXT NOT NULL,
  duration_seconds DOUBLE PRECISION NOT NULL DEFAULT 0,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  ingested_at TEXT NOT NULL,
  PRIMARY KEY (organization_id, event_id)
);
CREATE INDEX IF NOT EXISTS idx_gateway_org_time ON evidence_events(organization_id, observed_at, event_id);
CREATE INDEX IF NOT EXISTS idx_gateway_org_actor_time ON evidence_events(organization_id, actor_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_gateway_org_session_time ON evidence_events(organization_id, session_id, observed_at);

CREATE TABLE IF NOT EXISTS agent_session_messages (
  organization_id TEXT NOT NULL,
  message_ref TEXT NOT NULL,
  session_ref TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL,
  workspace_ref TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  ingested_at TEXT NOT NULL,
  PRIMARY KEY (organization_id, message_ref)
);
CREATE INDEX IF NOT EXISTS idx_gateway_agent_session_time ON agent_session_messages(organization_id, observed_at, message_ref);
CREATE INDEX IF NOT EXISTS idx_gateway_agent_session_ref ON agent_session_messages(organization_id, session_ref, observed_at);
CREATE INDEX IF NOT EXISTS idx_gateway_agent_session_workspace ON agent_session_messages(organization_id, workspace_ref, observed_at);
CREATE TABLE IF NOT EXISTS recorder_heartbeats (
  organization_id TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL,
  received_at TEXT NOT NULL,
  collector_state TEXT NOT NULL,
  capture_policy TEXT NOT NULL,
  collector_age_seconds INTEGER,
  device_token_id TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (organization_id, actor_id, device_id)
);
CREATE INDEX IF NOT EXISTS idx_recorder_heartbeat_actor
  ON recorder_heartbeats(organization_id, actor_id, received_at);
CREATE TABLE IF NOT EXISTS device_sync_health (
  organization_id TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL,
  device_token_id TEXT NOT NULL,
  received_at TEXT NOT NULL,
  sync_state TEXT NOT NULL,
  unprocessed_local_events INTEGER NOT NULL,
  quarantined_events INTEGER NOT NULL,
  last_success_age_seconds INTEGER,
  sync_error_present INTEGER NOT NULL,
  PRIMARY KEY (organization_id, actor_id, device_id)
);
CREATE TABLE IF NOT EXISTS access_tokens (
  token_id TEXT PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  token_type TEXT NOT NULL,
  organization_id TEXT NOT NULL,
  actor_id TEXT NOT NULL DEFAULT '',
  device_id TEXT NOT NULL DEFAULT '',
  scopes_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_gateway_tokens_org ON access_tokens(organization_id, token_type);
CREATE TABLE IF NOT EXISTS organization_policies (
  organization_id TEXT PRIMARY KEY,
  policy_json TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
  id BIGSERIAL PRIMARY KEY,
  observed_at TEXT NOT NULL,
  organization_id TEXT NOT NULL,
  principal_id TEXT NOT NULL,
  action TEXT NOT NULL,
  details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_gateway_audit_org_time ON audit_log(organization_id, observed_at);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# Internal proposal-source resource fence. This counts UTF-8 field bytes plus
# an allowance per row; it is not a measurement of Python process RSS.
PROPOSAL_SOURCE_BYTE_LIMIT = 32 * 1024 * 1024


class ProposalSourceBudgetExceeded(ValueError):
    """The selected source cannot fit the coherent proposal read budget."""


def _bounded_proposal_rows(cursor, columns, convert):
    rows = []
    used = 0
    for raw in cursor:
        row = convert(raw, columns)
        # Charge every field, including metadata_json, before retaining it.
        # The fixed allowance covers small scalar fields and container overhead.
        used += 512 + sum(len(value.encode("utf-8")) for value in row.values() if isinstance(value, str))
        if used > PROPOSAL_SOURCE_BYTE_LIMIT:
            raise ProposalSourceBudgetExceeded("proposal source byte budget exceeded; narrow the evidence window or source_event_limit")
        rows.append(row)
    return rows


class GatewayDB:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.sqlite_path: Path | None = None
        self.is_postgres = database_url.startswith(("postgres://", "postgresql://"))
        if not self.is_postgres:
            value = database_url.removeprefix("sqlite:///")
            self.sqlite_path = Path(value)
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self):
        if self.is_postgres:
            try:
                import psycopg
            except ImportError as exc:
                raise RuntimeError("PostgreSQL Gateway support requires `pip install '.[gateway]'`") from exc
            conn = psycopg.connect(self.database_url, prepare_threshold=None)
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()
        else:
            assert self.sqlite_path is not None
            conn = sqlite3.connect(self.sqlite_path, timeout=10)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def take_turns_changing_schema(self, conn: Any) -> None:
        """Let one starting server at a time touch the schema, until this transaction ends.

        Hosted servers often start in pairs, one per parallel request. Without this they wait on each
        other's table locks, PostgreSQL ends one as a deadlock, and that server's request fails.
        """
        if self.is_postgres:
            conn.execute("SELECT pg_advisory_xact_lock(%s, %s)", (0x4F574747, 2))

    def init(self) -> None:
        with self.connect() as conn:
            self.take_turns_changing_schema(conn)
            if self.is_postgres:
                for statement in [x.strip() for x in POSTGRES_SCHEMA.split(";") if x.strip()]:
                    conn.execute(statement)
                # Even a no-op ALTER waits for, and blocks, every reader of the table.
                if not conn.execute("""SELECT 1 FROM information_schema.columns
                        WHERE table_schema=current_schema() AND table_name='recorder_heartbeats'
                        AND column_name='device_token_id'""").fetchone():
                    conn.execute("ALTER TABLE recorder_heartbeats ADD COLUMN IF NOT EXISTS device_token_id TEXT NOT NULL DEFAULT ''")
            else:
                conn.executescript(SQLITE_SCHEMA)
                # Serialize legacy-schema inspection and upgrade across starters.
                conn.execute('BEGIN IMMEDIATE')
                columns={row[1] for row in conn.execute('PRAGMA table_info(recorder_heartbeats)').fetchall()}
                if 'device_token_id' not in columns:
                    conn.execute("ALTER TABLE recorder_heartbeats ADD COLUMN device_token_id TEXT NOT NULL DEFAULT ''")

    def reharden_stored_browser_rows(self, *, batch_size: int = 500) -> int:
        """Re-apply current browser masking to rows synced under older rules.

        Ingest is insert-or-ignore, so a device re-sending a row it re-hardened
        locally never replaces the gateway copy. Runs once per hardening
        revision, off the startup path, in separately committed keyset batches
        with a checkpoint so a restart resumes instead of starting over. New
        rows are hardened at ingest meanwhile. Each batch serializes the
        checkpoint read and update across concurrent replicas.
        """
        if type(batch_size) is not int or batch_size <= 0:
            raise ValueError("browser hardening batch_size must be a positive integer")
        key = f"browser_hardening:{BROWSER_HARDENING_REVISION}"
        changed = 0
        # The SQL is only a candidate superset; the shared Python policy makes
        # the actual exclusion decision. Include native personal-chat apps and
        # private-window title markers, not just URL-shaped browser titles.
        chat_names = tuple(sorted(PERSONAL_CHAT_APP_NAMES))
        # Python normalizes more whitespace than SQL TRIM. Use broad
        # candidates only; the shared classifier still requires exact identity.
        app_predicate = " OR ".join("LOWER(app) LIKE ?" for _ in ("excluded", *chat_names))
        app_patterns = tuple("%" + name + "%" for name in ("excluded", *chat_names))
        while True:
            with self.connect() as conn:
                # The checkpoint and evidence rewrite must share a writer
                # transaction. PostgreSQL uses a transaction-scoped lock
                # reserved for this migration family (independent of revision).
                # SQLite serializes writers before selecting any candidate rows.
                if self.is_postgres:
                    self._execute(conn, "SELECT pg_advisory_xact_lock(?, ?)", (0x4F574747, 1))
                else:
                    conn.execute("BEGIN IMMEDIATE")
                if self._execute(conn, "SELECT 1 FROM gateway_migrations WHERE migration_key = ?", (key,)).fetchone():
                    return changed
                progress = self._execute(
                    conn,
                    "SELECT last_organization_id, last_event_id FROM gateway_migration_progress WHERE migration_key = ?",
                    (key,),
                ).fetchone()
                after = (progress[0], progress[1]) if progress else ("", "")
                rows = self._execute(
                    conn,
                    "SELECT organization_id, event_id, window_title, metadata_json, app, event_type, source FROM evidence_events"
                    " WHERE (organization_id > ? OR (organization_id = ? AND event_id > ?))"
                    # Keep the newer broad title scan and include chat/explicit
                    # exclusions that may have no browser page or usable title.
                    f" AND (metadata_json LIKE ? OR metadata_json LIKE ? OR window_title <> '' OR {app_predicate})"
                    " ORDER BY organization_id, event_id LIMIT ?"
                    + (" FOR UPDATE" if self.is_postgres else ""),
                    (after[0], after[0], after[1], '%"page"%', '%"container_app"%', *app_patterns, int(batch_size)),
                ).fetchall()
                if not rows:
                    self._execute(
                        conn,
                        "INSERT INTO gateway_migrations(migration_key, applied_at) VALUES (?, ?) ON CONFLICT(migration_key) DO NOTHING",
                        (key, _now()),
                    )
                    self._execute(conn, "DELETE FROM gateway_migration_progress WHERE migration_key = ?", (key,))
                    return changed
                changed += self._reharden_rows(conn, rows)
                self._execute(
                    conn,
                    "INSERT INTO gateway_migration_progress(migration_key, last_organization_id, last_event_id)"
                    " VALUES (?, ?, ?) ON CONFLICT(migration_key) DO UPDATE SET"
                    " last_organization_id = excluded.last_organization_id, last_event_id = excluded.last_event_id",
                    (key, rows[-1][0], rows[-1][1]),
                )

    def evidence_rehardening_generation(self, organization_id: str) -> int:
        """Revision of committed browser privacy rewrites for this tenant."""
        with self.connect() as conn:
            row = self._execute(
                conn, "SELECT generation FROM organization_evidence_rehardening WHERE organization_id = ?",
                (organization_id,),
            ).fetchone()
        return int(row[0]) if row is not None else 0

    def _reharden_rows(self, conn, rows) -> int:
        changed = 0
        changed_organizations = set()
        for row in rows:
            org, event_id, title, raw, app, event_type, source = tuple(row)
            malformed = False
            try:
                meta = json.loads(raw or "{}")
            except (TypeError, ValueError, RecursionError):
                meta = {}
                malformed = True
            if not isinstance(meta, dict):
                meta = {}
                malformed = True
            before = {"window_title": title, "metadata": meta, "app": app,
                      "event_type": event_type, "source": source}
            # A corrupt metadata envelope cannot hide an independently
            # identifiable exclusion. Do not repair unrelated corrupt rows.
            if malformed and browser_or_explicit_exclusion_reason(before) is None:
                continue
            after = reharden_synced_browser_event(before)
            if after is before:
                continue
            new_meta = json.dumps(after.get("metadata") or {}, ensure_ascii=False)
            if (after.get("app") == app and after.get("window_title") == title
                    and not malformed and new_meta == json.dumps(meta, ensure_ascii=False)):
                continue
            # Do not overwrite another replica's newer projection or a row
            # that disappeared since this migration batch was selected.
            cur = self._execute(
                conn,
                "UPDATE evidence_events SET app = ?, window_title = ?, metadata_json = ?"
                " WHERE organization_id = ? AND event_id = ? AND metadata_json = ?"
                " AND (window_title = ? OR (window_title IS NULL AND CAST(? AS TEXT) IS NULL))"
                " AND (app = ? OR (app IS NULL AND CAST(? AS TEXT) IS NULL))",
                (after.get("app"), after.get("window_title"), new_meta, org, event_id, raw, title, title, app, app),
            )
            if cur.rowcount > 0:
                changed += cur.rowcount
                changed_organizations.add(org)
        # One increment per changed tenant per committed migration batch.
        # Rollback of the rewrite also rolls back the visibility revision.
        for org in sorted(changed_organizations):
            self._execute(
                conn,
                """INSERT INTO organization_evidence_rehardening(organization_id, generation)
                   VALUES (?, 1)
                   ON CONFLICT(organization_id) DO UPDATE
                   SET generation = organization_evidence_rehardening.generation + 1""",
                (org,),
            )
        return changed

    def _execute(self, conn, sql: str, params: tuple[Any, ...] = ()):
        if self.is_postgres:
            sql = sql.replace("?", "%s")
        return conn.execute(sql, params)

    @staticmethod
    def _row(row: Any, columns: list[str] | None = None) -> dict[str, Any]:
        if row is None:
            return {}
        if isinstance(row, sqlite3.Row):
            return dict(row)
        if hasattr(row, "keys"):
            return dict(row)
        if columns:
            return dict(zip(columns, row))
        return {}

    def put_token(
        self,
        *,
        token_id: str,
        token: str,
        token_type: str,
        organization_id: str,
        actor_id: str = "",
        device_id: str = "",
        scopes: set[str],
        replace_device: bool = False,
    ) -> None:
        with self.connect() as conn:
            if replace_device and token_type == "device":
                self._execute(
                    conn,
                    "UPDATE access_tokens SET revoked_at = ? WHERE organization_id = ? AND device_id = ? AND token_type = 'device' AND revoked_at IS NULL",
                    (_now(), organization_id, device_id),
                )
            self._execute(
                conn,
                """INSERT INTO access_tokens(token_id, token_hash, token_type, organization_id, actor_id, device_id, scopes_json, created_at, revoked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)""",
                (token_id, token_hash(token), token_type, organization_id, actor_id, device_id, json.dumps(sorted(scopes)), _now()),
            )

    def authenticate(self, token: str) -> Principal | None:
        if not token:
            return None
        with self.connect() as conn:
            cur = self._execute(
                conn,
                "SELECT token_id, token_type, organization_id, actor_id, device_id, scopes_json FROM access_tokens WHERE token_hash = ? AND revoked_at IS NULL",
                (token_hash(token),),
            )
            row = cur.fetchone()
            columns = [d[0] for d in cur.description] if cur.description else None
            data = self._row(row, columns)
            if data.get('token_type') == 'device' and self._inactive_device_roster(conn, data):
                return None
        if not data:
            return None
        try:
            scopes = frozenset(json.loads(data.get("scopes_json") or "[]"))
        except Exception:
            scopes = frozenset()
        # Never silently broaden an existing endpoint credential after upgrade.
        # Agent-session content is a distinct sensitivity class from structural
        # evidence, so older device tokens need explicit re-enrollment/rotation
        # before they can receive the new agent-sessions:write scope.
        return Principal(
            token_id=str(data["token_id"]),
            token_type=str(data["token_type"]),
            organization_id=str(data["organization_id"]),
            actor_id=str(data.get("actor_id") or ""),
            device_id=str(data.get("device_id") or ""),
            scopes=scopes,
        )

    def _inactive_device_roster(self, conn, data: dict[str, Any]) -> bool:
        """Known inactive roster identities cannot use an escaped old device key.

        The core Gateway also works without the optional roster. Detect its
        actual schema, caching only presence so a later schema install is seen.
        No email guessing or subject normalization establishes a device binding.
        """
        if not getattr(self, '_employee_roster_exists', False):
            if self.is_postgres:
                exists = conn.execute("SELECT to_regclass('gateway_employees') IS NOT NULL AND "
                                      "to_regclass('gateway_device_identity') IS NOT NULL").fetchone()[0]
            else:
                exists = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table' "
                    "AND name IN ('gateway_employees','gateway_device_identity')").fetchone()[0] == 2
            if not exists:
                return False
            self._employee_roster_exists = True
        return self._execute(conn, '''SELECT 1 FROM gateway_employees e
            WHERE e.organization_id=? AND e.status<>'active' AND
            (e.actor_id=? OR e.employee_id IN (SELECT employee_id FROM gateway_device_identity
                WHERE organization_id=? AND device_id=?)) LIMIT 1''',
            (data['organization_id'], data.get('actor_id') or '', data['organization_id'],
             data.get('device_id') or '')).fetchone() is not None

    def revoke_token(self, token_id: str) -> bool:
        with self.connect() as conn:
            cur = self._execute(
                conn,
                "UPDATE access_tokens SET revoked_at = ? WHERE token_id = ? AND revoked_at IS NULL",
                (_now(), token_id),
            )
            return bool(cur.rowcount)

    def insert_events(self, principal: Principal, events: list[dict[str, Any]], *,
                      upload_policy: dict[str, Any] | None = None) -> tuple[int, list[str]]:
        inserted = 0
        acknowledged: list[str] = []
        rows: list[tuple[Any, ...]] = []
        now = _now()
        with self.connect() as conn:
            for event in events:
                event_id = str(event.get("event_id") or "")
                if not event_id:
                    continue
                acknowledged.append(event_id)
                event = reharden_synced_browser_event(event)
                # Re-apply minimization after legacy browser hardening, which
                # can synthesize structural fields such as a root pathname.
                if upload_policy is not None:
                    event = enforce_structural_upload(event, upload_policy)
                rows.append((
                    event_id,
                    str(event.get("observed_at") or now),
                    str(event.get("schema_version") or "1.0"),
                    principal.organization_id,
                    principal.actor_id,
                    principal.device_id,
                    str(event.get("sensor_id") or ""),
                    str(event.get("source") or "desktop"),
                    str(event.get("session_id") or ""),
                    event.get("app"),
                    event.get("window_title"),
                    str(event.get("event_type") or "unknown"),
                    float(event.get("duration_seconds") or 0),
                    json.dumps(event.get("metadata") or {}, ensure_ascii=False),
                    now,
                ))
            columns = ("INSERT{} INTO evidence_events(event_id, observed_at, schema_version, organization_id, actor_id, "
                       "device_id, sensor_id, source, session_id, app, window_title, event_type, duration_seconds, "
                       "metadata_json, ingested_at) VALUES ")
            one = "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            if self.is_postgres:
                # One statement per chunk instead of one round trip per event; RETURNING counts only new rows.
                for start in range(0, len(rows), 500):
                    chunk = rows[start:start + 500]
                    sql = (columns.format("") + ", ".join([one] * len(chunk))
                           + " ON CONFLICT(organization_id, event_id) DO NOTHING RETURNING event_id")
                    cur = self._execute(conn, sql, tuple(v for row in chunk for v in row))
                    inserted += len(cur.fetchall())
            else:
                for row in rows:
                    cur = self._execute(conn, columns.format(" OR IGNORE") + one, row)
                    inserted += max(0, int(cur.rowcount or 0))
        return inserted, acknowledged

    def report_recorder_heartbeat(
        self, principal: Principal, *, collector_state: str,
        capture_policy: str, collector_age_seconds: int | None,
    ) -> None:
        """Only the enrolled device identity is trusted, never body-supplied IDs."""
        at = _now()
        with self.connect() as conn:
            # Fence the status write against credential replacement/revocation.
            # No provider or other slow work runs while this lock is held.
            if not self.is_postgres:
                conn.execute('BEGIN IMMEDIATE')
            active = self._execute(conn, """SELECT token_id FROM access_tokens
                WHERE token_id = ? AND organization_id = ? AND actor_id = ? AND device_id = ?
                AND token_type = 'device' AND revoked_at IS NULL""" +
                (' FOR UPDATE' if self.is_postgres else ''),
                (principal.token_id,principal.organization_id,principal.actor_id,principal.device_id)).fetchone()
            if not active:
                return
            self._execute(conn, """
                INSERT INTO recorder_heartbeats(
                    organization_id, actor_id, device_id, received_at,
                    collector_state, capture_policy, collector_age_seconds, device_token_id
                ) SELECT ?, ?, ?, ?, ?, ?, ?, ? WHERE EXISTS (
                    SELECT 1 FROM access_tokens t WHERE t.token_id = ?
                    AND t.organization_id = ? AND t.actor_id = ? AND t.device_id = ?
                    AND t.token_type = 'device' AND t.revoked_at IS NULL)
                ON CONFLICT(organization_id,actor_id,device_id)
                DO UPDATE SET received_at=excluded.received_at,
                  collector_state=excluded.collector_state,
                  capture_policy=excluded.capture_policy,
                  collector_age_seconds=excluded.collector_age_seconds,
                  device_token_id=excluded.device_token_id
            """, (
                principal.organization_id, principal.actor_id, principal.device_id,
                at, collector_state, capture_policy, collector_age_seconds, principal.token_id,
                principal.token_id, principal.organization_id, principal.actor_id, principal.device_id,
            ))

    def report_sync_health(
        self, principal: Principal, *, sync_state: str, unprocessed_local_events: int,
        quarantined_events: int, last_success_age_seconds: int | None, sync_error_present: bool,
    ) -> None:
        """Content-free sync counts, bound to the submitting active device credential."""
        at = _now()
        with self.connect() as conn:
            if not self.is_postgres:
                conn.execute('BEGIN IMMEDIATE')
            active = self._execute(conn, """SELECT token_id FROM access_tokens
                WHERE token_id = ? AND organization_id = ? AND actor_id = ? AND device_id = ?
                AND token_type = 'device' AND revoked_at IS NULL""" +
                (' FOR UPDATE' if self.is_postgres else ''),
                (principal.token_id,principal.organization_id,principal.actor_id,principal.device_id)).fetchone()
            if not active:
                return
            self._execute(conn, """
                INSERT INTO device_sync_health(
                    organization_id, actor_id, device_id, device_token_id, received_at, sync_state,
                    unprocessed_local_events, quarantined_events, last_success_age_seconds, sync_error_present
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(organization_id,actor_id,device_id)
                DO UPDATE SET device_token_id=excluded.device_token_id, received_at=excluded.received_at,
                  sync_state=excluded.sync_state, unprocessed_local_events=excluded.unprocessed_local_events,
                  quarantined_events=excluded.quarantined_events,
                  last_success_age_seconds=excluded.last_success_age_seconds,
                  sync_error_present=excluded.sync_error_present
            """, (
                principal.organization_id, principal.actor_id, principal.device_id, principal.token_id,
                at, sync_state, int(unprocessed_local_events), int(quarantined_events),
                last_success_age_seconds, 1 if sync_error_present else 0,
            ))

    def current_sync_health(self, conn: Any, organization_id: str) -> dict[tuple[str, str, str], dict[str, Any]]:
        """Reports keyed by (actor, device, credential) for still-active device credentials."""
        cur = self._execute(conn, """
            SELECT s.actor_id, s.device_id, s.device_token_id, s.received_at, s.sync_state,
                   s.unprocessed_local_events, s.quarantined_events, s.last_success_age_seconds,
                   s.sync_error_present
            FROM device_sync_health s JOIN access_tokens t
              ON t.token_id = s.device_token_id AND t.organization_id = s.organization_id
             AND t.actor_id = s.actor_id AND t.device_id = s.device_id
             AND t.token_type = 'device' AND t.revoked_at IS NULL
            WHERE s.organization_id = ?
        """, (organization_id,))
        columns = [d[0] for d in cur.description] if cur.description else None
        rows = [self._row(row, columns) for row in cur.fetchall()]
        return {(r["actor_id"], r["device_id"], r["device_token_id"]): r for r in rows}

    def actor_sync_health(self, *, organization_id: str, actor_id: str) -> list[dict[str, Any]]:
        """This actor's sync reports from still-active device credentials, with enrollment time."""
        with self.connect() as conn:
            cur = self._execute(conn, """
                SELECT s.received_at, s.sync_state, s.unprocessed_local_events, s.quarantined_events,
                       s.last_success_age_seconds, s.sync_error_present, t.created_at AS device_enrolled_at
                FROM device_sync_health s JOIN access_tokens t
                  ON t.token_id = s.device_token_id AND t.organization_id = s.organization_id
                 AND t.actor_id = s.actor_id AND t.device_id = s.device_id
                 AND t.token_type = 'device' AND t.revoked_at IS NULL
                WHERE s.organization_id = ? AND s.actor_id = ?
                ORDER BY s.received_at DESC LIMIT 20
            """, (organization_id, actor_id))
            columns = [d[0] for d in cur.description] if cur.description else None
            return [self._row(row, columns) for row in cur.fetchall()]

    def last_recorder_heartbeat(
        self, *, organization_id: str, actor_id: str,
    ) -> dict[str, Any] | None:
        """Latest report from this actor's still-enrolled device identity.

        Both times are generated by this database as UTC ISO strings. The
        consumer also validates aware timestamps and freshness independently.
        A report predating the current credential must not bury another device.
        """
        with self.connect() as conn:
            cur = self._execute(conn, """
                SELECT h.received_at, h.collector_state, h.capture_policy,
                       h.collector_age_seconds, t.created_at AS device_enrolled_at
                FROM recorder_heartbeats h JOIN access_tokens t
                  ON t.organization_id = h.organization_id AND t.actor_id = h.actor_id
                 AND t.device_id = h.device_id AND t.token_id = h.device_token_id AND t.token_type = 'device'
                 AND t.revoked_at IS NULL AND h.received_at >= t.created_at
                WHERE h.organization_id = ? AND h.actor_id = ?
                ORDER BY h.received_at DESC, t.created_at DESC LIMIT 1
            """, (organization_id, actor_id))
            row = cur.fetchone()
            columns = [d[0] for d in cur.description] if cur.description else None
        return self._row(row, columns) if row else None

    def insert_agent_session_messages(self, principal: Principal, items: list[dict[str, Any]]) -> tuple[int, list[str]]:
        inserted = 0
        acknowledged: list[str] = []
        now = _now()
        with self.connect() as conn:
            for item in items:
                message_ref = str(item.get("message_ref") or "")
                session_ref = str(item.get("session_ref") or "")
                if not message_ref or not session_ref:
                    continue
                acknowledged.append(message_ref)
                params = (
                    principal.organization_id, message_ref, session_ref,
                    str(item.get("observed_at") or now), principal.actor_id, principal.device_id,
                    str(item.get("source") or "")[:80], str(item.get("workspace_ref") or "")[:80],
                    str(item.get("role") or "")[:20], str(item.get("content") or "")[:20000], now,
                )
                sql = (
                    """INSERT INTO agent_session_messages(organization_id, message_ref, session_ref, observed_at, actor_id, device_id, source, workspace_ref, role, content, ingested_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(organization_id, message_ref) DO NOTHING"""
                    if self.is_postgres else
                    """INSERT OR IGNORE INTO agent_session_messages(organization_id, message_ref, session_ref, observed_at, actor_id, device_id, source, workspace_ref, role, content, ingested_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
                )
                cur = self._execute(conn, sql, params)
                inserted += max(0, int(cur.rowcount or 0))
        return inserted, acknowledged

    def agent_session_message_rows(
        self, *, organization_id: str, actor_id: str | None = None, source: str | None = None,
        workspace_ref: str | None = None, session_ref: str | None = None, limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses = ["organization_id = ?"]
        params: list[Any] = [organization_id]
        for key, value in (("actor_id", actor_id), ("source", source), ("workspace_ref", workspace_ref), ("session_ref", session_ref)):
            if value:
                clauses.append(f"{key} = ?")
                params.append(value)
        sql = f"SELECT organization_id, message_ref, session_ref, observed_at, actor_id, device_id, source, workspace_ref, role, content FROM agent_session_messages WHERE {' AND '.join(clauses)} ORDER BY observed_at DESC, message_ref DESC LIMIT ?"
        params.append(max(1, min(int(limit), 1000)))
        with self.connect() as conn:
            cur = self._execute(conn, sql, tuple(params))
            rows = cur.fetchall()
            columns = [d[0] for d in cur.description] if cur.description else None
        values = [self._row(row, columns) for row in rows]
        values.reverse()
        return values

    def trace_rows(
        self,
        *,
        organization_id: str,
        since: str | None = None,
        until: str | None = None,
        after_at: str | None = None,
        after_event_id: str | None = None,
        query: str | None = None,
        actor_id: str | None = None,
        device_id: str | None = None,
        session_id: str | None = None,
        event_type: str | None = None,
        limit: int = 101,
        descending: bool = False,
        agent_only: bool = False,
        single_statement_source: bool = False,
    ) -> list[dict[str, Any]]:
        # Internal bounded proposal reads use one SELECT rather than mixing
        # snapshots across cursor pages. Ordinary trace callers retain their
        # smaller limit and cannot enable this via the public trace API.
        if single_statement_source and (after_at or after_event_id):
            raise ValueError("single-statement evidence reads cannot use a cursor")
        clauses = ["organization_id = ?"]
        params: list[Any] = [organization_id]
        # observed_at is intentionally stored as portable ISO text. Valid ISO
        # instants can have different textual spellings (Z, +00:00, fractional
        # seconds), so lexical comparison can duplicate/skip cursor rows. Parse
        # instants in the database for bounds, cursor progression, and ordering.
        instant = "CAST(observed_at AS TIMESTAMPTZ)" if self.is_postgres else SQLITE_OBSERVED_INSTANT
        value = "CAST(? AS TIMESTAMPTZ)" if self.is_postgres else "julianday(?)"
        if since:
            clauses.append(f"{instant} >= {value}")
            params.append(since)
        if until:
            clauses.append(f"{instant} <= {value}")
            params.append(until)
        if actor_id:
            clauses.append("actor_id = ?")
            params.append(actor_id)
        if device_id:
            clauses.append("device_id = ?")
            params.append(device_id)
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        if agent_only:
            clauses.append(AGENT_RECALL_PREDICATE)
        if query:
            like = f"%{query}%"
            clauses.append("(COALESCE(app,'') LIKE ? OR COALESCE(window_title,'') LIKE ? OR event_type LIKE ? OR metadata_json LIKE ?)")
            params.extend([like, like, like, like])
        comparison, order = ("<", "DESC") if descending else (">", "ASC")
        if after_at:
            # Give the optimizer an explicit inclusive instant range. The
            # disjunction still enforces the strict event-ID tie-breaker.
            clauses.append(f"{instant} {comparison}= {value}")
            params.append(after_at)
            clauses.append(f"({instant} {comparison} {value} OR ({instant} = {value} AND event_id {comparison} ?))")
            params.extend([after_at, after_at, after_event_id or ""])
        sql = f"SELECT * FROM evidence_events WHERE {' AND '.join(clauses)} ORDER BY {instant} {order}, event_id {order} LIMIT ?"
        params.append(max(1, min(int(limit), 100_001 if single_statement_source else 5001)))
        with self.connect() as conn:
            if single_statement_source and self.is_postgres:
                # A server-side cursor prevents libpq from materializing the
                # entire bounded result before Python can enforce the byte cap.
                # FETCH batches consume one SELECT's snapshot, not new queries.
                with conn.cursor(name="owg_proposal_source") as cur:
                    cur.itersize = 8
                    cur.execute(sql.replace("?", "%s"), tuple(params))
                    columns = [d[0] for d in cur.description] if cur.description else None
                    return _bounded_proposal_rows(cur, columns, self._row)
            cur = self._execute(conn, sql, tuple(params))
            columns = [d[0] for d in cur.description] if cur.description else None
            if single_statement_source:
                return _bounded_proposal_rows(cur, columns, self._row)
            rows = cur.fetchall()
        return [self._row(row, columns) for row in rows]

    def recent_rows(
        self,
        *,
        organization_id: str,
        actor_id: str | None = None,
        device_id: str | None = None,
        limit: int = 50,
        exclude_event_types: tuple[str, ...] = (),
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["organization_id = ?"]
        params: list[Any] = [organization_id]
        if actor_id:
            clauses.append("actor_id = ?")
            params.append(actor_id)
        if device_id:
            clauses.append("device_id = ?")
            params.append(device_id)
        instant = "CAST(observed_at AS TIMESTAMPTZ)" if self.is_postgres else SQLITE_OBSERVED_INSTANT
        if exclude_event_types:
            clauses.append("event_type NOT IN (" + ",".join("?" for _ in exclude_event_types) + ")")
            params.extend(exclude_event_types)
        if since:
            bound = "CAST(? AS TIMESTAMPTZ)" if self.is_postgres else "julianday(?)"
            clauses.append(f"{instant} >= {bound}")
            params.append(since)
        sql = f"SELECT * FROM evidence_events WHERE {' AND '.join(clauses)} ORDER BY {instant} DESC, event_id DESC LIMIT ?"
        params.append(max(1, min(int(limit), 500)))
        with self.connect() as conn:
            cur = self._execute(conn, sql, tuple(params))
            rows = cur.fetchall()
            columns = [d[0] for d in cur.description] if cur.description else None
        values = [self._row(row, columns) for row in rows]
        values.reverse()
        return values

    def set_policy(self, organization_id: str, policy: dict[str, Any]) -> dict[str, Any]:
        normalized = normalize_policy(policy)
        payload = json.dumps(normalized, ensure_ascii=False)
        with self.connect() as conn:
            if self.is_postgres:
                self._execute(
                    conn,
                    """INSERT INTO organization_policies(organization_id, policy_json, updated_at) VALUES (?, ?, ?) ON CONFLICT(organization_id) DO UPDATE SET policy_json = EXCLUDED.policy_json, updated_at = EXCLUDED.updated_at""",
                    (organization_id, payload, _now()),
                )
            else:
                self._execute(
                    conn,
                    """INSERT INTO organization_policies(organization_id, policy_json, updated_at) VALUES (?, ?, ?) ON CONFLICT(organization_id) DO UPDATE SET policy_json = excluded.policy_json, updated_at = excluded.updated_at""",
                    (organization_id, payload, _now()),
                )
        return normalized

    def get_policy(self, organization_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            cur = self._execute(conn, "SELECT policy_json FROM organization_policies WHERE organization_id = ?", (organization_id,))
            row = cur.fetchone()
            columns = [d[0] for d in cur.description] if cur.description else None
        data = self._row(row, columns)
        if not data:
            return dict(DEFAULT_ORGANIZATION_POLICY)
        try:
            return normalize_policy(json.loads(data.get("policy_json") or "{}"))
        except Exception:
            return dict(DEFAULT_ORGANIZATION_POLICY)

    def audit(
        self,
        *,
        organization_id: str,
        principal_id: str,
        action: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        if principal_id == "gateway-admin":
            # Record the named administrator behind a shared admin check.
            from .admin_accounts import current_admin

            admin = current_admin()
            if admin is not None:
                principal_id = admin.audit_id
        with self.connect() as conn:
            self._execute(
                conn,
                "INSERT INTO audit_log(observed_at, organization_id, principal_id, action, details_json) VALUES (?, ?, ?, ?, ?)",
                (_now(), organization_id, principal_id, action, json.dumps(details or {}, ensure_ascii=False)),
            )

    def audit_rows(self, organization_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            cur = self._execute(
                conn,
                "SELECT observed_at, principal_id, action, details_json FROM audit_log WHERE organization_id = ? ORDER BY id DESC LIMIT ?",
                (organization_id, max(1, min(int(limit), 1000))),
            )
            rows = cur.fetchall()
            columns = [d[0] for d in cur.description] if cur.description else None
        result: list[dict[str, Any]] = []
        for row in rows:
            data = self._row(row, columns)
            try:
                data["details"] = json.loads(data.pop("details_json") or "{}")
            except Exception:
                data["details"] = {}
            result.append(data)
        return result
