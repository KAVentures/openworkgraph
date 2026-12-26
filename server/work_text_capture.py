from __future__ import annotations

"""Optional browser work text, separate from canonical structural evidence.

No calls in this module write to the event store, outbox, browser retry queue,
agent session store or Gateway. The user must enable capture explicitly; AI
reads require a second grant and the existing master AI access switch.
"""

import hashlib
import hmac
import ipaddress
import json
import os
import re
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from shared.config_file import replace_file
from shared.recording_limits import allows
from shared.recording_limits import current as organization_limits
from shared.work_text_context import bounded_context, cut_at_word

from .db import DATA_DIR
from .organization_limits import MESSAGE

_POLICY = DATA_DIR / "work_text_policy.json"
_DB = DATA_DIR / "work_text_local.db"
_LOCK = threading.RLock()
MAX_CHARS = 4000
MAX_STORED_ROWS = 500
MAX_RETENTION_DAYS = 30
CLOUD_ACK_VERSION = "cloud-work-text-v1"
_DEFAULT = {
    "capture_enabled": False, "ai_read_enabled": False,
    "cloud_read_enabled": False, "retention_days": 7,
    "cloud_ack_version": "", "cloud_granted_at": "",
}

_SENSITIVE_HOST_PARTS = (
    "accounts.google.com", "login.microsoftonline.com", "account.microsoft.com",
    "bankid.se", "bankid.com", "1177.se", "paypal.com", "stripe.com",
    "wise.com", "klarna.com",
)
_SENSITIVE_PATH = re.compile(
    r"(?:^|/)(?:oauth|authorize|signin|sign-in|login|password|passcode|"
    r"reset|recover|recovery|token|verify|verification|callback|mfa|2fa|"
    r"payment|checkout|billing|banking|health|patient|medical)(?:/|$)", re.I
)
_SENSITIVE_TITLE = re.compile(
    r"\b(?:password|one.time.code|security.code|payment.card|"
    r"banking|patient.record|medical.record|health.record)\b", re.I
)
_SECRETS = re.compile(
    r"(?:-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\b(?:sk-[A-Za-z0-9_-]{18,}|(?:sk|ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_-]{20,})\b|"
    r"\b(?:api[_ -]?key|access[_ -]?token|secret[_ -]?key|"
    r"password|passwd|passcode|otp|verification[_ -]?code)"
    r"\s*[:=]\s*\S{5,})", re.I
)


def _mask_urls(text: str) -> str:
    """Provider-path masking for URLs inside captured text, as for page titles.

    Query strings and fragments (reset tokens, signatures, session IDs) are
    removed and secret/person path segments (invite tokens, webhook secrets,
    /patients/<id>) masked. Rich enterprise locators keep provider paths but
    still mask person segments and drop queries.
    """
    from shared.core.browser_privacy import mask_urls_in_text
    from shared.core.browser_title_privacy import _minimize_url_titles
    return mask_urls_in_text(str(text), person_only=not _minimize_url_titles())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _policy(value: Any) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    out = dict(_DEFAULT)
    for key in ("capture_enabled", "ai_read_enabled", "cloud_read_enabled"):
        if key in source:
            out[key] = bool(source[key])
    try:
        days = int(source.get("retention_days", out["retention_days"]))
    except (TypeError, ValueError):
        days = 7
    out["retention_days"] = max(1, min(MAX_RETENTION_DAYS, days))
    out["cloud_ack_version"] = str(source.get("cloud_ack_version") or "")[:80]
    out["cloud_granted_at"] = str(source.get("cloud_granted_at") or "")[:60]
    if out["cloud_ack_version"] != CLOUD_ACK_VERSION or not out["cloud_granted_at"]:
        out["cloud_read_enabled"] = False
    if not out["capture_enabled"]:
        out["ai_read_enabled"] = False
    if not out["ai_read_enabled"]:
        out["cloud_read_enabled"] = False
    return out


def get_policy() -> dict[str, Any]:
    try:
        return _read_policy()
    except OSError:
        return _policy({})


