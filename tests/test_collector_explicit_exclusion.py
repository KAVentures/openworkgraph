"""Explicit never-capture provenance survives the collector's blank window state."""
from __future__ import annotations

import queue
from types import SimpleNamespace

import pytest

from collector import main as recorder
from collector.interactions import RawClipboardAction, RawInteraction


@pytest.fixture
def config():
    return {"excluded_apps": [], "excluded_title_patterns": [],
            "window_title_mode": "full", "device_id": "device",
            "sensor_id": "sensor", "capture_ui_labels": True,
            "interaction_screenshots_enabled": True, "screenshots_enabled": True}


def _forbidden(*args, **kwargs):
    raise AssertionError("Excluded state must not invoke native enrichment")


@pytest.fixture(params=[
    ("Signal.exe", "SECRET", "personal_chat_default"),
    ("msedge.exe", "SECRET (InPrivate)", "private_browser_window"),
])
def excluded_state(request, config, monkeypatch):
    app, title, reason = request.param
    monkeypatch.setattr(recorder, "capture_business_context", _forbidden)
    state = recorder._public_window(SimpleNamespace(app=app, title=title), config)
    assert state["excluded"] is True
    assert state["excluded_by"] == reason
    assert state["app"] == "Excluded"
    assert state["window_title"] == state["document_key"] == ""
    assert state["business_context"] == {}
    return state


def _assert_structural(event, state, event_type):
    assert event["app"] == "Excluded"
    assert event["window_title"] == ""
    assert event["event_type"] == event_type
    assert event["source"] == "desktop"
    assert event["session_id"] == "s"
    assert event["device_id"] == "device"
    assert event["sensor_id"] == "sensor"
    assert event["screenshot_path"] is None
    assert event["metadata"] == {
        "excluded": True, "excluded_by": state["excluded_by"],
    }
    assert "SECRET" not in repr(event)


def test_focus_span_never_attaches_old_capture_or_activity(excluded_state, config, monkeypatch):
    monkeypatch.setattr(recorder.screen_capture, "event_summary", _forbidden)
    event = recorder._focus_span_event(
        state=excluded_state, started_at="2026-12-01T10:00:00Z",
        duration_seconds=42, cfg=config, session_id="s",
        screenshot_path="/SECRET", activity={"unexpected": "SECRET"},
        screen_captures=[{"event_id": "SECRET"}],
    )
    _assert_structural(event, excluded_state, "focus_span")
    assert event["duration_seconds"] == 42


@pytest.mark.parametrize("kind", ["click", "drag", "pointer_trajectory", "hover_dwell"])
def test_explicit_interaction_has_no_coordinates_or_enrichment(excluded_state, config, monkeypatch, kind):
    for name in ("_interaction_enrichment_status", "_capture", "element_at_position"):
        monkeypatch.setattr(recorder, name, _forbidden)
    monkeypatch.setattr(recorder, "_occurred_at", lambda stamp: "2026-12-01T10:00:00Z")
    raw = RawInteraction(kind=kind, x=42, y=19, dx=8, dy=9, button="left",
                         context=excluded_state, points=[[0, 42, 19], [1, 50, 28]])
    event = recorder._interaction_event(raw=raw, cfg=config, session_id="s")
    _assert_structural(event, excluded_state, f"screen_{kind}")


@pytest.mark.parametrize("kind", ["copy", "cut", "write", "paste"])
def test_explicit_clipboard_event_has_no_transfer_link(excluded_state, config, monkeypatch, kind):
    monkeypatch.setattr(recorder, "_occurred_at", lambda stamp: "2026-12-01T10:00:00Z")
    event = recorder._clipboard_event(
        raw=RawClipboardAction(kind=kind, context=excluded_state, clipboard_change_token=42),
        cfg=config, session_id="s", event_id="e", transfer_id="SECRET",
        linked_copy_event_id="SECRET", link_age_seconds=2,
    )
    _assert_structural(event, excluded_state, f"clipboard_{kind}")
    assert event["event_id"] == "e"


