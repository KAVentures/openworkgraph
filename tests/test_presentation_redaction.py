from __future__ import annotations

import importlib
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _set_owner(monkeypatch, presentation):
    monkeypatch.setattr(
        presentation,
        "_load_config",
        lambda: {
            "owner_aliases": ["Koyar Afrasyab", "Koyar"],
            "owner_emails": ["koyar@example.com"],
            "owner_phones": ["+46 70 111 22 33"],
        },
    )
    monkeypatch.setattr(presentation, "_windows_display_name", lambda: "")
    monkeypatch.setattr(presentation, "_posix_display_name", lambda: "")
    monkeypatch.setattr(presentation.getpass, "getuser", lambda: "")
    presentation._OWNER_CACHE.clear()


def test_redaction_masks_identifiers_without_losing_workflow_words(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)

    payload = {
        "surface": "Gmail",
        "window_title": "Contract renewal - Anna Svensson <anna.svensson@acme.com> - Gmail",
        "label": "Reply to Anna Svensson",
        "note": "Call +46 70 123 45 67 after review",
        "event_id": "evt-123",
        "duration_seconds": 12.5,
    }
    safe = presentation.redact_for_display(payload)
    blob = json.dumps(safe, ensure_ascii=False)

    assert "anna.svensson@acme.com" not in blob.lower()
    assert "Anna Svensson" not in blob
    assert "+46 70 123 45 67" not in blob
    assert "EMAIL_" in blob
    assert "PERSON_" in blob
    assert "PHONE_" in blob
    assert "Contract renewal" in safe["window_title"]
    assert "Gmail" in safe["window_title"]
    assert safe["label"].startswith("Reply to PERSON_")
    assert safe["event_id"] == "evt-123"
    assert safe["duration_seconds"] == 12.5


def test_display_name_is_masked_even_when_email_localpart_is_initials(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)

    safe = presentation.redact_for_display({
        "surface": "Gmail",
        "window_title": "Contract renewal - Anna Svensson <a.s@acme.com> - Gmail",
    })
    assert "Anna Svensson" not in safe["window_title"]
    assert "a.s@acme.com" not in safe["window_title"].lower()
    assert "PERSON_" in safe["window_title"]
    assert "EMAIL_" in safe["window_title"]
    assert "Contract renewal" in safe["window_title"]


def test_email_title_name_is_masked_even_without_email_address(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)

    safe = presentation.redact_for_display({
        "app": "Google Chrome",
        "window_title": "Question - Anna Svensson - Gmail",
        "event_type": "focus_span",
    })
    assert "Anna Svensson" not in safe["window_title"]
    assert "PERSON_" in safe["window_title"]
    assert "Question" in safe["window_title"]
    assert "Gmail" in safe["window_title"]


def test_owner_name_is_owner_everywhere_without_changing_structure(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)
    _set_owner(monkeypatch, presentation)

    payload = {
        "app": "Google Chrome",
        "window_title": "Koyar Afrasyab - Google Chrome",
        "metadata": {
            "target": {"role": "button", "label": "Koyar"},
            "action": "click",
        },
        "event_id": "owner-1",
        "duration_seconds": 3.0,
    }
    before = json.loads(json.dumps(payload))
    safe = presentation.redact_for_display(payload)

    assert payload == before
    assert "Koyar" not in json.dumps(safe)
    assert "OWNER" in safe["window_title"]
    assert safe["metadata"]["target"]["label"] == "OWNER"
    assert safe["event_id"] == "owner-1"
    assert safe["duration_seconds"] == 3.0


def test_owner_contact_details_use_owner_tokens(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)
    _set_owner(monkeypatch, presentation)

    safe = presentation.redact_for_display({
        "surface": "Gmail",
        "label": "Koyar Afrasyab <koyar@example.com> call +46 70 111 22 33",
    })["label"]
    assert "Koyar" not in safe
    assert "koyar@example.com" not in safe
    assert "+46 70 111 22 33" not in safe
    assert "OWNER" in safe
    assert "OWNER_EMAIL" in safe
    assert "OWNER_PHONE" in safe


