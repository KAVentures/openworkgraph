"""Participant lists with a count or the viewer, and paired given names, are protected."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


def test_counted_attendee_list_keeps_the_viewer():
    for out in _both("Attendees (4): Anna, Lars, Priya, You"):
        assert not any(n in out for n in ("Anna", "Lars", "Priya")) and out.endswith(", You"), out


@pytest.mark.parametrize("text", ["Anna x Lars sync", "Anna <> Lars"])
def test_paired_given_names_are_tokenized(text):
    for out in _both(text):
        assert "Anna" not in out and "Lars" not in out and out.count("PERSON_") == 2, out


@pytest.mark.parametrize("text", ["Design x Engineering sync", "Mark x Will"])
def test_paired_teams_and_ambiguous_names_stay_readable(text):
    for out in _both(text):
        assert out == text
