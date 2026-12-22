"""Personal chat sites stay excluded on every capture path.

Browser events already treated web.whatsapp.com, messenger.com and the other
built-in personal chat sites as never-record. Opt-in work text did not, so the
visible text of a personal chat was saved. WhatsApp Web's usual title with
unread messages, "(3) WhatsApp", was not recognised either, so the desktop
recorder kept UI labels from that window where it cannot read the page address.
"""
from __future__ import annotations

import json
import sqlite3
import time
from types import SimpleNamespace

import pytest

from collector import main as recorder
from collector.interactions import RawInteraction
from server import work_text_capture as wt
from server.capture_exclusions import DEFAULTS, apply_to_desktop_event
from shared.core.personal_chat_privacy import personal_chat_surface

CHAT_TEXT = "Mamma: ring när du kan, jag hämtar barnen vid fem"


@pytest.fixture()
def work_text(monkeypatch, tmp_path):
    from server import ai_access, capture_exclusions
    from shared import capture_control
    monkeypatch.setattr(wt, "_POLICY", tmp_path / "policy.json")
    monkeypatch.setattr(wt, "_DB", tmp_path / "work_text.db")
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    monkeypatch.setattr(capture_control, "read_state", lambda: {"state": "recording"})
    monkeypatch.setattr(capture_exclusions, "current", lambda: {
        "hosts": [], "title_words": list(DEFAULTS["excluded_title_patterns"]),
        "apps": list(DEFAULTS["excluded_apps"]), "defaults": {},
    })
    wt.set_policy({"capture_enabled": True})
    return wt


@pytest.mark.parametrize("hostname,title", [
    ("web.whatsapp.com", "(3) WhatsApp"),
    ("web.whatsapp.com", "Chat"),
    ("www.messenger.com", "Anna Svensson | Messenger"),
    ("messages.google.com", "Messages for web"),
])
def test_work_text_from_a_personal_chat_site_is_never_saved(work_text, hostname, title):
    with pytest.raises(PermissionError):
        work_text.ingest({"hostname": hostname, "pathname": "/", "title": title,
                          "kind": "page", "text": CHAT_TEXT})
    if work_text._DB.exists():
        with sqlite3.connect(work_text._DB) as db:
            assert db.execute("SELECT COUNT(*) FROM work_text").fetchone()[0] == 0


def test_work_text_from_an_ordinary_site_is_still_saved(work_text):
    out = work_text.ingest({"hostname": "docs.example.org", "pathname": "/plan",
                            "title": "Rollout plan", "kind": "page",
                            "text": "Rollout needs a QA review."})
    assert out["status"] == "recorded_locally"


@pytest.mark.parametrize("title", [
    "(3) WhatsApp", "(3) WhatsApp - Google Chrome", "(12+) Telegram", "(2) Signal",
])
def test_an_unread_counter_does_not_hide_a_chat_app_title(title):
    assert personal_chat_surface(title=title)


@pytest.mark.parametrize("title", [
    "(3) Signal processing report", "Inbox (3) - Messages API", "Report (3) WhatsApp export",
    "(2) Ylvi Brennecke | LinkedIn",
])
def test_an_unread_counter_alone_does_not_make_a_chat(title):
    assert not personal_chat_surface(title=title)


def _config():
    return {"excluded_apps": list(DEFAULTS["excluded_apps"]),
            "excluded_title_patterns": list(DEFAULTS["excluded_title_patterns"]),
            "window_title_mode": "full", "device_id": "d", "sensor_id": "s",
            "capture_ui_labels": True}


def test_recorder_excludes_whatsapp_web_with_unread_messages(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("an excluded window must not be inspected")

    # macOS and Linux: the recorder cannot read the page address, only the title.
    monkeypatch.setattr(recorder, "capture_business_context", forbidden)
    monkeypatch.setattr(recorder, "element_at_position", forbidden)
    window = SimpleNamespace(app="Google Chrome", title="(3) WhatsApp")
    cfg = _config()
    state = recorder._public_window(window, cfg)
    assert state["app"] == "Excluded" and state["window_title"] == ""
    assert state["excluded_by"] == "personal_chat_default"
    monkeypatch.setattr(recorder, "active_window", lambda: window)
    raw = RawInteraction(kind="click", x=1.0, y=2.0, occurred_mono=time.monotonic())
    raw.context = recorder._interaction_snapshot(window, cfg)
    event = recorder._interaction_event(raw=raw, cfg=cfg, session_id="s")
    assert event["app"] == "Excluded" and event["window_title"] == ""
    assert "WhatsApp" not in json.dumps(event)


def test_server_blanks_an_interaction_from_whatsapp_web_sent_by_an_older_recorder():
    event = {
        "event_id": "e1", "observed_at": "2026-12-19T10:00:00+00:00", "source": "desktop",
        "app": "Google Chrome", "window_title": "(3) WhatsApp", "event_type": "screen_click",
        "duration_seconds": 0.0, "screenshot_path": None,
        "metadata": {"source": "desktop", "action": "click", "excluded": False,
                     "target": {"role": "AXStaticText", "title": CHAT_TEXT},
                     "target_observation_status": "retained"},
    }
    out = apply_to_desktop_event(event, _config())
    assert out["app"] == "Excluded" and out["window_title"] == ""
    assert CHAT_TEXT not in json.dumps(out) and "WhatsApp" not in json.dumps(out)
