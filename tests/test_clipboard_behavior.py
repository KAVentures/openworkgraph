from types import SimpleNamespace

from collector.interactions import RawClipboardAction, classify_clipboard_shortcut
from collector import main as collector_main


def test_clipboard_shortcuts_are_platform_specific_and_minimal():
    assert classify_clipboard_shortcut(
        "c", command_down=True, control_down=False, platform_name="Darwin"
    ) == "copy"
    assert classify_clipboard_shortcut(
        "x", command_down=True, control_down=False, platform_name="Darwin"
    ) == "cut"
    assert classify_clipboard_shortcut(
        "v", command_down=False, control_down=True, platform_name="Windows"
    ) == "paste"

    assert classify_clipboard_shortcut(
        "c", command_down=False, control_down=True, platform_name="Darwin"
    ) is None
    assert classify_clipboard_shortcut(
        "a", command_down=True, control_down=True, platform_name="Darwin"
    ) is None
    assert classify_clipboard_shortcut(
        None, command_down=True, control_down=True, platform_name="Windows"
    ) is None


def test_clipboard_event_contains_behavior_not_contents(monkeypatch):
    monkeypatch.setattr(
        collector_main,
        "active_window",
        lambda: SimpleNamespace(app="Google Chrome", title="OpenWorkGraph - Google Chrome"),
    )
    cfg = {
        "device_id": "device-1",
        "sensor_id": "sensor-1",
        "organization_id": "",
        "actor_id": "",
        "excluded_apps": [],
        "excluded_title_patterns": [],
        "window_title_mode": "full",
    }
    raw = RawClipboardAction(kind="copy", occurred_mono=10.0, clipboard_change_token=42,
                             context=collector_main._interaction_snapshot(collector_main.active_window(), cfg))
    event = collector_main._clipboard_event(
        raw=raw,
        cfg=cfg,
        session_id="session-1",
        event_id="event-1",
        transfer_id="transfer-1",
    )

    assert event["event_type"] == "clipboard_copy"
    assert event["app"] == "Google Chrome"
    assert event["metadata"]["action"] == "copy"
    assert event["metadata"]["clipboard_transfer_id"] == "transfer-1"
    assert event["metadata"]["clipboard_change_token"] == 42
    assert event["metadata"]["clipboard_contents_captured"] is False
    assert event["metadata"]["privacy"]["clipboard_contents"] is False
    assert "clipboard_contents" not in event
    assert "text" not in event["metadata"]


