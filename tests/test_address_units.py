"""Flat, floor and stairwell parts join the street address, so the postcode after them is protected."""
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


@pytest.mark.parametrize("text,leaks", [
    ("Dirección: Calle Mayor 5, 3º B, 28013 Madrid", ("3º", "28013")),
    ("Osoite: Mannerheimintie 5 A 7, 00100 Helsinki", ("A 7", "00100")),
    ("Adres: Keizersgracht 123-H, 1015 CJ Amsterdam", ("-H", "1015")),
    ("Address: Flat 2, 14 Baker Street, London NW1 6XE", ("Flat 2", "Baker")),
    ("123 Main Street Apt 4B, Springfield, IL 62704", ("4B", "62704")),
    ("Storgatan 5 B 2 tr, 114 51 Stockholm", ("2 tr", "114 51")),
])
def test_unit_parts_join_the_address(text, leaks):
    for out in _both(text):
        assert not any(leak in _plain(out) for leak in leaks), out
        assert out.count("ADDRESS_") == 1, out


def test_street_name_without_a_house_number_stays_readable():
    assert redact_contextually("Baker Street 14 A new office") == "Baker Street 14 A new office"


def test_many_addresses_in_long_text_stay_linear():
    # The ticket-number check before each address used to rescan the whole
    # prefix (17 s per 100 KB); it now looks only at the words just before.
    import time

    from shared.core.sensitive_identifiers import redact_sensitive_identifiers

    text = "Calle Mayor 5, 3º B, 28013 Madrid; Storgatan 5 B 2 tr, 114 51 Stockholm. " * 1500
    started = time.perf_counter()
    out = redact_sensitive_identifiers(text)
    assert time.perf_counter() - started < 8
    assert "Storgatan" not in out and "PR 1800 Main Street" in redact_sensitive_identifiers("x " * 100 + "PR 1800 Main Street")
