"""US ITIN/EIN, Australian ABN and social insurance numbers named by their label are protected."""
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


@pytest.mark.parametrize("text,leak", [
    ("ITIN 912-70-1234", "1234"),
    ("EIN 12-3456789", "3456789"),
    ("ABN: 51 824 753 556", "753"),
    ("social insurance number 046 454 286", "454"),
    ("número de la seguridad social 28 1234567840", "1234567840"),
    ("Sozialversicherungsnummer 12 150785 M 123", "M 123"),
])
def test_labelled_tax_and_social_ids_are_protected(text, leak):
    for out in _both(text):
        assert leak not in _plain(out) and "SENSITIVE_NUMBER_" in out, out


def test_spaced_and_compact_german_insurance_numbers_share_a_token():
    spaced = redact_contextually("Sozialversicherungsnummer 12 150785 M 123").split()[-1]
    assert redact_contextually("SVNR: 12150785M123").split()[-1] == spaced


@pytest.mark.parametrize("text", ["ich habe ein 3-teiliges Set", "SSN 123-45-6789 a 5 day wait"])
def test_lowercase_german_article_and_trailing_words_stay_readable(text):
    out = redact_contextually(text)
    assert out.endswith(text.split()[-1]) and ("3-teiliges" in out or "a 5 day wait" in out)
