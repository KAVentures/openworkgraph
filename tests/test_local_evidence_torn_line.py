"""A crash that tears the last line of the local evidence file loses only that line.

The startup pass keeps unclassifiable bytes for deletion verification. It
must end them with a newline, or the next appended event is joined onto the
torn line and becomes unreadable too.
"""
from __future__ import annotations

import json


def test_the_event_appended_after_a_torn_line_stays_readable(monkeypatch, tmp_path):
    import collector.main as collector_main

    monkeypatch.setattr(collector_main, "LOCAL_DIR", tmp_path)
    path = tmp_path / "events.jsonl"
    whole = {"event_id": "evt_before", "observed_at": "2026-12-01T09:00:00+00:00", "app": "Editor"}
    path.write_bytes((json.dumps(whole) + "\n").encode() + b'{"event_id": "evt_torn", "observed_at": "2026-12-01T09:0')

    collector_main._sanitize_existing_jsonl()
    after = {"event_id": "evt_after", "observed_at": "2026-12-01T09:05:00+00:00", "app": "Editor"}
    collector_main.append_local(after)

    lines = path.read_bytes().split(b"\n")
    assert lines[-1] == b""
    readable = []
    for line in lines[:-1]:
        try:
            readable.append(json.loads(line)["event_id"])
        except ValueError:
            readable.append(None)
    assert readable == ["evt_before", None, "evt_after"]
    # The torn bytes are kept, unchanged, for deletion verification.
    assert lines[1] == b'{"event_id": "evt_torn", "observed_at": "2026-12-01T09:0'


def test_a_complete_file_is_left_byte_for_byte(monkeypatch, tmp_path):
    import collector.main as collector_main

    monkeypatch.setattr(collector_main, "LOCAL_DIR", tmp_path)
    path = tmp_path / "events.jsonl"
    content = b'{"event_id": "evt_a", "app": "Editor"}\nnot json but complete\n'
    path.write_bytes(content)
    collector_main._sanitize_existing_jsonl()
    assert path.read_bytes() == content
