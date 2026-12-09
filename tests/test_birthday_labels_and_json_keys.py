"""Birthday labels in several languages and JSON/form keys protect the birth date as one token."""
import re

import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _plain(out):
    """Output with tokens removed, so a short leak check cannot hit a token's random hex."""
    return re.sub(r"\b[A-Z][A-Z_]*_[0-9A-F]{6,10}\b", "TOKEN", out)


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


FORMS = [
    "DOB: 14/03/1987",
    "Geburtstag: 14. März 1987",
    "Födelsedag: 14 mars 1987",
    '"dateOfBirth": "1987-03-14"',
    '{"date_of_birth":"14/03/1987"}',
    "birth_date: 1987-03-14",
]


@pytest.mark.parametrize("text", FORMS)
def test_birth_date_forms_are_protected(text):
    for out in _both(text):
        assert "1987" not in _plain(out) and "SENSITIVE_NUMBER_" in out, out


def test_one_birth_date_gets_one_token_across_forms():
    tokens = {re.search(r"SENSITIVE_NUMBER_[0-9A-F]{6}", redact_contextually(t)).group(0) for t in FORMS}
    assert len(tokens) == 1


def test_quoted_labelled_id_value_is_protected():
    for out in _both('"ssn": "123-45-6789"'):
        assert "6789" not in _plain(out) and out.startswith('"ssn": "SENSITIVE_NUMBER_'), out


def test_birthday_wish_stays_readable():
    for out in _both("happy birthday team"):
        assert out == "happy birthday team"
