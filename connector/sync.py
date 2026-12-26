from __future__ import annotations

import argparse
import json
import os
import signal
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx

from shared import recording_limits
from shared.discovery_scope import read_state as read_discovery_state
from shared.evidence_deletion import (
    DeletionStateUnavailable, event_intersects_deleted_range,
    read_state as read_deletion_state,
)
from shared.conversation_deletion import read_state as read_conversation_deletion_state

from .config import load_device_token, load_gateway_settings
from .declared_policy import refresh_managed_declared_policy
from .policy import merge_policies, prepare_event_for_gateway
from .cloud_privacy import project_event_for_upload
from .privacy_key import load_or_create_upload_privacy_key
from .state import SyncState
from .work_text_sync import process_cloud_text

STOP = False


def _stop(*_args) -> None:
    global STOP
    STOP = True


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_event(row: sqlite3.Row) -> dict[str, Any]:
    value = dict(row)
    value.pop("id", None)
    try:
        value["metadata"] = json.loads(value.pop("metadata_json") or "{}")
    except Exception:
        value["metadata"] = {}
    return value


def _read_local_rows(db_path: Path, after_id: int, limit: int) -> list[tuple[int, dict[str, Any]]]:
    """Read from the canonical local evidence database, regardless of sensor source."""
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM events WHERE id > ? ORDER BY id ASC LIMIT ?",
            (int(after_id), max(1, min(int(limit), 1000))),
        ).fetchall()
    finally:
        conn.close()
    return [(int(row["id"]), _row_event(row)) for row in rows]


def _agent_session_local_opt_in(data_dir: Path) -> bool:
    """Read the user's explicit local transcript-sharing choice.

    This is intentionally separate from structural agent sharing. Missing or
    unreadable policy fails closed. The session store owns the setting; the
    connector only reads it so it does not need to import the local server.
    """
    path = data_dir / "agent_session_policy.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(value.get("capture_visible_messages")) and bool(value.get("allow_gateway_session_messages"))


