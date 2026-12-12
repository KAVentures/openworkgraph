import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


def _hosted(text):
    return PublicRedactor(secret="s" * 32, principal="p").text(text)


@pytest.mark.parametrize("text", ["+46 8 123 456", "+46 8 12 34 56", "Fax +46 8 123 456"])
def test_short_number_with_a_country_code_is_protected_in_hosted_output(text):
    out = _hosted(text)
    assert "123" not in plain(out) and "PHONE_" in out


def test_labelled_fax_number_is_protected_locally():
    out = redact_contextually("Fax: 08-123 456")
    assert "123 456" not in out and out.startswith("Fax: PHONE_")


@pytest.mark.parametrize("text", ["balance +1 234 567 kr", "Score +12 345 678", "+1 2025", "Up +3.5% to 1234"])
def test_short_signed_amounts_stay_readable_in_hosted_output(text):
    assert _hosted(text) == text


@pytest.mark.parametrize(
    "text",
    ["balance +1 234 567 kr", "Saldo +12 345 678 SEK", "Diff +1 234 567", "Revenue +2 500 000 USD"],
)
def test_signed_amounts_are_not_local_phone_numbers(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize("text", ["+1 415 555 0123", "+1 (415) 555-0123", "+46 8 123 456", "+33 612 345 678"])
def test_international_numbers_are_still_local_phone_numbers(text):
    assert redact_contextually(text).startswith("PHONE_")
