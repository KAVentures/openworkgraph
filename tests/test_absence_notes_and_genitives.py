"""Absence notes, genitive -s names and w/ cues are protected; ordinary words stay readable."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak,kept", [
    ("Anna (OOO)", "Anna", "(OOO)"),
    ("Lars Holm (PTO)", "Holm", "(PTO)"),
    ("Annas födelsedag", "Anna", "födelsedag"),
    ("Saras Geburtstag", "Sara", "Geburtstag"),
    ("Sync w/ priya", "priya", "Sync w/"),
])
def test_names_are_protected(text, leak, kept):
    for out in _both(text):
        assert leak not in out and kept in out and "PERSON_" in out, out


def test_genitive_uses_the_same_token_as_the_name():
    out = redact_contextually("Meeting with Anna. Annas födelsedag")
    tokens = [w.strip(".") for w in out.split() if w.startswith("PERSON_")]
    assert len(tokens) == 2 and tokens[0] == tokens[1], out


@pytest.mark.parametrize("text", ["Docs (OOO)", "News today", "Others said"])
def test_plain_words_and_s_names_are_not_genitives(text):
    for out in _both(text):
        assert out == text