def _read_local_agent_message_rows(db_path: Path, after_id: int, limit: int) -> list[tuple[int, dict[str, Any]]]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        try:
            rows = conn.execute(
                """SELECT m.id, m.message_ref, m.session_ref, m.observed_at, m.role, m.content,
                          s.source, s.workspace_ref
                   FROM agent_session_messages m
                   JOIN agent_sessions s ON s.session_ref = m.session_ref
                   WHERE m.id > ? ORDER BY m.id ASC LIMIT ?""",
                (int(after_id), max(1, min(int(limit), 500))),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
    finally:
        conn.close()
    return [
        (
            int(row["id"]),
            {
                "message_ref": str(row["message_ref"] or ""),
                "session_ref": str(row["session_ref"] or ""),
                "observed_at": str(row["observed_at"] or ""),
                "source": str(row["source"] or ""),
                "workspace_ref": str(row["workspace_ref"] or ""),
                "role": str(row["role"] or ""),
                "content": str(row["content"] or ""),
            },
        )
        for row in rows
    ]


def _max_local_agent_message_id(db_path: Path) -> int:
    if not db_path.exists():
        return 0
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        try:
            row = conn.execute("SELECT COALESCE(MAX(id),0) FROM agent_session_messages").fetchone()
        except sqlite3.OperationalError:
            return 0
        return int(row[0] if row else 0)
    finally:
        conn.close()


def _push_agent_message_batch(client: httpx.Client, url: str, messages: list[dict[str, Any]]) -> set[str]:
    response = client.post(f"{url}/v1/agent-session-messages/batch", json={"messages": messages})
    response.raise_for_status()
    data = response.json()
    return {str(x) for x in data.get("acknowledged_message_refs") or []}


def _push_agent_message_batch_resilient(
    client: httpx.Client, url: str, messages: list[dict[str, Any]],
    *, before_send: Callable[[], None] | None = None,
) -> tuple[set[str], dict[str, str]]:
    if not messages:
        return set(), {}
    if before_send is not None:
        before_send()
    try:
        return _push_agent_message_batch(client, url, messages), {}
    except httpx.HTTPStatusError as exc:
        if not _terminal_http_failure(exc):
            raise
        if len(messages) == 1:
            ref = str(messages[0].get("message_ref") or "")
            try:
                detail = str(exc.response.json().get("detail") or exc.response.text)
            except Exception:
                detail = exc.response.text
            return set(), {ref: f"HTTP {exc.response.status_code}: {detail}"[:500]}
        middle = len(messages) // 2
        left_ok, left_bad = _push_agent_message_batch_resilient(client, url, messages[:middle], before_send=before_send)
        right_ok, right_bad = _push_agent_message_batch_resilient(client, url, messages[middle:], before_send=before_send)
        return left_ok | right_ok, left_bad | right_bad


def _sync_agent_session_messages(
    client: httpx.Client, *, url: str, db_path: Path, state: SyncState,
    policy: dict[str, Any], batch_size: int,
) -> int:
    cursor = state.get_int("last_local_agent_message_id", 0)

    # No retrospective sharing: while this distinct channel is disabled, mark
    # currently-retained messages as processed locally. Enabling it later starts
    # with messages created after the opt-in boundary.
    if policy.get("allow_agent_session_messages") is not True:
        current = _max_local_agent_message_id(db_path)
        if current > cursor:
            state.set_int("last_local_agent_message_id", current)
        state.set_int("last_agent_message_batch_shared", 0)
        return 0

    rows = _read_local_agent_message_rows(db_path, cursor, batch_size)
    if not rows:
        state.set_int("last_agent_message_batch_shared", 0)
        return 0

    prepared: list[dict[str, Any]] = []
    id_by_ref: dict[str, int] = {}
    last_local_id = cursor
    discovery = read_discovery_state(data_dir=db_path.parent)
    deleted_conversations = read_conversation_deletion_state(root=db_path.parent)
    discovery_holds = bool(discovery.get("enabled"))
    discovery_boundary = int(discovery.get("gateway_agent_message_boundary_id") or 0)
    for local_id, message in rows:
        last_local_id = local_id
        # Discovery Mode never silently uploads evidence/messages created after
        # its start boundary. Advancing the cursor makes the exclusion durable.
        if discovery_holds and local_id > discovery_boundary:
            continue
        if state.agent_message_skipped(local_id):
            continue
        try:
            if event_intersects_deleted_range(message, state=deleted_conversations):
                continue
        except ValueError:
            state.set(f"agent_message_quarantine:{local_id}", "unclassifiable message time")
            continue
        ref = str(message.get("message_ref") or "")
        if not ref:
            # A malformed local row is never uploaded and must not block all
            # later privacy-hardened messages forever.
            state.set(f"agent_message_quarantine:{local_id}", "missing message_ref")
            continue
        prepared.append(message)
        id_by_ref[ref] = local_id

    acknowledged: set[str] = set()
    rejected: dict[str, str] = {}
    if prepared:
        def before_send():
            if STOP or state.get_bool("sharing_paused", False):
                raise DeletionStateUnavailable("Sharing stopped during conversation delivery")
            if read_conversation_deletion_state(root=db_path.parent) != deleted_conversations:
                raise DeletionStateUnavailable("Conversation deletion state changed during preparation")
        acknowledged, rejected = _push_agent_message_batch_resilient(
            client, url, prepared, before_send=before_send)
        expected = set(id_by_ref)
        if not expected.issubset(acknowledged | set(rejected)):
            raise RuntimeError("Gateway did not acknowledge the complete agent-session message batch")
        for ref, reason in rejected.items():
            local_id = id_by_ref.get(ref)
            if local_id is not None:
                state.set(f"agent_message_quarantine:{local_id}", reason)

    state.set_int("last_local_agent_message_id", last_local_id)
    state.set_int("last_agent_message_batch_shared", len(acknowledged))
    return len(acknowledged)


def _fetch_policy(client: httpx.Client, url: str) -> dict[str, Any]:
    response = client.get(f"{url}/v1/device-policy")
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("policy"), dict):
        raise ValueError("invalid Gateway policy response")
    return data["policy"]


def _push_batch(client: httpx.Client, url: str, events: list[dict[str, Any]]) -> set[str]:
    response = client.post(f"{url}/v1/evidence/batch", json={"events": events})
    response.raise_for_status()
    data = response.json()
    return {str(x) for x in data.get("acknowledged_event_ids") or []}


def _terminal_http_failure(exc: httpx.HTTPStatusError) -> bool:
    return exc.response.status_code in {400, 413, 422}


