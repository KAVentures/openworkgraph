"""Clicks and copies before a browser window's page address is checked.

On Windows the recorder learns a browser window's page address only when its
regular poll asks the browser. Interaction snapshots run inside the mouse and
keyboard hooks and do not ask, and the server cannot see a host on those
events. So until the poll has checked the address of the current window
(a new window, or a new title) against the never-record websites list, a
click or copy in it must not keep the window title, UI labels or a
screenshot. A fake clock stands in for the time between polls.
"""
from __future__ import annotations

import json

import pytest

from collector import main as recorder
from collector.interactions import RawClipboardAction, RawInteraction

HOSTS = {"Northwind Online": "northwind-bank.example", "Docs": "docs.example.com"}


class _Window:
    def __init__(self, app, title):
        self.app, self.title = app, title


class _Desktop:
    """Foreground window, fake clock and native lookups, all observable."""

    def __init__(self, monkeypatch, patterns=("northwind-bank.example",)):
        self.now = 1000.0
        self.window = _Window("Microsoft Excel", "Budget.xlsx")
        self.address_lookups: list[str] = []
        self.label_lookups = 0
        self.screenshots = 0
        self.cfg = {
            **recorder.load_config(recorder.Path("/nonexistent")),
            "excluded_apps": [], "excluded_title_patterns": [], "window_title_mode": "full",
            "excluded_browser_host_patterns": list(patterns),
            "capture_ui_labels": True, "interaction_screenshots_enabled": True,
            "upload_screenshots": False,
        }
        monkeypatch.setattr(recorder, "_HOST_EXCLUDED_WINDOWS", {"patterns": (), "windows": {}})
        monkeypatch.setattr(recorder.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(recorder, "active_window", lambda: self.window)
        monkeypatch.setattr(recorder, "capture_business_context", self._address)
        monkeypatch.setattr(recorder, "element_at_position", self._label)
        monkeypatch.setattr(recorder, "_capture", self._screenshot)
        monkeypatch.setattr(recorder, "take_screen_manifest", lambda event_id: {})

    def _address(self, app, title):
        self.address_lookups.append(title)
        host = next((h for marker, h in HOSTS.items() if marker in title), "")
        return {"page": {"hostname": host}} if host and "Excel" not in app else {}

    def _label(self, x, y):
        self.label_lookups += 1
        return {"role": "button", "label": "Transfer to Anna Svensson"}

    def _screenshot(self, *args):
        self.screenshots += 1
        return "/synthetic/screen.jpg"

    def switch_to(self, app, title, *, after):
        self.now += after
        self.window = _Window(app, title)

    def poll(self, *, after=0.0):
        self.now += after
        return recorder._public_window(self.window, self.cfg)

    def click(self, *, after=0.1):
        self.now += after
        raw = RawInteraction("click", 10, 20, button="left", occurred_mono=self.now,
                             context=recorder._interaction_snapshot(self.window, self.cfg))
        self.now += 0.05  # the worker builds the event a moment later
        return recorder._interaction_event(raw=raw, cfg=self.cfg, session_id="s")

    def copy(self, *, after=0.1):
        self.now += after
        raw = RawClipboardAction("copy", occurred_mono=self.now,
                                 context=recorder._interaction_snapshot(self.window, self.cfg))
        return recorder._clipboard_event(raw=raw, cfg=self.cfg, session_id="s",
                                         event_id="c1", transfer_id=None)


def _assert_withheld(event):
    text = json.dumps(event)
    assert event["window_title"] == ""
    for secret in ("Northwind", "Account overview", "Anna Svensson", "Guide", "Pricing", "screen.jpg"):
        assert secret not in text
    meta = event["metadata"]
    assert "target" not in meta and event["screenshot_path"] is None
    assert meta.get("screenshot_captured_locally", False) is False


def test_clicks_and_copies_before_the_first_address_check_keep_no_title_labels_or_screenshot(monkeypatch):
    desk = _Desktop(monkeypatch)
    desk.poll()  # last poll saw Excel
    desk.address_lookups.clear()

    # 0.4 s later the user switches to the bank tab; the next poll is ~2 s away.
    desk.switch_to("Google Chrome", "Account overview - Northwind Online", after=0.4)
    click, copy = desk.click(after=0.1), desk.copy(after=0.3)
    for event in (click, copy):
        _assert_withheld(event)
        assert event["app"] == "Google Chrome"
    assert click["metadata"]["post_interaction_context_status"] == "page_address_unchecked"
    assert click["metadata"]["target_observation_status"] == "withheld"
    assert click["metadata"]["screenshot_observation_status"] == "withheld"
    # Nothing was looked up in the interaction path: no address, no labels, no screen.
    assert desk.address_lookups == [] and desk.label_lookups == 0 and desk.screenshots == 0

    # The poll checks the address: the site is on the list, so later
    # interactions in the same window are excluded as before.
    assert desk.poll(after=1.2)["excluded"] is True
    later = desk.click(after=0.2)
    assert later["app"] == "Excluded" and later["metadata"]["excluded"] is True
    _assert_withheld(later)


def test_an_allowed_site_keeps_its_title_labels_and_screenshot_once_checked(monkeypatch):
    desk = _Desktop(monkeypatch)
    desk.switch_to("Google Chrome", "Guide - Docs", after=0.5)
    _assert_withheld(desk.click())

    state = desk.poll(after=1.5)
    assert state["excluded"] is False and desk.address_lookups == ["Guide - Docs"]
    event = desk.click(after=0.3)
    assert event["window_title"] == "Guide - Docs"
    assert event["metadata"]["target"]["label"] == "Transfer to Anna Svensson"
    assert event["metadata"]["post_interaction_context_status"] == "matched_foreground_best_effort"
    assert event["screenshot_path"] == "/synthetic/screen.jpg"
    assert desk.copy()["window_title"] == "Guide - Docs"

    # Navigating in the same tab changes the title: the new page is unchecked
    # again until the next poll, even though its host may still be allowed.
    desk.switch_to("Google Chrome", "Pricing - Docs", after=0.4)
    _assert_withheld(desk.click())
    desk.poll(after=1.5)
    assert desk.click()["window_title"] == "Pricing - Docs"


def test_an_unavailable_address_does_not_authorize_or_keep_interaction_details(monkeypatch):
    desk = _Desktop(monkeypatch)
    desk.switch_to("Google Chrome", "Guide - Docs", after=0.5)
    monkeypatch.setattr(recorder, "capture_business_context", lambda *_args: {})
    desk.poll()
    _assert_withheld(desk.click())
    _assert_withheld(desk.copy())
    assert desk.label_lookups == 0 and desk.screenshots == 0

    monkeypatch.setattr(recorder, "capture_business_context", desk._address)
    desk.poll()
    assert desk.click()["window_title"] == "Guide - Docs"

    # A later poll fails to find the address of the same title.
    monkeypatch.setattr(recorder, "capture_business_context", lambda *_args: {})
    desk.poll()
    _assert_withheld(desk.click())
    _assert_withheld(desk.copy())
    monkeypatch.setattr(recorder, "capture_business_context", desk._address)
    desk.poll()
    assert desk.click()["window_title"] == "Guide - Docs"


def test_changing_the_websites_list_requires_a_new_check(monkeypatch):
    desk = _Desktop(monkeypatch)
    desk.switch_to("Google Chrome", "Guide - Docs", after=0.5)
    desk.poll(after=1.5)
    assert desk.click()["window_title"] == "Guide - Docs"
    desk.cfg["excluded_browser_host_patterns"] = ["docs.example.com"]
    _assert_withheld(desk.click())
    assert desk.poll(after=1.5)["excluded"] is True


@pytest.mark.parametrize("patterns", [("northwind-bank.example",), ()])
def test_other_apps_are_unchanged(monkeypatch, patterns):
    desk = _Desktop(monkeypatch, patterns=patterns)
    desk.poll()
    desk.switch_to("Microsoft Word", "Letter to Anna Svensson.docx", after=0.4)
    event = desk.click()  # no poll has seen this window yet
    assert event["window_title"] == "Letter to Anna Svensson.docx"
    assert event["metadata"]["target"]["label"] == "Transfer to Anna Svensson"
    assert event["screenshot_path"] == "/synthetic/screen.jpg"


def test_browsers_are_unchanged_when_no_website_is_listed(monkeypatch):
    desk = _Desktop(monkeypatch, patterns=())
    desk.switch_to("Google Chrome", "Guide - Docs", after=0.4)
    event = desk.click()
    assert event["window_title"] == "Guide - Docs"
    assert event["metadata"]["target"]["label"] == "Transfer to Anna Svensson"
    assert desk.address_lookups == []
