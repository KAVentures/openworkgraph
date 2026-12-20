"""Never expose identifiable evidence from explicitly marked private windows.

Use browser chrome markers, not a generic occurrence of 'private' in work text.
Also applies on reads so pre-upgrade rows need no blocking startup migration.
"""
from __future__ import annotations

import re
from typing import Any

from .browser_utils import DEFAULT_BROWSER_APP_PATTERNS

# A browser name must be a complete word, not a substring of ordinary work
# vocabulary (e.g. Operations). Exact registered process names remain valid.
_BROWSER = re.compile(
    r"(?<!\w)(?:chrome|chromium|safari|firefox|microsoft edge|brave|vivaldi|opera)(?!\w)", re.I,
)
_MARKER = re.compile(
    r"(?:\(\s*(?:incognito|inkognito|inprivate)\s*\)|"
    r"[-–—]\s*(?:inprivate|private browsing|privat surfning))\s*$", re.I,
)


def _browser_application(app: str) -> bool:
    # Windows capture reports executable names. Reuse the supported browser
    # registry, but not its fuzzy matching: privacy suppression is destructive.
    normalized = " ".join(app.strip().casefold().removesuffix(".exe").split())
    return bool(_BROWSER.search(app) or normalized in DEFAULT_BROWSER_APP_PATTERNS)


def private_browser_window(app: str = "", title: str = "") -> bool:
    return bool((_browser_application(str(app)) or _BROWSER.search(str(title)))
                and _MARKER.search(str(title)))


def private_browser_record(value: dict[str, Any]) -> bool:
    """Check only explicit window identity on this evidence record."""
    # Projected and legacy rows may carry several aliases at once. A generic
    # display label must never hide an explicit private-window marker elsewhere
    # on the same row. Do not combine identity from different nested records.
    meta = value.get("metadata")
    page = meta.get("page") if isinstance(meta, dict) else None
    titles = (value.get(field) for field in (
        "window_title", "page_title", "context_title", "resource_title", "display_hint",
    ))
    page_title = page.get("title") if isinstance(page, dict) else None
    apps = (value.get(field) for field in (
        "app", "container_app", "app_or_surface", "surface", "work_surface",
    ))
    container_app = meta.get("container_app") if isinstance(meta, dict) else None
    browser_app = next((app for app in (*apps, container_app)
                        if isinstance(app, str) and _browser_application(app)), "")
    return any(private_browser_window(browser_app, title) for title in (*titles, page_title)
               if isinstance(title, str))


def explicit_surface_exclusion_reason(value: dict[str, Any]) -> str | None:
    """Apply the shared never-capture policy before transforming an event."""
    from .personal_chat_privacy import personal_chat_record

    if private_browser_record(value):
        return "private_browser_window"
    if personal_chat_record(value):
        return "personal_chat_default"
    meta = value.get("metadata")
    excluded_surface = value.get("app") == "Excluded" or value.get("surface") == "Excluded"
    if excluded_surface and isinstance(meta, dict) and meta.get("excluded") is True:
        reason = meta.get("excluded_by")
        if reason in ("private_browser_window", "personal_chat_default"):
            return reason
    if excluded_surface and value.get("excluded") is True:
        reason = value.get("excluded_by")
        if reason in ("private_browser_window", "personal_chat_default"):
            return reason
    return None


def browser_or_explicit_exclusion_reason(value: dict[str, Any]) -> str | None:
    """Also recognize an already-excluded browser event after metadata stripping."""
    reason = explicit_surface_exclusion_reason(value)
    if reason is not None:
        return reason
    # Derived context rows use surface instead of app. Do not infer
    # an exclusion from arbitrary metadata or a partial application name.
    context_row = "app" not in value and value.get("surface") == "Excluded"
    if value.get("app") != "Excluded" and not context_row:
        return None
    meta = value.get("metadata")
    meta = meta if isinstance(meta, dict) else {}
    previous = meta.get("excluded_by")
    if meta.get("excluded") is True and previous in (
        "private_browser_window", "personal_chat_default", "previously_excluded",
    ):
        return previous
    event_type = value.get("event_type")
    if context_row and event_type is None:
        event_type = meta.get("event_type")
    if ((isinstance(event_type, str) and event_type.startswith("browser_"))
            or value.get("source") == "browser_extension"
            or meta.get("source") == "browser_extension"):
        if meta.get("excluded") is True and previous == "never_record_list":
            return "never_record_list"
        return "previously_excluded"
    return None


def excluded_evidence_record(value: dict[str, Any], *, reason: str) -> dict[str, Any]:
    """Retain the same structural envelope at capture and disclosure boundaries."""
    # An allowlist prevents new target/file/clipboard/screenshot fields from
    # accidentally bypassing the boundary. Keep structural event linkage.
    safe = {key: value[key] for key in (
        "event_id", "observed_at", "event_type", "source", "session_id",
        "schema_version", "organization_id", "actor_id", "device_id", "sensor_id",
        "duration_seconds", "started_at", "ended_at", "context_id",
    ) if key in value and (value[key] is None or isinstance(value[key], (str, int, float, bool)))}
    safe.update(app="Excluded", window_title="", metadata={
        "excluded": True, "excluded_by": reason,
    })
    for field in ("surface", "work_surface", "container_app", "app_or_surface"):
        if field in value:
            safe[field] = "Excluded"
    for field in ("resource_title", "page_title", "context_title", "display_hint"):
        if field in value:
            safe[field] = ""
    return safe


def suppress_private_browsing(value: Any) -> Any:
    if isinstance(value, list):
        return [suppress_private_browsing(item) for item in value]
    if isinstance(value, tuple):
        return tuple(suppress_private_browsing(item) for item in value)
    if not isinstance(value, dict):
        return value
    if private_browser_record(value):
        return excluded_evidence_record(value, reason="private_browser_window")
    # Earlier producers can blank the foreground identity before removing
    # target/resource details. A recognized exclusion must remain a content
    # boundary even when the original private-window marker is gone.
    if value.get("app") == "Excluded" or (
        "app" not in value and value.get("surface") == "Excluded"
    ):
        reason = browser_or_explicit_exclusion_reason(value)
        if reason == "personal_chat_default" and value.get("app") == "Excluded" and (
            value.get("excluded") is True and value.get("excluded_by") == reason
        ):
            # Older AI payloads use top-level personal-chat markers.
            # Keep their established projection shape across repeated passes.
            from .personal_chat_privacy import suppress_personal_chat_evidence

            return suppress_personal_chat_evidence(value)
        if reason is not None:
            safe = excluded_evidence_record(value, reason=reason)
            # Preserve structural pagination and numeric context timing,
            # never stale text, arbitrary metadata or screenshot pointers.
            if type(value.get("id")) is int:
                safe["id"] = value["id"]
            metadata = value.get("metadata")
            if "context_text" in value and isinstance(metadata, dict):
                duration = metadata.get("duration_seconds")
                if type(duration) in (int, float) and 0 <= duration < float("inf"):
                    safe["metadata"]["duration_seconds"] = duration
            for key in ("action", "resource_locator", "target_label", "context_text"):
                if key in value:
                    safe[key] = ""
            if "screenshot_path" in value:
                safe["screenshot_path"] = None
            return safe
    return {key: suppress_private_browsing(child) for key, child in value.items()}
