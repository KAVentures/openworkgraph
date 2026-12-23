"""Separately opted-in, personal-account cloud storage for redacted browser text.

Reuse the authenticated Gateway, without a new relay key, poll queue, or
full-history upload. No enterprise support: organization policy/legal review
must precede any managed-device content sharing.
"""
from __future__ import annotations

import json
import os
import re
import ipaddress
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from .auth import Principal
from .db import GatewayDB
from shared.work_text_context import bounded_context

CONSENT_VERSION = "cloud-work-text-v1"
MAX_BATCH = 50
MAX_MANIFEST = 500
MAX_BODY = 1600
RETENTION_DAYS = 7
MAX_ACCOUNT_ROWS = 500
MAX_ACCOUNT_STORAGE_BYTES = 500_000
MAX_APPROVED_DEVICES = 10
SQL_SCHEMA = """
CREATE TABLE IF NOT EXISTS cloud_work_text (
 organization_id TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 device_id TEXT NOT NULL,
 item_ref TEXT NOT NULL,
 public_ref TEXT NOT NULL,
 observed_at TEXT NOT NULL,
 expires_at TEXT NOT NULL,
 hostname TEXT NOT NULL,
 page_title TEXT NOT NULL,
 kind TEXT NOT NULL,
 redacted_text TEXT NOT NULL,
 context_json TEXT NOT NULL DEFAULT '{}',
 PRIMARY KEY (organization_id, actor_id, device_id, item_ref)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cloud_work_text_public_ref ON cloud_work_text
 (organization_id, actor_id, public_ref);
CREATE INDEX IF NOT EXISTS idx_cloud_work_text_actor ON cloud_work_text
 (organization_id, actor_id, expires_at, observed_at);
CREATE INDEX IF NOT EXISTS idx_cloud_work_text_expiry ON cloud_work_text (expires_at);
CREATE TABLE IF NOT EXISTS cloud_work_text_grants (
 organization_id TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 device_id TEXT NOT NULL,
 consent_version TEXT NOT NULL,
 granted_at TEXT NOT NULL,
 refreshed_at TEXT NOT NULL,
 PRIMARY KEY (organization_id, actor_id, device_id)
);
CREATE TABLE IF NOT EXISTS cloud_work_text_revocations (
 organization_id TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 device_id TEXT NOT NULL,
 revoked_at TEXT NOT NULL,
 PRIMARY KEY (organization_id, actor_id, device_id)
);
CREATE TABLE IF NOT EXISTS cloud_work_text_account_revocations (
 organization_id TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 revoked_at TEXT NOT NULL,
 PRIMARY KEY (organization_id, actor_id)
);
CREATE TABLE IF NOT EXISTS cloud_work_text_account_reapprovals (
 organization_id TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 approved_at TEXT NOT NULL,
 consent_version TEXT NOT NULL,
 PRIMARY KEY (organization_id, actor_id)
);
CREATE TABLE IF NOT EXISTS cloud_work_text_device_approvals (
 organization_id TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 device_id TEXT NOT NULL,
 token_id TEXT NOT NULL,
 consent_version TEXT NOT NULL,
 approved_at TEXT NOT NULL,
 PRIMARY KEY (organization_id, actor_id, device_id)
);
CREATE TABLE IF NOT EXISTS cloud_work_text_actor_mutex (
 organization_id TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 PRIMARY KEY (organization_id, actor_id)
);
"""
_SECRET_RE = re.compile(
    r"(?i)(?:-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\bsk-[a-z0-9_-]{18,}|"
    r"\b(?:sk|ghp|gho|ghu|ghs|ghr)_[a-z0-9_-]{20,}|"
    r"\b(?:api[_ -]?key|access[_ -]?token|secret[_ -]?key|password)"
    r"\s*[:=]\s*\S{5,})"
)
_BAD_HOSTS = (
    "accounts.google.com", "login.microsoftonline.com", "account.microsoft.com",
    "bankid.se", "bankid.com", "1177.se", "paypal.com", "stripe.com",
    "wise.com", "klarna.com",
)