def test_missing_clipboard_context_is_not_reconstructed_from_later_foreground(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("A later window is not the clipboard action's context")

    monkeypatch.setattr(collector_main, "active_window", forbidden)
    event = collector_main._clipboard_event(
        raw=RawClipboardAction(kind="paste", occurred_mono=10.0),
        cfg={}, session_id="s", event_id="paste", transfer_id=None,
    )
    assert event["app"] == "Unknown"
    assert event["window_title"] == ""
    assert event["metadata"]["excluded"] is True
    assert event["metadata"]["context_observed_at_interaction"] is False
    assert event["metadata"]["clipboard_source_observed"] is False


def _worker_clipboard_events(monkeypatch, actions, *, fail_at=(), suppress_at=(), link_max_seconds=30):
    import queue
    q = queue.Queue()
    for kind, at, generation in actions:
        q.put(RawClipboardAction(kind=kind, occurred_mono=at, source_generation=generation,
                                 context={"app": "Editor", "window_title": "Document", "excluded": False}))
    q.put(None)
    events = []
    attempted = 0

    def persist(event, _outbox, *, health=None):
        nonlocal attempted
        index = attempted
        attempted += 1
        if index in fail_at:
            raise OSError("fixture outbox unavailable")
        if index in suppress_at:
            return False
        events.append(event)
        return True

    monkeypatch.setattr(collector_main, "persist_event", persist)
    health = {}
    collector_main._interaction_worker(q, {"clipboard_link_max_seconds": link_max_seconds}, "session", None, health)
    assert q.unfinished_tasks == 0
    return events, health


def test_clipboard_worker_links_only_current_source_generation_and_chronological_time(monkeypatch):
    events, health = _worker_clipboard_events(monkeypatch, [
        ("copy", 10, 1),
        ("paste", 11, 1),  # same observed source
        ("paste", 9, 1),   # queued late; cannot point into its future
        ("paste", 12, 2),  # generation 2 source was dropped/not yet processed
        ("write", 13, 3),
        ("paste", 14, 3),
        ("paste", 44, 3),  # expired link
    ])
    assert not health
    first, second, future, dropped, write, linked, expired = events
    assert second["metadata"]["linked_copy_event_id"] == first["event_id"]
    assert second["metadata"]["clipboard_link_age_seconds"] == 1
    assert second["metadata"]["clipboard_link_basis"] == "observed_source_generation_and_time"
    assert linked["metadata"]["linked_copy_event_id"] == write["event_id"]
    for event in (future, dropped, expired):
        assert "linked_copy_event_id" not in event["metadata"]
        assert "clipboard_transfer_id" not in event["metadata"]
        assert event["metadata"]["clipboard_source_observed"] is False
    assert all("source_generation" not in event["metadata"] for event in events)


def test_failed_new_clipboard_source_does_not_link_to_orphan_or_previous_event(monkeypatch):
    events, health = _worker_clipboard_events(monkeypatch, [
        ("copy", 10, 1),
        ("copy", 11, 2),   # persistence fails
        ("paste", 12, 2),
        ("paste", 13, 1),  # cannot fall back to source invalidated by failed write
        ("cut", 14, 3),
        ("paste", 15, 3),
    ], fail_at=(1,))
    assert health == {"interaction_worker_errors": 1}
    first, orphan, older, cut, linked = events
    assert all("linked_copy_event_id" not in e["metadata"] for e in (orphan, older))
    assert linked["metadata"]["linked_copy_event_id"] == cut["event_id"]
    assert linked["metadata"]["clipboard_transfer_id"] == cut["metadata"]["clipboard_transfer_id"]
    assert first["metadata"]["clipboard_transfer_id"] != linked["metadata"]["clipboard_transfer_id"]


def test_late_or_tied_source_does_not_replace_newer_chronological_source(monkeypatch):
    events, health = _worker_clipboard_events(monkeypatch, [
        ("copy", 20, 1),
        ("copy", 10, 2),  # callback order is not chronological order
        ("paste", 21, 2),
        ("write", 20, 3), # tied source time, ambiguous order
        ("paste", 22, 3),
        ("copy", 23, 4),
        ("paste", 24, 4),
    ])
    assert not health
    assert "linked_copy_event_id" not in events[2]["metadata"]
    assert "linked_copy_event_id" not in events[4]["metadata"]
    assert events[6]["metadata"]["linked_copy_event_id"] == events[5]["event_id"]


def test_clipboard_links_require_strict_time_positive_generation_and_nonzero_window(monkeypatch):
    cases = [
        ([("copy", 10, 1), ("paste", 10, 1)], 30),
        ([("copy", 10, 1), ("paste", 11, 1)], 0),
        ([("copy", 10, None), ("paste", 11, None)], 30),
        ([("copy", 10, 0), ("paste", 11, 0)], 30),
        ([("copy", 10, True), ("paste", 11, True)], 30),
    ]
    for actions, maximum in cases:
        events, health = _worker_clipboard_events(monkeypatch, actions, link_max_seconds=maximum)
        assert not health
        assert "linked_copy_event_id" not in events[-1]["metadata"]
        assert events[-1]["metadata"]["clipboard_source_observed"] is False


def test_privacy_suppressed_clipboard_source_cannot_establish_a_link(monkeypatch):
    events, health = _worker_clipboard_events(monkeypatch, [
        ("copy", 10, 1),
        ("copy", 11, 2),
        ("paste", 12, 2),
        ("paste", 13, 1),
        ("copy", 14, 3),
        ("paste", 15, 3),
    ], suppress_at=(1,))
    assert not health
    assert len(events) == 5
    assert "linked_copy_event_id" not in events[1]["metadata"]
    assert "linked_copy_event_id" not in events[2]["metadata"]
    assert events[4]["metadata"]["linked_copy_event_id"] == events[3]["event_id"]
