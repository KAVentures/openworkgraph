"""Shortening captured text never splits an identifier into an undetectable fragment."""
from shared.work_text_context import cut_at_word


def test_short_text_is_unchanged():
    assert cut_at_word("short text", 50) == "short text"


def test_partial_trailing_word_is_dropped():
    text = "pay to IBAN SE4550000000058398257466 today"
    out = cut_at_word(text, 25)
    assert out == "pay to IBAN" and "SE45" not in out


def test_cut_on_a_space_keeps_the_whole_word():
    assert cut_at_word("alpha beta gamma", 10) == "alpha beta"


def test_single_long_token_is_dropped_entirely():
    assert cut_at_word("lena.svensson@firma.se", 10) == ""


def test_newlines_count_as_word_boundaries():
    assert cut_at_word("notes\nlena.svensson@firma.se", 15) == "notes"


def test_time_allocation_titles_are_cut_at_a_word():
    import server.analytics as analytics
    label = analytics._workflow_label({"app": "Google Chrome", "window_title": "x " * 37 + "lena.svensson@firma.se more"})
    assert "lena" not in label and label.endswith("…")
