"""An area code with an unbroken subscriber number is a phone; URL path digits are not."""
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


@pytest.mark.parametrize("text,leak", [("030 12345678", "12345678"), ("Tel. 089/1234567", "1234567")])
def test_area_code_phones_are_tokenized(text, leak):
    for out in _both(text):
        assert leak not in _plain(out) and "PHONE_" in out, out


@pytest.mark.parametrize("text", ["path /api/012/3456789/x", "version 01 2024"])
def test_path_digits_and_short_numbers_stay_readable(text):
    for out in _both(text):
        assert out == text
