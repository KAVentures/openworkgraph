from __future__ import annotations

import json
import os
import socket
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

LEGACY_PLACEHOLDER_DEVICE_IDS = {"my-laptop", "my-computer", "device"}


def _write_atomically(path: Path, text: str) -> None:
    """Replace ``path`` whole: a crash or full disk leaves the old file intact."""
    fd, name = tempfile.mkstemp(prefix=path.name + "-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        try:
            os.unlink(name)
        except OSError:
            pass


def _set_aside_unreadable(path: Path) -> None:
    """Keep a damaged identity file for recovery instead of overwriting it."""
    try:
        os.replace(path, path.with_name(f"{path.name}.unreadable-{int(time.time())}"))
    except OSError:
        pass


def load_or_create_identity(data_dir: Path, config: dict[str, Any]) -> dict[str, str]:
    """Return stable local identity without requiring an account.

    organization_id and actor_id are optional deployment policy values. Device
    and installation IDs persist locally so restarts do not create a new machine.
    Legacy example device IDs are treated as unset so two copied installs do not
    accidentally share the same identity.
    """
    path = Path(data_dir) / "identity.json"
    stored: dict[str, Any] = {}
    can_write = True
    if path.exists():
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError("identity must be an object")
            stored = value
        except OSError:
            # Temporarily unreadable: do not replace an identity we cannot see.
            can_write = False
        except (ValueError, RecursionError):
            _set_aside_unreadable(path)

    installation_id = str(stored.get("installation_id") or uuid.uuid4())
    configured_device = str(config.get("device_id") or "").strip()
    if configured_device.lower() in LEGACY_PLACEHOLDER_DEVICE_IDS:
        configured_device = ""
    stored_device = str(stored.get("device_id") or "").strip()
    if stored_device.lower() in LEGACY_PLACEHOLDER_DEVICE_IDS:
        stored_device = ""
    device_id = configured_device or stored_device or f"{socket.gethostname()}-{installation_id[:8]}"

    identity = {
        "installation_id": installation_id,
        "device_id": device_id,
        "sensor_id": f"desktop:{installation_id}",
        "organization_id": str(config.get("organization_id") or stored.get("organization_id") or ""),
        "actor_id": str(config.get("actor_id") or stored.get("actor_id") or ""),
    }

    persisted = {
        "installation_id": installation_id,
        "device_id": device_id,
        "organization_id": identity["organization_id"],
        "actor_id": identity["actor_id"],
    }
    # Rewrite only on change, and never in place: a truncated file would give
    # this machine a new identity on the next start.
    if can_write and {key: stored.get(key) for key in persisted} != persisted:
        try:
            _write_atomically(path, json.dumps(persisted, ensure_ascii=False, indent=2))
        except Exception:
            pass
    return identity