def test_gmail_checkbox_masks_sender_but_keeps_subject(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)
    _set_owner(monkeypatch, presentation)

    payload = {
        "surface": "Gmail",
        "page": {"hostname": "mail.google.com", "title": "Inbox - Gmail"},
        "metadata": {
            "action": "click",
            "target": {
                "role": "checkbox",
                "label": "Select Anna Svensson, Contract renewal with Koyar Afrasyab",
            },
        },
    }
    safe = presentation.redact_for_display(payload)
    label = safe["metadata"]["target"]["label"]
    assert "Anna Svensson" not in label
    assert "Koyar" not in label
    assert label.startswith("Select PERSON_")
    assert "Contract renewal with OWNER" in label


def test_learned_person_is_masked_in_later_subject_without_storing_literal_name(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)

    from server.privacy_pipeline import learn_persistent_identities
    learn_persistent_identities({"surface": "Gmail", "label": "Reply to Sarah Johnson"})
    registry_path = tmp_path / ".presentation_people.json"
    assert registry_path.exists()
    assert "Sarah" not in registry_path.read_text(encoding="utf-8")

    importlib.reload(presentation)
    later = presentation.redact_for_display({
        "surface": "Gmail",
        "label": "Select Bob Smith, Update from Sarah Johnson",
    })["label"]
    assert "Bob Smith" not in later
    assert "Sarah Johnson" not in later
    assert "Update from" in later
    assert later.count("PERSON_") >= 2


def test_redaction_is_pure_and_preserves_event_structure(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)

    raw = {
        "events": [
            {
                "event_id": "e1",
                "observed_at": "2026-09-17T08:00:00+00:00",
                "session_id": "s1",
                "device_id": "d1",
                "app": "Google Chrome",
                "window_title": "Question - Anna Svensson - Gmail",
                "event_type": "focus_span",
                "duration_seconds": 31.0,
                "metadata": {"activity": {"keypress_count": 18, "click_count": 2}},
            },
            {
                "event_id": "e2",
                "observed_at": "2026-09-17T08:00:31+00:00",
                "session_id": "s1",
                "device_id": "d1",
                "app": "Google Chrome",
                "window_title": "Question - Anna Svensson - Gmail",
                "event_type": "browser_click",
                "duration_seconds": 0.0,
                "metadata": {"action": "click", "target": {"label": "Send to anna.svensson@acme.com"}},
            },
        ]
    }
    before = json.loads(json.dumps(raw))
    safe = presentation.redact_for_display(raw)

    assert raw == before
    assert len(safe["events"]) == len(raw["events"])
    for original, shown in zip(raw["events"], safe["events"]):
        for key in ("event_id", "observed_at", "session_id", "device_id", "event_type", "duration_seconds"):
            assert shown[key] == original[key]
    assert safe["events"][0]["metadata"]["activity"] == raw["events"][0]["metadata"]["activity"]


def test_existing_privacy_token_after_person_cue_is_idempotent(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)

    assert not presentation._looks_like_person_name("PERSON_ABCDEF", allow_single=True)
    safe = presentation.redact_for_display({
        "surface": "Gmail",
        "label": "Reply to PERSON_ABCDEF",
    })
    assert safe["label"] == "Reply to PERSON_ABCDEF"


