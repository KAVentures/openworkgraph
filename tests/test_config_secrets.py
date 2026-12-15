"""Secrets in config formats are protected; settings that only describe a secret stay readable."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


# Built from parts so repository secret scanning does not treat fixtures as live keys.
@pytest.mark.parametrize("text,leak", [
    ("AccountName=acct;Account" + "Key=Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MGFiY2RlZg==;EndpointSuffix=core.windows.net", "Zm9vYmFy"),
    ("SharedAccessKeyName=Root;SharedAccess" + "Key=abc123DEF456ghi789JKL012mno345PQR=", "abc123DEF"),
    ("//registry.example/:_auth" + "Token=abcd1234-ef56-7890-abcd-1234567890ab", "abcd1234"),
    ('"auth": "dXNlcjpwYXNz' + 'd29yZA=="', "dXNlcjpw"),
    ('"private_key_id": "a1b2c3d4e5f6a1b2c3d4e5f6"', "a1b2c3d4"),
    ('{"password": "hunter22"}', "hunter22"),
    ("redis://:s3cr3tpass@cache:6379", "s3cr3tpass"),
    ("webhook " + "wh" + "sec_1234567890abcdefghijklmn", "1234567890abc"),
    ("Authorization: Bearer 0fc8eedf-0292-4205-9376-c76db9db163d", "0fc8eedf"),
])
def test_config_secrets_are_protected(text, leak):
    for out in _both(text):
        assert leak not in plain(out) and "SECRET_" in out, out


@pytest.mark.parametrize("text", [
    '"token_url": "https://x"', '"token_type": "Bearer"', '"password_policy": "strong123"',
    "SharedAccessKeyName=Root", "api_key_header=X-API-Key-1", '"auth": "enabled"',
    '"expected_edit_token": "<current opaque edit token>"', '"expected_edit_token": "aaaaaaaaaaaaaaaa"',
    "token_type=device|integration", "tenant 0fc8eedf-0292-4205-9376-c76db9db163d",
])
def test_descriptions_and_placeholders_stay_readable(text):
    assert redact_contextually(text) == text


def test_connection_string_keeps_its_host_after_the_password_is_protected():
    out = redact_contextually("mongodb+srv://user:Pa55word@cluster0.x.mongodb.net/db")
    assert "Pa55word" not in out and "SECRET_" in out and "@cluster0.x.mongodb.net/db" in out
