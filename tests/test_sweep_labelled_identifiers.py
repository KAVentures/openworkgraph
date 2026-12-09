"""Labelled identifiers and name cues found by a hosted-vs-local leak sweep."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _hosted(text):
    return PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,secret,kind", [
    ("Med. record no. 4455-221", "4455", "PATIENT_ID_"),
    ("Medical record no. 4455-221.", "4455", "PATIENT_ID_"),
    ("Journalnummer: 2024-88123", "88123", "_ID_"),
    ("Reg nr: ABC12D", "ABC12D", "SENSITIVE_NUMBER_"),
    ("phone: 555-0132", "0132", "PHONE_"),
    ("Tel 123 45 67.", "45 67", "PHONE_"),
    ("PIN 4821", "4821", "SECRET_"),
    ("Wi-Fi password Sommar2024", "Sommar2024", "SECRET_"),
    ("Ping Björn about it", "Björn", "PERSON_"),
    ("Tack, /Anders", "Anders", "PERSON_"),
    ("Hälsningar\n/Karin\nAcme", "Karin", "PERSON_"),
])
def test_local_and_hosted_mask(text, secret, kind):
    for out in (redact_contextually(text), _hosted(text)):
        assert secret not in out and kind in out, out


@pytest.mark.parametrize("text", [
    "Medical record review today", "patient-id abcd", "Reg nr updated", "phone 2024 roadmap",
    "Phone: 2024-12-09", "phone call 10.30 tomorrow", "Pin 2024 roadmap", "PIN code reset",
    "wifi password reset", "Ask Jeeves", "Tell Apple support", "Ask Questions", "/Anders said",
    "scope_ref TEXT COLLATE NOCASE changes", "PING Björn",
])
def test_ordinary_text_stays_readable(text):
    assert redact_contextually(text) == text
    assert _hosted(text) == text
