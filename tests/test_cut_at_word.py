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


def test_browser_action_labels_are_cut_at_a_word():
    import server.analytics as analytics
    label = analytics._browser_label({"event_type": "browser_click", "metadata": {
        "action": "click", "page": {"hostname": "mail.example"},
        "target": {"label": "y " * 48 + "lena.svensson@firma.se more", "role": "button"}}})
    assert "lena" not in label and "…" in label



def test_hosted_goal_context_target_labels_are_cut_at_a_word():
    import gateway.goal_context as goal
    label = "z " * 85 + "lena.svensson@firma.se more"
    event = goal._safe_event({"event_id": "e1",
                              "metadata": {"target": {"title": label}}})
    assert "lena" not in event["target_label"] and len(event["target_label"]) <= 180


def test_hosted_text_limit_never_ends_inside_a_word(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    from gateway.plugin_redaction import PublicRedactor

    text = "Meeting notes about the quarterly budget " * 3 + "with Anna Berg afterwards"
    out = PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text, max_chars=120)
    body = out.removesuffix("…[truncated]")
    assert out.endswith("…[truncated]") and len(body) <= 120
    assert text.startswith(body) and text[len(body)] == " "