def available() -> bool:
    # Operator-controlled product/legal readiness gate, OFF by default.
    return os.getenv("OWG_CLOUD_WORK_TEXT_ENABLED", "").strip().lower() in {"1", "true", "yes"}


def status(db: GatewayDB, *, organization_id: str, actor_id: str) -> dict[str, Any]:
    """Describe hosted visibility without enabling capture, reads or sync."""
    if not available():
        return {"status": "operator_disabled", "local_capture_state": "unknown"}
    if not _personal(organization_id, actor_id):
        return {"status": "personal_accounts_only", "local_capture_state": "unknown"}
    with db.connect() as conn:
        if not _eligible(db, organization_id, actor_id, conn):
            return {"status": "not_enabled", "local_capture_state": "unknown",
                    "requires_separate_device_and_local_consent": True}
        cur = db._execute(conn, """SELECT COUNT(*), MAX(observed_at) FROM cloud_work_text
            WHERE organization_id=? AND actor_id=? AND expires_at > ?""",
            (organization_id, actor_id, _now().isoformat()))
        row = cur.fetchone()
    return {"status": "ready" if row[0] else "enabled_no_retained_snapshots",
            "retained_snapshots": row[0], "latest_snapshot_at": row[1],
            "local_capture_state": "unknown", "retention_days": RETENTION_DAYS,
            "complete_page_content": False}


def account_status(db: GatewayDB, *, organization_id: str, actor_id: str) -> dict[str, Any]:
    if not _personal(organization_id, actor_id):
        raise PermissionError("personal account required")
    with db.connect() as conn:
        cur = db._execute(conn, """SELECT t.device_id,
            MAX(CASE WHEN a.token_id=t.token_id AND a.consent_version=? THEN 1 ELSE 0 END)
            FROM access_tokens t LEFT JOIN cloud_work_text_device_approvals a
            ON a.organization_id=t.organization_id AND a.actor_id=t.actor_id AND a.device_id=t.device_id
            WHERE t.organization_id=? AND t.actor_id=? AND t.token_type='device'
            AND t.revoked_at IS NULL GROUP BY t.device_id ORDER BY t.device_id LIMIT 50""",
            (CONSENT_VERSION, organization_id, actor_id))
        devices = [{"device_id": row[0], "approved": bool(row[1])} for row in cur.fetchall()]
    return {**status(db, organization_id=organization_id, actor_id=actor_id),
            "operator_available": available(), "devices": devices,
            "consent_version": CONSENT_VERSION}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: str) -> datetime:
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp must have a timezone")
    return dt.astimezone(timezone.utc)


def _personal(org: str, actor: str) -> bool:
    return org.startswith("oauth-sub:") and org == actor


def _device(p: Principal) -> None:
    if p.token_type != "device" or "evidence:write" not in p.scopes or not p.device_id:
        raise PermissionError("a linked device is required")
    if not _personal(p.organization_id, p.actor_id):
        raise PermissionError("cloud text sharing is not available to organizations")


def _guard() -> None:
    if not available():
        raise RuntimeError("Cloud work-text sharing is unavailable")


def init_schema(db: GatewayDB) -> None:
    # Deliberately separate from the canonical event schema.
    with db.connect() as conn:
        db.take_turns_changing_schema(conn)
        for sql in (p.strip() for p in SQL_SCHEMA.split(";") if p.strip()):
            db._execute(conn, sql)
        if db.is_postgres:
            exists = db._execute(conn, """SELECT 1 FROM information_schema.columns
                WHERE table_schema=current_schema() AND table_name='cloud_work_text'
                AND column_name='context_json'""").fetchone()
            if not exists:
                db._execute(conn, "ALTER TABLE cloud_work_text ADD COLUMN IF NOT EXISTS context_json TEXT NOT NULL DEFAULT '{}'")
        elif "context_json" not in {str(row[1]) for row in db._execute(conn, "PRAGMA table_info(cloud_work_text)").fetchall()}:
            db._execute(conn, "ALTER TABLE cloud_work_text ADD COLUMN context_json TEXT NOT NULL DEFAULT '{}'")
        # Upgrade any prerelease database created before OAuth grants were
        # tied to a specific enrolled token. Old grants remain invalid (empty
        # token_id) until the user approves the device again.
        if db.is_postgres:
            # Avoid an unconditional ALTER on each serverless cold start.
            exists = db._execute(conn, """SELECT 1 FROM information_schema.columns
                WHERE table_schema=current_schema()
                AND table_name='cloud_work_text_device_approvals'
                AND column_name='token_id'""").fetchone()
            if not exists:
                db._execute(conn, """ALTER TABLE cloud_work_text_device_approvals
                    ADD COLUMN IF NOT EXISTS token_id TEXT NOT NULL DEFAULT ''""")
        else:
            columns = {str(row[1]) for row in db._execute(
                conn, "PRAGMA table_info(cloud_work_text_device_approvals)"
            ).fetchall()}
            if "token_id" not in columns:
                db._execute(conn, """ALTER TABLE cloud_work_text_device_approvals
                    ADD COLUMN token_id TEXT NOT NULL DEFAULT ''""")


