"""Checkpointed, retry-safe SAP order-to-cash extraction into a local event log (#370 R3).

Off until configured. A run happens only on an explicit, confirmed request (or a
scheduled check the user turns on elsewhere). Each run:

1. reads every order-to-cash document changed since the checkpoint minus an overlap
   (late changes), up to now;
2. fingerprints each service's ``$metadata`` and flags a schema change;
3. projects the documents into OCEL 2.0 and imports or appends them to one local log.
   Append skips events already present, so re-reading the overlap never duplicates;
4. moves the checkpoint forward in the same database transaction as the log write. Any
   failure, including an expired grant or a killed process, leaves both where they were
   or moves both, so a retry neither loses nor duplicates events. The configuration file
   is a copy that catches up on the next run.

The credential is read from an environment variable at run time and is never
stored. ``disconnect`` removes the configuration and checkpoint; the event log is kept
until the user deletes it.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
from io import BytesIO
import json
import os
import random
import secrets
import ssl
import tempfile
import threading
import time
from email.utils import parsedate_to_datetime
from typing import Any, Callable
import urllib.error
import urllib.request

from shared import sap_odata_o2c as sap

from . import event_log_workspace as workspace
from .db import DATA_DIR

MAX_OVERLAP_HOURS = 168
MAX_INITIAL_DAYS = 366
MAX_RESPONSE_BYTES = 20 * 1024 * 1024
MAX_ATTEMPTS = 4
MAX_RETRY_AFTER = 60
MAX_RESPONSE_SECONDS = 120
_LOCK = threading.RLock()
CLOCK_TOLERANCE = timedelta(seconds=5)  # whole-second Date headers and ordinary time-sync drift
_ENV_NAME = "OWG_SAP_"
# The document an activity belongs to. Its other links can change later (an order gains an item).
_SUBJECT = {"Create sales order": "order", "Create delivery": "delivery", "Pick items": "delivery",
            "Post goods issue": "delivery", "Create billing document": "invoice", "Cancel billing document": "invoice"}
_SCHEMA = """CREATE TABLE IF NOT EXISTS sap_o2c_commits (
    source_key VARCHAR PRIMARY KEY, log_id VARCHAR NOT NULL, checkpoint VARCHAR NOT NULL,
    schema_fingerprints VARCHAR NOT NULL, last_run VARCHAR NOT NULL)"""


class SyncError(ValueError):
    def __init__(self, message: str, code: str = "failed", status: int = 409):
        super().__init__(message)
        self.code = code
        self.status = status


def _path():
    return DATA_DIR / "sap_o2c_source.json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def _write(data: dict[str, Any]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".owg-sap-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, separators=(",", ":"))
        if os.name == "posix":
            os.chmod(temp, 0o600)
        os.replace(temp, path)
    finally:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass


def _source_key(data: dict[str, Any]) -> str:
    return hashlib.sha256(("owg-sap-o2c-source\0" + data["pseudonym_key"]).encode()).hexdigest()


def _committed(data: dict[str, Any]) -> dict[str, Any]:
    """The configuration with the last committed window, which a stopped process may not have copied to the file."""
    if not data.get("config") or not data.get("pseudonym_key") or not workspace.database_path().is_file():
        return data
    with workspace._LOCK:
        conn = workspace._connect()
        try:
            if not conn.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'sap_o2c_commits'").fetchone():
                return data
            row = conn.execute("SELECT log_id, checkpoint, schema_fingerprints, last_run FROM sap_o2c_commits "
                               "WHERE source_key = ?", [_source_key(data)]).fetchone()
        finally:
            conn.close()
    if row is None or data.get("checkpoint") and datetime.fromisoformat(row[1]) <= datetime.fromisoformat(data["checkpoint"]):
        return data
    return {**data, "log_id": row[0], "checkpoint": row[1], "schema_fingerprints": json.loads(row[2]),
            "last_run": json.loads(row[3])}


def forget_dataset(conn, log_id: str) -> None:
    """Called inside the log's deletion: no committed window may outlive its events."""
    if conn.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'sap_o2c_commits'").fetchone():
        conn.execute("DELETE FROM sap_o2c_commits WHERE log_id = ?", [log_id])


def _log_exists(log_id: str) -> bool:
    with workspace._LOCK:
        conn = workspace._connect()
        try:
            return bool(conn.execute("SELECT 1 FROM logs WHERE log_id = ?", [log_id]).fetchone())
        finally:
            conn.close()


