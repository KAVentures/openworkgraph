import re

import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


_TOKEN_RE = re.compile(r"\b[A-Z][A-Z_]*_[0-9A-F]{6,}\b")


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="s" * 32, principal="p").text(text)


@pytest.mark.parametrize(
    "text,parts",
    [
        ("Leveransadress: Box 1234, 752 37 Uppsala", ["1234", "752 37"]),
        ("Postfach 10 20 30, 10115 Berlin", ["10 20 30", "10115"]),
        ("ul. Marszałkowska 10/12, 00-590 Warszawa", ["Marszałkowska", "00-590"]),
        ("Kungsgatan 5 lgh 1102", ["Kungsgatan", "1102"]),
        ("Lägenhetsnummer: 1102", ["1102"]),
    ],
)
def test_boxes_flats_and_polish_addresses_are_protected(text, parts):
    for out in _both(text):
        visible = _TOKEN_RE.sub("", out)  # token hex can contain digits like "789"
        assert not any(part in visible for part in parts), out


@pytest.mark.parametrize("text", ["Box 3 of 10", "lgh 2 rok", "Box 1234 items, 752 left"])
def test_box_and_flat_words_without_an_address_stay_readable(text):
    for out in _both(text):
        assert out == text
