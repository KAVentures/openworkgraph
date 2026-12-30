from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from collector.identity import load_or_create_identity
from shared.config_file import read_config, update_config
from .config import load_device_token, load_gateway_settings, store_device_token
from .state import SyncState


def _paths(config_path: Path) -> tuple[Path, Path, Path]:
    root = config_path.resolve().parent
    data_dir = Path(os.getenv("WORKFLOW_OBSERVER_DATA", root / "data" / "live"))
    auth_dir = Path(os.getenv("WORKFLOW_OBSERVER_AUTH_DIR", root / "data" / "auth"))
    return root, data_dir, auth_dir


def _max_local_event_id(data_dir: Path) -> int:
    db_path = data_dir / "workflow_observer.db"
    if not db_path.exists():
        return 0
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        row = conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()
        return int(row[0] if row else 0)
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


def normalize_gateway_url(value: str, *, allow_insecure_http: bool = False) -> str:
    url = str(value or "").strip().rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Gateway URL must be an http(s) URL with a hostname")
    if parsed.username or parsed.password:
        raise ValueError("Gateway URL must not contain embedded credentials")
    host = parsed.hostname.lower()
    loopback = host in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not loopback and not allow_insecure_http:
        raise ValueError("Non-local Gateway connections require HTTPS")
    return url


def enroll_endpoint(
    config_path: Path,
    *,
    gateway_url: str,
    organization_id: str,
    actor_id: str = "",
    enrollment_token: str,
    verify_tls: bool = True,
    allow_insecure_http: bool = False,
    device_id: str = "",
) -> dict[str, Any]:
    """Enroll this endpoint without creating an OpenWorkGraph cloud account.

    The enrollment credential is used only for this request and is never written
    to config. New enrollment shares evidence from this point forward by default;
    pre-enrollment local history remains local unless a future explicit backfill
    flow is requested.
    """
    gateway_url = normalize_gateway_url(gateway_url, allow_insecure_http=allow_insecure_http)
    organization_id = str(organization_id or "").strip()
    actor_id = str(actor_id or "").strip()
    enrollment_token = str(enrollment_token or "").strip()
    if not enrollment_token:
        raise ValueError("enrollment token is required")

    # Refuse before contacting the Gateway if the settings cannot be saved.
    read_config(config_path)
    _, data_dir, auth_dir = _paths(config_path)
    identity = load_or_create_identity(data_dir, {"device_id": device_id, "sensor_id": ""})
    resolved_device_id = str(device_id or identity.get("device_id") or "").strip()
    if not resolved_device_id:
        raise RuntimeError("Could not determine a device ID")

    with httpx.Client(timeout=15, verify=bool(verify_tls)) as client:
        response = client.post(
            f"{gateway_url}/v1/devices/enroll",
            headers={"Authorization": f"Bearer {enrollment_token}"},
            json={
                "organization_id": organization_id,
                "actor_id": actor_id,
                "device_id": resolved_device_id,
            },
        )
        response.raise_for_status()
        payload = response.json()

    resolved_organization_id = str(payload.get("organization_id") or organization_id).strip()
    resolved_actor_id = str(payload.get("actor_id") or actor_id).strip()
    if not resolved_organization_id:
        raise RuntimeError("Gateway enrollment did not resolve an organization")
    # A one-time account-bound grant is authoritative. If the caller supplied
    # identifiers, require the Gateway response to agree rather than silently
    # linking the local endpoint to another account.
    if organization_id and resolved_organization_id != organization_id:
        raise RuntimeError("Gateway enrollment resolved a different organization")
    if actor_id and resolved_actor_id != actor_id:
        raise RuntimeError("Gateway enrollment resolved a different actor")

    token = str(payload.get("token") or "").strip()
    if not token:
        raise RuntimeError("Gateway did not return a device credential")

    credential_path = auth_dir / ".gateway_device_token"
    store_device_token(credential_path, token)

    def apply(root: dict[str, Any]) -> None:
        gateway = root.get("gateway") if isinstance(root.get("gateway"), dict) else {}
        gateway = dict(gateway)
        gateway.update({
            "enabled": True,
            "url": gateway_url,
            "verify_tls": bool(verify_tls),
        })
        gateway.setdefault("batch_size", 100)
        gateway.setdefault("poll_seconds", 2)
        gateway.setdefault("policy_refresh_seconds", 60)
        gateway.setdefault("local_policy", {
            "share_excluded": False,
            "share_window_titles": True,
            "share_metadata": True,
            "allowed_event_types": [],
            "strip_metadata_keys": [],
        })
        root["gateway"] = gateway

    update_config(config_path, apply)

    state = SyncState(data_dir / "gateway_sync_state.db")
    # Privacy-safe default: connecting now does not silently backfill historical
    # evidence captured before the user/organization established this connection.
    enrollment_boundary = _max_local_event_id(data_dir)
    state.set_int("last_local_event_id", enrollment_boundary)
    # Immutable boundary for optional, separately consented historical preview.
    # Legacy enrollments without this marker cannot silently enable backfill.
    state.set_int("history_enrollment_boundary_event_id", enrollment_boundary)
    state.delete("history_backfill_preview_token")
    state.delete("history_backfill_preview_expiry")
    state.delete("pause_started_after_id")
    state.set_bool("sharing_paused", False)
    state.set("status", "not_started")
    state.delete("last_success_at")
    state.delete("revoked_at")
    state.set("last_error", "")
    state.set("gateway_url", gateway_url)
    # A personal OWG account is its own organization on the hosted Gateway.
    personal = resolved_organization_id.startswith("oauth-sub:") and resolved_organization_id == resolved_actor_id
    state.set("account_kind", "personal" if personal else "organization")
    state.set("history_sync_mode", "from_enrollment_forward")

    return {
        "gateway_url": gateway_url,
        "organization_id": resolved_organization_id,
        "actor_id": resolved_actor_id,
        "device_id": str(payload.get("device_id") or resolved_device_id),
        "enrolled": True,
        "sharing_paused": False,
        "history_sync_mode": "from_enrollment_forward",
        "pre_enrollment_rows_kept_local": enrollment_boundary,
        "credential_exposed": False,
    }