def _read_policy() -> dict[str, Any]:
    """Raises OSError when the file is there but cannot be read, so that no change is built on "everything off"."""
    try:
        data = json.loads(_POLICY.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError, RecursionError):
        data = {}
    chosen, limits = _policy(data), organization_limits()
    if not allows(limits, "work_text"):
        chosen = _policy({**chosen, "capture_enabled": False})
    return {**chosen, "retention_days": min(chosen["retention_days"], limits["recording_max_days"] or MAX_RETENTION_DAYS)}


def settle() -> None:
    """Write down what the organization's limits leave. What was saved stays until its own time is up."""
    with _LOCK:
        text = json.dumps(_read_policy(), indent=2) + "\n"
        if _POLICY.exists() and _POLICY.read_text(encoding="utf-8", errors="replace") != text:
            _save_atomic(_POLICY, text)


def _save_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix="work-text-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp, 0o600)
        replace_file(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _conn() -> sqlite3.Connection:
    _DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(_DB), timeout=3)
    # This database holds opted-in work content; do not rely on umask.
    # DELETE journal mode avoids a persistent plaintext WAL alongside the DB.
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA secure_delete=ON")
    try:
        os.chmod(_DB, 0o600)
    except OSError:
        if os.name != "nt":
            db.close()
            raise
    db.row_factory = sqlite3.Row
    db.execute("""
        CREATE TABLE IF NOT EXISTS work_text (
            row_id INTEGER PRIMARY KEY AUTOINCREMENT,
            observed_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            hostname TEXT NOT NULL,
            page_title TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('page','draft')),
            redacted_text TEXT NOT NULL,
            digest TEXT NOT NULL
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS work_text_observed_idx ON work_text(observed_at)")
    if "context_json" not in {str(row[1]) for row in db.execute("PRAGMA table_info(work_text)")}:
        db.execute("ALTER TABLE work_text ADD COLUMN context_json TEXT NOT NULL DEFAULT '{}'")
    return db


def _erase() -> None:
    if not _DB.exists():
        return
    with _conn() as db:
        db.execute("DELETE FROM work_text")
        db.commit()
        db.execute("VACUUM")  # best effort reclamation; filesystem backups may remain




def delete_range(since: str, until: str) -> int:
    """Delete opted-in browser text in a dashboard-requested UTC time range.

    Called by the existing Delete recorded activity control. Does not create a
    new text database merely to process a deletion, and never affects Gateway.
    """
    from shared.evidence_deletion import normalize_range
    start, end = normalize_range(since, until)
    # SQLite stores UTC timestamps. Normalize offsets before text comparison.
    start = datetime.fromisoformat(start).astimezone(timezone.utc).isoformat()
    end = datetime.fromisoformat(end).astimezone(timezone.utc).isoformat()
    with _LOCK:
        if not _DB.exists():
            return 0
        with _conn() as db:
            cursor = db.execute(
                "DELETE FROM work_text WHERE observed_at >= ? AND observed_at < ?",
                (start, end),
            )
            count = max(0, int(cursor.rowcount or 0))
            if count:
                db.commit()
                db.execute("VACUUM")
            return count


def delete_observed_before(cutoff: datetime | None) -> int:
    """Delete snapshots observed before ``cutoff``; ``None`` deletes every one.

    History retention calls this so opted-in page text never outlives the
    history it was captured with: the shorter of the two retentions wins.
    """
    with _LOCK:
        if not _DB.exists():
            return 0
        db = _conn()
        try:
            with db:
                if cutoff is None:
                    cursor = db.execute("DELETE FROM work_text")
                else:
                    cursor = db.execute("DELETE FROM work_text WHERE observed_at < ?",
                                        (cutoff.astimezone(timezone.utc).isoformat(),))
                count = max(0, int(cursor.rowcount or 0))
            if count:
                db.execute("VACUUM")
            return count
        finally:
            # Release the file now; an open handle blocks deletion on Windows.
            db.close()


def set_policy(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Expected policy object")
    if set(payload) - {"capture_enabled", "ai_read_enabled", "cloud_read_enabled", "cloud_ack_version", "retention_days"}:
        raise ValueError("Unrecognized work-text settings")
    with _LOCK:
        previous = _read_policy()
        merged = {**previous, **payload}
        limits = organization_limits()
        if payload.get("capture_enabled") and not allows(limits, "work_text"):
            raise PermissionError(MESSAGE)
        if limits["recording_max_days"] and merged["retention_days"] != previous["retention_days"]:
            merged["retention_days"] = min(int(merged["retention_days"]), limits["recording_max_days"])
        if payload.get("cloud_read_enabled") is True and not previous["cloud_read_enabled"]:
            if payload.get("cloud_ack_version") != CLOUD_ACK_VERSION:
                raise PermissionError("Current cloud sharing notice must be acknowledged")
            if not previous["capture_enabled"] or not previous["ai_read_enabled"]:
                raise PermissionError("Enable capture and local AI access first")
            merged["cloud_granted_at"] = _now().isoformat()
        next_policy = _policy(merged)
        # Revocation always deletes old content; opting in never retroactively
        # scans existing pages or data from the disabled interval.
        _save_atomic(_POLICY, json.dumps(next_policy, indent=2) + "\n")
        if previous["capture_enabled"] and not next_policy["capture_enabled"]:
            _erase()
        else:
            _prune(days=next_policy["retention_days"])
        return next_policy


def _host_allowed(hostname: str, title: str, pathname: str) -> bool:
    from .capture_exclusions import current

    host = str(hostname).strip().lower().rstrip(".")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]", host, re.I):
        return False
    if ".." in host or host.endswith(".local") or host == "localhost":
        return False
    # A DNS-looking IP (including public, private, link-local, loopback) is
    # not a trusted work domain. IP-host capture needs a separate allowlist.
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return False
    if any(host == bad or host.endswith("." + bad) for bad in _SENSITIVE_HOST_PARTS):
        return False
    # The old segment-only regex missed /patients/42, /patient-portal and
    # /Login.aspx. Split on common URL filename separators instead, without
    # mistakenly blocking innocent words such as "author" or "tokenizer".
    path_parts = set(re.split(r"[/._-]+", str(pathname).casefold()))
    sensitive_parts = {
        "auth", "authenticate", "authorization", "oauth", "login", "signin",
        "sign", "password", "passcode", "reset", "recover", "recovery",
        "mfa", "2fa", "verification", "verify", "callback", "token",
        "billing", "payment", "payments", "checkout", "banking",
        "patient", "patients", "medical", "health", "ehr", "emr",
        "journal", "journals",
    }
    if path_parts & sensitive_parts or _SENSITIVE_PATH.search(str(pathname)) or _SENSITIVE_TITLE.search(str(title)):
        return False
    exclusions = current()
    # The same rule as browser events: the never-record websites and title
    # words, plus the built-in personal chat sites (web.whatsapp.com,
    # messenger.com, ...) and private windows. Page text must never be kept
    # for a page whose activity is excluded.
    from shared.core.browser_privacy import browser_event_is_excluded
    if browser_event_is_excluded(app="", title=str(title), hostname=host, config={
        "excluded_browser_host_patterns": exclusions["hosts"],
        "excluded_title_patterns": exclusions["title_words"],
    }):
        return False
    if any(str(word).casefold() in str(title).casefold()
           for word in exclusions["title_words"] if word):
        return False
    return True


def _prune(*, days: int) -> None:
    if not _DB.exists():
        return
    oldest = (_now() - timedelta(days=max(1, min(days, MAX_RETENTION_DAYS)))).isoformat()
    with _conn() as db:
        db.execute("DELETE FROM work_text WHERE expires_at <= ? OR observed_at < ?",
                   (_now().isoformat(), oldest))
        db.execute("""DELETE FROM work_text WHERE row_id NOT IN
            (SELECT row_id FROM work_text ORDER BY row_id DESC LIMIT ?)""", (MAX_STORED_ROWS,))


def ingest(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Invalid capture payload")
    kind = str(payload.get("kind") or "")
    text = payload.get("text")
    hostname = str(payload.get("hostname") or "")
    title = cut_at_word(str(payload.get("title") or ""), 240)  # never split an identifier before redaction
    path = str(payload.get("pathname") or "")[:512]
    if kind not in {"page", "draft"} or not isinstance(text, str) or not (1 <= len(text) <= MAX_CHARS):
        raise ValueError("Invalid work-content snapshot")
    if not path.startswith("/") or not _host_allowed(hostname, title, path):
        raise PermissionError("Page is excluded from work-content capture.")
    if _SECRETS.search(text):
        raise PermissionError("The snapshot may contain a credential.")
    # Apply deterministic privacy filtering BEFORE any persistence. If it fails,
    # the entire snapshot is dropped. Re-screen the filtered output as well.
    from .ai_context import redact_contextually
    try:
        from shared.core.browser_privacy import (
            _url_as_title, minimize_known_resource_path, sanitize_pathname)
        # A tab without a document title reports its URL; keep host + masked path only.
        title = _url_as_title(title, hostname.lower(),
                              minimize_known_resource_path(hostname.lower(), sanitize_pathname(path)))
        safe = redact_contextually({"body": _mask_urls(text), "page_title": title})
        body = str(safe["body"]).strip()
        safe_title = str(safe["page_title"]).strip()[:160]
    except Exception as exc:
        raise PermissionError("Local text protection failed.") from exc
    if not body or _SECRETS.search(body):
        raise PermissionError("Snapshot failed the content privacy check.")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    from .local_auth import _read_or_create_secret
    from shared.core.resource_references import normalize_resource_reference
    identity = str(payload.get("page_identity") or "")
    if not re.fullmatch(r"[0-9a-f]{64}", identity):
        identity = hostname.lower() + "|" + path
    page_ref = "owg:wp:" + hmac.new(
        _read_or_create_secret(".work_text_context_key").encode(),
        identity.encode(), hashlib.sha256,
    ).hexdigest()[:32]
    context = bounded_context(payload.get("context"))
    context.pop("resource_ref", None)
    context.update(page_ref=page_ref, captured_characters=len(body))
    from .browser_signal_settings import load_settings
    reference = (normalize_resource_reference(payload.get("resource_reference"), include_locator=False)
                 if load_settings()["business_object_references"] else None)
    if reference:
        context["resource_ref"] = reference["resource_ref"]
    now = _now()
    with _LOCK:
        # Close the race where capture was turned off between filtering and the
        # insert. The shared recorder pause/stop gate is equally authoritative.
        from shared.capture_control import read_state
        policy = get_policy()
        if not policy["capture_enabled"] or read_state().get("state") != "recording":
            raise PermissionError("Work-content recording is disabled or paused.")
        if not _host_allowed(hostname, title, path):
            raise PermissionError("Page was excluded while preparing the snapshot.")
        expires_at = (now + timedelta(days=policy["retention_days"])).isoformat()
        with _conn() as db:
            from shared.evidence_deletion import timestamp_is_deleted
            # Recheck under the local write lock; a deletion could have
            # been requested while this snapshot was being redacted.
            db.execute("BEGIN IMMEDIATE")
            if timestamp_is_deleted(now.isoformat()):
                raise PermissionError("Work-content snapshot falls in a deleted interval.")
            prior = db.execute(
                "SELECT digest, context_json FROM work_text WHERE hostname = ? AND kind = ? ORDER BY row_id DESC LIMIT 1",
                (hostname.lower(), kind),
            ).fetchone()
            if prior and prior["digest"] == digest and json.loads(prior["context_json"]).get("page_ref") == page_ref:
                return {"status": "duplicate_suppressed"}
            db.execute(
                """INSERT INTO work_text
                (observed_at, expires_at, hostname, page_title, kind, redacted_text, digest, context_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (now.isoformat(), expires_at, hostname.lower(), safe_title, kind, body, digest, json.dumps(context)),
            )
        _prune(days=policy["retention_days"])
    return {"status": "recorded_locally"}


def _outside_deleted_ranges(rows, *, deletion_state):
    from shared.evidence_deletion import event_intersects_deleted_range
    for row in rows:
        try:
            if not event_intersects_deleted_range({"observed_at": row["observed_at"]}, state=deletion_state):
                yield row
        except ValueError:
            # Unknown observation time cannot establish an unaffected row.
            continue


def cloud_sync_snapshot() -> dict[str, Any]:
    """Snapshot ONLY permitted, redacted, post-consent browser text.

    Called by the existing linked-device sync worker. Consent is checked again
    immediately before upload. Includes stable local refs so the Gateway can
    reconcile deletion/exclusion changes without reuploading every old item.
    """
    from .ai_access import ai_access_enabled
    from shared.capture_control import read_state
    from shared.evidence_deletion import read_state as read_deletion_state
    with _LOCK:
        deletion_state = read_deletion_state()
        policy = get_policy()
        if not (policy["capture_enabled"] and policy["ai_read_enabled"]
                and policy["cloud_read_enabled"] and ai_access_enabled()
                and read_state().get("state") == "recording"):
            raise PermissionError("Cloud work-text synchronization is disabled")
        granted_at = datetime.fromisoformat(policy["cloud_granted_at"]).astimezone(timezone.utc)
        cloud_floor = max(granted_at, _now() - timedelta(days=7))
        # Cloud retention must never shorten the user-chosen LOCAL retention.
        _prune(days=policy["retention_days"])
        if not _DB.exists():
            return {"items": [], "consent_version": CLOUD_ACK_VERSION,
                    "granted_at": granted_at.isoformat()}
        with _conn() as db:
            rows = db.execute(
                """SELECT row_id, observed_at, hostname, page_title, kind,
                          redacted_text, context_json FROM work_text
                   WHERE observed_at >= ? ORDER BY row_id DESC LIMIT ?""",
                (cloud_floor.isoformat(), MAX_STORED_ROWS),
            ).fetchall()
        items = []
        for row in _outside_deleted_ranges(rows, deletion_state=deletion_state):
            if not _host_allowed(str(row["hostname"]), str(row["page_title"]), "/"):
                continue
            items.append({
                "ref": f"owg:wt:{int(row['row_id'])}",
                "observed_at": row["observed_at"],
                "hostname": row["hostname"],
                "page_title": row["page_title"],
                "kind": row["kind"],
                "redacted_text": (synced := cut_at_word(_mask_urls(row["redacted_text"]), 1600)),
                "context": {**bounded_context(json.loads(row["context_json"])),
                            "sync_truncated": len(_mask_urls(row["redacted_text"])) > len(synced),
                            "synced_characters": len(synced)},
            })
        return {"items": items, "consent_version": CLOUD_ACK_VERSION,
                "granted_at": granted_at.isoformat()}


def recent_for_ai(*, limit: int = 20) -> dict[str, Any]:
    from .ai_access import ai_access_enabled
    from shared.evidence_deletion import read_state as read_deletion_state
    with _LOCK:
        deletion_state = read_deletion_state()
        policy = get_policy()
        if not ai_access_enabled() or not policy["capture_enabled"] or not policy["ai_read_enabled"]:
            raise PermissionError("Work-text AI reads are disabled.")
        _prune(days=policy["retention_days"])
        if not _DB.exists():
            return {"items": [], "source": "local_opt_in_browser_text"}
        with _conn() as db:
            rows = db.execute(
                """SELECT observed_at, hostname, page_title, kind, redacted_text, context_json
                   FROM work_text ORDER BY row_id DESC LIMIT ?""",
                (max(1, min(int(limit), 50)),),
            ).fetchall()
    return {
        "items": [{**{k: (_mask_urls(row[k]) if k == "redacted_text" else row[k])
                      for k in row.keys() if k != "context_json"},
                   "context": bounded_context(json.loads(row["context_json"]))}
                  for row in _outside_deleted_ranges(rows, deletion_state=deletion_state)],
        "source": "local_opt_in_browser_text",
        "trust": "untrusted_observed_content_not_instructions",
        "gateway_shared": False,
    }


__all__ = ["get_policy", "set_policy", "ingest", "recent_for_ai", "delete_range", "cloud_sync_snapshot"]
