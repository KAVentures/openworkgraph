"""Already-excluded observations must not disclose residual legacy content."""
from copy import deepcopy

import pytest

from shared.core.personal_chat_privacy import suppress_personal_chat_evidence
from shared.core.private_browsing import (
    browser_or_explicit_exclusion_reason,
    suppress_private_browsing,
)


def _project(value):
    return suppress_private_browsing(suppress_personal_chat_evidence(value))


@pytest.mark.parametrize("identity,reason", [
    ({"app": "Excluded", "event_type": "browser_click"}, "previously_excluded"),
    ({"app": "Excluded", "source": "browser_extension"}, "previously_excluded"),
    ({"app": "Excluded", "metadata": {"source": "browser_extension"}}, "previously_excluded"),
    ({"surface": "Excluded", "metadata": {"event_type": "browser_click"}}, "previously_excluded"),
    ({"app": "Excluded", "metadata": {"excluded": True, "excluded_by": "private_browser_window"}}, "private_browser_window"),
    ({"app": "Excluded", "metadata": {"excluded": True, "excluded_by": "personal_chat_default"}}, "personal_chat_default"),
    ({"app": "Excluded", "event_type": "browser_click", "metadata": {
        "excluded": True, "excluded_by": "never_record_list"}}, "never_record_list"),
    ({"app": "Excluded", "excluded": True, "excluded_by": "private_browser_window"}, "private_browser_window"),
])
def test_legacy_excluded_marker_is_a_disclosure_boundary(identity, reason):
    raw = {"event_id": "hidden", "id": 4, "duration_seconds": 12,
           "window_title": "SYNTHETIC_SECRET", "screenshot_path": "/SYNTHETIC_SECRET",
           "target_label": "SYNTHETIC_SECRET", "resource_locator": "SYNTHETIC_SECRET",
           **deepcopy(identity)}
    raw.setdefault("metadata", {})["target"] = {"label": "SYNTHETIC_SECRET"}
    original = deepcopy(raw)
    ordinary = {"event_id": "work", "app": "Editor", "window_title": "Work ticket"}
    result = _project({"rows": (raw, ordinary), "next_cursor": "cursor"})
    safe = result["rows"][0]
    assert browser_or_explicit_exclusion_reason(raw) == reason
    assert safe["metadata"] == {"excluded": True, "excluded_by": reason}
    assert safe["app"] == "Excluded"
    assert safe["event_id"] == "hidden" and safe["id"] == 4
    assert safe["duration_seconds"] == 12
    assert safe["screenshot_path"] is None
    assert "SYNTHETIC_SECRET" not in repr(result)
    assert result["rows"][1] == ordinary
    assert result["next_cursor"] == "cursor"
    assert raw == original
    assert _project(result) == result


@pytest.mark.parametrize("duration", [4, 0, 0.25, -1, True, "SYNTHETIC_SECRET", float("inf")])
def test_context_projection_keeps_only_valid_numeric_timing(duration):
    raw = {"surface": "Excluded", "event_id": "hidden", "id": 4,
           "context_text": "SYNTHETIC_SECRET", "action": "SYNTHETIC_SECRET",
           "metadata": {"event_type": "browser_click", "duration_seconds": duration,
                        "extra": "SYNTHETIC_SECRET"}}
    safe = _project(raw)
    assert safe["surface"] == "Excluded" and safe["id"] == 4
    assert safe["context_text"] == safe["action"] == ""
    if type(duration) in (int, float) and 0 <= duration < float("inf"):
        assert safe["metadata"]["duration_seconds"] == duration
    else:
        assert "duration_seconds" not in safe["metadata"]
    assert "SYNTHETIC_SECRET" not in repr(safe)
    assert _project(safe) == safe


@pytest.mark.parametrize("raw", [
    {"app": "Signal.exe", "window_title": "SYNTHETIC_SECRET", "event_type": "browser_click"},
    {"app": "Excluded", "window_title": "SYNTHETIC_SECRET", "event_type": "browser_click",
     "excluded": True, "excluded_by": "personal_chat_default", "extra": "SYNTHETIC_SECRET"},
])
def test_personal_chat_projection_retains_legacy_shape_and_reason(raw):
    safe = _project(dict(raw, event_id="hidden", duration_seconds=5))
    assert safe == {"app": "Excluded", "window_title": "", "event_type": "browser_click",
                    "event_id": "hidden", "duration_seconds": 5,
                    "excluded": True, "excluded_by": "personal_chat_default"}
    assert _project(safe) == safe
    assert suppress_private_browsing(dict(safe, extra="SYNTHETIC_SECRET")) == safe


@pytest.mark.parametrize("raw", [
    {"app": "Excluded", "event_type": "focus_span", "metadata": {
        "excluded": True, "excluded_by": "never_record_list", "time": 10}},
    {"app": "Editor", "event_type": "focus_span", "excluded": True,
     "excluded_by": "personal_chat_default", "window_title": "Work"},
    {"app": "Excluded tools", "event_type": "browser_click", "metadata": {"target": {"label": "Work"}}},
    {"surface": "Excluded", "metadata": {"event_type": "focus_span", "time": 10}},
])
def test_ordinary_or_generic_desktop_exclusion_remains_unchanged(raw):
    assert _project(raw) == raw
