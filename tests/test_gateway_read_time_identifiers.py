"""Hosted text cleaning re-applies the shared identifier detectors at read time."""
import os

from gateway.plugin_redaction import PublicRedactor
from token_text import plain


def _redactor(principal="org|actor"):
    return PublicRedactor(secret="k" * 32, principal=principal, owner_names=[])


def test_identifiers_stored_by_older_devices_are_masked_on_read(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "gw"))
    out = _redactor().text("IBAN SE45 5000 0000 0583 9825 7466. Born 1984-03-02. mail lena@firma.se.")
    assert "5000" not in plain(out) and "7466" not in plain(out)
    assert "1984-03-02" not in out
    assert "lena@firma.se" not in out and out.endswith(".")
    # Hosted cleaning never touches a device-local key file.
    assert not os.path.exists(tmp_path / "gw")


def test_hosted_identifier_tokens_are_principal_scoped():
    a = _redactor("org|a").text("IBAN SE45 5000 0000 0583 9825 7466")
    b = _redactor("org|b").text("IBAN SE45 5000 0000 0583 9825 7466")
    assert a.startswith("IBAN IBAN_") and a != b


def test_ordinary_text_is_unchanged():
    for text in ("Meeting at 10:30 about Q3 plan.", "Build 2024-05-01 v1.2.3 ok"):
        assert _redactor().text(text) == text


import pytest

from shared.core.sensitive_identifiers import redact_sensitive_identifiers


@pytest.mark.parametrize("text,secret", [
    ("pw: hunter2.", "hunter2"),
    ("pwd: hunter2", "hunter2"),
    ("PW=Sommar2024!", "Sommar2024!"),
    ("new pw is hunter2", "hunter2"),
    ("lösenord: abc123", "abc123"),
    ("Your password is hunter2. Thanks", "hunter2"),
])
def test_short_labelled_passwords_are_secrets(text, secret, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    out = redact_sensitive_identifiers(text)
    assert secret not in out and "SECRET_" in out


@pytest.mark.parametrize("text", [
    "The password is required.",
    "reset your password: click here",
    "pw: ok",
    "password is SECRET_ABCDEF",
])
def test_password_prose_stays_readable(text, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    assert redact_sensitive_identifiers(text) == text


def test_gateway_masks_short_password_on_read():
    assert "hunter2" not in _redactor().text("pw: hunter2.")


@pytest.mark.parametrize("text,kept", [
    ("Call +46 70 123 45 67.", "Call PHONE_"),
    ("Ring 070-123 45 67, then", ", then"),
    ("(08) 123 456 78 ok", " ok"),
])
def test_gateway_phone_tokens_keep_surrounding_punctuation(text, kept):
    out = _redactor().text(text)
    assert kept in out and "123" not in plain(out)
    assert out.endswith(text[-1]) and "(" not in out