def _lock_actor(db: GatewayDB, conn: Any, org: str, actor: str) -> None:
    """Serialize content writes, deletions and approvals across deployments.

    A PostgreSQL row lock protects against a concurrent device upload racing
    an OAuth account deletion. SQLite's insert/upsert obtains a writer lock.
    No other Gateway data plane is modified or serialized by this mechanism.
    """
    db._execute(conn, """INSERT INTO cloud_work_text_actor_mutex
        (organization_id, actor_id) VALUES (?,?)
        ON CONFLICT(organization_id,actor_id) DO NOTHING""", (org, actor))
    if db.is_postgres:
        db._execute(conn, """SELECT actor_id FROM cloud_work_text_actor_mutex
            WHERE organization_id=? AND actor_id=? FOR UPDATE""", (org, actor))


def _purge(db: GatewayDB, conn: Any) -> None:
    db._execute(conn, "DELETE FROM cloud_work_text WHERE expires_at <= ?", (_now().isoformat(),))


def _item(value: Any, *, consent_since: datetime) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError("invalid text item")
    if set(value) - {"ref", "observed_at", "hostname", "page_title", "kind", "redacted_text", "context"}:
        raise ValueError("unexpected cloud text fields")
    ref = str(value.get("ref") or "")
    host = str(value.get("hostname") or "").lower().strip().rstrip(".")
    title = str(value.get("page_title") or "")
    kind = str(value.get("kind") or "")
    content = str(value.get("redacted_text") or "")
    context = bounded_context(value.get("context"))
    input_characters = len(content)
    if not re.fullmatch(r"owg:wt:[1-9][0-9]{0,11}", ref):
        raise ValueError("invalid local text reference")
    if not re.fullmatch(r"[a-z0-9.-]{1,255}", host) or ".." in host:
        raise ValueError("invalid page host")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP-host content is excluded")
    if re.search(r"(?i)\b(?:password|patient.record|medical.record|banking)\b", title):
        raise ValueError("sensitive page title is excluded")
    if any(host == h or host.endswith("." + h) for h in _BAD_HOSTS):
        raise ValueError("sensitive host is excluded")
    if len(title) > 160 or kind not in {"page", "draft"} or not content or len(content) > MAX_BODY:
        raise ValueError("invalid bounded redacted text")
    if _SECRET_RE.search(content) or _SECRET_RE.search(title):
        raise ValueError("credential-like page title or text is excluded")
    # Cloud redaction must never consult desktop-only settings, identity
    # registries, local privacy keys or a shared on-disk profile. The public
    # projector already works in isolated hosted MCP deployments. Give this
    # ingestion pass an ephemeral secret: tokens cannot become cross-tenant
    # stable identity links, and no key is persisted or operator-managed.
    from .plugin_redaction import PublicRedactor
    try:
        cleaner = PublicRedactor(secret=secrets.token_urlsafe(32), principal="cloud-ingest")
        content = cleaner.text(content, max_chars=MAX_BODY)
        title = cleaner.text(title, max_chars=160)
    except Exception as exc:
        raise ValueError("cloud-side text redaction failed") from exc
    if not content or _SECRET_RE.search(content) or _SECRET_RE.search(title):
        raise ValueError("cloud text failed security screening")
    seen = _iso(str(value.get("observed_at") or ""))
    now = _now()
    if seen < consent_since or seen < now - timedelta(days=RETENTION_DAYS) or seen > now + timedelta(minutes=5):
        raise ValueError("snapshot outside consent or retention window")
    context["sync_truncated"] = bool(context.get("sync_truncated")) or input_characters > 1200
    context["synced_characters"] = len(content)
    return {
        "ref": ref, "observed_at": seen.isoformat(), "hostname": host,
        "page_title": title, "kind": kind, "redacted_text": content,
        "expires_at": (seen + timedelta(days=RETENTION_DAYS)).isoformat(),
        "context_json": json.dumps(context),
    }


