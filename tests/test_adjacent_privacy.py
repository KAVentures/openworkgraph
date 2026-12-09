"""Synthetic regression tests for privacy policy across projected payloads."""
from copy import deepcopy

import pytest

from shared.core.personal_chat_privacy import personal_chat_surface, suppress_personal_chat_evidence
from shared.core.private_browsing import suppress_private_browsing


@pytest.mark.parametrize("app", ["WhatsApp.exe", "SIGNAL.EXE", " Telegram.exe "])
def test_personal_chat_windows_process(app):
    assert personal_chat_surface(app=app)


@pytest.mark.parametrize("host", ["WEB.WHATSAPP.COM.:443", "web.telegram.org.:443", "messenger.com."])
def test_personal_chat_exact_dns_host_with_optional_port(host):
    assert personal_chat_surface(hostname=host)


@pytest.mark.parametrize("field", ["app", "container_app", "app_or_surface", "surface", "work_surface"])
def test_personal_chat_application_alias(field):
    row = {"app": "Workspace", "window_title": "Generic", "event_id": "e1", "target_label": "SECRET"}
    row[field] = "Signal"
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"
    assert "SECRET" not in str(suppress_personal_chat_evidence(row))


@pytest.mark.parametrize("field", ["window_title", "page_title", "context_title", "resource_title", "display_hint"])
def test_personal_chat_title_alias(field):
    row = {"app": "Chrome", "window_title": "Generic", "event_id": "e1", "target_label": "SECRET"}
    row[field] = "WhatsApp - SECRET"
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"
    assert "SECRET" not in str(suppress_personal_chat_evidence(row))


@pytest.mark.parametrize("page", [{"hostname": "web.whatsapp.com"}, {"title": "Telegram - SECRET"}])
def test_personal_chat_nested_page_cannot_be_shadowed(page):
    row = {"app": "Chrome", "window_title": "Generic", "page_host": "example.org",
           "browser_hostname": "example.org", "event_id": "e1", "target_label": "SECRET",
           "metadata": {"page": page, "target": {"label": "SECRET"}}}
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"
    assert "SECRET" not in str(suppress_personal_chat_evidence(row))


def test_personal_chat_secondary_host_alias():
    row = {"app": "Chrome", "window_title": "Generic", "page_host": "example.org",
           "browser_hostname": "web.whatsapp.com", "target_label": "SECRET"}
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"


@pytest.mark.parametrize("app,host", [("Signal Desktop Helper", "example.org"),
    ("Slack.exe", "app.slack.com"), ("Microsoft Teams", "teams.microsoft.com"),
    ("Chrome", "web.whatsapp.com.example.org"), ("Chrome", "notmessenger.com")])
def test_ordinary_or_similarly_named_apps_and_hosts_are_not_excluded(app, host):
    assert not personal_chat_surface(app=app, hostname=host)


@pytest.mark.parametrize("filter_fn,private", [
    (suppress_private_browsing, {"app": "Chrome", "window_title": "SECRET (Incognito)"}),
    (suppress_personal_chat_evidence, {"app": "Signal", "window_title": "SECRET"}),
])
def test_tuple_projection_does_not_bypass_exclusion(filter_fn, private):
    ordinary = {"app": "Chrome", "window_title": "Work ticket"}
    private = dict(private, event_id="e1", target_label="SECRET", duration_seconds=3)
    payload = {"rows": (ordinary, private), "next_cursor": "cursor"}
    original = deepcopy(payload)
    safe = filter_fn(payload)
    assert isinstance(safe["rows"], tuple)
    assert safe["rows"][0] == ordinary
    assert safe["rows"][1]["app"] == "Excluded"
    assert safe["rows"][1]["event_id"] == "e1"
    assert safe["rows"][1]["duration_seconds"] == 3
    assert safe["next_cursor"] == "cursor"
    assert "SECRET" not in str(safe)
    assert safe == filter_fn(safe)
    assert payload == original


@pytest.mark.parametrize("filter_fn,private", [
    (suppress_private_browsing, {"app": "Chrome", "window_title": "SECRET (Incognito)"}),
    (suppress_personal_chat_evidence, {"app": "Signal", "window_title": "SECRET"}),
])
@pytest.mark.parametrize("bad", [("SECRET",), {"SECRET"}, ["SECRET"], {"value": "SECRET"}])
def test_structural_allowlist_rejects_non_scalar_values(filter_fn, private, bad):
    safe = filter_fn(dict(private, event_id=bad, duration_seconds=bad))
    assert "event_id" not in safe
    assert "duration_seconds" not in safe
    assert "SECRET" not in str(safe)


@pytest.mark.parametrize("detail", ["compact", "rich"])
def test_hosted_projection_applies_both_exclusion_policies_before_redaction(detail):
    from gateway.plugin_redaction import project

    base = {"observed_at": "2026-12-01T10:00:00Z", "event_type": "browser_click",
            "source": "browser_extension", "app": "Chrome"}
    ordinary = dict(base, event_id="ordinary", window_title="Work ticket",
                    target_label="Open ticket")
    chat = dict(base, event_id="chat", window_title="Generic workspace",
                page_host="example.org", browser_hostname="web.whatsapp.com",
                target_label="Private message text", metadata={
                    "resource_reference": {"resource_ref": "owg:r:chatsecret"},
                })
    private = dict(base, event_id="private", window_title="Generic workspace",
                   page_title="Private window (Incognito)", target_label="Private tab text",
                   metadata={"resource_reference": {"resource_ref": "owg:r:tabsecret"}})
    raw = {"rows": (ordinary, chat, private), "next_cursor": "next"}
    original = deepcopy(raw)
    safe = project(raw, secret="synthetic-key", principal="actor", detail=detail)
    assert safe["next_cursor"] == "next"
    assert [row["event_id"] for row in safe["rows"]] == ["ordinary", "chat", "private"]
    assert safe["rows"][0]["target_label"] == "Open ticket"
    for row in safe["rows"][1:]:
        assert "window_title" not in row
        assert "target_label" not in row
        assert "resource_ref" not in row
        assert "metadata" not in row
    assert raw == original
