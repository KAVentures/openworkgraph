"""Personal-name, username and phone keys in JSON and query strings are protected; config keys stay."""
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
    ('{"firstName": "Jonas", "lastName": "Berg"}', ("Jonas", "Berg")),
    ('{"full_name":"ingrid holm","address":"Storgatan 5"}', ("ingrid", "holm")),
    ("first_name=Jonas&last_name=Berg", ("Jonas", "Berg")),
    ('{"username": "jberg92"}', ("jberg92",)),
    ('"phoneNumber": "555-0132"', ("555-0132",)),
    ('{"name": "Jonas Berg", "phone": "555-0132"}', ("Berg", "555-0132")),
])
def test_personal_json_keys_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in _plain(out) for leak in leaks), out


@pytest.mark.parametrize("text", ['"client": "entra",', '"displayName": "Analysts",', '{"firstName": "required"}'])
def test_config_keys_and_placeholders_stay_readable(text):
    for out in _both(text):
        assert out == text
