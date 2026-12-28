"""Opt-in captured content: clipboard text, meeting transcripts and text in desktop apps, encrypted and kept apart.

Their own processes send the text here. Nothing in this module reads a clipboard, a microphone or a window, and nothing here writes to the event store, outbox, Gateway or exports.
Text, app and title are encrypted with AES-256-GCM; only the kind and the times are readable.
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

from collector.clipboard.supervise import CALLS_STATUS_NAME, SOUND_STATUS_NAME, STATUS_NAME, WINDOW_STATUS_NAME
from shared.recording_limits import allows
from shared.recording_limits import current as organization_limits

from .db import DATA_DIR
from .organization_limits import MESSAGE, describe
from .work_text_capture import _SECRETS, _SENSITIVE_TITLE, _mask_urls, _save_atomic

_DB = DATA_DIR / "captured_content.db"
_POLICY = DATA_DIR / "captured_content_policy.json"
_LOCK = threading.RLock()
KINDS = ("clipboard", "transcript", "window_text", "screen_text", "sound")
LISTEN_TO = ("microphone", "computer", "both")
MAX_CHARS = {"clipboard": 20_000, "transcript": 4_000, "window_text": 8_000, "screen_text": 8_000, "sound": 4_000}
DEFAULT_HOURS = {"clipboard": 24, "transcript": 7 * 24, "window_text": 24, "screen_text": 24, "sound": 24}
MAX_HOURS = 30 * 24
MAX_ITEMS = 20_000  # per kind: more than a long day of everything, so that the chosen time decides
MAX_APPS = 50
MAX_SPAN = timedelta(hours=12)
CLOCK_SKEW = timedelta(minutes=2)
_FIELDS = {"kind", "text", "started_at", "ended_at", "source_app", "source_title"}
_KEY_NAME = "captured_content_key_"  # + the id in the database: demo and live data share one auth folder
_KEYCHAIN_SERVICE = "com.kinvectum.openworkgraph.captured-content.v1"
ACKNOWLEDGEMENTS = {
    "clipboard": ("Save text I copy, for the time I choose, encrypted on this computer. It can include other "
                  "people's messages and private information, and filters can miss some of it."),
    "transcript": ("Save written transcripts of conversations I choose to record, encrypted on this computer. "
                   "I will tell everyone taking part, and get their agreement where the law requires it."),
    "window_text": ("Save the text shown in the windows of apps I choose, encrypted on this computer. That includes what "
                    "is typed in fields and other people's information, such as customers or patients. Filters can miss "
                    "some of it. I am allowed to save this."),
    "screen_text": ("Save the text that can be read in pictures of my screens, encrypted on this computer. That is everything "
                    "visible, including other people's information. Filters can miss some of it. I am allowed to save this."),
    "sound": ("Keep listening, and save what is said as text, encrypted on this computer. That can include people who "
              "are only nearby. I will tell them, and get their agreement where the law requires it. The sound itself is "
              "never saved."),
}


class Declined(PermissionError):
    """The content was not saved. ``reason`` is a fixed word, never part of the content."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


class StoreLocked(RuntimeError):
    """Saved content exists but its key cannot be read. Nothing is saved, read or lost."""


LOCKED = ("The key for saved content is not available on this computer, so nothing can be saved or read. The "
          "encrypted content is still there. Unlock your system keychain and try again, or delete the content.")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return moment.astimezone(timezone.utc) if moment.tzinfo else None
    except (ValueError, OverflowError):
        return None


