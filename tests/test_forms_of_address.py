"""Stacked titles, French M. and lower-case Nordic forms of address protect the surname."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,title,leak", [
    ("Termin mit Frau Dr. Schmidt-Weber", "Frau Dr. PERSON_", "Schmidt"),
    ("Mrs Prof. Lind", "Mrs Prof. PERSON_", "Lind"),
    ("Rendez-vous avec M. Dupont", "M. PERSON_", "Dupont"),
    ("Møde med fru Nielsen", "fru PERSON_", "Nielsen"),
    ("möte med herr Andersson", "herr PERSON_", "Andersson"),
    ("hr. Hansen ringede", "hr. PERSON_", "Hansen"),
])
def test_surname_after_form_of_address_is_protected(text, title, leak):
    for out in _both(text):
        assert leak not in out and title in out, out


@pytest.mark.parametrize("text", ["Size M Blue shirt", "Plan M. Budget review", "the hr team"])
def test_letters_and_words_that_look_like_titles_stay_readable(text):
    for out in _both(text):
        assert out == text
