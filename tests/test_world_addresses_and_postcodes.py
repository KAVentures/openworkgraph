"""More street address and postcode formats, locally and hosted, without masking sizes or gates."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leaks", [
    ("Hauptstraße 5, 10115 Berlin", ["10115"]),
    ("Damrak 1, 1012 LG Amsterdam", ["1012 LG"]),
    ("Rue de Rivoli 99, 75001 Paris", ["Rivoli", "75001"]),
    ("Calle Mayor 5, 28013 Madrid", ["Mayor", "28013"]),
    ("Karl Johans gate 22, 0159 Oslo", ["Johans", "0159"]),
    ("ZIP 94105", ["94105"]),
    ("PLZ 80331", ["80331"]),
    ("Postnummer 114 51", ["114 51"]),
    ("45 Queen St W, Toronto, ON M5H 2M9", ["M5H"]),
    ("George Street, Sydney NSW 2000", ["2000"]),
    ("São Paulo - SP, 01310-200", ["01310"]),
    ("〒100-0005 東京都", ["100-0005"]),
])
def test_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in plain(out) for leak in leaks) and ("POSTCODE_" in out or "ADDRESS_" in out), out


@pytest.mark.parametrize("text", [
    "Departure gate 22", "Terminal 2 gate 22", "zip 2024 archive", "zip 3 files", "version 2.0, 2048 MB Free",
    "Meeting, 1030 AM Daily", "Rue 2 times", "Rue de la Paix", "Calle 5 a la derecha",
])
def test_lookalikes_stay_readable(text):
    assert redact_contextually(text) == text
