"""Unicode spacing, dash, width and digit variants must not hide names, emails or numbers."""
from __future__ import annotations

import re

import pytest

from shared.core.text_variants import detect_on_plain, plain_for_detection


@pytest.mark.parametrize(("typed", "plain"), [
    ("Anna\u00a0Svensson", "Anna Svensson"),
    ("Anna\tSvensson", "Anna Svensson"),
    ("Anna   Svensson", "Anna Svensson"),
    ("An\u200bna", "Anna"),
    ("\uff21\uff4e\uff4e\uff41", "Anna"),
    ("Jo\u0308nsson", "J\u00f6nsson"),
    ("19850101\u20111234", "19850101-1234"),
    ("070\u2012123", "070-123"),
    ("4111\u00a01111\u202f1111", "4111 1111 1111"),
    ("\u0660\u0667\u0660", "070"),
    ("anna\uff20example\u3002com", "anna@example.com"),
])
def test_variants_become_plain(typed, plain):
    assert plain_for_detection(typed) == plain


@pytest.mark.parametrize("text", [
    "plain ascii title", "    indented code", "a|  aligned  |b", "2024\u20132025 plan", "9:00\u201317:00",
    "Roadmap 2024\u20132025\u20132026\u20132027", "0.001\u2013525600",
    "\u5b8c\u6210\u3002\u4e0b\u4e00\u6b65",
])
def test_ranges_indentation_and_sentence_punctuation_are_not_rewritten(text):
    # Indentation, aligned columns, en-dash ranges and CJK full stops are not
    # spacing or width variants of a name or number.
    assert detect_on_plain(text, lambda t: t) == text
    assert plain_for_detection(text).startswith(text[:2])


def test_text_with_nothing_found_keeps_its_original_spelling():
    typed = "Budget\u00a0\u00a0Q3 \uff32\uff45\uff50\uff4f\uff52\uff54"
    assert detect_on_plain(typed, lambda t: t) == typed
    assert detect_on_plain(typed, lambda t: t.replace("Report", "X")) == "Budget Q3 X"


VARIANTS = [
    ("Personnummer 19850101\u20111234 form", "PERSONNUMMER_", "19850101"),
    ("Card 4111\u00a01111\u00a01111\u00a01111 receipt", "PAYMENT_CARD_", "4111"),
    ("Card 4111\u20131111\u20131111\u20131111 receipt", "PAYMENT_CARD_", "4111"),
    ("Paid 5555\u20144444\u20143333\u20141111 yesterday", "PAYMENT_CARD_", "5555"),
    ("IBAN SE45\u00a05000\u00a00000\u00a00583\u00a09825\u00a07466 payment", "IBAN_", "5000"),
    ("SSN 123\u201145\u20116789 form", "SENSITIVE_NUMBER_", "6789"),
    ("Call 070\u2011123\u00a045\u00a067 re invoice", "PHONE_", "070"),
    ("Call \uff10\uff17\uff10-\uff11\uff12\uff13 \uff14\uff15 \uff16\uff17 re invoice", "PHONE_", "\uff10\uff17"),
    ("Mail anna.svensson\uff20example.com today", "EMAIL_", "svensson"),
    ("Mail anna.svensson\u200b@example.com today", "EMAIL_", "svensson"),
    ("Mail anna.svensson@example\u3002com today", "EMAIL_", "svensson"),
]


def without_codes(text, token):
    """Codes come from a random key, so one can happen to contain the digits looked for (PHONE_914070).

    Digits left behind right after a code make it too long, so they stay visible here."""
    return re.sub(rf"{token}(?:[0-9A-F]{{10}}|[0-9A-F]{{6}})(?![0-9A-Za-z])", token, text)


def test_a_code_that_contains_the_digits_is_not_a_leak_but_digits_beside_it_are():
    assert "070" not in without_codes("Call PHONE_914070 re invoice", "PHONE_")
    for left in ("Call PHONE_914070070 re", "Call PHONE_914A2C 070 re", "Call 070 PHONE_914A2C re"):
        assert "070" in without_codes(left, "PHONE_")


