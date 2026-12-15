"""Names in presence lines are protected; bots that comment or reply are not people."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak,kept", [
    ("Femi Adeyemi joined the meeting", "Adeyemi", "joined the meeting"),
    ("Ngozi left the channel", "Ngozi", "left the channel"),
    ("Today Anna Berg joined", "Berg", "Today "),
    ("Anna Berg reagerade på ditt meddelande", "Berg", "reagerade"),
    ("Talbot commented", "Talbot", "commented"),
])
def test_presence_names_are_protected(text, leak, kept):
    for out in _both(text):
        assert leak not in out and "PERSON_" in out and kept in out, out


@pytest.mark.parametrize("text", [
    "Sales Team joined", "Mark left early", "Grace joined", "Release Notes shared a link",
    "Code Review commented", "Monday Standup accepted",
    "GitHub Actions commented", "Dependabot commented", "Build Bot replied", "Renovate commented",
])
def test_vocabulary_and_bots_stay_readable(text):
    for out in _both(text):
        assert out == text