def _keep_retained_links(document: dict[str, Any], log_id: str) -> None:
    """Describe an event the log already holds with the links it was saved with.

    Events are recognised by activity, time and linked objects. When a document gains or loses an item after its
    event was saved, the same event would otherwise be saved a second time."""
    with workspace._LOCK:
        conn = workspace._connect()
        try:
            rows = conn.execute("""SELECT e.event_id, e.activity, epoch_us(e.ts), l.object_id, l.qualifier, o.object_type
                FROM events e JOIN event_objects l ON l.log_id = e.log_id AND l.event_id = e.event_id
                JOIN objects o ON o.log_id = l.log_id AND o.object_id = l.object_id
                WHERE e.log_id = ? ORDER BY e.event_id""", [log_id]).fetchall()
        finally:
            conn.close()
    saved: dict[str, tuple[str, int, list[tuple[str, str, str]]]] = {}
    for event_id, activity, at, object_id, qualifier, kind in rows:
        saved.setdefault(event_id, (activity, at, []))[2].append((object_id, qualifier, kind))
    known: dict[tuple[str, int, str], list[list[tuple[str, str, str]]]] = {}
    for activity, at, links in saved.values():
        for object_id, qualifier, _ in links:
            if qualifier == _SUBJECT.get(activity):
                known.setdefault((activity, at, object_id), []).append(links)
    present = {o["id"] for o in document["objects"]}
    types = {t["name"] for t in document["objectTypes"]}
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    for event in document["events"]:
        at = (datetime.fromisoformat(event["time"].replace("Z", "+00:00")) - epoch) // timedelta(microseconds=1)
        subject = next(r["objectId"] for r in event["relationships"] if r["qualifier"] == _SUBJECT[event["type"]])
        candidates = known.get((event["type"], at, subject), [])
        current = {r["objectId"] for r in event["relationships"]}
        if not candidates or any({link[0] for link in links} == current for links in candidates):
            continue
        event["relationships"] = [{"objectId": o, "qualifier": q} for o, q, _ in candidates[0]]
        for object_id, _, kind in candidates[0]:
            if object_id not in present:
                present.add(object_id)
                document["objects"].append({"id": object_id, "type": kind, "attributes": [], "relationships": []})
            if kind not in types:
                types.add(kind)
                document["objectTypes"].append({"name": kind, "attributes": []})


def _public(data: dict[str, Any]) -> dict[str, Any]:
    if not data.get("config"):
        return {"configured": False, "extraction_by_default": False}
    c = data["config"]
    return {"configured": True, "service_root": c["service_root"], "auth_type": c["auth_type"],
            "credential_env": c["credential_env"], "overlap_hours": c["overlap_hours"],
            "initial_days": c["initial_days"], "include_amounts": c["include_amounts"],
            "log_id": data.get("log_id"), "checkpoint": data.get("checkpoint"), "last_run": data.get("last_run"),
            "schema_fingerprints": data.get("schema_fingerprints", {}), "credential_stored": False,
            "extraction_by_default": False}


def status() -> dict[str, Any]:
    with _LOCK:
        return _public(_committed(_load()))


def configure(payload: Any) -> dict[str, Any]:
    allowed = {"service_root", "auth_type", "credential_env", "overlap_hours", "initial_days", "include_amounts"}
    if not isinstance(payload, dict) or set(payload) - allowed:
        raise SyncError("configuration takes " + ", ".join(sorted(allowed)), "invalid", 422)
    try:
        root = sap.validate_base(payload.get("service_root"))
    except sap.SapError as exc:
        raise SyncError(str(exc), "invalid", 422) from None
    auth_type = payload.get("auth_type", "bearer")
    env = payload.get("credential_env", "OWG_SAP_TOKEN")
    if auth_type not in ("bearer", "basic"):
        raise SyncError("auth_type is bearer or basic", "invalid", 422)
    if not isinstance(env, str) or not env.startswith(_ENV_NAME) or not env.replace("_", "").isalnum() or len(env) > 64:
        raise SyncError("credential_env must name an environment variable starting with OWG_SAP_", "invalid", 422)
    overlap, initial = payload.get("overlap_hours", 24), payload.get("initial_days", 30)
    if not isinstance(overlap, int) or isinstance(overlap, bool) or not 0 <= overlap <= MAX_OVERLAP_HOURS:
        raise SyncError(f"overlap_hours must be 0 to {MAX_OVERLAP_HOURS}", "invalid", 422)
    if not isinstance(initial, int) or isinstance(initial, bool) or not 1 <= initial <= MAX_INITIAL_DAYS:
        raise SyncError(f"initial_days must be 1 to {MAX_INITIAL_DAYS}", "invalid", 422)
    amounts = payload.get("include_amounts", False)
    if not isinstance(amounts, bool):
        raise SyncError("include_amounts must be true or false", "invalid", 422)
    with _LOCK:
        data = _committed(_load())
        if data.get("config") and data["config"]["service_root"] != root:
            raise SyncError("disconnect before pointing this source at a different SAP system", "invalid", 409)
        data["config"] = {"service_root": root, "auth_type": auth_type, "credential_env": env,
                          "overlap_hours": overlap, "initial_days": initial, "include_amounts": amounts}
        data.setdefault("pseudonym_key", secrets.token_hex(32))
        _write(data)
        return _public(data)


