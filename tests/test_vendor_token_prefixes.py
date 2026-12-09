"""Fixed-prefix vendor tokens and Basic auth headers are secrets in local and hosted cleaning."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


# Fixtures are split so repository secret scanning does not treat them as live keys.
@pytest.mark.parametrize("text,secret", [
    ("np" + "m_abcdefghijklmnopqrstuvwxyz0123456789", "abcdefghij"),
    ("Authorization: Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpw"),
    ("gl" + "pat-abcdefghij1234567890", "abcdefghij"),
    ("S" + "G.abcdefghijklmnopqrstuv.abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG", "abcdefghijklmnop"),
    ("h" + "f_abcdefghijklmnopqrstuvwxyzABCDEFGH", "abcdefghijklmnop"),
    ("twilio S" + "K0123456789abcdef0123456789abcdef", "0123456789abcdef"),
    ("shp" + "at_0123456789abcdef0123456789abcdef", "0123456789abcdef"),
    ("sk" + "_test_4eC39HqLyjWDarjtT1zdp7dc", "4eC39HqL"),
])
def test_vendor_tokens_are_secrets(text, secret):
    for out in _both(text):
        assert secret not in out and "SECRET_" in out, out


@pytest.mark.parametrize("text", ["Basic plan pricing", "SKU12345", "npm_modules", "hf_hub_download",
                                  "Authorization: Basic", "sk_test_mode"])
def test_lookalikes_stay_readable(text):
    for out in _both(text):
        assert out == text
