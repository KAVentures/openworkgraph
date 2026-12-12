import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="s" * 32, principal="p").text(text)


@pytest.mark.parametrize(
    "text,name",
    [
        ("Kära Elif", "Elif"),
        ("Lieber Thomas,", "Thomas"),
        ("Bonjour Camille", "Camille"),
        ("Hola Lucía,", "Lucía"),
        ("Beste Pieter,", "Pieter"),
        ("Tjena Ville!", "Ville"),
    ],
)
def test_names_after_greetings_in_other_languages_are_protected(text, name):
    for out in _both(text):
        assert name not in out and "PERSON_" in out


@pytest.mark.parametrize(
    "text",
    ["Hallo Welt", "Hola Mundo", "Hey Siri", "Liebe Grüße", "Liebe Kollegen,", "Hallo Zusammen", "Bonjour Tous", "Hey everyone"],
)
def test_group_and_test_greetings_stay_readable(text):
    for out in _both(text):
        assert out == text