def disconnect() -> dict[str, Any]:
    with _LOCK:
        data = _committed(_load())
        _path().unlink(missing_ok=True)
    return {"disconnected": True, "event_log_kept": data.get("log_id"), "credential_stored": False}


def _credential(config: dict[str, Any]) -> str:
    value = os.environ.get(config["credential_env"], "")
    if not value:
        raise SyncError(f"set {config['credential_env']} for this OWG process first", "missing_credential", 409)
    if config["auth_type"] == "basic":
        import base64
        if ":" not in value:
            raise SyncError("a basic credential is user:password", "missing_credential", 409)
        return "Basic " + base64.b64encode(value.encode()).decode()
    return "Bearer " + value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would resend the SAP credential to whichever address the response names."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _http_fetch(authorization: str) -> Callable[[str, bool], Any]:
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl.create_default_context()), _NoRedirect())

    def fetch(url: str, raw: bool = False) -> Any:
        request = urllib.request.Request(url, headers={"Authorization": authorization,
                                                       "Accept": "application/xml" if raw else "application/json"})
        with opener.open(request, timeout=30) as response:
            # The socket timeout restarts with every byte, so a trickling server needs a limit of its own.
            deadline, body = time.monotonic() + MAX_RESPONSE_SECONDS, bytearray()
            while len(body) <= MAX_RESPONSE_BYTES and (chunk := response.read1(65536)):
                body += chunk
                if time.monotonic() > deadline:
                    raise sap.SapError("SAP sent a response too slowly; nothing was added")
            if response.length and len(body) <= MAX_RESPONSE_BYTES:
                raise ConnectionError("SAP closed the connection early")  # retried like any lost connection
            try:
                served = parsedate_to_datetime(response.headers.get("Date") or "")
                fetch.served_at = min(served, fetch.served_at or served)
            except (TypeError, ValueError):
                pass
        if len(body) > MAX_RESPONSE_BYTES:
            raise sap.SapError("an SAP response was larger than the supported limit")
        return bytes(body) if raw else json.loads(bytes(body))
    fetch.served_at = None
    return fetch


def _with_retries(fetch: Callable[[str, bool], Any], sleep: Callable[[float], None], counters: dict[str, int]):
    def call(url: str, raw: bool = False) -> Any:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return fetch(url, raw)
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    raise SyncError("SAP refused the credential: it expired or lacks the needed API scopes",
                                    "grant_expired_or_insufficient", 409) from None
                if exc.code in (429, 502, 503, 504) and attempt < MAX_ATTEMPTS:
                    counters["retries"] += 1
                    after = exc.headers.get("Retry-After") if exc.headers else None
                    try:
                        delay = min(float(after), MAX_RETRY_AFTER) if after else min(2 ** attempt, 30)
                    except ValueError:
                        delay = min(2 ** attempt, 30)
                    sleep(delay + random.uniform(0, 0.25))
                    continue
                raise SyncError(f"SAP answered HTTP {exc.code}", "source_error", 502) from None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < MAX_ATTEMPTS:
                    counters["retries"] += 1
                    sleep(min(2 ** attempt, 30))
                    continue
                raise SyncError("SAP could not be reached", "unreachable", 502) from None
            except sap.SapError:
                raise  # already says what was wrong with the response
            except ValueError:
                raise SyncError("SAP returned a response that is not JSON", "source_error", 502) from None
        raise SyncError("SAP could not be reached", "unreachable", 502)
    return call


