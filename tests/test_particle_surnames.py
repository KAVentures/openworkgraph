"""Names with surname particles and Arabic hyphenated articles become one token; place names stay."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leaks", [
    ("Cc: Pieter van der Berg", ("Pieter", "Berg")),
    ("Cc: Mohammed al-Rashid", ("Mohammed", "Rashid")),
    ("Ali el-Sayed approved the PR", ("Ali", "Sayed")),
    ("Jan van der Meer sent it", ("Jan", "Meer")),
    ("Sven van Rossum", ("Sven", "Rossum")),
    ("Pieter de Groot approved", ("Pieter", "Groot")),
])
def test_particle_names_are_one_token(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out
        assert out.count("PERSON_") == 1, out


@pytest.mark.parametrize("text", [
    "Rio de Janeiro", "Santiago de Chile", "Notre Dame de Paris", "the van der Waals force",
])
def test_place_and_science_names_stay_readable(text):
    for out in _both(text):
        assert out == text