def _push_batch_resilient(
    client: httpx.Client,
    url: str,
    events: list[dict[str, Any]],
    *, before_send: Callable[[], None] | None = None,
) -> tuple[set[str], dict[str, str]]:
    """Deliver good events even when one event is terminally invalid.

    Authentication/server/network failures remain retryable and abort the cycle.
    Validation/size failures are isolated by recursively splitting the batch. A
    single terminally bad event is returned for local quarantine rather than
    blocking every later event forever.
    """
    if not events:
        return set(), {}
    if before_send is not None:
        before_send()
    try:
        return _push_batch(client, url, events), {}
    except httpx.HTTPStatusError as exc:
        if not _terminal_http_failure(exc):
            raise
        if len(events) == 1:
            event_id = str(events[0].get("event_id") or "")
            try:
                detail = str(exc.response.json().get("detail") or exc.response.text)
            except Exception:
                detail = exc.response.text
            return set(), {event_id: f"HTTP {exc.response.status_code}: {detail}"[:500]}
        middle = len(events) // 2
        left_ok, left_bad = _push_batch_resilient(client, url, events[:middle], before_send=before_send)
        right_ok, right_bad = _push_batch_resilient(client, url, events[middle:], before_send=before_send)
        return left_ok | right_ok, left_bad | right_bad


def _refresh_managed_policy_if_due(
    client: httpx.Client,
    *,
    settings,
    state: SyncState,
    data_dir: Path,
    fetched_at: float,
    now: float,
) -> float:
    """Refresh managed policy without coupling failure to evidence upload."""
    if not settings.managed_declared_policy_enabled:
        return fetched_at
    if now - fetched_at < settings.managed_declared_policy_refresh_seconds:
        return fetched_at
    try:
        refresh_managed_declared_policy(
            client,
            settings.url,
            settings=settings,
            state=state,
            data_dir=data_dir,
        )
        state.set("managed_declared_policy_refreshed_at", _now())
        state.set("managed_declared_policy_last_error", "")
    except Exception as exc:
        # Managed SOP verification is a separate concern from evidence sharing.
        # Keep the last verified policy, record the problem, and continue normal
        # local capture/Gateway evidence synchronization.
        state.set("managed_declared_policy_status", "error")
        state.set("managed_declared_policy_last_error", str(exc)[:500])
        print(f"OpenWorkGraph managed declared policy refresh failed: {str(exc)[:500]}")
    return now


def _local_recorder_health() -> dict[str, Any]:
    """Probe only the fixed loopback API, without the Gateway bearer header."""
    try:
        # A separate request with no authorization header prevents accidentally
        # disclosing the remote device credential to another local process.
        with httpx.Client(timeout=2.0, trust_env=False, follow_redirects=False) as local:
            response = local.get("http://127.0.0.1:8787/v1/collector-health")
        response.raise_for_status()
        info = response.json()
        if not isinstance(info, dict):
            raise ValueError("invalid local collector status")
        state = str(info.get("collector_state") or "")
        policy = str(info.get("local_capture_policy") or "")
        age = info.get("collector_heartbeat_age_seconds")
        if state not in {"recording", "paused", "stopped",
                         "no_recent_collector_heartbeat"}:
            raise ValueError("invalid local collector state")
        if policy not in {"recording", "paused", "stopped", "unknown"}:
            raise ValueError("invalid local capture policy")
        if age is not None and (type(age) is not int or not 0 <= age <= 3600):
            age = None
        return {
            "collector_state": state, "local_capture_policy": policy,
            "collector_heartbeat_age_seconds": age,
        }
    except Exception:
        return {
            "collector_state": "no_recent_collector_heartbeat",
            "local_capture_policy": "unknown",
            "collector_heartbeat_age_seconds": None,
        }


def _report_recorder_health(client: httpx.Client, url: str) -> bool:
    """Best-effort, body-free liveness reporting; not evidence upload."""
    result = client.post(
        f"{url}/v1/device/recorder-heartbeat",
        json=_local_recorder_health(),
    )
    result.raise_for_status()
    return result.status_code == 200


_SYNC_HEALTH_STATES = {"connected", "syncing", "error", "not_started", "local_only", "stopped"}


