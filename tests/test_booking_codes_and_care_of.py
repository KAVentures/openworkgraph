"""Booking codes, colon-less account numbers, user= names and c/o names are protected locally and hosted."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak,kind", [
    ("Flight SK1415 booking ref ABC12X for", "ABC12X", "SECRET_"),
    ("Confirmation code: QX7Z2M", "QX7Z2M", "SECRET_"),
    ("Seat 14C, gate B22, PNR K9XQ3L", "K9XQ3L", "SECRET_"),
    ("Booking reference: KXQTLM", "KXQTLM", "SECRET_"),
    ("Bokningsnummer 4711-22", "4711-22", "SECRET_"),
    ("Confirmation number: 123456789", "123456789", "SECRET_"),
    ("Account 1234-5678901 Swedbank", "5678901", "ACCOUNT_ID_"),
    ("account 12345678 closed", "12345678", "ACCOUNT_ID_"),
    ("user=k.andersson", "andersson", "USER_"),
    ("c/o Johansson", "Johansson", "PERSON_"),
    ("Attn: Mira Okafor", "Okafor", "PERSON_"),
    ("care of Erik Nyström", "Nyström", "PERSON_"),
])
def test_protected(text, leak, kind):
    for out in _both(text):
        assert leak not in plain(out) and kind in out, out


@pytest.mark.parametrize("text", [
    "Booking reference: required", "booking code is missing", "Confirmation # pending", "PNR lookup page",
    "PNR STATUS", "Booking reference: PENDING", "account 2024", "Konto 3", "account 1.5 million",
    "CARE OF THE PLANT", "take care of Ops",
])
def test_lookalikes_stay_readable(text):
    for out in _both(text):
        assert out == text
