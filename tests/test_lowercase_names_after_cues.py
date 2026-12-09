import time

import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="s" * 32, principal="p").text(text)


@pytest.mark.parametrize(
    "text,name",
    [
        ("hej anna berg", "anna berg"),
        ("a meeting with anna berg", "anna berg"),
        ("meeting with anna berg", "anna berg"),
        ("lunch with erik johansson today", "erik johansson"),
        ("cc: anna berg", "anna berg"),
    ],
)
def test_lowercase_full_names_after_a_cue_are_protected(text, name):
    for out in _both(text):
        assert name not in out and "PERSON_" in out


def test_hosted_lowercase_and_capitalised_names_share_a_token():
    redactor = PublicRedactor(secret="s" * 32, principal="p")
    assert redactor.text("meeting with anna berg") == redactor.text("Meeting with Anna Berg").replace("Meeting", "meeting")


@pytest.mark.parametrize("text", ["call with sales team", "meeting with will smith", "chat with apple support"])
def test_lowercase_words_after_a_cue_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_long_text_with_many_lowercase_pairs_stays_fast():
    redact_contextually("warm up")
    started = time.monotonic()
    redact_contextually("anna berg met lars ek about the plan. " * 1500)
    assert time.monotonic() - started < 15