def validate_device_approval(db: GatewayDB, *, organization_id: str, actor_id: str,
                             device_id: str, consent_version: str) -> None:
    """Preflight the identity before an OAuth approval alters any account state."""
    _guard()
    if not _personal(organization_id, actor_id) or consent_version != CONSENT_VERSION:
        raise PermissionError("personal OAuth approval with current notice required")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,159}", device_id):
        raise ValueError("invalid enrolled device ID")
    with db.connect() as conn:
        cur = db._execute(conn, """SELECT scopes_json FROM access_tokens
            WHERE organization_id=? AND actor_id=? AND device_id=?
            AND token_type='device' AND revoked_at IS NULL""",
            (organization_id, actor_id, device_id))
        valid = any("evidence:write" in json.loads(str(row[0]))
                    for row in cur.fetchall())
        if not valid:
            raise PermissionError("device must be actively enrolled to this OAuth account")


def approve_device(db: GatewayDB, *, organization_id: str, actor_id: str,
                   device_id: str, consent_version: str) -> dict[str, Any]:
    """Authorize one enrolled device from an independent signed-in OAuth action.

    A device bearer and client-supplied consent timestamp cannot mint this grant.
    Account deletion and device revocation erase it, including across offline
    devices. Fresh OAuth approval is required to enable that device again.
    """
    _guard()
    if not _personal(organization_id, actor_id) or consent_version != CONSENT_VERSION:
        raise PermissionError("personal OAuth approval with current notice required")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,159}", device_id):
        raise ValueError("invalid enrolled device ID")
    with db.connect() as conn:
        _lock_actor(db, conn, organization_id, actor_id)
        cur = db._execute(conn, """SELECT approved_at,consent_version
            FROM cloud_work_text_account_reapprovals
            WHERE organization_id=? AND actor_id=?""", (organization_id, actor_id))
        account_approval = cur.fetchone()
        if not account_approval or str(account_approval[1]) != CONSENT_VERSION:
            raise PermissionError("OAuth account cloud-text approval is required")
        cur = db._execute(conn, """SELECT token_id,scopes_json FROM access_tokens
            WHERE organization_id=? AND actor_id=? AND device_id=?
            AND token_type='device' AND revoked_at IS NULL
            ORDER BY created_at DESC,token_id DESC""",
            (organization_id, actor_id, device_id))
        enrolled = next((row for row in cur.fetchall()
                         if "evidence:write" in json.loads(str(row[1]))), None)
        if not enrolled:
            raise PermissionError("device must be actively enrolled to this OAuth account")
        cur = db._execute(conn, """SELECT 1 FROM cloud_work_text_device_approvals
            WHERE organization_id=? AND actor_id=? AND device_id=?""",
            (organization_id, actor_id, device_id))
        existing = cur.fetchone()
        if not existing:
            cur = db._execute(conn, """SELECT COUNT(*) FROM cloud_work_text_device_approvals
                WHERE organization_id=? AND actor_id=?""", (organization_id, actor_id))
            if int(cur.fetchone()[0]) >= MAX_APPROVED_DEVICES:
                raise ValueError("maximum number of approved cloud-text devices reached")
        now = _now().isoformat()
        db._execute(conn, """INSERT INTO cloud_work_text_device_approvals
            (organization_id,actor_id,device_id,token_id,consent_version,approved_at)
            VALUES (?,?,?,?,?,?)
            ON CONFLICT(organization_id,actor_id,device_id) DO UPDATE SET
            token_id=excluded.token_id,
            consent_version=excluded.consent_version,approved_at=excluded.approved_at""",
            (organization_id, actor_id, device_id, str(enrolled[0]), CONSENT_VERSION, now))
    return {"status": "device_approved", "device_id": device_id,
            "notice_version": CONSENT_VERSION}