@pytest.mark.parametrize(("typed", "token", "leak"), VARIANTS)
def test_identifier_variants_are_tokenised_in_every_pipeline(typed, token, leak, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from gateway.plugin_redaction import PublicRedactor
    from server.ai_context import redact_contextually
    from shared.core.browser_title_privacy import protect_titles_at_rest

    outputs = (
        redact_contextually(typed),
        PublicRedactor(secret="x" * 32, principal="p").text(typed),
        protect_titles_at_rest({"app": "Notes", "window_title": typed})["window_title"],
    )
    for out in outputs:
        assert token in out and leak not in without_codes(out, token), (typed, out)


def test_a_variant_spelling_gets_the_same_token_as_the_plain_one(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from shared.core.browser_title_privacy import protect_titles_at_rest

    def stored(title):
        return protect_titles_at_rest({"app": "Notes", "window_title": title})["window_title"]

    assert stored("Mail anna.svensson\uff20example.com today") == stored("Mail anna.svensson@example.com today")
    assert stored("Personnummer 19850101\u20111234 form") == stored("Personnummer 19850101-1234 form")


@pytest.mark.parametrize("typed", [
    "Mail \u00e5sa.str\u00f6m@f\u00f6retag.se today",
    "Mail bj\u00f6rn.j\u00f6nsson@example.se today",
    "Mail anna.svensson@ex\u00e4mple.se today",
])
def test_international_email_addresses_are_tokenised_in_every_pipeline(typed, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from gateway.plugin_redaction import PublicRedactor
    from server.ai_context import redact_contextually
    from shared.core.browser_title_privacy import protect_titles_at_rest

    for out in (redact_contextually(typed), PublicRedactor(secret="x" * 32, principal="p").text(typed),
                protect_titles_at_rest({"app": "Notes", "window_title": typed})["window_title"]):
        assert out.startswith("Mail EMAIL_") and out.endswith(" today") and "@" not in out, (typed, out)


@pytest.mark.parametrize("text", ["employee_onboarding@1.0.0", "pkg@\u00e4.b", "see x@a.b"])
def test_version_pins_and_short_domains_are_not_addresses(text):
    from server.presentation import EMAIL_RE

    assert EMAIL_RE.search(text) is None


@pytest.mark.parametrize("typed", ["Re: John_Smith notes", "Anna_Svensson - Slack", "DM from anna_svensson"])
def test_names_joined_by_an_underscore_are_tokenised_whole(typed, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from gateway.plugin_redaction import PublicRedactor
    from server.ai_context import redact_contextually
    from shared.core.browser_title_privacy import protect_titles_at_rest

    outputs = (
        redact_contextually(typed),
        PublicRedactor(secret="x" * 32, principal="p").text(typed),
        protect_titles_at_rest({"app": "Slack", "window_title": typed})["window_title"],
    )
    for out in outputs:
        assert "PERSON_" in out, (typed, out)
        for part in ("John", "Smith", "Svensson", "svensson", "Anna", "anna"):
            assert part not in out, (typed, out)
    spaced = redact_contextually(typed.replace("_", " "))
    assert redact_contextually(typed) == spaced


@pytest.mark.parametrize("typed", ["snake_case", "Read_Me.md", "user_name = 3", "max_length", "mark_price", "Sales_Report"])
def test_code_identifiers_joined_by_an_underscore_stay_as_written(typed, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from server.ai_context import redact_contextually
    from shared.core.browser_title_privacy import protect_titles_at_rest

    assert redact_contextually(typed) == typed
    assert protect_titles_at_rest({"app": "Code", "window_title": typed})["window_title"] == typed


@pytest.mark.parametrize("typed", [
    "Chat with JohnSmith", "DM @AnnaSvensson", "Notes Anna%20Svensson draft", "Notes Anna+Svensson draft",
])
def test_names_written_together_or_url_encoded_are_tokenised(typed, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from gateway.plugin_redaction import PublicRedactor
    from server.ai_context import redact_contextually
    from shared.core.browser_title_privacy import protect_titles_at_rest

    outputs = (
        redact_contextually(typed),
        PublicRedactor(secret="x" * 32, principal="p").text(typed),
        protect_titles_at_rest({"app": "Slack", "window_title": typed})["window_title"],
    )
    for out in outputs:
        assert "PERSON_" in out, (typed, out)
        assert "Smith" not in out and "Svensson" not in out, (typed, out)


@pytest.mark.parametrize("typed", [
    "JavaScript notes", "PowerPoint - Deck", "GitHub MacBook", "YouTube PayPal", "C++ and Ctrl+Shift notes", "LeBron",
])
def test_product_names_and_plus_signs_stay_as_written(typed, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from server.ai_context import redact_contextually

    assert redact_contextually(typed) == typed


@pytest.mark.parametrize("typed", [
    "Budget notes anna svensson draft", "call with john smith re budget", "from priya patel: invoice",
    "Budget notes anna-svensson draft",
])
def test_lowercase_full_names_are_tokenised(typed, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from gateway.plugin_redaction import PublicRedactor
    from server.ai_context import redact_contextually
    from shared.core.browser_title_privacy import protect_titles_at_rest

    outputs = (
        redact_contextually(typed),
        PublicRedactor(secret="x" * 32, principal="p").text(typed),
        protect_titles_at_rest({"app": "Notes", "window_title": typed})["window_title"],
    )
    for out in outputs:
        assert "PERSON_" in out, (typed, out)
        for part in ("svensson", "smith", "patel"):
            assert part not in out, (typed, out)


@pytest.mark.parametrize("typed", [
    "emma brown and james wilson", "mark price list", "grace hopper day", "sales forecast", "grant access to will",
    "rose gold case", "paris hilton hotel", "victoria station", "fix-login-bug", "rose-gold case", "well-known issue",
])
def test_lowercase_word_pairs_stay_as_written(typed, tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from server.ai_context import redact_contextually

    assert redact_contextually(typed) == typed


def test_never_redact_names_stay_readable_in_every_spelling():
    from server.contextual_redaction import Detector, Settings

    detector = Detector(
        token=lambda kind, value: f"{kind}_X", is_learned=lambda key: False, learned_token=lambda key: None,
        settings=Settings(never_redact=("Anna Svensson",)),
    )
    text = "notes anna svensson, AnnaSvensson and anna_svensson"
    assert detector.redact(text) == text
