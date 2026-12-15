import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="s" * 32, principal="p").text(text)


@pytest.mark.parametrize(
    "text,names",
    [
        ("Attendees: Oskar, Lars, Priya", ["Oskar", "Lars", "Priya"]),
        ("cc: Fatima, Lars, Mei", ["Fatima", "Lars", "Mei"]),
        ("Deltagare: Anna Berg, Olle och Kim", ["Anna", "Berg", "Olle", "Kim"]),
        ("Attendees: Oskar, Lars, Priya\nAgenda: Q3 planning", ["Oskar", "Lars", "Priya"]),
    ],
)
def test_names_in_a_participant_list_are_protected(text, names):
    for out in _both(text):
        assert not any(name in out for name in names), out


@pytest.mark.parametrize(
    "text",
    [
        "Attendees: see the calendar invite",
        "Members: Engineering, Design",
        "Attendees: Engineering, Design",
        "Guests: Sales Team and Marketing",
        "Participants: 12",
    ],
)
def test_lists_of_teams_and_prose_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_agenda_after_a_participant_list_stays_readable():
    for out in _both("Attendees: Oskar, Lars\nAgenda: Q3 planning"):
        assert out.endswith("\nAgenda: Q3 planning")