def sync(db: GatewayDB, p: Principal, *, items: Any, active_refs: Any,
         consent_version: str, granted_at: str) -> dict[str, Any]:
    _guard()
    _device(p)
    if consent_version != CONSENT_VERSION:
        raise PermissionError("explicit current content-sharing acknowledgement required")
    if not isinstance(items, list) or len(items) > MAX_BATCH:
        raise ValueError("too many text snapshots")
    if not isinstance(active_refs, list) or len(active_refs) > MAX_MANIFEST:
        raise ValueError("invalid active text manifest")
    refs = [str(x) for x in active_refs]
    if len(set(refs)) != len(refs) or any(not re.fullmatch(r"owg:wt:[1-9][0-9]{0,11}", x) for x in refs):
        raise ValueError("invalid text reference manifest")
    consent_since = _iso(granted_at)
    if consent_since > _now() + timedelta(minutes=5) or consent_since.year < 2020:
        raise ValueError("consent date out of range")
    rows = [_item(x, consent_since=consent_since) for x in items]
    if any(row["ref"] not in refs for row in rows):
        raise ValueError("uploaded item not in manifest")
    org, actor, device = p.organization_id, p.actor_id, p.device_id
    with db.connect() as conn:
        _lock_actor(db, conn, org, actor)
        _purge(db, conn)
        # Cloud account deletion must be effective even when all desktop
        # recorders are offline. Old device uploads cannot resurrect the corpus.
        cur = db._execute(conn, """SELECT revoked_at FROM cloud_work_text_account_revocations
            WHERE organization_id=? AND actor_id=?""", (org, actor))
        account_revocation = cur.fetchone()
        cur = db._execute(conn, """SELECT approved_at, consent_version
            FROM cloud_work_text_account_reapprovals
            WHERE organization_id=? AND actor_id=?""", (org, actor))
        approval = cur.fetchone()
        # A device credential alone is insufficient: this server-side grant
        # must be created by an independently authenticated OAuth account
        # action. Older installations have no grant and therefore fail closed.
        if not approval or str(approval[1]) != CONSENT_VERSION:
            if account_revocation:
                raise PermissionError(
                    "Cloud text was deleted from this account; OAuth reauthorization required"
                )
            raise PermissionError("OAuth cloud work-text approval required before upload")
        cur = db._execute(conn, """SELECT approved_at,consent_version,token_id
            FROM cloud_work_text_device_approvals
            WHERE organization_id=? AND actor_id=? AND device_id=?""",
            (org, actor, device))
        device_approval = cur.fetchone()
        if (not device_approval or str(device_approval[1]) != CONSENT_VERSION
                or str(device_approval[2]) != p.token_id):
            raise PermissionError("OAuth device-specific cloud-text approval required")
        if account_revocation:
            # A durable deletion tombstone survives account reauthorization.
            # Both the OAuth approval and desktop grant must be newer than it.
            revoked_at = _iso(str(account_revocation[0]))
            if (_iso(str(approval[0])) <= revoked_at
                    or _iso(str(device_approval[0])) <= revoked_at
                    or consent_since <= revoked_at):
                raise PermissionError(
                    "Cloud text was deleted from this account; OAuth reauthorization required; "
                    "fresh local grant required"
                )
        # Revocation is durable: delayed/retried requests must not resurrect
        # data after a successful device revoke.
        cur = db._execute(conn, """SELECT revoked_at FROM cloud_work_text_revocations
            WHERE organization_id=? AND actor_id=? AND device_id=?""", (org, actor, device))
        revocation = cur.fetchone()
        if revocation and consent_since <= _iso(str(revocation[0])):
            raise PermissionError("Cloud work-text consent has been revoked; grant it again on this desktop")
        cur = db._execute(conn, """SELECT granted_at FROM cloud_work_text_grants
            WHERE organization_id=? AND actor_id=? AND device_id=?""", (org, actor, device))
        old = cur.fetchone()
        if old:
            previous_grant = _iso(str(old[0]))
            if consent_since < previous_grant:
                raise PermissionError("Previous consent epoch cannot be replayed")
            if consent_since > previous_grant:
                db._execute(conn, """DELETE FROM cloud_work_text WHERE
                    organization_id=? AND actor_id=? AND device_id=?""", (org, actor, device))
        db._execute(conn, """INSERT INTO cloud_work_text_grants
            (organization_id, actor_id, device_id, consent_version, granted_at, refreshed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(organization_id,actor_id,device_id) DO UPDATE SET
            consent_version=excluded.consent_version,
            granted_at=excluded.granted_at,
            refreshed_at=excluded.refreshed_at""",
            (org, actor, device, consent_version, consent_since.isoformat(), _now().isoformat()))
        for row in rows:
            db._execute(conn, """INSERT INTO cloud_work_text
                (organization_id, actor_id, device_id, item_ref, public_ref, observed_at,
                 expires_at, hostname, page_title, kind, redacted_text, context_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(organization_id,actor_id,device_id,item_ref)
                DO UPDATE SET observed_at=excluded.observed_at, expires_at=excluded.expires_at,
                  hostname=excluded.hostname, page_title=excluded.page_title,
                  kind=excluded.kind, redacted_text=excluded.redacted_text,
                  context_json=excluded.context_json""",
                (org, actor, device, row["ref"], secrets.token_urlsafe(18),
                 row["observed_at"], row["expires_at"],
                 row["hostname"], row["page_title"], row["kind"], row["redacted_text"], row["context_json"]))
        # Manifest reconciliation propagates local deletions and Never record
        # changes without having to upload an entire text corpus again.
        if refs:
            where = ",".join("?" for _ in refs)
            db._execute(conn, f"""DELETE FROM cloud_work_text WHERE
                organization_id=? AND actor_id=? AND device_id=? AND item_ref NOT IN ({where})""",
                (org, actor, device, *refs))
        else:
            db._execute(conn, """DELETE FROM cloud_work_text WHERE
                organization_id=? AND actor_id=? AND device_id=?""", (org, actor, device))
        # All devices of this actor share the same bounded storage budget.
        # The actor row lock ensures concurrent writers cannot both pass the cap.
        # A quota failure rolls back this transaction (including new rows).
        # Measure actual UTF-8 storage bytes on both supported databases.
        size = (lambda field: f"OCTET_LENGTH({field})") if db.is_postgres else (
            lambda field: f"LENGTH(CAST({field} AS BLOB))"
        )
        byte_expr = " + ".join(size(field) for field in (
            "redacted_text", "page_title", "hostname",
        ))
        cur = db._execute(conn, f"""SELECT COUNT(*),COALESCE(SUM({byte_expr}),0)
            FROM cloud_work_text WHERE organization_id=? AND actor_id=?""",
            (org, actor))
        count, stored_bytes = cur.fetchone()
        if int(count) > MAX_ACCOUNT_ROWS or int(stored_bytes) > MAX_ACCOUNT_STORAGE_BYTES:
            raise ValueError("account cloud-text storage quota exceeded")
        cur = db._execute(conn, """SELECT item_ref FROM cloud_work_text WHERE
            organization_id=? AND actor_id=? AND device_id=? AND expires_at > ?""",
            (org, actor, device, _now().isoformat()))
        known = {str(r[0]) for r in cur.fetchall()}
    # The worker fills any remaining references in small batches.
    return {"status": "synced", "uploaded": len(rows),
            "missing_refs": [x for x in refs if x not in known][:MAX_BATCH]}


