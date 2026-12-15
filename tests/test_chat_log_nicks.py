"""Chat-log speakers in angle brackets are tokenized; HTML tags and ambiguous nicks stay readable."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,nick", [
    ("[10:42] <erik> deploy done", "erik"),
    ("<lars_h> ok", "lars_h"),
    ("[09:01] <holm> hi", "holm"),
])
def test_chat_speakers_are_tokenized(text, nick):
    for out in _both(text):
        assert nick not in out and "<PERSON_" in out, out


@pytest.mark.parametrize("text", ["<main> content", "<mark> text", "[10:42] <will> ping", "<holm> hi", "<bot> build passed"])
def test_html_tags_and_unclear_nicks_stay_readable(text):
    for out in _both(text):
        assert out == text