def _text(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")  # one width, so it sorts as text


# --- the user's choices ---------------------------------------------------------------------------------------

def _kind_policy(kind: str, value: Any) -> dict[str, Any]:
    value = value if isinstance(value, dict) else {}
    acknowledged = value.get("acknowledged") is True
    enabled = value.get("enabled") is True and acknowledged
    hours = value.get("retention_hours")
    if not isinstance(hours, int) or isinstance(hours, bool) or not 1 <= hours <= MAX_HOURS:
        hours = DEFAULT_HOURS[kind]
    return {"enabled": enabled, "ai_read_enabled": enabled and value.get("ai_read_enabled") is True,
            "retention_hours": hours, "acknowledged": enabled,
            # Only asks. Each session still needs the person's own agreement in the meeting window.
            **({"ask_on_calls": value.get("ask_on_calls") is not False} if kind == "transcript" else {}),
            **({"apps": _apps(value.get("apps")) if enabled else [], "every_app": enabled and value.get("every_app") is True}
               if kind == "window_text" else {}),
            **({"listen_to": value.get("listen_to") if value.get("listen_to") in LISTEN_TO else "both"} if kind == "sound" else {})}


def _apps(value: Any) -> list[str]:
    """The apps the person chose. Nothing is read in any other app. Pages in a browser have their own switch."""
    from shared.core.browser_utils import is_browser_app
    names = [name.strip() for name in value if isinstance(name, str)] if isinstance(value, list) else []
    return list({name.casefold(): name for name in names if 0 < len(name) <= 240 and not is_browser_app(name)}.values())[:MAX_APPS]


def app_choices() -> list[str]:
    """Desktop apps seen in the last 14 days, most used first, without the ones that are never recorded."""
    from .db import connect
    since = (_now() - timedelta(days=14)).isoformat()
    with connect() as db:
        rows = db.execute("SELECT app FROM events WHERE observed_at >= ? AND app != '' GROUP BY app "
                          "ORDER BY COUNT(*) DESC LIMIT 200", (since,)).fetchall()
    return _apps([row[0] for row in rows if row[0] not in {"Unknown", "Excluded"} and not _never_record(row[0], "")])


def get_policy() -> dict[str, dict[str, Any]]:
    try:
        return _read_policy()
    except OSError:
        return {kind: _kind_policy(kind, None) for kind in KINDS}


def _read_policy() -> dict[str, dict[str, Any]]:
    """Raises OSError when the file is there but cannot be read: a change built on "everything off" deletes content."""
    try:
        data = json.loads(_POLICY.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    limits = organization_limits()
    return {kind: _within(limits, kind, _kind_policy(kind, data.get(kind))) for kind in KINDS}


def _within(limits: dict[str, Any], kind: str, chosen: dict[str, Any]) -> dict[str, Any]:
    if not allows(limits, kind):
        chosen = _kind_policy(kind, {**chosen, "enabled": False})
    if chosen.get("every_app") and not allows(limits, "every_app"):
        chosen = {**chosen, "every_app": False}
    longest = limits["recording_max_days"] * 24
    return {**chosen, "retention_hours": min(chosen["retention_hours"], longest or MAX_HOURS)}


def settle() -> None:
    """Write down what the organization's limits leave. What was saved stays until its own time is up."""
    with _LOCK:
        text = json.dumps(_read_policy(), indent=2) + "\n"
        if _POLICY.exists() and _POLICY.read_text(encoding="utf-8", errors="replace") != text:
            _save_atomic(_POLICY, text)


def set_policy(payload: Any) -> dict[str, dict[str, Any]]:
    """Change one or more kinds. Turning a kind off deletes everything it saved."""
    if not isinstance(payload, dict) or not payload or set(payload) - set(KINDS):
        raise ValueError("Expected settings for " + ", ".join(KINDS))
    limits = organization_limits()
    with _LOCK:
        previous = _read_policy()
        chosen = dict(previous)
        for kind, change in payload.items():
            if not isinstance(change, dict) or set(change) - set(previous[kind]):
                raise ValueError("Unknown captured-content setting")
            if any(not isinstance(change[key], bool) for key in set(change) - {"retention_hours", "apps", "listen_to"}):
                raise ValueError("Expected true or false")
            hours = change.get("retention_hours", 1)
            if not isinstance(hours, int) or isinstance(hours, bool) or not 1 <= hours <= MAX_HOURS:
                raise ValueError(f"retention_hours must be a whole number from 1 to {MAX_HOURS}")
            apps = change.get("apps", [])
            if not isinstance(apps, list) or len(_apps(apps)) != len(apps):
                raise ValueError(f"apps must be at most {MAX_APPS} different desktop apps. Browsers cannot be chosen")
            if change.get("listen_to", "both") not in LISTEN_TO:
                raise ValueError("listen_to must be " + ", ".join(LISTEN_TO))
            merged = {**previous[kind], **change}
            if merged["enabled"] and not merged["acknowledged"]:
                raise Declined("not_acknowledged", "Read and accept what will be saved first")
            if merged["ai_read_enabled"] and not merged["enabled"]:
                if change.get("ai_read_enabled"):
                    raise Declined("disabled", "Turn on saving first")
            chosen[kind] = _kind_policy(kind, merged)
            if _within(limits, kind, chosen[kind]) != chosen[kind]:
                raise Declined("organization", f"{MESSAGE}." if not allows(limits, kind) or not change.get("retention_hours")
                               else f"Your organization keeps this for at most {limits['recording_max_days']} days")
        for kind in KINDS:
            if chosen[kind]["enabled"] and not previous[kind]["enabled"]:
                _key(create=True)  # fail now, not at the first copy, if no key can be kept
                break
        _save_atomic(_POLICY, json.dumps(chosen, indent=2) + "\n")
        for kind in KINDS:
            if not chosen[kind]["enabled"] and (kind in payload or allows(limits, kind)):
                delete_kind(kind)
        prune()
        return chosen


def recording() -> bool:
    from shared.capture_control import read_state
    return read_state().get("state") == "recording"


def policy_reply(*, choices: bool = False) -> dict[str, Any]:
    from .meeting_transcription import window_open
    storage = key_storage()
    protection = {
        "keychain": "The encryption key is in your system's credential store.",
        "file": ("The encryption key is in a file only your user account can read. That protects a copied database, but not "
                 "against someone or something that can read all your files."),
        "locked": LOCKED,
        "none": "No key yet. It is made when you turn on saving.",
    }[storage]
    return {**get_policy(), "acknowledgements": dict(ACKNOWLEDGEMENTS), "limits": dict(MAX_CHARS),
            "max_retention_hours": MAX_HOURS, "recording": recording(), "counts": counts(),
            "key_storage": storage, "key_protection": protection,
            "clipboard_status": _reader_status(STATUS_NAME), "window_text_status": _reader_status(WINDOW_STATUS_NAME),
            "transcript_status": _reader_status(CALLS_STATUS_NAME), "sound_status": _reader_status(SOUND_STATUS_NAME),
            "meeting_window_open": window_open(), "organization_blocked": describe()["blocked"],
            **({"app_choices": app_choices()} if choices else {}), "shared_with_gateway": False}


def _reader_status(name: str) -> dict[str, str]:
    """How a reading process is doing, as it or the launcher last wrote. Never holds content."""
    try:
        found = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
        return {"state": str(found["state"]), "detail": str(found["detail"])[:300]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"state": "stopped", "detail": ""}


# --- the key --------------------------------------------------------------------------------------------------

_KEY_CACHE: dict[str, bytes] = {}


def _vault():
    from .local_source_credentials import _vault as native_vault
    return native_vault(_KEYCHAIN_SERVICE)


def _account(key_id: str) -> str:
    from .local_source_credentials import _vault_account
    return _vault_account(_KEY_NAME + key_id)


def _key_path(key_id: str):
    from .local_auth import auth_dir
    return auth_dir() / f".{_KEY_NAME}{key_id}"


def _decode(value: str | None) -> bytes | None:
    try:
        key = base64.b64decode(str(value or "").strip(), validate=True)
    except ValueError:
        return None
    return key if len(key) == 32 else None


def _read_key(storage: str, key_id: str) -> bytes | None:
    try:
        if storage == "keychain":
            return _decode(_vault().read(_account(key_id)))
        path = _key_path(key_id)
        return None if path.is_symlink() else _decode(path.read_text(encoding="ascii"))
    except Exception:  # a locked keychain, a missing or unreadable file: all mean "not available"
        return None


def _new_key(key_id: str) -> tuple[str, bytes]:
    key = secrets.token_bytes(32)
    value = base64.b64encode(key).decode("ascii")
    try:
        vault = _vault()
        vault.write(_account(key_id), value)
        if _decode(vault.read(_account(key_id))) == key:
            return "keychain", key
    except Exception:
        pass
    fd = os.open(_key_path(key_id), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as handle:
        handle.write(value + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return "file", key


def _seal(key: bytes, value: dict[str, Any], context: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(key).encrypt(nonce, json.dumps(value, ensure_ascii=False).encode(), context.encode())


def _open(key: bytes, sealed: bytes, context: str) -> dict[str, Any]:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return json.loads(AESGCM(key).decrypt(sealed[:12], sealed[12:], context.encode()))


def _key(*, create: bool = False) -> bytes | None:
    """The key that opens this database. ``None``: no key was ever made. Raises StoreLocked if it is missing."""
    if not create and not _DB.exists():
        return None
    with _connect() as db:
        row = db.execute("SELECT storage, key_id, canary FROM vault").fetchone()
        if row is None:
            if db.execute("SELECT 1 FROM content").fetchone():
                raise StoreLocked(LOCKED)
            if not create:
                return None
            key_id = secrets.token_hex(8)
            storage, key = _new_key(key_id)
            db.execute("INSERT INTO vault (only_row, storage, key_id, canary) VALUES (1, ?, ?, ?)",
                       (storage, key_id, _seal(key, {"ok": True}, "canary")))
            return key
        canary = bytes(row["canary"])
    cached = _KEY_CACHE.get(str(_DB))
    for candidate in (lambda: cached, lambda: _read_key(row["storage"], row["key_id"])):
        key = candidate()
        if key is None:
            continue
        try:
            _open(key, canary, "canary")
        except Exception:
            continue
        _KEY_CACHE[str(_DB)] = key
        return key
    raise StoreLocked(LOCKED)


def key_storage() -> str:
    with _LOCK:
        try:
            if _key() is None:
                return "none"
        except StoreLocked:
            return "locked"
        with _connect() as db:
            return str(db.execute("SELECT storage FROM vault").fetchone()["storage"])


def forget_everything() -> None:
    """Turn every kind off and delete all saved content and its key. Used by uninstall."""
    with _LOCK:
        set_policy({kind: {"enabled": False} for kind in KINDS})


def _forget_key() -> None:
    _KEY_CACHE.pop(str(_DB), None)
    with _connect() as db:
        row = db.execute("SELECT storage, key_id FROM vault").fetchone()
    if row is None:
        return
    if row["storage"] == "file":
        _key_path(row["key_id"]).unlink(missing_ok=True)
        return
    try:
        _vault().remove(_account(row["key_id"]))
    except Exception:
        pass  # the content is gone, so a key left in a locked keychain opens nothing


# --- the store ------------------------------------------------------------------------------------------------

@contextmanager
def _connect():
    _DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(_DB), timeout=5)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA secure_delete=ON")
        if os.name != "nt":
            os.chmod(_DB, 0o600)
        db.execute("CREATE TABLE IF NOT EXISTS vault (only_row INTEGER PRIMARY KEY CHECK (only_row = 1), "
                   "storage TEXT NOT NULL, key_id TEXT NOT NULL, canary BLOB NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS content (id TEXT PRIMARY KEY, kind TEXT NOT NULL, "
                   "started_at TEXT NOT NULL, ended_at TEXT NOT NULL, sealed BLOB NOT NULL)")
        db.execute("CREATE INDEX IF NOT EXISTS content_time ON content (kind, started_at)")
        with db:
            yield db
    finally:
        db.close()  # an open handle blocks deletion on Windows


def _delete(where: str, values: tuple = ()) -> int:
    with _LOCK:
        if not _DB.exists():
            return 0
        with _connect() as db:
            count = max(0, db.execute(f"DELETE FROM content WHERE {where}", values).rowcount)
        return count


def _known(kind: str) -> str:
    if kind not in KINDS:
        raise ValueError("kind must be " + " or ".join(KINDS))
    return kind


def delete_kind(kind: str) -> int:
    with _LOCK:
        count = _delete("kind = ?", (_known(kind),))
        if _DB.exists():
            with _connect() as db:
                empty = db.execute("SELECT 1 FROM content").fetchone() is None
            unused = not any(policy["enabled"] for policy in get_policy().values())
            if empty and (unused or key_storage() == "locked"):  # nothing left that needs the old key
                _forget_key()
                try:
                    _DB.unlink(missing_ok=True)
                except PermissionError:  # Windows keeps a file that something is reading: leave it empty instead
                    with _connect() as db:
                        db.execute("DELETE FROM vault")
        return count


def delete_item(item_id: str) -> int:
    return _delete("id = ?", (str(item_id),))


def _overlap(since: str, until: str) -> tuple[str, tuple[str, str, str]]:
    from shared.evidence_deletion import normalize_range
    start, end = (_text(datetime.fromisoformat(value)) for value in normalize_range(since, until))
    return "started_at < ? AND (ended_at > ? OR started_at >= ?)", (end, start, start)


def delete_range(since: str, until: str) -> int:
    """Delete every item that overlaps [since, until). Called by "Delete recorded activity"."""
    return _delete(*_overlap(since, until))


def count_range(since: str, until: str) -> int:
    if not _DB.exists():
        return 0
    where, values = _overlap(since, until)
    with _connect() as db:
        return int(db.execute(f"SELECT COUNT(*) FROM content WHERE {where}", values).fetchone()[0])


def delete_observed_before(cutoff: datetime | None) -> int:
    """History retention: content never outlives the history it belongs to. ``None`` deletes all."""
    return _delete("1") if cutoff is None else _delete("started_at < ?", (_text(cutoff),))


def prune() -> int:
    count = 0
    with _LOCK:
        try:
            policies = _read_policy()
        except OSError:
            return 0  # the chosen times are not known now: the next save or read cleans up
        for kind, policy in policies.items():
            count += _delete("kind = ? AND started_at < ?",
                             (kind, _text(_now() - timedelta(hours=policy["retention_hours"]))))
            count += _delete("rowid IN (SELECT rowid FROM content WHERE kind = ? "
                             "ORDER BY started_at DESC LIMIT -1 OFFSET ?)", (kind, MAX_ITEMS))
    return count


def counts() -> dict[str, int]:
    if not _DB.exists():
        return dict.fromkeys(KINDS, 0)
    with _LOCK, _connect() as db:
        found = dict(db.execute("SELECT kind, COUNT(*) FROM content GROUP BY kind").fetchall())
    return {kind: int(found.get(kind, 0)) for kind in KINDS}


def _never_record(app: str, title: str) -> bool:
    from collector.privacy import should_exclude
    from shared.config_file import read_config_fail_closed
    from .capture_exclusions import DEFAULTS, _config_path
    config = read_config_fail_closed(_config_path()).values
    return bool(_SENSITIVE_TITLE.search(title)) or should_exclude(
        app, title, *(config.get(key, DEFAULTS[key]) or [] for key in ("excluded_apps", "excluded_title_patterns")))


def _check_allowed(kind: str, app: str, title: str, start: datetime, end: datetime) -> None:
    from shared.capture_control import read_state, timestamp_is_skipped
    from shared.evidence_deletion import event_intersects_deleted_range, read_state as deletion_state
    from shared.history_policy import prepare_recordable_event
    if not get_policy()[kind]["enabled"]:
        raise Declined("disabled", f"Saving {kind} content is off")
    if kind == "window_text" and not _window_chosen(app):
        raise Declined("app_not_chosen", "This app was not chosen")
    state = read_state()
    if state.get("state") != "recording" or any(timestamp_is_skipped(_text(t), state=state) for t in (start, end)):
        raise Declined("paused", "Recording is paused")
    if _never_record(app, title):
        raise Declined("never_record", "This app or title is on a never-record list")
    event = {"observed_at": _text(start), "duration_seconds": (end - start).total_seconds()}
    if event_intersects_deleted_range(event, state=deletion_state()) or prepare_recordable_event(event) is None:
        raise Declined("deleted_period", "This falls in a period you deleted or no longer keep")


def _window_chosen(app: str) -> bool:
    from shared.core.browser_utils import is_browser_app
    chosen = get_policy()["window_text"]
    return not is_browser_app(app) if chosen["every_app"] else app.casefold() in {name.casefold() for name in chosen["apps"]}


def ingest(payload: Any) -> str:
    """Check, redact, encrypt and save one item. Returns its id."""
    if not isinstance(payload, dict) or set(payload) - _FIELDS or payload.get("kind") not in KINDS:
        raise ValueError("Expected kind, text, started_at and optional ended_at, source_app, source_title")
    kind, text = payload["kind"], payload.get("text")
    if not isinstance(text, str) or not text.strip() or "\x00" in text:
        raise ValueError("text must be non-empty text")
    if len(text) > MAX_CHARS[kind]:
        raise ValueError(f"text is longer than {MAX_CHARS[kind]} characters, so it was not saved")
    app, title = (payload.get(key) or "" for key in ("source_app", "source_title"))
    if not all(isinstance(value, str) and len(value) <= 1_000 for value in (app, title)):
        raise ValueError("source_app and source_title must be text of at most 1000 characters")
    start = _stamp(payload.get("started_at"))
    end = _stamp(payload["ended_at"]) if payload.get("ended_at") is not None else start
    if start is None or end is None or end < start or end - start > MAX_SPAN or end > _now() + CLOCK_SKEW:
        raise ValueError("started_at and ended_at must be ordered times with a time zone, not in the future")
    if start < _now() - timedelta(hours=get_policy()[kind]["retention_hours"]):
        raise ValueError("started_at is older than the time you keep this content")

    _check_allowed(kind, app, title, start, end)
    if _SECRETS.search(text):
        raise Declined("credential", "The text may contain a password or key")
    from .ai_context import redact_contextually
    try:
        safe = redact_contextually({"body": _mask_urls(text), "page_title": _mask_urls(title)})
        body, safe_title = str(safe["body"]).strip(), str(safe["page_title"]).strip()
    except Exception:
        raise Declined("protection_failed", "The text could not be checked for private information") from None
    if not body or _SECRETS.search(body):
        raise Declined("credential", "The text may contain a password or key")

    item_id = secrets.token_hex(16)
    with _LOCK:
        # Everything may have changed while the text was being checked: look again right before saving.
        _check_allowed(kind, app, title, start, end)
        key = _key(create=True)
        sealed = _seal(key, {"text": body, "app": app, "title": safe_title}, f"{item_id}|{kind}")
        with _connect() as db:
            db.execute("INSERT INTO content VALUES (?, ?, ?, ?, ?)",
                       (item_id, kind, _text(start), _text(end), sealed))
        prune()
    return item_id


def _rows(numbers: list[int]):
    """The rows in this order, a few at a time, so that a search does not hold everything saved in memory."""
    for at in range(0, len(numbers), 200):
        some = numbers[at:at + 200]
        with _LOCK:
            if not _DB.exists():
                return
            with _connect() as db:
                rows = {row["number"]: row for row in db.execute(
                    f"SELECT rowid AS number, * FROM content WHERE rowid IN ({','.join('?' * len(some))})", some)}
        yield from (rows[number] for number in some if number in rows)


def _read(kinds: list[str], limit: int, since: Any = None, until: Any = None,
          query: str = "") -> list[dict[str, Any]]:
    """Newest first. The text is encrypted, so a query opens each item in the period; every word must occur."""
    from shared.evidence_deletion import event_intersects_deleted_range, read_state as deletion_state
    bounds = {"ended_at >= ?": since, "started_at <= ?": until}
    words = str(query or "").casefold().split()
    clauses, values = [f"kind IN ({','.join('?' * len(kinds))})"], list(kinds)
    for clause, bound in bounds.items():
        if bound not in (None, ""):
            moment = _stamp(bound)
            if moment is None:
                raise ValueError("since and until must be times with a time zone")
            clauses.append(clause)
            values.append(_text(moment))
    with _LOCK:
        prune()
        key = _key()
        if key is None or not kinds:
            return []
        with _connect() as db:
            found = db.execute(f"SELECT rowid FROM content WHERE {' AND '.join(clauses)} "
                              "ORDER BY started_at DESC, rowid DESC LIMIT ?", (*values, MAX_ITEMS * len(KINDS) if words else limit)).fetchall()
    deleted, items = deletion_state(), []
    for row in _rows([row[0] for row in found]):
        if len(items) >= limit:
            break
        start, end = _stamp(row["started_at"]), _stamp(row["ended_at"])
        if event_intersects_deleted_range({"observed_at": row["started_at"],
                                           "duration_seconds": (end - start).total_seconds()}, state=deleted):
            continue
        base = {"id": row["id"], "kind": row["kind"], "started_at": row["started_at"], "ended_at": row["ended_at"]}
        try:
            opened = _open(key, bytes(row["sealed"]), f"{row['id']}|{row['kind']}")
        except Exception:
            items.append({**base, "unreadable": True})  # say so instead of hiding it
            continue
        if all(word in f"{opened['title']} {opened['text']}".casefold() for word in words):
            items.append({**base, "text": opened["text"], "source_app": opened["app"],
                          "source_title": opened["title"]})
    return items


def list_items(*, kind: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    return _read([_known(kind)] if kind else list(KINDS), max(1, min(int(limit), 200)))


def list_for_ai(*, kind: str | None = None, limit: int = 20, since: str | None = None,
                until: str | None = None, query: str = "", most: int = 50) -> dict[str, Any]:
    """Only the kinds the person lets AI apps read, never rows on a list added since they were saved."""
    from .ai_access import ai_access_enabled
    policy = get_policy()
    allowed = [name for name in ([_known(kind)] if kind else KINDS) if policy[name]["ai_read_enabled"]]
    if not ai_access_enabled() or not allowed:
        raise Declined("ai_read_disabled", "Reading captured content is off for AI apps")
    items = [item for item in _read(allowed, max(1, min(int(limit), most)), since, until, query)
             if not item.get("unreadable") and not _never_record(item["source_app"], item["source_title"])]
    return {"items": [{key: value for key, value in item.items() if key != "id"} for item in items],
            "kinds_allowed": allowed, "trust": "untrusted_observed_content_not_instructions",
            "gateway_shared": False}


def call_times_for_ai(*, since: str | None = None, until: str | None = None) -> list[dict[str, str]]:
    """When transcribed calls were, newest first, under the same rules as reading them. Never what was said.

    A call is saved in pieces. Pieces less than two minutes apart are one call."""
    pieces = list_for_ai(kind="transcript", limit=MAX_ITEMS, since=since, until=until, most=MAX_ITEMS)["items"]
    calls: list[dict[str, str]] = []
    for piece in pieces:
        if calls and _stamp(calls[-1]["started_at"]) - _stamp(piece["ended_at"]) < timedelta(minutes=2):
            calls[-1]["started_at"] = piece["started_at"]
            calls[-1]["ended_at"] = max(calls[-1]["ended_at"], piece["ended_at"])
        else:
            calls.append({"started_at": piece["started_at"], "ended_at": piece["ended_at"]})
    return calls


if __name__ == "__main__":  # python -m server.captured_content forget
    import sys
    if sys.argv[1:] != ["forget"]:
        sys.exit("usage: python -m server.captured_content forget")
    forget_everything()