def disconnect_endpoint(config_path: Path, *, require_remote_revoke: bool = True) -> dict[str, Any]:
    """Revoke the current device credential and return the endpoint to local-only mode."""
    # Refuse before revoking anything if the settings cannot be saved.
    read_config(config_path)
    _, data_dir, auth_dir = _paths(config_path)
    settings = load_gateway_settings(config_path, auth_dir=auth_dir)
    token = load_device_token(settings)

    if token and settings.url:
        try:
            with httpx.Client(timeout=10, verify=settings.verify_tls) as client:
                response = client.post(
                    f"{settings.url}/v1/device/revoke",
                    headers={"Authorization": f"Bearer {token}"},
                )
                response.raise_for_status()
        except Exception:
            if require_remote_revoke:
                raise

    try:
        settings.token_file.unlink(missing_ok=True)
    except Exception as exc:
        raise RuntimeError("Could not remove the local Gateway device credential") from exc

    def apply(root: dict[str, Any]) -> None:
        gateway = root.get("gateway") if isinstance(root.get("gateway"), dict) else {}
        gateway = dict(gateway)
        gateway["enabled"] = False
        root["gateway"] = gateway

    update_config(config_path, apply)

    state = SyncState(data_dir / "gateway_sync_state.db")
    state.set_bool("sharing_paused", True)
    state.set("status", "local_only")
    state.set("last_error", "")

    return {
        "mode": "local_only",
        "gateway_enabled": False,
        "enrolled": False,
        "sharing_paused": True,
        "credential_exposed": False,
    }
