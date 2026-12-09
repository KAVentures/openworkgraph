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


def test_long_text_with_links_and_names_stays_fast():
    redact_contextually("warm up")
    started = time.monotonic()
    out = redact_contextually("Hej Anna, see https://x.com/a?b=1 and BG 5050-1055. " * 1500)
    assert time.monotonic() - started < 20
    assert "Anna" not in out and "5050-1055" not in out


def test_blocked_range_lookup_matches_a_plain_scan():
    import random

    from server.contextual_redaction import _starts_in_ranges

    rng = random.Random(7)
    for _ in range(500):
        ranges = [(a, a + rng.randint(0, 15)) for a in (rng.randint(0, 80) for _ in range(rng.randint(0, 6)))]
        starts = [rng.randint(0, 100) for _ in range(20)]
        assert _starts_in_ranges(starts, ranges) == [any(a <= p < b for a, b in ranges) for p in starts]


@pytest.mark.parametrize(
    "text,surname",
    [("1:1 with Ian McDonald", "McDonald"), ("Call with Lars Ericsson", "Ericsson"), ("Meeting with Anna Ford", "Ford")],
)
def test_company_surnames_after_a_given_name_are_protected(text, surname):
    for out in _both(text):
        assert surname not in out


@pytest.mark.parametrize("text", ["Lunch at McDonald's", "Ericsson Q3 report"])
def test_company_names_alone_stay_readable_locally(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize(
    "text,name",
    [
        ("Slack | DM with priya | Acme", "priya"),
        ("Chat with priya", "priya"),
        ("hej anna", "anna"),
        ("Messenger - Farmor Gunnel", "Gunnel"),
        ("call with anna about the plan", "anna"),
        ("möte med erik idag", "erik"),
    ],
)
def test_single_names_after_cues_and_family_words_are_protected(text, name):
    for out in _both(text):
        assert name not in out and "PERSON_" in out


@pytest.mark.parametrize("text", ["chat with support", "meeting with will", "email from marketing", "Mamma", "Farmor ringde", "chat with support about billing", "meeting with will today"])
def test_single_words_after_cues_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_cue_words_inside_longer_words_are_not_cues():
    # "ring" (Swedish: call) at the end of "clearing" is not a person cue.
    text = "Swedish clearing numbers and an account"
    assert redact_contextually(text) == text


@pytest.mark.parametrize("text", ["Git commit SHA for Git sources", "chat with git", "call with md", "hej don"])
def test_list_artifacts_stay_readable_as_words(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize("text,name", [("Don Draper called", "Draper"), ("Meeting with Al Pacino", "Pacino")])
def test_list_artifacts_still_count_beside_a_surname(text, name):
    assert name not in redact_contextually(text)


@pytest.mark.parametrize(
    "text,kept",
    [
        ("hej anna can you check", " can you check"),
        ("hi sara do you have time", " do you have time"),
        ("call with lars back later", " back later"),
        ("meeting with anna page 2", " page 2"),
    ],
)
def test_common_words_after_a_lowercase_name_stay_readable(text, kept):
    name = text.split()[2] if text.startswith(("call", "meeting")) else text.split()[1]
    for out in _both(text):
        assert out.endswith(kept) and name not in out and "PERSON_" in out


@pytest.mark.parametrize("text,names", [
    ("Cc: anna", ("anna",)),
    ("Patient: maria", ("maria",)),
    ("Cc: anna, lars, priya", ("anna", "lars", "priya")),
    ("Cc: anna, lars och priya", ("anna", "lars", "priya")),
    ("To: Karin Lindqvist, erik", ("Karin", "erik")),
])
def test_labelled_lowercase_names_and_list_items_are_masked(text, names):
    for out in _both(text):
        assert not any(name in out for name in names), out


@pytest.mark.parametrize("text,kept", [
    ("Cc: anna and the team", "and the team"),
    ("Contact: anna, then call support", "then call support"),
    ("Owner: platform", "platform"),
])
def test_lowercase_list_rule_keeps_ordinary_words(text, kept):
    for out in _both(text):
        assert out.endswith(kept), out


@pytest.mark.parametrize("text,names", [
    ("Last edited by mohammed 5 min ago", ("mohammed",)),
    ("Shared by anna berg", ("anna", "berg")),
    ("Seen by Lars, Priya and 3 others", ("Lars", "Priya")),
])
def test_names_after_by_cues_and_in_seen_by_lists(text, names):
    for out in _both(text):
        assert not any(name in out for name in names), out


@pytest.mark.parametrize("text", ["created by design", "approved by legal"])
def test_by_cue_keeps_ordinary_words(text):
    for out in _both(text):
        assert out == text
