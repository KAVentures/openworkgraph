"""Street address formats from more countries, in local and hosted cleaning."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,street", [
    ("Hauptstr. 5", "Hauptstr"),
    ("12 rue de la Paix, 75002 Paris", "rue de la Paix"),
    ("Via Roma 1, 00100 Roma", "Via Roma 1"),
    ("ul. Marszałkowska 1, 00-001 Warszawa", "Marszałkowska"),
    ("Rua Augusta 20 1100-053 Lisboa", "Augusta"),
    ("PO Box 1234, Springfield IL 62701", "Box 1234"),
    ("Leveransadress: Box 77, Solna", "Box 77"),
])
def test_addresses_are_protected(text, street):
    for out in _both(text):
        assert street not in out and "ADDRESS_" in out, out


@pytest.mark.parametrize("text", ["Via Slack 2 times", "via email 2", "Corso Python 3", "Box 3 of 10",
                                  "see str. 5 in the doc", "Plaza 2024 report", "Version 5 avenue"])
def test_ordinary_text_stays_readable(text):
    for out in _both(text):
        assert out == text
