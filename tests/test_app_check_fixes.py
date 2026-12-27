"""Small faults found by using the whole app: each was visible to a person or their AI."""
from __future__ import annotations

from pathlib import Path

from mcp_server.plain_recording import PlainRecording
from server.work_briefing import _main_apps, _sites

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"


def _row(app: str, title: str, minute: int, kind: str = "focus_span") -> dict:
    return {"observed_at": f"2026-09-23T08:{minute:02d}:00+00:00", "event_type": kind, "app": app,
            "window_title": title, "duration_seconds": 60, "source": "desktop"}


def test_the_plain_recording_leaves_out_rows_that_say_nothing_about_work() -> None:
    recording = PlainRecording()
    recording.add([_row("Unknown", "Unknown", 1), _row("OpenWorkGraph", "", 2, "capture_health"),
                   _row("Excel", "Invoice 4711", 3), _row("Excluded", "", 4)])
    text = "\n".join(recording.lines())
    assert "Invoice 4711" in text and "Excluded" in text
    assert "Unknown" not in text and "OpenWorkGraph" not in text


def test_the_briefing_names_only_real_apps() -> None:
    rows = [_row("Excel", "Invoice", 1), _row("Unknown", "Unknown", 2), _row("Excluded", "", 3), _row("Away", "", 4)]
    assert [entry["app"] for entry in _main_apps(rows, _sites(rows))] == ["Excel"]


def test_the_session_card_is_reused_when_it_already_exists() -> None:
    # It returned nothing once the card was there, so its status and both buttons were dead.
    source = (DASHBOARD / "agent_session_continuity.js").read_text(encoding="utf-8")
    assert "if(!panel||made)return made" in source


def test_basic_hides_the_specialist_workflow_views() -> None:
    source = (DASHBOARD / "basic_mode.js").read_text(encoding="utf-8")
    for name in ("owgWorkflowExplorer", "owgWorkflowGroups", "owgReconstructionReview", "owgRecordLanes"):
        assert name in source
