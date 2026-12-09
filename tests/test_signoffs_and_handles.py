"""Sign-offs, signature lines and account handles after person cues."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,name", [
    ("Lunch w/ Siobhan", "Siobhan"),
    ("Re: offer letter for Tuomas Virtanen", "Tuomas"),
    ("Assignee: dmitri.ivanov", "dmitri"),
    ("Owner = priya.k", "priya"),
    ("PR by olle-svensson", "olle"),
    ("Mvh, Lotta", "Lotta"),
    ("— Johanna", "Johanna"),
    ("Thanks,\nErik", "Erik"),
])
def test_names_are_protected(text, name):
    for out in _both(text):
        assert name not in out and "PERSON_" in out, out


def test_sign_off_word_is_kept_when_a_name_follows_on_the_next_line():
    for out in _both("Best,\nRose"):
        assert out.startswith("Best,\n") and "Rose" not in out, out


@pytest.mark.parametrize("text", [
    "from main.py import x", "by user-agent", "to do-list", "w/ Docker", "Best practices",
    "Regards, Acme team", "- Summary", "— Notes", "Cheers mate", "cc: build-bot",
    "owner: team.platform", "by rose.garden",
])
def test_ordinary_text_stays_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text", ['"<current-owner-token-a>"', "owner-token-b", "cc-ken-a"])
def test_cue_words_inside_identifiers_are_not_cues(text):
    for out in _both(text):
        assert out == text
