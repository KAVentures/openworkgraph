"""An event from a never-record app keeps only structural metadata at ingest.

The recorder re-reads the lists while it runs, but evidence captured or queued
just before an app is added, or sent by an older recorder, still arrives with
its enrichment. The server's second pass must not keep any of that text.
"""
from __future__ import annotations

import json

from server.capture_exclusions import apply_to_desktop_event

CONFIG = {"excluded_apps": ["Acme Payroll"], "excluded_title_patterns": []}
SECRETS = ("Anna Svensson", "Salaries", "bonus", "payroll.acme.example", "Q4-2027", "review_id")


def _drag() -> dict:
    return {
        "event_id": "e1", "observed_at": "2026-12-19T10:00:00+00:00", "source": "desktop",
        "app": "Acme Payroll", "window_title": "Salaries 2027", "event_type": "interaction_drag",
        "duration_seconds": 0.0, "screenshot_path": None,
        "metadata": {
            "source": "desktop", "button": "left", "dx": 10.0, "dy": 4.0, "end_x": 110.0, "end_y": 54.0,
            "completion": "complete", "payload_kinds": [],
            "target": {"role": "AXRow", "title": "Anna Svensson"},
            "target_observation_status": "retained",
            "destination_target": {"role": "AXCell", "title": "Bonus: Anna Svensson", "description": "Q4 bonus pool"},
            "destination_target_observation_status": "retained",
        },
    }


def _focus_span() -> dict:
    return {
        "event_id": "e2", "observed_at": "2026-12-19T10:00:00+00:00", "source": "desktop",
        "app": "Acme Payroll", "window_title": "Salaries 2027", "event_type": "focus_span",
        "duration_seconds": 42.0, "screenshot_path": None,
        "metadata": {
            "source": "desktop", "excluded": False, "screenshot_captured_locally": False,
            "change_detection": "application", "focus_boundary": "app_switch",
            "activity": {"click": 3, "key": 40, "scroll": 1},
            "privacy": {"key_identities": False, "typed_values": False},
            "file_reference": {"file_ref": "owg:f:0123456789abcdef01234567",
                               "path": "/Users/me/HR/Salaries Q4-2027.xlsx", "size": 1, "contents_stored": False},
            "message_reference": {"kind": "outlook", "subject": "Bonus for Anna Svensson", "body_stored": False},
            "business_object_references": [{"system": "payroll", "id": "review_id=88"}],
            "hostname": "payroll.acme.example", "url_query": "employee=Anna+Svensson",
            "screen_capture": {"mode": "full", "capture_id": "e2", "monitor_count": 1,
                               "ocr_status": "done", "text_captured": True, "stored": "local_only"},
        },
    }


def test_drag_from_an_excluded_app_keeps_no_drop_target_labels():
    out = apply_to_desktop_event(_drag(), CONFIG)
    assert out["app"] == "Excluded" and out["window_title"] == ""
    assert "destination_target" not in out["metadata"] and "target" not in out["metadata"]
    assert not any(secret in json.dumps(out) for secret in SECRETS)
    # The action itself stays countable.
    assert out["metadata"]["button"] == "left" and out["metadata"]["end_x"] == 110.0
    assert out["metadata"]["excluded_by"] == "never_record_list"


def test_focus_span_from_an_excluded_app_drops_references_and_page_context():
    out = apply_to_desktop_event(_focus_span(), CONFIG)
    meta = out["metadata"]
    for field in ("file_reference", "message_reference", "business_object_references",
                  "hostname", "url_query", "screen_capture"):
        assert field not in meta
    assert not any(secret in json.dumps(out) for secret in SECRETS)
    assert out["duration_seconds"] == 42.0
    assert meta["activity"] == {"click": 3, "key": 40, "scroll": 1}
    assert meta["focus_boundary"] == "app_switch" and meta["excluded"] is True


def test_an_unknown_future_field_is_dropped_too():
    event = _focus_span()
    event["metadata"]["new_enrichment"] = {"visible_text": "Anna Svensson"}
    event["metadata"]["source"] = "desktop " + "x" * 200
    out = apply_to_desktop_event(event, CONFIG)
    assert "new_enrichment" not in out["metadata"]
    assert "source" not in out["metadata"]


def test_events_from_other_apps_are_untouched():
    event = _focus_span()
    event["app"] = "Microsoft Excel"
    assert apply_to_desktop_event(event, CONFIG) == event
