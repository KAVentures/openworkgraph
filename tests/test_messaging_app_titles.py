"""Conversation partners in messaging and social app window titles."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leaks,kept", [
    ("Chat | Ylvi Brennecke | Microsoft Teams", ("Ylvi", "Brennecke"), "| Microsoft Teams"),
    ("WhatsApp - Quirin Habermehl", ("Quirin", "Habermehl"), "WhatsApp - "),
    ("(3) Ylvi Brennecke | LinkedIn", ("Ylvi", "Brennecke"), "(3) "),
    ("Signal - Ottilie Brandauer", ("Ottilie", "Brandauer"), "Signal - "),
    ("Messenger | Ottilie Brandauer", ("Ottilie", "Brandauer"), "Messenger | "),
    ("DM with Ottilie Brandauer — Discord", ("Ottilie", "Brandauer"), "— Discord"),
    ("Quirin Habermehl (Guest) | Microsoft Teams", ("Quirin", "Habermehl"), "(Guest)"),
])
def test_conversation_partner_is_protected(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and kept in out, out


@pytest.mark.parametrize("text", [
    "Brand Refresh | Microsoft Teams", "Ocean Breeze | Slack", "Product Design | Microsoft Teams",
    "Help Center - Slack", "Office Hours - Slack", "Activity | Microsoft Teams", "Family Group - WhatsApp",
])
def test_channels_and_teams_stay_readable(text):
    for out in _both(text):
        assert out == text
