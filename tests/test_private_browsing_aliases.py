"""Explicit private-window markers must survive projection alias precedence."""
from copy import deepcopy

import pytest

from shared.core.private_browsing import suppress_private_browsing


TITLE_FIELDS = ("window_title", "page_title", "context_title", "resource_title", "display_hint")
APP_FIELDS = ("app", "container_app", "app_or_surface", "surface", "work_surface")


@pytest.mark.parametrize("title_field", TITLE_FIELDS)
@pytest.mark.parametrize("app_field", APP_FIELDS)
def test_private_marker_cannot_be_shadowed_by_other_aliases(title_field, app_field):
    row = {field: "Generic work context" for field in TITLE_FIELDS}
    row.update({field: "Workspace" for field in APP_FIELDS})
    row.update(event_id="e1", duration_seconds=42, target_label="secret target",
               metadata={"page": {"title": "secret page"}},
               future_field={"content": "secret content"})
    row[title_field] = "Secret window (Incognito)"
    row[app_field] = "Google Chrome"
    original = deepcopy(row)

    safe = suppress_private_browsing(row)

    assert safe["event_id"] == "e1"
    assert safe["duration_seconds"] == 42
    assert safe["metadata"] == {"excluded": True, "excluded_by": "private_browser_window"}
    assert all(safe[field] == "" for field in TITLE_FIELDS)
    assert all(safe[field] == "Excluded" for field in APP_FIELDS)
    assert "secret" not in str(safe).lower()
    assert "future_field" not in safe
    assert row == original
    assert suppress_private_browsing(safe) == safe


@pytest.mark.parametrize("title_field", TITLE_FIELDS)
def test_browser_name_in_marked_title_does_not_require_application_alias(title_field):
    row = {field: "Generic context" for field in TITLE_FIELDS}
    row[title_field] = "Sensitive page - Firefox - Private Browsing"
    assert suppress_private_browsing(row)["app"] == "Excluded"


@pytest.mark.parametrize("row", [
    {"app": "Slack", "window_title": "Private project notes"},
    {"app": "Google Chrome", "window_title": "Private project notes"},
    {"app": "Editor", "window_title": "Draft (Incognito)"},
    {"app": "Firefox", "window_title": "Private Browsing documentation"},
    {"app": "Chrome", "window_title": "Normal", "page_title": "Incognito setup guide"},
    {"app": None, "window_title": None, "metadata": {"note": "private"}},
])
def test_ordinary_or_unattributed_work_is_preserved(row):
    assert suppress_private_browsing(row) == row


def test_nested_private_row_does_not_erase_ordinary_sibling_or_envelope():
    ordinary = {"app": "Chrome", "window_title": "Work ticket", "event_id": "ordinary"}
    private = {"app": "Browser", "container_app": "Safari", "window_title": "Generic",
               "resource_title": "Secret record - Privat surfning", "event_id": "private"}
    out = suppress_private_browsing({"rows": [ordinary, private], "has_more": True})
    assert out["has_more"] is True
    assert out["rows"][0] == ordinary
    assert out["rows"][1]["event_id"] == "private"
    assert out["rows"][1]["app"] == "Excluded"
    assert "Secret record" not in str(out)


@pytest.mark.parametrize("app", ["msedge.exe", "MSEDGE.EXE", "Arc", "Tor Browser", "librewolf.exe", "Orion"])
def test_explicit_private_marker_with_known_browser_process_or_app_name(app):
    from shared.core.private_browsing import private_browser_window

    title = "Sensitive - InPrivate"
    assert private_browser_window(app, title)
    row = {"app": "Workspace", "container_app": app, "page_title": title}
    assert suppress_private_browsing(row)["app"] == "Excluded"
    assert not private_browser_window(app, "Normal work")


@pytest.mark.parametrize("app", ["ar", "Architecture", "Shift Planner", "Edge report"])
def test_short_or_partial_browser_names_do_not_extend_private_window_policy(app):
    from shared.core.private_browsing import private_browser_window

    assert not private_browser_window(app, "Draft (Incognito)")


@pytest.mark.parametrize("app,title", [
    ("Operations", "Draft (Incognito)"),
    ("Operations Dashboard", "Draft - InPrivate"),
    ("Editor", "Operations handbook (Incognito)"),
    ("Editor", "Cooperation guide - Private Browsing"),
    ("Chromebook Inventory", "Draft (Incognito)"),
    ("Editor", "Chromebook inventory (Incognito)"),
    ("Bravery Training", "Draft (Incognito)"),
    ("Editor", "Bravery training - InPrivate"),
])
def test_browser_name_substrings_do_not_destroy_ordinary_work(app, title):
    from shared.core.private_browsing import private_browser_window, private_browser_record

    row = {"app": app, "window_title": title, "metadata": {"target": {"label": "Work ticket"}}}
    assert not private_browser_window(app, title)
    assert not private_browser_record(row)
    assert suppress_private_browsing(row) == row


@pytest.mark.parametrize("app,title", [
    ("Opera", "Page (Incognito)"),
    ("Opera GX.exe", "Page (Incognito)"),
    ("Google Chrome Beta", "Page (Incognito)"),
    ("chrome.exe", "Page (Incognito)"),
    ("Firefox ESR", "Page - Private Browsing"),
    ("Microsoft Edge", "Page - InPrivate"),
    ("msedge.exe", "Page - InPrivate"),
    ("Arc", "Page (Incognito)"),
    ("Editor", "Page - Firefox - Private Browsing"),
    ("Editor", "Page - Google Chrome (Incognito)"),
    ("Safari Technology Preview", "Page - Private Browsing"),
    ("Brave Browser", "Page (Incognito)"),
])
def test_complete_browser_names_still_protect_private_windows(app, title):
    from shared.core.private_browsing import private_browser_window

    row = {"app": app, "window_title": title, "target_label": "SYNTHETIC_SECRET"}
    assert private_browser_window(app, title)
    safe = suppress_private_browsing(row)
    assert safe["app"] == "Excluded"
    assert safe["metadata"]["excluded_by"] == "private_browser_window"
    assert "SYNTHETIC_SECRET" not in repr(safe)