def test_titles_keep_context_with_sensitive_details_tokenized_at_rest(isolated_evidence_db):
    import server.presentation as presentation

    db = isolated_evidence_db
    importlib.reload(presentation)
    db.init_db()

    event = {
        "event_id": "raw1",
        "observed_at": "2026-09-17T08:00:00+00:00",
        "device_id": "d1",
        "session_id": "s1",
        "app": "Google Chrome",
        "window_title": "Contract renewal - Anna Svensson <anna.svensson@acme.com> - Gmail",
        "event_type": "browser_click",
        "duration_seconds": 0.0,
        "metadata": {
            "source": "browser_extension",
            "action": "click",
            "page": {"hostname": "mail.google.com", "title": "Contract renewal - Anna Svensson <anna.svensson@acme.com> - Gmail"},
            "target": {"label": "Reply to Anna Svensson"},
        },
    }
    db.insert_events([event])
    stored = db.rows("SELECT * FROM events WHERE event_id = ?", ("raw1",))[0]
    shown = presentation.redact_for_display(stored)

    # v0.108: the title keeps its context; name and address become stable tokens.
    assert re.fullmatch(r"Contract renewal - PERSON_[0-9A-F]{6} <EMAIL_[0-9A-F]{6}> - Gmail", stored["window_title"])
    assert stored["metadata"]["page"]["title"] == stored["window_title"]
    assert stored["metadata"]["page"]["surface"] == "Gmail"
    assert stored["metadata"]["privacy"]["titles"] == "kept_with_sensitive_details_tokenized"
    assert re.fullmatch(r"Reply to PERSON_[0-9A-F]{6}", stored["metadata"]["target"]["label"])
    assert "Anna" not in json.dumps(stored) and "anna.svensson" not in json.dumps(stored).lower()
    assert shown["window_title"] == stored["window_title"]  # display redaction is idempotent
    assert stored["event_id"] == shown["event_id"] == "raw1"
    assert stored["event_type"] == shown["event_type"] == "browser_click"


def test_same_identifier_gets_stable_pseudonym_across_reload(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)

    first = presentation.redact_for_display({"label": "Send to anna.svensson@acme.com"})["label"]
    first_token = next(part for part in first.split() if part.startswith("EMAIL_"))

    importlib.reload(presentation)
    second = presentation.redact_for_display({"label": "Reply to anna.svensson@acme.com"})["label"]
    second_token = next(part for part in second.split() if part.startswith("EMAIL_"))
    assert first_token == second_token


def test_dates_and_workflow_metrics_are_not_mistaken_for_phone_numbers(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    import server.presentation as presentation
    importlib.reload(presentation)

    payload = {
        "label": "Review due 2026-09-17",
        "observed_at": "2026-09-17T08:31:00+00:00",
        "keypress_count": 12345,
        "duration_seconds": 70.0,
    }
    assert presentation.redact_for_display(payload) == payload


def test_presentation_layer_cannot_enter_capture_or_inference_path():
    protected = [
        "collector/main.py",
        "collector/interactions.py",
        "normalizer.py",
        "contextualizer.py",
        "server/db.py",
        "server/analytics.py",
    ]
    for rel in protected:
        source = (ROOT / rel).read_text(encoding="utf-8")
        assert "server.presentation" not in source
        assert "redact_for_display" not in source


def test_api_and_export_routes_apply_redaction_after_computation():
    source = (ROOT / "server" / "main.py").read_text(encoding="utf-8")
    assert "return redact_for_display(result)" in source
    assert 'redact_for_display({"events": search_events' in source
    assert "payload = redact_for_display(build_export_payload" in source


@pytest.mark.parametrize("newest", [None, 1])
def test_candidate_tasks_are_redacted_after_they_are_computed(monkeypatch, newest):
    from server import main
    raw = {"tasks": [{"label": "Reply to person@example.com", "last_seen": "2026-01-02T00:00:00Z"}], "patterns": [], "inference": {}}
    monkeypatch.setattr(main, "candidate_tasks", lambda **_: raw)
    shown = json.dumps(main.get_candidate_tasks(newest=newest))
    assert "Reply to" in shown and "person@example.com" not in shown


def test_macos_release_uses_single_embedded_launcher_and_ditto():
    source = (ROOT / "scripts" / "build_macos_release.sh").read_text(encoding="utf-8")
    assert "__OPENWORKGRAPH_PAYLOAD_BELOW__" in source
    assert "/usr/bin/ditto -c -k --keepParent" in source
    assert '.openworkgraph-src/START_ON_MAC.command' not in source
