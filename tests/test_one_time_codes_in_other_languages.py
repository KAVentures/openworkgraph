import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


@pytest.mark.parametrize(
    "text",
    [
        "Använd koden 482913 för att logga in",
        "Din engångskod är 482913",
        "Ihr Bestätigungscode lautet 482913",
        "Ihr Code ist: 482913",
        "Votre code de vérification : 482913",
        "Tu código es 482913",
        "Uw verificatiecode is 482913",
        "TAN: 482913",
    ],
)
def test_one_time_codes_are_protected_in_other_languages(text):
    hosted = PublicRedactor(secret="s" * 32, principal="p").text
    for out in (redact_contextually(text), hosted(text)):
        assert "482913" not in plain(out) and "SECRET_" in out


@pytest.mark.parametrize(
    "text",
    ["Koden 2024 är ny", "Koden för version 2 är klar", "Den nya koden är klar", "Code de la route 2024"],
)
def test_code_words_without_a_code_stay_readable(text):
    assert redact_contextually(text) == text