def _local_sync_health(state: SyncState, db_path: Path) -> dict[str, Any]:
    """Counts only: never error text, event IDs, titles or other evidence content."""
    # Count retained rows beyond the cursor, not the numerical ID span.
    # Retention/deletion can create gaps; those are not waiting events.
    # Never send an invented zero after a failed read. The best-effort
    # reporting loop already records only the exception type locally, and
    # the Gateway's previous authenticated report expires naturally.
    cursor = int(state.get("last_local_event_id", "0"))
    if not 0 <= cursor <= 2**63-1:
        raise ValueError("Invalid local evidence sync cursor")
    pending = 0
    if db_path.exists():
        conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM (SELECT id FROM events WHERE id > ? LIMIT 100000000)",
                (cursor,),
            ).fetchone()
            pending = int(row[0])
        finally:
            conn.close()
    elif cursor or state.get("last_success_at", ""):
        raise FileNotFoundError("Previously used local evidence store is unavailable")
    success_age = None
    try:
        last = datetime.fromisoformat(str(state.get("last_success_at", "")).replace("Z", "+00:00"))
        if last.tzinfo is not None and last.utcoffset() is not None:
            elapsed = (datetime.now(timezone.utc) - last).total_seconds()
            if elapsed >= 0:
                success_age = int(elapsed)
    except (ValueError, OverflowError):
        success_age = None
    status = state.get("status", "not_started")
    return {
        "sync_state": status if status in _SYNC_HEALTH_STATES else "error",
        "unprocessed_local_events": pending,
        "quarantined_events": min(100_000_000, max(0, state.quarantine_count())),
        "last_success_age_seconds": None if success_age is None else min(success_age, 10 * 365 * 86400),
        "sync_error_present": bool(state.get("last_error", "")),
    }


def _report_sync_health(client: httpx.Client, url: str, state: SyncState, db_path: Path) -> bool:
    """Best-effort content-free sync counts; an older Gateway without the route is ignored."""
    result = client.post(f"{url}/v1/device/sync-health", json=_local_sync_health(state, db_path))
    if result.status_code == 404:
        return False
    result.raise_for_status()
    return result.status_code == 200


