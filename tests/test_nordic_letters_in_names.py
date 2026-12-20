import pytest

from server.ai_context import redact_contextually


@pytest.mark.parametrize("text", ["Lön: 54 000 kr", "Lønn: 54 000 kr", "Bö: ok", "En bjørn i skogen", "Bjørnen sov"])
def test_nordic_words_are_not_folded_into_names(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize(
    "text,name",
    [
        ("Søren: ok", "Søren"),
        ("Øystein Sørensen ringte", "Sørensen"),
        ("Mvh Torbjørn", "Torbjørn"),
        ("Hilsen Bjørn", "Bjørn"),
        ("Bjørn: ok", "Bjørn"),
        ("Bjørn Larsen skrev", "Larsen"),
        ("Mårta: ok", "Mårta"),
        ("Göran Persson ringde", "Göran"),
        ("María García said", "García"),
        ("Jörg Müller wrote", "Müller"),
    ],
)
def test_names_with_nordic_letters_and_accents_are_protected(text, name):
    out = redact_contextually(text)
    assert name not in out and "PERSON_" in out
