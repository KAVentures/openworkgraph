"""Later bare mentions of a person found in the same text get that person's token."""
import re

import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak", [
    ("Meeting with Anna Berg. Later Berg said it was fine.", "Berg"),
    ("Hej Anna! Anna, kan du kolla?", "Anna"),
    ("Call with Priya Shah. Shah will send the deck.", "Shah"),
])
def test_later_mentions_share_the_token(text, leak):
    for out in _both(text):
        tokens = re.findall(r"PERSON_[0-9A-F]{6,10}", out)
        assert leak not in out and len(tokens) == 2 and tokens[0] == tokens[1], out


def test_a_part_shared_by_two_people_stays_readable():
    for out in _both("Meeting with Anna Berg and Anna Lind. Anna said ok."):
        assert out.endswith("Anna said ok."), out


@pytest.mark.parametrize("text,kept", [
    ("Mail from Will Smith. Will you join?", "Will you join?"),
    ("Berg is a mountain.", "Berg is a mountain."),
])
def test_ambiguous_words_and_unrelated_texts_stay_readable(text, kept):
    for out in _both(text):
        assert out.endswith(kept), out


@pytest.mark.parametrize("text,kept", [
    ("Meeting with Anna Berg about https://wiki.acme.com/Berg/Plan", "https://wiki.acme.com/Berg/Plan"),
    ("Meeting with Anna Berg in /Users/shared/Berg/docs", "/Users/shared/Berg/docs"),
])
def test_links_and_paths_keep_their_segments(text, kept):
    assert redact_contextually(text).endswith(kept)


@pytest.mark.parametrize("text,leaks", [
    ("@Priya Shah can you check", ("Priya", "Shah")),
    ("@Erik Johansson and @Lars Holm", ("Erik", "Johansson", "Lars", "Holm")),
])
def test_display_name_mentions_are_one_token(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


def test_mention_before_a_capitalised_sentence_word_keeps_it():
    for out in _both("@Anna Please review"):
        assert out.endswith(" Please review"), out


@pytest.mark.parametrize("text", ["From: O'Brien, Mary", "Meeting with Mary O'Brien"])
def test_apostrophe_surnames_are_recognised(text):
    for out in _both(text):
        assert "Brien" not in out and "Mary" not in out, out


def test_apostrophe_surname_alone_stays_readable():
    for out in _both("the O'Brien case"):
        assert out == "the O'Brien case"


def test_lowercase_given_name_repeats_share_the_token():
    for out in _both("hej anna! anna, kan du kolla?"):
        tokens = re.findall(r"PERSON_[0-9A-F]{6,10}", out)
        assert "anna" not in out and len(tokens) == 2 and tokens[0] == tokens[1], out


def test_lowercase_surname_is_not_carried_over():
    for out in _both("meeting with lars berg. lars will send it, berg too"):
        assert "lars" not in out and out.endswith("berg too"), out


def test_lowercase_repeat_leaves_domains_alone():
    for out in _both("chat with priya. see priya.example.com"):
        assert out.endswith("priya.example.com"), out