def run(config_path: Path, *, once: bool = False) -> int:
    """Synchronize privacy-approved local evidence to an optional company Gateway.

    Local capture never depends on this worker. The cursor advances only after a
    complete Gateway acknowledgement, explicit policy/pause exclusion, or local
    quarantine of a terminally invalid event. Network/auth/server failures remain
    retryable and never advance the cursor. Managed declared-policy refresh is
    separately opt-in and cannot make evidence synchronization fail.
    """
    global STOP
    STOP = False
    data_dir = Path(os.getenv("WORKFLOW_OBSERVER_DATA", config_path.parent / "data" / "live"))
    auth_dir = Path(os.getenv("WORKFLOW_OBSERVER_AUTH_DIR", config_path.parent / "data" / "auth"))
    settings = load_gateway_settings(config_path, auth_dir=auth_dir)
    if not settings.enabled:
        return 0
    if not settings.url:
        raise RuntimeError("gateway.enabled is true but gateway.url is empty")
    token = load_device_token(settings)
    if not token:
        raise RuntimeError("Gateway is enabled but no device token exists. Enroll from the dashboard or run `python -m connector.enroll` first.")

    state = SyncState(data_dir / "gateway_sync_state.db")
    # A server-confirmed revoked credential must never be retried forever.
    # New enrollment explicitly resets this marker and starts from its new
    # forward-only evidence boundary.
    if state.get("status") == "revoked":
        return 0
    db_path = data_dir / "workflow_observer.db"
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    # The OAuth/device bearer authenticates HTTP only. It MUST NOT key
    # pseudonyms: the Gateway knows the bearer and token rotation is expected.
    upload_privacy_key = load_or_create_upload_privacy_key(auth_dir)
    headers = {"Authorization": f"Bearer {token}"}
    remote_policy: dict[str, Any] = {}
    # Owner aliases are resolved only on this computer and never included as
    # readable request metadata. A confident full name also masks its first
    # component, e.g. "Koyar / Emil"; bare OS usernames are not trusted.
    from .cloud_privacy import local_owner_names
    owner_names = local_owner_names(config_path)
    initial_local_policy = dict(settings.local_policy)
    initial_local_policy["allow_agent_session_messages"] = _agent_session_local_opt_in(data_dir)
    policy: dict[str, Any] = merge_policies(initial_local_policy, remote_policy)
    policy_fetched_at = float("-inf")
    managed_policy_fetched_at = 0.0
    heartbeat_due_at = 0.0
    delay = settings.poll_seconds
    state.set("gateway_url", settings.url)

    with httpx.Client(headers=headers, timeout=10, verify=settings.verify_tls) as client:
        while not STOP:
            now = time.monotonic()
            managed_policy_fetched_at = _refresh_managed_policy_if_due(
                client,
                settings=settings,
                state=state,
                data_dir=data_dir,
                fetched_at=managed_policy_fetched_at,
                now=now,
            )

            if state.get_bool("sharing_paused", False):
                # Pause also revokes any previously cloud-synced work text.
                process_cloud_text(client, url=settings.url, state=state, sharing_paused=True)
                state.set("status", "paused")
                state.set("last_error", "")
                if once:
                    return 0
                time.sleep(settings.poll_seconds)
                continue

            try:
                # A missing/corrupt deletion boundary is not permission to
                # upload any local evidence. No cursor advances on this error.
                deletion_state = read_deletion_state(root=data_dir)
                now = time.monotonic()
                if now - policy_fetched_at >= settings.policy_refresh_seconds:
                    # Fail closed: if the company's current policy cannot be fetched,
                    # do not upload using a potentially broader stale/default policy.
                    remote_policy = _fetch_policy(client, settings.url)
                    local_policy = dict(settings.local_policy)
                    # Session messages have their own explicit local opt-in. The
                    # organization may only narrow it; it can never enable it.
                    local_policy["allow_agent_session_messages"] = _agent_session_local_opt_in(data_dir)
                    policy = merge_policies(local_policy, remote_policy)
                    policy_fetched_at = now
                    state.set("policy_refreshed_at", _now())
                    # Read by the local server (server.ai_context) to lock AI
                    # context detail to Redacted when the organization requires it.
                    state.set_bool("org_force_redacted_ai_context", bool(policy.get("force_redacted_ai_context")))
                    recording_limits.save(data_dir, policy)

                # This is separate from evidence synchronization and carries no
                # work content. One failure must not block normal data delivery.
                if not once and time.monotonic() >= heartbeat_due_at:
                    heartbeat_due_at = time.monotonic() + 20.0
                    try:
                        _report_recorder_health(client, settings.url)
                        state.set("last_recorder_health_report_error", "")
                    except Exception as exc:
                        state.set("last_recorder_health_report_error", type(exc).__name__)
                    try:
                        _report_sync_health(client, settings.url, state, db_path)
                        state.set("last_sync_health_report_error", "")
                    except Exception as exc:
                        state.set("last_sync_health_report_error", type(exc).__name__)

                # Apply local transcript opt-in immediately even between remote
                # policy refreshes, using the last successfully fetched org policy.
                local_policy = dict(settings.local_policy)
                local_policy["allow_agent_session_messages"] = _agent_session_local_opt_in(data_dir)
                policy = merge_policies(local_policy, remote_policy)
                shared_messages = _sync_agent_session_messages(
                    client, url=settings.url, db_path=db_path, state=state,
                    policy=policy, batch_size=settings.batch_size,
                )

                # Independently opted-in cloud text channel. Reuses the same
                # authenticated client, but never the ordinary event queue.
                process_cloud_text(client, url=settings.url, state=state, now=time.monotonic())

                cursor = state.get_int("last_local_event_id", 0)
                rows = _read_local_rows(db_path, cursor, settings.batch_size)
                if not rows:
                    state.set("status", "connected")
                    state.set("last_error", "")
                    if once:
                        return shared_messages
                    time.sleep(settings.poll_seconds)
                    continue

                state.set("status", "syncing")
                prepared: list[dict[str, Any]] = []
                local_id_by_event_id: dict[str, int] = {}
                last_local_id = cursor
                discovery = read_discovery_state(data_dir=data_dir)
                discovery_holds = bool(discovery.get("enabled"))
                discovery_boundary = int(discovery.get("gateway_event_boundary_id") or 0)
                for local_id, event in rows:
                    last_local_id = local_id
                    # Evidence created during an active/reviewing Discovery study
                    # is processed locally but never uploaded by normal Gateway sync.
                    if discovery_holds and local_id > discovery_boundary:
                        continue
                    if state.skipped(local_id):
                        continue
                    try:
                        if event_intersects_deleted_range(event, state=deletion_state):
                            continue
                    except ValueError:
                        state.quarantine(local_id, str(event.get("event_id") or ""),
                                         "unclassifiable stored evidence time")
                        continue
                    item = prepare_event_for_gateway(event, policy)
                    if item is None:
                        continue
                    # Drop preview/body fields and locally redact all allowed
                    # title/label surfaces before constructing an HTTP batch.
                    # A failed projection stops sync; it NEVER retries with
                    # the original unredacted event.
                    item = project_event_for_upload(
                        item, secret=upload_privacy_key, owner_names=owner_names,
                    )
                    event_id = str(item.get("event_id") or "").strip()
                    if not event_id:
                        raise RuntimeError(
                            f"Local evidence row {local_id} is missing event_id; sync cursor was not advanced"
                        )
                    prepared.append(item)
                    local_id_by_event_id[event_id] = local_id

                acknowledged: set[str] = set()
                rejected: dict[str, str] = {}
                if prepared:
                    def before_send():
                        if STOP or state.get_bool("sharing_paused", False):
                            raise DeletionStateUnavailable("Sharing stopped during evidence delivery")
                        if read_deletion_state(root=data_dir) != deletion_state:
                            raise DeletionStateUnavailable("Evidence deletion state changed during preparation")
                    acknowledged, rejected = _push_batch_resilient(
                        client, settings.url, prepared, before_send=before_send)
                    expected = set(local_id_by_event_id)
                    processed = acknowledged | set(rejected)
                    if not expected.issubset(processed):
                        raise RuntimeError("Gateway did not acknowledge the complete evidence batch")
                    for event_id, reason in rejected.items():
                        local_id = local_id_by_event_id.get(event_id)
                        if local_id is not None:
                            state.quarantine(local_id, event_id, reason)

                # Policy-excluded, pause-excluded and terminally quarantined rows are
                # intentionally processed. Shareable rows advance only after ACK.
                state.set_int("last_local_event_id", last_local_id)
                state.set("last_success_at", _now())
                state.set_int("last_batch_shared", len(acknowledged))
                state.set_int("quarantined_events", state.quarantine_count())
                state.set("last_error", "")
                state.set("status", "connected")
                delay = settings.poll_seconds
                if once:
                    return len(acknowledged) + shared_messages
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 409:
                    # The Gateway may have narrowed its organization ceiling
                    # since the last fetch. Rebuild the next batch from the
                    # original local evidence under the refreshed policy.
                    policy_fetched_at = float("-inf")
                if exc.response.status_code == 401:
                    state.set("status", "revoked")
                    state.set("last_error", "Organization access removed or device credential invalid")
                    state.set("revoked_at", _now())
                    state.set("org_force_redacted_ai_context", "")
                    recording_limits.forget(data_dir)
                    # No more network requests using the revoked credential.
                    # Local capture remains untouched; no failed batch cursor
                    # advances, so nothing accidentally uploads on reconnect.
                    return 0
                message = f"Gateway HTTP {exc.response.status_code}"
                state.set("status", "error")
                state.set("last_error", message)
                if once:
                    raise
                time.sleep(delay)
                delay = min(30.0, max(settings.poll_seconds, delay * 1.8))
            except Exception as exc:
                message = str(exc)[:500]
                state.set("status", "error")
                state.set("last_error", message)
                if once:
                    raise
                print(f"OpenWorkGraph Gateway sync paused by error: {message}")
                time.sleep(delay)
                delay = min(30.0, max(settings.poll_seconds, delay * 1.8))
    state.set("status", "stopped")
    return 0


def main() -> None:
    from shared.settings_path import settings_path

    parser = argparse.ArgumentParser(description="Synchronize local OpenWorkGraph evidence to a self-hosted Gateway")
    # WORKFLOW_OBSERVER_CONFIG, else config.json in the current folder.
    parser.add_argument("--config", default=str(settings_path(Path.cwd())))
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    run(Path(args.config).resolve(), once=args.once)


if __name__ == "__main__":
    main()
