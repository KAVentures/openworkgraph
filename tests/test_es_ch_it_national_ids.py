"""Unlabelled Spanish DNI/NIE, Swiss AHV and Italian codice fiscale numbers are protected when check-valid."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak", [
    ("DNI holder 12345678Z", "12345678"),
    ("NIE X1234567L renewal", "1234567"),
    ("AHV 756.1234.5678.97", "5678"),
    ("ahv 7561234567897", "7561234567897"),
    ("CF RSSMRA85T10A562S", "RSSMRA85T10A562S"),
])
def test_valid_ids_are_protected(text, leak):
    for out in _both(text):
        assert leak not in plain(out) and "SENSITIVE_NUMBER_" in out, out


def test_labelled_and_unlabelled_dni_share_a_token():
    assert redact_contextually("DNI 12345678Z").split()[-1] == redact_contextually("12345678Z")


@pytest.mark.parametrize("text", ["12345678A", "X1234567A", "RSSMRA85T10A562A", "20240106Z", "build 20240106Z"])
def test_invalid_or_date_shaped_values_stay_readable(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize("text", ["Patient 1 85 03 75 116 238 81", "NIR: 185037511623881", "N° sécu 2 90 12 2A 123 456 44"])
def test_valid_french_social_security_numbers_are_one_token(text):
    import re

    for out in (redact_contextually(text), PublicRedactor(secret="s" * 32, principal="p").text(text)):
        rest = re.sub(r"[A-Z_]+_[0-9A-F]{6,10}", "", out)
        assert "SENSITIVE_NUMBER_" in out and not re.search(r"\d|2A", rest), out
