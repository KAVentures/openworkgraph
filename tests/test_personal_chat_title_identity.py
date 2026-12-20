"""A chat-like work title is not by itself a personal messaging application."""
from copy import deepcopy

import pytest

from shared.core.personal_chat_privacy import (
    personal_chat_surface, personal_chat_record, suppress_personal_chat_evidence,
)


@pytest.mark.parametrize("app,title", [
    ("Editor", "Signal processing report"),
    ("Editor", "Signal integrity analysis"),
    ("Chrome", "Messages API documentation"),
    ("Slack", "Messages from the support queue"),
    ("Editor", "Report - Signal analysis"),
    ("Chrome", "Reference | Messages endpoint"),
    ("Editor", "Meeting — Signal quality"),
    ("Editor", "Runbook · Messages retention"),
    ("Editor", "Notes: Signal detection"),
    ("Microsoft Teams", "Messages awaiting review"),
])
def test_ordinary_title(app, title):
    row = {"app": app, "window_title": title, "metadata": {"target": {"label": "Work"}}}
    assert not personal_chat_surface(app=app, title=title)
    assert not personal_chat_record(row)
    assert suppress_personal_chat_evidence(row) == row


@pytest.mark.parametrize("app,title,hostname", [
    ("Signal.exe", "Signal processing report", ""),
    ("Messages", "Messages API documentation", ""),
    ("Chrome", "Signal processing report", "web.signal.org"),
    ("Chrome", "Messages API documentation", "messages.google.com"),
    ("Chrome", "Signal", ""),
    ("Chrome", "Signal - Conversation", ""),
    ("Chrome", "Messages: Conversation", ""),
    ("Chrome", "Conversation - Messages", ""),
    ("Chrome", "Conversation | Signal", ""),
    ("Chrome", "Messages · Conversation", ""),
    ("Chrome", "WhatsApp - Conversation", ""),
    ("Chrome", "Telegram | Private DM", ""),
    ("Chrome", "iMessage Conversation", ""),
    ("Chrome", "WhatsApp Conversation", ""),
    ("Chrome", "Signal — Conversation", ""),
    ("Chrome", "Messages  ", ""),
])
def test_explicit_chat_identity(app, title, hostname):
    row = {"event_id": "e1", "app": app, "window_title": title,
           "metadata": {"page": {"hostname": hostname}, "target": {"label": "SYNTHETIC_SECRET"}}}
    original = deepcopy(row)
    assert personal_chat_surface(app=app, title=title, hostname=hostname)
    assert personal_chat_record(row)
    safe = suppress_personal_chat_evidence(row)
    assert safe["app"] == "Excluded"
    assert safe["excluded_by"] == "personal_chat_default"
    assert "SYNTHETIC_SECRET" not in repr(safe)
    assert row == original
    assert suppress_personal_chat_evidence(safe) == safe


@pytest.mark.parametrize("title_field", ["window_title", "page_title", "context_title", "resource_title", "display_hint"])
def test_ambiguous_alias_does_not_override_explicit_host(title_field):
    row = {"app": "Chrome", title_field: "Signal processing report",
           "metadata": {"page": {"hostname": "web.signal.org"}}}
    assert personal_chat_record(row)
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"
