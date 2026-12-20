from __future__ import annotations

"""The "never record" lists: apps, websites and words in a window title.

The lists live in the local config file next to the other capture settings
(``excluded_apps``, ``excluded_browser_host_patterns``,
``excluded_title_patterns``). The desktop recorder re-reads the app and title
lists while it runs; the server applies them again when activity arrives, so
evidence captured or queued before a change, or sent by an older recorder, is
blanked too. An excluded event keeps only structural metadata. Browser
events are filtered by the existing browser privacy path, which reads the same
config on every request.
"""

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from collector.privacy import should_exclude
from shared.core.browser_privacy import host_is_excluded, reharden_synced_browser_event
from shared.core.private_browsing import browser_or_explicit_exclusion_reason

DEFAULTS: dict[str, list[str]] = {
    "excluded_apps": ["1Password", "Bitwarden", "KeePass", "Keychain Access", "Messages", "iMessage", "WhatsApp", "Signal", "Telegram"],
    "excluded_title_patterns": ["password", "private", "incognito", "bank"],
    "excluded_browser_host_patterns": [],
}
_PUBLIC = {"apps": "excluded_apps", "title_words": "excluded_title_patterns", "hosts": "excluded_browser_host_patterns"}
MAX_ENTRIES = 100
MAX_LENGTH = 120
_LOCK = threading.Lock()
# Structural desktop metadata an excluded event keeps: counts, enums and
# linkage the recorder itself produces. Everything else is dropped, so new or
# unlisted fields (drop targets, file and message references, page context,
# screen-capture summaries) cannot carry text out of an excluded window.
_STRUCTURAL_METADATA = frozenset({
    "source", "change_detection", "focus_boundary", "activity", "privacy",
    "button", "dx", "dy", "end_x", "end_y", "completion", "coordinates", "payload_kinds",
    "target_observation_status", "destination_target_observation_status",
    "screenshot_observation_status", "post_interaction_context_status",
    "clipboard_change_token", "clipboard_transfer_id", "linked_copy_event_id",
    "clipboard_link_basis", "clipboard_link_age_seconds",
})


def _structural_value(value: Any) -> bool:
    if value is None or isinstance(value, (bool, int, float)):
        return True
    if isinstance(value, str):
        return len(value) <= 64
    if isinstance(value, list):
        return all(isinstance(item, str) and len(item) <= 32 for item in value[:16]) and len(value) <= 16
    if isinstance(value, dict):
        # activity (interaction counts) and privacy (flags): scalar values only.
        return all(isinstance(item, (bool, int, float)) for item in value.values())
    return False


def _config_path() -> Path:
    from .main import CONFIG_PATH

    return Path(CONFIG_PATH)


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _clean(values: Any, *, host: bool = False) -> list[str]:
    if not isinstance(values, list):
        raise ValueError("each list must be an array of strings")
    out: list[str] = []
    seen: set[str] = set()
    for raw in values:
        text = " ".join(str(raw or "").split())[:MAX_LENGTH]
        if host:
            text = text.lower().removeprefix("https://").removeprefix("http://").split("/", 1)[0]
        if not text or text.casefold() in seen:
            continue
        seen.add(text.casefold())
        out.append(text)
    if len(out) > MAX_ENTRIES:
        raise ValueError(f"at most {MAX_ENTRIES} entries per list")
    return out


def current() -> dict[str, Any]:
    cfg = _read(_config_path())
    result = {public: list(cfg.get(key, DEFAULTS[key]) or []) for public, key in _PUBLIC.items()}
    result["defaults"] = {public: list(DEFAULTS[key]) for public, key in _PUBLIC.items()}
    result["applies_to"] = "new activity from now on"
    return result


def update(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("expected an object")
    path = _config_path()
    with _LOCK:
        cfg = _read(path)
        for public, key in _PUBLIC.items():
            if public in payload:
                cfg[key] = _clean(payload[public], host=public == "hosts")
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".config-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(cfg, handle, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
        except Exception:
            Path(tmp).unlink(missing_ok=True)
            raise
    return current()


def _discard_capture(event: dict[str, Any], source: str) -> None:
    # A stale collector may have recorded the entire monitor set before
    # exclusion, plus further interval captures listed only in the metadata.
    if source not in {"desktop", "collector"}:
        return
    from .evidence_delete import DATA_DIR, event_capture_paths, remove_local_screenshots

    root = DATA_DIR.resolve()
    for raw in event_capture_paths(event.get("screenshot_path"), event.get("metadata")):
        if Path(raw).suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        try:
            path = Path(raw).expanduser()
            if path.is_symlink():
                continue
            parent = path.parent.resolve()
            # Current captures may have only OCR or manifest files left. For legacy
            # root-level captures require a real image before deriving sibling names.
            if parent == root / "screenshots" or (parent == root and path.is_file()):
                remove_local_screenshots([str(path)])
        except (OSError, ValueError, RuntimeError):
            continue


def _desktop_page_host(meta: dict[str, Any]) -> str:
    """The browser page host a desktop recorder observed, if any."""
    for field in ("page", "resource_reference"):
        value = meta.get(field)
        if isinstance(value, dict):
            host = value.get("hostname") or value.get("host")
            if isinstance(host, str) and host:
                return host.strip().lower().rstrip(".")
    return ""


def apply_to_desktop_event(event: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Blank an incoming desktop event the way the recorder would have.

    Agent and browser-extension evidence keeps its own configurable privacy
    path. Explicit never-capture surfaces are protected before identity learning,
    including events already marked with the explicit exclusion reason.
    """
    meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
    source = str(event.get("source") or meta.get("source") or "desktop").lower()
    browser = str(event.get("event_type") or "").startswith("browser_")
    explicit = browser_or_explicit_exclusion_reason(event) is not None
    if source in {"agent", "browser_extension"} or browser:
        return reharden_synced_browser_event(event) if explicit else event
    if explicit:
        _discard_capture(event, source)
        return reharden_synced_browser_event(event)
    if meta.get("excluded") or str(event.get("app") or "") == "Excluded":
        return event
    if not should_exclude(
        str(event.get("app") or ""),
        str(event.get("window_title") or ""),
        config.get("excluded_apps") or [],
        config.get("excluded_title_patterns") or [],
    ) and not host_is_excluded(_desktop_page_host(meta), config):
        return event
    out = dict(event)
    out["app"] = "Excluded"
    out["window_title"] = ""
    _discard_capture(event, source)
    out["screenshot_path"] = None
    safe = {k: v for k, v in meta.items() if k in _STRUCTURAL_METADATA and _structural_value(v)}
    safe["excluded"] = True
    safe["excluded_by"] = "never_record_list"
    out["metadata"] = safe
    return out


__all__ = ["DEFAULTS", "apply_to_desktop_event", "current", "update"]