def revoke(db: GatewayDB, p: Principal) -> dict[str, Any]:
    _device(p)
    with db.connect() as conn:
        _lock_actor(db, conn, p.organization_id, p.actor_id)
        cur = db._execute(conn, """DELETE FROM cloud_work_text WHERE
            organization_id=? AND actor_id=? AND device_id=?""",
            (p.organization_id, p.actor_id, p.device_id))
        count = max(0, int(cur.rowcount or 0))
        db._execute(conn, """DELETE FROM cloud_work_text_grants WHERE
            organization_id=? AND actor_id=? AND device_id=?""",
            (p.organization_id, p.actor_id, p.device_id))
        db._execute(conn, """DELETE FROM cloud_work_text_device_approvals WHERE
            organization_id=? AND actor_id=? AND device_id=?""",
            (p.organization_id, p.actor_id, p.device_id))
        # Remember a server-generated revocation boundary instead of dropping
        # all knowledge of the old grant. This blocks stale in-flight writes.
        db._execute(conn, """INSERT INTO cloud_work_text_revocations
            (organization_id, actor_id, device_id, revoked_at) VALUES (?,?,?,?)
            ON CONFLICT(organization_id,actor_id,device_id) DO UPDATE SET
            revoked_at=excluded.revoked_at""",
            (p.organization_id, p.actor_id, p.device_id, _now().isoformat()))
    return {"status": "revoked", "deleted": count}


