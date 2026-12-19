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


HOST_CONFIG = {"excluded_apps": [], "excluded_title_patterns": [], "excluded_browser_host_patterns": ["northwind-bank.example"]}


def _browser_span(meta: dict) -> dict:
    return {
        "event_id": "e3", "observed_at": "2026-12-19T10:00:00+00:00", "source": "desktop",
        "app": "Google Chrome", "window_title": "Account overview - Northwind Online", "event_type": "focus_span",
        "duration_seconds": 12.0, "screenshot_path": None, "metadata": {"source": "desktop", **meta},
    }


def test_desktop_browser_span_on_a_never_record_website_is_excluded():
    # The Windows recorder reads the active page URL; the websites list must
    # apply to that evidence, not only to the browser extension's.
    for meta in ({"page": {"hostname": "northwind-bank.example"}},
                 {"resource_reference": {"host": "northwind-bank.example", "kind": "account", "id": "ACC-99812"}}):
        out = apply_to_desktop_event(_browser_span(meta), HOST_CONFIG)
        assert out["app"] == "Excluded" and out["window_title"] == ""
        assert "Northwind" not in json.dumps(out) and "ACC-99812" not in json.dumps(out)
        assert "northwind-bank" not in json.dumps(out)


def test_desktop_browser_span_on_another_website_is_untouched():
    event = _browser_span({"page": {"hostname": "docs.example.com"}})
    assert apply_to_desktop_event(event, HOST_CONFIG) == event


class _Window:
    def __init__(self, app, title):
        self.app, self.title = app, title


def test_recorder_excludes_a_never_record_website_and_remembers_it_for_interactions(monkeypatch):
    from collector import main as recorder

    lookups = []

    def context(app, title):
        lookups.append(title)
        host = "northwind-bank.example" if "Northwind" in title else "docs.example.com"
        return {"page": {"hostname": host}, "browser_context_source": "native_active_url"}

    monkeypatch.setattr(recorder, "capture_business_context", context)
    monkeypatch.setattr(recorder, "_HOST_EXCLUDED_WINDOWS", {"patterns": (), "windows": {}})
    cfg = {**recorder.load_config(recorder.Path("/nonexistent")), **HOST_CONFIG}
    bank = _Window("Google Chrome", "Account overview - Northwind Online")

    state = recorder._public_window(bank, cfg)
    assert state["excluded"] is True and state["app"] == "Excluded" and state["window_title"] == ""
    assert state["business_context"] == {} and state["document_key"] == ""
    # An interaction snapshot does not ask the browser for its page; the
    # earlier decision for the same window still applies.
    lookups.clear()
    snapshot = recorder._interaction_snapshot(bank, cfg)
    assert snapshot["excluded"] is True and snapshot["window_title"] == "" and lookups == []

    docs = recorder._public_window(_Window("Google Chrome", "Guide - Docs"), cfg)
    assert docs["excluded"] is False and docs["business_context"]["page"]["hostname"] == "docs.example.com"

    # Removing the website from the list takes effect for the same window.
    cfg["excluded_browser_host_patterns"] = []
    assert recorder._interaction_snapshot(bank, cfg)["excluded"] is False


def test_recorder_reloads_the_websites_list_while_running(tmp_path):
    from collector import main as recorder

    config = tmp_path / "config.json"
    config.write_text(json.dumps({"excluded_browser_host_patterns": ["northwind-bank.example"]}))
    cfg, cache = {"excluded_browser_host_patterns": []}, {}
    assert recorder.refresh_live_exclusions(config, cfg, cache)
    assert cfg["excluded_browser_host_patterns"] == ["northwind-bank.example"]


def test_one_website_rule_for_every_capture_path(monkeypatch):
    # "*.example.com" is the natural way to list a site with subdomains. It is
    # not a valid regular expression, and its literal text never occurs in a
    # hostname, so the browser path used to keep every page on the site. A bare
    # word excluded browser events but not work-text capture of page contents.
    from unittest import mock

    from server import capture_exclusions, work_text_capture
    from shared.core.browser_privacy import harden_browser_event, host_is_excluded

    cases = [
        ("*.northwind.example", "app.northwind.example", True),
        ("*.northwind.example", "northwind.example", True),
        (".northwind.example", "app.northwind.example", True),
        ("northwind.example", "app.northwind.example", True),
        ("northwind", "app.northwind.example", True),
        ("northwind.example", "northwind.example.org", True),  # earlier substring rule still applies
        ("northwind.example", "docs.example.org", False),
    ]
    for pattern, host, expected in cases:
        saved = capture_exclusions._clean([pattern], host=True)
        config = {"excluded_browser_host_patterns": saved}
        assert host_is_excluded(host, config) is expected, (pattern, host)
        with mock.patch.object(capture_exclusions, "current",
                               lambda saved=saved: {"hosts": saved, "title_words": [], "apps": []}):
            assert work_text_capture._host_allowed(host, "Quarterly plan", "/doc") is not expected, (pattern, host)
        event = {"event_id": "b1", "observed_at": "2026-12-19T10:00:00+00:00", "source": "browser_extension",
                 "app": "Google Chrome", "window_title": "Quarterly plan - Northwind", "event_type": "browser_click",
                 "metadata": {"page": {"hostname": host, "pathname": "/doc", "title": "Quarterly plan - Northwind"},
                              "target": {"label": "Approve"}}}
        out = harden_browser_event(event, {**config, "excluded_apps": [], "excluded_title_patterns": []})
        assert ("Quarterly plan" not in json.dumps(out)) is expected, (pattern, host)


def test_work_text_title_words_use_the_same_pattern_rule(monkeypatch):
    from unittest import mock

    from server import capture_exclusions, work_text_capture

    with mock.patch.object(capture_exclusions, "current",
                           lambda: {"hosts": [], "title_words": ["pay(roll|slip)"], "apps": []}):
        assert not work_text_capture._host_allowed("hr.example.com", "Payslip December", "/doc")
        assert work_text_capture._host_allowed("hr.example.com", "Team calendar", "/doc")
