"""Name fields, student/applicant labels and customer numbers, without masking UI names."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak,kind", [
    ("Name: Wanjiru Kamau", "Kamau", "PERSON_"),
    ("Name: Anna", "Anna", "PERSON_"),
    ("Nombre: Lucía Fernández", "Fernández", "PERSON_"),
    ("Student: Liang Chen", "Chen", "PERSON_"),
    ("Applicant: Rana Saleh", "Saleh", "PERSON_"),
    ("Kundnummer 4471203", "4471203", "ACCOUNT_ID_"),
    ("Customer number: 99812345", "99812345", "ACCOUNT_ID_"),
    ("Medlemsnummer 551234", "551234", "ACCOUNT_ID_"),
])
def test_protected(text, leak, kind):
    for out in _both(text):
        assert leak not in plain(out) and kind in out, out


@pytest.mark.parametrize("text", [
    "Name: Main Branch", "Name: Feature Flags", "Name: Rose Garden", "Name: Jordan Release", "Name: Paris Office",
    "Name: Victoria Line", "Name: Wells Fargo", "Name: Grant Proposal", "Name: Project Alpha",
    "Ordernummer 123456", "customer number required", "member number: n/a",
])
def test_ui_values_stay_readable(text):
    assert redact_contextually(text) == text
