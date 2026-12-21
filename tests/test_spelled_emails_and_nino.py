"""Spelled-out email addresses and spaced UK National Insurance numbers."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,secret,kind", [
    ("lena at firma dot se", "firma", "EMAIL_"),
    ("mail lena.svensson at firma dot co dot uk now", "svensson", "EMAIL_"),
    ("j.doe at acme dot io", "acme", "EMAIL_"),
    ("NI number QQ 12 34 56 C", "12 34", "SENSITIVE_NUMBER_"),
    ("NI number: QQ123456C", "123456", "SENSITIVE_NUMBER_"),
    ("AB 12 34 56 C", "12 34", "SENSITIVE_NUMBER_"),
])
def test_protected(text, secret, kind):
    for out in _both(text):
        assert secret not in out and kind in out, out


@pytest.mark.parametrize("text", ["meet at noon dot com", "we are at Acme dot com", "find us at acme dot com",
                                  "look at home dot matrix", "QQ 12 34 56 C"])
def test_ordinary_text_stays_readable(text):
    for out in _both(text):
        assert out == text