def test_excluded_clipboard_source_cannot_establish_or_preserve_links(excluded_state, config, monkeypatch):
    work = {"app": "Editor", "window_title": "Document", "excluded": False}
    q = queue.Queue()
    for kind, at, generation, context in [
        ("copy", 10, 1, work),
        ("copy", 11, 2, excluded_state),
        ("paste", 12, 2, work),
        ("paste", 13, 1, work),
        ("copy", 14, 3, work),
        ("paste", 15, 3, work),
    ]:
        q.put(RawClipboardAction(kind=kind, occurred_mono=at,
                                 source_generation=generation, context=context))
    q.put(None)
    events = []

    def persist(event, _outbox, *, health=None):
        events.append(event)
        return True

    monkeypatch.setattr(recorder, "persist_event", persist)
    monkeypatch.setattr(recorder, "_occurred_at", lambda stamp: "2026-12-01T10:00:00Z")
    health = {}
    recorder._interaction_worker(q, config, "s", None, health)
    assert health == {}
    assert q.unfinished_tasks == 0
    assert len(events) == 6
    _assert_structural(events[1], excluded_state, "clipboard_copy")
    assert "linked_copy_event_id" not in events[2]["metadata"]
    assert "linked_copy_event_id" not in events[3]["metadata"]
    assert events[5]["metadata"]["linked_copy_event_id"] == events[4]["event_id"]
    assert events[5]["metadata"]["clipboard_transfer_id"] == events[4]["metadata"]["clipboard_transfer_id"]


def test_private_provenance_transition_is_not_generic_exclusion(excluded_state, config):
    generic = {"app": "Excluded", "window_title": "", "excluded": True}
    assert recorder._change_key(excluded_state, config) != recorder._change_key(generic, config)


def test_ordinary_foreground_and_custom_exclusion_remain_compatible(config, monkeypatch):
    monkeypatch.setattr(recorder, "capture_business_context", lambda app, title: {"work": True})
    ordinary = recorder._public_window(SimpleNamespace(app="Slack", title="Team"), config)
    assert ordinary["app"] == "Slack"
    assert ordinary["excluded"] is False
    assert ordinary["business_context"] == {"work": True}
    assert "excluded_by" not in ordinary
    generic = recorder._public_window(SimpleNamespace(app="Editor", title="Work"),
                                      dict(config, excluded_apps=["Editor"]))
    assert generic["excluded"] is True
    assert generic["business_context"] == {}
    assert "excluded_by" not in generic


@pytest.mark.parametrize("identity", [
    {"app": "Signal.exe", "window_title": "SECRET"},
    {"app": "msedge.exe", "window_title": "SECRET (InPrivate)"},
    {"app": "Excluded", "window_title": "SECRET",
     "metadata": {"excluded": True, "excluded_by": "personal_chat_default"}},
])
def test_direct_durable_persistence_cannot_bypass_explicit_exclusion(identity, tmp_path, monkeypatch):
    from contextlib import nullcontext
    from copy import deepcopy
    from collector.outbox import EventOutbox

    monkeypatch.setattr(recorder, "LOCAL_DIR", tmp_path)
    monkeypatch.setattr(recorder, "local_evidence_write_lock", lambda root: nullcontext())
    monkeypatch.setattr(recorder, "read_deletion_state", lambda **kwargs: {})
    monkeypatch.setattr(recorder, "event_intersects_deleted_range", lambda *args, **kwargs: False)
    outbox = EventOutbox(tmp_path / "outbox.db")
    raw = {"event_id": "e", "observed_at": "2026-12-01T10:00:00Z",
           "source": "desktop", "event_type": "focus_span", "duration_seconds": 4,
           "device_id": "d", "session_id": "s", "screenshot_path": "/SECRET",
           **deepcopy(identity)}
    raw.setdefault("metadata", {})["target"] = {"label": "SECRET"}
    raw["metadata"]["resource_reference"] = {"locator": "SECRET"}
    original = deepcopy(raw)
    assert recorder.persist_event(raw, outbox)
    assert raw == original
    pending = outbox.pending()
    assert len(pending) == 1
    assert pending[0]["event_id"] == "e"
    assert pending[0]["app"] == "Excluded"
    assert pending[0]["metadata"]["excluded"] is True
    assert pending[0]["screenshot_path"] is None
    assert "SECRET" not in repr(pending)
    import json
    auxiliary = json.loads((tmp_path / "events.jsonl").read_text())
    assert auxiliary == pending[0]
