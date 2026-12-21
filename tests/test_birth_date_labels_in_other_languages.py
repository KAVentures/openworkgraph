import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="s" * 32, principal="p").text(text)


@pytest.mark.parametrize(
    "text,date",
    [
        ("Född: 1985-03-14", "1985-03-14"),
        ("Date de naissance : 14/03/1985", "14/03/1985"),
        ("Née le 14/03/1985", "14/03/1985"),
        ("Fecha de nacimiento: 14/03/1985", "14/03/1985"),
        ("Geboortedatum: 14-03-1985", "14-03-1985"),
        ("Geboren am 14.03.1985", "14.03.1985"),
        ("Syntymäaika 14.3.1985", "14.3.1985"),
        ("Data di nascita: 14/03/1985", "14/03/1985"),
        ("born on March 14th, 1985", "1985"),
    ],
)
def test_birth_dates_after_labels_in_other_languages_are_protected(text, date):
    for out in _both(text):
        assert date not in out and "SENSITIVE_NUMBER_" in out


@pytest.mark.parametrize("text", ["Född i Göteborg", "Born in 1985"])
def test_birth_words_without_a_date_stay_readable(text):
    for out in _both(text):
        assert out == text