def run(*, fetch: Callable[[str, bool], Any] | None = None, sleep: Callable[[float], None] = time.sleep,
        now: datetime | None = None) -> dict[str, Any]:
    """One extraction window. Returns counts only; no document numbers or values."""
    with _LOCK:
        data = _committed(_load())
        config = data.get("config")
        if not config:
            raise SyncError("configure the SAP source first", "not_configured", 409)
        moment = (now or _now()).astimezone(timezone.utc)
        checkpoint = datetime.fromisoformat(data["checkpoint"]) if data.get("checkpoint") else None
        since = (checkpoint - timedelta(hours=config["overlap_hours"])) if checkpoint else \
            moment - timedelta(days=config["initial_days"])
        counters = {"retries": 0}
        if data.get("log_id") and not _log_exists(data["log_id"]):
            raise SyncError("the event log of this SAP source was deleted; disconnect and set up the source again to "
                            "start a new one", "dataset_deleted", 409)
        source = fetch or _http_fetch(_credential(config))
        caller = _with_retries(source, sleep, counters)
        started = time.monotonic()
        record = {"started_at": moment.isoformat(), "window_since": since.isoformat(), "window_until": moment.isoformat()}
        try:
            fingerprints = {e.service: hashlib.sha256(caller(sap.metadata_url(config["service_root"], e), True)).hexdigest()
                            for e in sap.ENTITY_SETS}
            changed = sorted(s for s, f in fingerprints.items()
                             if data.get("schema_fingerprints", {}).get(s) not in (None, f))
            extracted = sap.extract(config["service_root"], lambda url: caller(url, False), since,
                                    include_amounts=config["include_amounts"])
            document = sap.project(extracted["records"], bytes.fromhex(data["pseudonym_key"]),
                                   include_amounts=config["include_amounts"])
            skipped = document.pop("_skipped_records")
            served = getattr(source, "served_at", None)
            if served is not None and \
                    served + timedelta(hours=config["overlap_hours"]) + CLOCK_TOLERANCE < moment:
                # Documents changed after this read would carry times before the new checkpoint and never be read.
                raise SyncError("the SAP system's clock is behind this computer's clock; correct this computer's date "
                                "and time, then run again", "clock_mismatch", 409)
            if data.get("log_id"):
                _keep_retained_links(document, data["log_id"])
            payload = json.dumps(document).encode()
            data["checkpoint"] = moment.isoformat()
            data["schema_fingerprints"] = fingerprints

            def finished(log_id: str | None, added: int, duplicates: int) -> None:
                data["log_id"] = log_id
                data["last_run"] = {**record, "outcome": "succeeded", "documents": extracted["counts"],
                                    "pages": extracted["pages"], "retries": counters["retries"],
                                    "events_in_window": len(document["events"]), "events_added": added,
                                    "duplicates_skipped": duplicates, "records_without_identifier": skipped,
                                    "schema_changed_services": changed, "seconds": round(time.monotonic() - started, 2)}

            def commit(conn, log_id: str) -> None:
                if data.get("log_id"):
                    added, duplicates = conn.execute("SELECT added_events, duplicate_events FROM log_appends WHERE "
                                                     "log_id = ? ORDER BY batch DESC LIMIT 1", [log_id]).fetchone()
                else:
                    added = conn.execute("SELECT events FROM logs WHERE log_id = ?", [log_id]).fetchone()[0]
                    duplicates = 0
                finished(log_id, added, duplicates)
                conn.execute(_SCHEMA)
                conn.execute("INSERT OR REPLACE INTO sap_o2c_commits VALUES (?, ?, ?, ?, ?)",
                             [_source_key(data), log_id, data["checkpoint"], json.dumps(fingerprints),
                              json.dumps(data["last_run"])])

            if not document["events"]:
                finished(data.get("log_id"), 0, 0)
            elif data.get("log_id"):
                workspace.append_log(data["log_id"], BytesIO(payload), source_format="ocel", kind="sap_o2c_sync",
                                     _transaction_hook=commit)
            else:
                workspace.import_log(BytesIO(payload), name="SAP order to cash", source_format="ocel",
                                     _transaction_hook=commit)
        except Exception as exc:
            if isinstance(exc, SyncError):
                error = exc
            elif isinstance(exc, sap.SapError):
                error = SyncError(str(exc), "invalid_response", 502)
            elif isinstance(exc, workspace.EventLogWorkspaceError):
                error = SyncError(str(exc), "not_retained", 409)
            else:
                error = SyncError("the SAP documents could not be read or saved; nothing was added", "failed", 502)
            # The database decides what was committed, including when an error followed the commit.
            data = _committed(_load())
            if data.get("checkpoint") != moment.isoformat():
                data["last_run"] = {**record, "outcome": "failed", "error": error.code, "message": str(error)[:200],
                                    "retries": counters["retries"], "checkpoint_unchanged": True}
                _write(data)
                raise error from None
        _write(data)
        return {**data["last_run"], "log_id": data["log_id"], "checkpoint": data["checkpoint"],
                "deleted_documents_detected": False, "business_values_returned": False}


__all__ = ["SyncError", "configure", "disconnect", "run", "status"]
