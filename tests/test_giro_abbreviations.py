import re

import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


_TOKEN_RE = re.compile(r"\b[A-Z][A-Z_]*_[0-9A-F]{6,}\b")


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="s" * 32, principal="p").text(text)


@pytest.mark.parametrize(
    "text,number",
    [("Betala till BG 5050-1055", "5050-1055"), ("PG 90 20 03-0", "90 20 03-0"), ("PG: 1234-5", "1234-5")],
)
def test_giro_abbreviations_protect_the_number(text, number):
    for out in _both(text):
        assert number not in out and "BANK_ACCOUNT_" in out


def test_bg_and_bankgiro_share_a_token():
    assert redact_contextually("BG 5050-1055").split()[-1] == redact_contextually("Bankgiro 5050-1055").split()[-1]


@pytest.mark.parametrize("text", ["BG 2024", "PG-13 movie", "bg 5050-1055 lowercase"])
def test_other_bg_and_pg_text_stays_readable(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize(
    "text,parts",
    [
        ("Kontonummer 8327-9, 123 456 789-0", ["8327", "123 456", "789"]),
        ("Kontonr 3300 12 34 56", ["3300", "12 34 56"]),
        ("Konto: 6000 123 456 789", ["6000", "123 456"]),
    ],
)
def test_swedish_clearing_and_account_numbers_are_protected_whole(text, parts):
    for out in _both(text):
        visible = _TOKEN_RE.sub("", out)  # token hex can contain digits like "789"
        assert not any(part in visible for part in parts), out


@pytest.mark.parametrize("text", ["Konto 2024 budget", "Konto: 1234", "Konto 3 av 5"])
def test_short_konto_values_stay_readable(text):
    assert redact_contextually(text) == text