def delete_account(db: GatewayDB, *, organization_id: str, actor_id: str) -> dict[str, Any]:
    """Delete an OAuth-authenticated personal account's cloud work text now.

    Also creates a server-side consent boundary. A desktop still holding an
    older grant must not restore cloud data while the user is offline.
    Only a *new* separately confirmed desktop grant can resume sharing.
    """
    if not _personal(organization_id, actor_id):
        raise PermissionError("only personal OAuth actors may delete their cloud work text")
    now = _now().isoformat()
    with db.connect() as conn:
        _lock_actor(db, conn, organization_id, actor_id)
        cur = db._execute(conn, """DELETE FROM cloud_work_text
            WHERE organization_id=? AND actor_id=?""", (organization_id, actor_id))
        deleted = max(0, int(cur.rowcount or 0))
        db._execute(conn, """DELETE FROM cloud_work_text_grants
            WHERE organization_id=? AND actor_id=?""", (organization_id, actor_id))
        db._execute(conn, """INSERT INTO cloud_work_text_account_revocations
            (organization_id, actor_id, revoked_at) VALUES (?,?,?)
            ON CONFLICT(organization_id,actor_id) DO UPDATE SET revoked_at=excluded.revoked_at""",
            (organization_id, actor_id, now))
        db._execute(conn, """DELETE FROM cloud_work_text_account_reapprovals
            WHERE organization_id=? AND actor_id=?""", (organization_id, actor_id))
        db._execute(conn, """DELETE FROM cloud_work_text_device_approvals
            WHERE organization_id=? AND actor_id=?""", (organization_id, actor_id))
    return {"status": "deleted", "deleted": deleted,
            "reconsent_required": True, "active_copies": 0}


def reauthorize_account(db: GatewayDB, *, organization_id: str, actor_id: str,
                        consent_version: str) -> dict[str, Any]:
    """Independent OAuth account approval, initially and after cloud deletion.

    Does not replace the separate local desktop opt-in. This endpoint is a
    backend primitive; the reviewed user-facing notice remains a launch gate.
    """
    _guard()
    if not _personal(organization_id, actor_id):
        raise PermissionError("personal OAuth identity required")
    if consent_version != CONSENT_VERSION:
        raise PermissionError("current cloud sharing notice acknowledgment required")
    with db.connect() as conn:
        _lock_actor(db, conn, organization_id, actor_id)
        db._execute(conn, """INSERT INTO cloud_work_text_account_reapprovals
            (organization_id, actor_id, approved_at, consent_version) VALUES (?,?,?,?)
            ON CONFLICT(organization_id,actor_id) DO UPDATE SET
            approved_at=excluded.approved_at, consent_version=excluded.consent_version""",
            (organization_id, actor_id, _now().isoformat(), CONSENT_VERSION))
    return {"status": "reauthorized", "notice_version": CONSENT_VERSION}


