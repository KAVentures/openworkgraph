"""Conservative never-capture policy for personal messaging surfaces.

Business collaboration (Slack, Teams, workplace Google Chat) is deliberately
not in this denylist. Personal chat page titles/bodies are not workflow evidence
unless a future explicit opt-in policy is designed separately.
"""
from __future__ import annotations

import re
from typing import Any

PERSONAL_CHAT_APP_NAMES = frozenset({"messages", "imessage", "whatsapp", "signal", "telegram"})
_PERSONAL_HOSTS = frozenset({
    "web.whatsapp.com", "whatsapp.com", "web.telegram.org",
    "web.telegram.com", "messages.google.com", "messenger.com",
    "www.messenger.com", "web.signal.org",
})
_TITLE_CHAT = re.compile(
    # Signal and Messages are also ordinary work vocabulary. A title alone
    # needs a complete application label, rather than a leading prose word.
    # Exact app and hostname checks remain authoritative.
    # A leading unread counter, as in WhatsApp Web's "(3) WhatsApp", counts
    # as the start of the title.
    r"(?:^(?:\(\d{1,5}\+?\)\s*)?|\s[-–—|·:]\s)(?:(?:WhatsApp|Telegram|iMessage)(?=\s|$|[-–—|·:])|"
    r"(?:Signal|Messages)(?=\s*(?:$|[-–—|·:])))",
    re.IGNORECASE,
)


def personal_chat_surface(*, app: str = "", title: str = "", hostname: str = "") -> bool:
    application = str(app or "").strip().casefold().removesuffix(".exe")
    host = str(hostname or "").strip().casefold().split(":", 1)[0].removesuffix(".")
    return (
        application in PERSONAL_CHAT_APP_NAMES
        or host in _PERSONAL_HOSTS
        or bool(_TITLE_CHAT.search(str(title or "")))
    )


def personal_chat_record(value: dict[str, Any]) -> bool:
    """Check explicit personal-messaging identity on this evidence record."""
    meta = value.get("metadata") if isinstance(value.get("metadata"), dict) else {}
    page = meta.get("page") if isinstance(meta.get("page"), dict) else {}
    # Any explicit personal surface on this record takes precedence over
    # generic aliases. Do not combine identity across neighboring records.
    apps = (value.get(field) for field in (
        "app", "container_app", "app_or_surface", "surface", "work_surface",
    ))
    titles = (value.get(field) for field in (
        "window_title", "page_title", "context_title", "resource_title", "display_hint",
    ))
    hosts = (value.get("page_host"), value.get("browser_hostname"), page.get("hostname"))
    return (any(personal_chat_surface(app=app) for app in (*apps, meta.get("container_app")) if isinstance(app, str))
        or any(personal_chat_surface(title=title) for title in (*titles, page.get("title"))
               if isinstance(title, str))
        or any(personal_chat_surface(hostname=host) for host in hosts if isinstance(host, str)))


def suppress_personal_chat_evidence(value: Any) -> Any:
    """Strip personal chat evidence from current/legacy AI payloads.

    This safety boundary is applied even to legacy rows recorded before the
    exclusion policy was introduced. Preserve only structural timestamps and
    opaque event IDs, never titles, message bodies, resource URLs or target text.
    """
    if isinstance(value, list):
        return [suppress_personal_chat_evidence(item) for item in value]
    if isinstance(value, tuple):
        return tuple(suppress_personal_chat_evidence(item) for item in value)
    if not isinstance(value, dict):
        return value
    already_excluded = (
        value.get("app") == "Excluded"
        and value.get("excluded") is True
        and value.get("excluded_by") == "personal_chat_default"
    )
    if personal_chat_record(value) or already_excluded:
        structural = {
            field: value[field]
            for field in ("event_id", "observed_at", "source", "event_type", "duration_seconds")
            if field in value and (value[field] is None or isinstance(value[field], (str, int, float, bool)))
        }
        structural.update(
            app="Excluded",
            window_title="",
            excluded=True,
            excluded_by="personal_chat_default",
        )
        return structural
    return {key: suppress_personal_chat_evidence(child) for key, child in value.items()}


__all__ = ["PERSONAL_CHAT_APP_NAMES", "personal_chat_record", "personal_chat_surface",
           "suppress_personal_chat_evidence"]