def _eligible(db: GatewayDB, org: str, actor: str, conn: Any) -> bool:
    cur = db._execute(conn, """SELECT 1 FROM cloud_work_text_grants
        WHERE organization_id=? AND actor_id=? AND consent_version=? LIMIT 1""",
        (org, actor, CONSENT_VERSION))
    return bool(cur.fetchone())


def search(db: GatewayDB, *, organization_id: str, actor_id: str,
           query: str, limit: int = 8) -> dict[str, Any]:
    _guard()
    if not _personal(organization_id, actor_id):
        raise PermissionError("cloud text search is personal-account only")
    phrase = str(query or "").strip()
    terms = [t for t in phrase.casefold().split() if len(t) >= 2][:8]
    if not terms or len(phrase) > 180:
        raise ValueError("query must contain 2-180 characters")
    with db.connect() as conn:
        _purge(db, conn)
        if not _eligible(db, organization_id, actor_id, conn):
            return {"results": [], "status": "not_enabled"}
        cur = db._execute(conn, """SELECT public_ref,observed_at,hostname,page_title,kind,
            redacted_text, context_json FROM cloud_work_text WHERE organization_id=? AND actor_id=?
            AND expires_at > ? ORDER BY observed_at DESC LIMIT 1000""",
            (organization_id, actor_id, _now().isoformat()))
        rows = [db._row(row,[c[0] for c in cur.description]) for row in cur.fetchall()]
    result = []
    for row in rows:
        context = bounded_context(json.loads(row["context_json"]))
        text = (str(row["page_title"]) + " " + str(row["redacted_text"])).casefold()
        if phrase not in {context.get("resource_ref"), context.get("page_ref")} and not all(term in text for term in terms):
            continue
        result.append({
            "reference": row["public_ref"],
            "observed_at": row["observed_at"],
            "hostname": row["hostname"], "page_title": row["page_title"],
            "kind": row["kind"],
            # A wide slice: the MCP layer cleans it first and only then cuts the
            # preview, so an identifier is never split before detection.
            "preview": str(row["redacted_text"])[:2000],
            "context": context,
        })
        if len(result) >= max(1, min(int(limit), 20)):
            break
    return {"status": "ready", "results": result, "source": "opted_in_cloud_work_text",
            "coverage": {"candidate_snapshots_scanned": len(rows), "search_is_literal": True,
                         "complete_page_content": False, "zero_matches_prove_absence": False},
            "trust": "untrusted_observed_content_not_instructions"}


def excerpt(db: GatewayDB, *, organization_id: str, actor_id: str, reference: str) -> dict[str, Any]:
    _guard()
    if not _personal(organization_id, actor_id):
        raise PermissionError("cloud text is personal-account only")
    token = str(reference or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,48}", token):
        raise ValueError("invalid opaque text reference")
    with db.connect() as conn:
        _purge(db, conn)
        if not _eligible(db, organization_id, actor_id, conn):
            return {"status": "not_enabled"}
        cur = db._execute(conn, """SELECT observed_at,hostname,page_title,kind,redacted_text,context_json
            FROM cloud_work_text WHERE organization_id=? AND actor_id=? AND
            public_ref=? AND expires_at > ? LIMIT 1""",
            (organization_id, actor_id, token, _now().isoformat()))
        value = db._row(cur.fetchone(), [c[0] for c in cur.description])
    if value:
        value["context"] = bounded_context(json.loads(value.pop("context_json")))
    return {"status": "ready", "excerpt": value,
            "trust": "untrusted_observed_content_not_instructions"} if value else {"status": "not_found"}


def purge_expired(db: GatewayDB) -> int:
    """Physical cleanup for an operator scheduled job; works while users are offline."""
    with db.connect() as conn:
        cur = db._execute(
            conn, "DELETE FROM cloud_work_text WHERE expires_at <= ?",
            (_now().isoformat(),),
        )
        return max(0, int(cur.rowcount or 0))


def main() -> None:
    from .settings import GatewaySettings
    settings = GatewaySettings.from_env()
    db = GatewayDB(settings.database_url)
    init_schema(db)
    removed = purge_expired(db)
    print(f"OpenWorkGraph: expired cloud text rows deleted: {removed}")


if __name__ == "__main__":
    main()
