"""Synthetic regression tests for privacy policy across projected payloads."""
from copy import deepcopy

import pytest

from shared.core.personal_chat_privacy import personal_chat_surface, suppress_personal_chat_evidence
from shared.core.private_browsing import suppress_private_browsing


@pytest.mark.parametrize("app", ["WhatsApp.exe", "SIGNAL.EXE", " Telegram.exe "])
def test_personal_chat_windows_process(app):
    assert personal_chat_surface(app=app)


@pytest.mark.parametrize("host", ["WEB.WHATSAPP.COM.:443", "web.telegram.org.:443", "messenger.com."])
def test_personal_chat_exact_dns_host_with_optional_port(host):
    assert personal_chat_surface(hostname=host)


@pytest.mark.parametrize("field", ["app", "container_app", "app_or_surface", "surface", "work_surface"])
def test_personal_chat_application_alias(field):
    row = {"app": "Workspace", "window_title": "Generic", "event_id": "e1", "target_label": "SECRET"}
    row[field] = "Signal"
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"
    assert "SECRET" not in str(suppress_personal_chat_evidence(row))


@pytest.mark.parametrize("field", ["window_title", "page_title", "context_title", "resource_title", "display_hint"])
def test_personal_chat_title_alias(field):
    row = {"app": "Chrome", "window_title": "Generic", "event_id": "e1", "target_label": "SECRET"}
    row[field] = "WhatsApp - SECRET"
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"
    assert "SECRET" not in str(suppress_personal_chat_evidence(row))


@pytest.mark.parametrize("page", [{"hostname": "web.whatsapp.com"}, {"title": "Telegram - SECRET"}])
def test_personal_chat_nested_page_cannot_be_shadowed(page):
    row = {"app": "Chrome", "window_title": "Generic", "page_host": "example.org",
           "browser_hostname": "example.org", "event_id": "e1", "target_label": "SECRET",
           "metadata": {"page": page, "target": {"label": "SECRET"}}}
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"
    assert "SECRET" not in str(suppress_personal_chat_evidence(row))


def test_personal_chat_secondary_host_alias():
    row = {"app": "Chrome", "window_title": "Generic", "page_host": "example.org",
           "browser_hostname": "web.whatsapp.com", "target_label": "SECRET"}
    assert suppress_personal_chat_evidence(row)["app"] == "Excluded"


@pytest.mark.parametrize("app,host", [("Signal Desktop Helper", "example.org"),
    ("Slack.exe", "app.slack.com"), ("Microsoft Teams", "teams.microsoft.com"),
    ("Chrome", "web.whatsapp.com.example.org"), ("Chrome", "notmessenger.com")])
def test_ordinary_or_similarly_named_apps_and_hosts_are_not_excluded(app, host):
    assert not personal_chat_surface(app=app, hostname=host)


@pytest.mark.parametrize("filter_fn,private", [
    (suppress_private_browsing, {"app": "Chrome", "window_title": "SECRET (Incognito)"}),
    (suppress_personal_chat_evidence, {"app": "Signal", "window_title": "SECRET"}),
])
def test_tuple_projection_does_not_bypass_exclusion(filter_fn, private):
    ordinary = {"app": "Chrome", "window_title": "Work ticket"}
    private = dict(private, event_id="e1", target_label="SECRET", duration_seconds=3)
    payload = {"rows": (ordinary, private), "next_cursor": "cursor"}
    original = deepcopy(payload)
    safe = filter_fn(payload)
    assert isinstance(safe["rows"], tuple)
    assert safe["rows"][0] == ordinary
    assert safe["rows"][1]["app"] == "Excluded"
    assert safe["rows"][1]["event_id"] == "e1"
    assert safe["rows"][1]["duration_seconds"] == 3
    assert safe["next_cursor"] == "cursor"
    assert "SECRET" not in str(safe)
    assert safe == filter_fn(safe)
    assert payload == original


@pytest.mark.parametrize("filter_fn,private", [
    (suppress_private_browsing, {"app": "Chrome", "window_title": "SECRET (Incognito)"}),
    (suppress_personal_chat_evidence, {"app": "Signal", "window_title": "SECRET"}),
])
@pytest.mark.parametrize("bad", [("SECRET",), {"SECRET"}, ["SECRET"], {"value": "SECRET"}])
def test_structural_allowlist_rejects_non_scalar_values(filter_fn, private, bad):
    safe = filter_fn(dict(private, event_id=bad, duration_seconds=bad))
    assert "event_id" not in safe
    assert "duration_seconds" not in safe
    assert "SECRET" not in str(safe)


@pytest.mark.parametrize("detail", ["compact", "rich"])
def test_hosted_projection_applies_both_exclusion_policies_before_redaction(detail):
    from gateway.plugin_redaction import project

    base = {"observed_at": "2026-12-01T10:00:00Z", "event_type": "browser_click",
            "source": "browser_extension", "app": "Chrome"}
    ordinary = dict(base, event_id="ordinary", window_title="Work ticket",
                    target_label="Open ticket")
    chat = dict(base, event_id="chat", window_title="Generic workspace",
                page_host="example.org", browser_hostname="web.whatsapp.com",
                target_label="Private message text", metadata={
                    "resource_reference": {"resource_ref": "owg:r:chatsecret"},
                })
    private = dict(base, event_id="private", window_title="Generic workspace",
                   page_title="Private window (Incognito)", target_label="Private tab text",
                   metadata={"resource_reference": {"resource_ref": "owg:r:tabsecret"}})
    raw = {"rows": (ordinary, chat, private), "next_cursor": "next"}
    original = deepcopy(raw)
    safe = project(raw, secret="synthetic-key", principal="actor", detail=detail)
    assert safe["next_cursor"] == "next"
    assert [row["event_id"] for row in safe["rows"]] == ["ordinary", "chat", "private"]
    assert safe["rows"][0]["target_label"] == "Open ticket"
    for row in safe["rows"][1:]:
        assert "window_title" not in row
        assert "target_label" not in row
        assert "resource_ref" not in row
        assert "metadata" not in row
    assert raw == original


@pytest.mark.parametrize("boundary", ["local", "gateway"])
@pytest.mark.parametrize("app,window_title,page,reason", [
    ("msedge.exe", "SECRET (InPrivate)", {"title": "Work", "hostname": "example.org"},
     "private_browser_window"),
    ("Chrome", "Work", {"title": "SECRET (Incognito)", "hostname": "example.org"},
     "private_browser_window"),
    ("Chrome", "WhatsApp - SECRET", {"title": "Work", "hostname": "example.org"},
     "personal_chat_default"),
    ("Chrome", "Work", {"title": "Work", "hostname": "web.whatsapp.com"},
     "personal_chat_default"),
    ("Signal.exe", "SECRET", {"title": "Work", "hostname": "example.org"},
     "personal_chat_default"),
])
def test_explicit_exclusion_at_persistence_before_reference_processing(
    monkeypatch, boundary, app, window_title, page, reason,
):
    from shared.core import browser_privacy as privacy

    def unexpected(*args, **kwargs):
        pytest.fail("Excluded events must not enter reference normalization or lookup")

    monkeypatch.setattr(privacy, "normalize_resource_reference", unexpected)
    monkeypatch.setattr(privacy, "remember_normalized_reference", unexpected)
    raw = {"event_id": "e1", "observed_at": "2026-12-01T10:00:00Z",
           "source": "browser_extension", "event_type": "browser_click",
           "session_id": "session-1", "device_id": "device-1", "duration_seconds": 3,
           "app": app, "window_title": window_title, "target_label": "SECRET",
           "screenshot_path": "/SECRET", "metadata": {
               "page": page, "target": {"label": "SECRET"},
               "resource_reference": {"locator": "SECRET"},
               "privacy": {"typed_values": False, "unexpected": "SECRET"},
           }}
    original = deepcopy(raw)
    config = {"business_object_references": True, "resource_reference_locators": True}
    harden = (lambda event: privacy.harden_browser_event(event, config)) if boundary == "local" else privacy.reharden_synced_browser_event
    safe = harden(raw)
    assert safe["app"] == "Excluded"
    assert safe["window_title"] == ""
    assert safe["event_id"] == "e1"
    assert safe["session_id"] == "session-1"
    assert safe["device_id"] == "device-1"
    assert safe["duration_seconds"] == 3
    assert safe["screenshot_path"] is None
    assert safe["metadata"]["excluded"] is True
    assert safe["metadata"]["excluded_by"] == reason
    assert safe["metadata"]["action"] == "click"
    assert "SECRET" not in str(safe)
    assert "resource_reference" not in safe["metadata"]
    assert harden(safe) == safe
    assert raw == original


def test_local_configured_exclusion_cannot_be_shadowed_and_is_idempotent():
    from shared.core.browser_privacy import harden_browser_event

    raw = {"event_id": "e1", "source": "browser_extension", "event_type": "browser_click",
           "app": "Chrome", "window_title": "Restricted SECRET",
           "metadata": {"page": {"title": "Work", "hostname": "example.org"},
                        "target": {"label": "SECRET"}}}
    safe = harden_browser_event(raw, {"excluded_title_patterns": ["Restricted"]})
    assert safe["app"] == "Excluded"
    assert safe["metadata"]["excluded"] is True
    assert safe["metadata"]["excluded_by"] == "never_record_list"
    assert "SECRET" not in str(safe)
    # A later config change is not evidence that the old event was observed.
    assert harden_browser_event(safe, {}) == safe


def test_legacy_browser_exclusion_stays_excluded_without_a_reason():
    from shared.core.browser_privacy import harden_browser_event, reharden_synced_browser_event

    raw = {"event_id": "e1", "source": "browser_extension", "event_type": "browser_click",
           "app": "Excluded", "window_title": "", "metadata": {
               "source": "browser_extension", "excluded": True, "target": {"label": "SECRET"},
           }}
    for harden in (lambda event: harden_browser_event(event, {}), reharden_synced_browser_event):
        safe = harden(raw)
        assert safe["metadata"]["excluded"] is True
        assert safe["metadata"]["excluded_by"] == "previously_excluded"
        assert "SECRET" not in str(safe)
        assert harden(safe) == safe


def test_gateway_preserves_ordinary_desktop_aggregate_exclusion():
    from shared.core.browser_privacy import reharden_synced_browser_event

    raw = {"app": "Excluded", "window_title": "", "event_type": "focus_span",
           "metadata": {"excluded": True, "excluded_by": "never_record_list", "time": 120}}
    assert reharden_synced_browser_event(raw) == raw


@pytest.mark.parametrize("event", [
    {"app": "msedge.exe", "window_title": "SECRET (InPrivate)"},
    {"app": "Chrome", "window_title": "Work", "metadata": {
        "page": {"hostname": "web.whatsapp.com"}}},
    {"app": "Signal.exe", "window_title": "SECRET"},
    {"app": "Excluded", "window_title": "SECRET", "metadata": {
        "excluded": True, "excluded_by": "private_browser_window"}},
])
@pytest.mark.parametrize("share_excluded", [False, True])
@pytest.mark.parametrize("share_metadata", [False, True])
def test_device_policy_excludes_before_stripping_identity(event, share_excluded, share_metadata):
    from connector.policy import prepare_event_for_gateway

    raw = {"event_id": "evt-1", "observed_at": "2026-12-01T10:00:00Z",
           "source": "browser_extension", "event_type": "browser_click",
           "session_id": "session-1", "duration_seconds": 3, **deepcopy(event)}
    raw.setdefault("metadata", {})["target"] = {"label": "SECRET"}
    raw["metadata"]["resource_reference"] = {"resource_ref": "owg:r:secret"}
    before = deepcopy(raw)
    result = prepare_event_for_gateway(raw, {
        "share_excluded": share_excluded, "share_window_titles": False,
        "share_metadata": share_metadata, "strip_metadata_keys": ["page"],
    })
    assert raw == before
    if not share_excluded:
        assert result is None
        return
    assert result["app"] == "Excluded"
    assert result["window_title"] == ""
    assert result["event_id"] == "evt-1"
    assert result["session_id"] == "session-1"
    assert result["duration_seconds"] == 3
    assert "secret" not in str(result).lower()
    assert result["metadata"]["gateway_sync"]["raw_metadata_preserved"] is False
    if not share_metadata:
        assert set(result["metadata"]) == {"gateway_sync"}


def test_device_policy_does_not_restore_restricted_ordinary_work_metadata():
    from connector.policy import prepare_event_for_gateway

    raw = {"event_id": "normal", "app": "Slack", "window_title": "Work ticket",
           "event_type": "focus_span", "metadata": {"target": {"label": "Open ticket"}}}
    safe = prepare_event_for_gateway(raw, {"share_window_titles": False, "share_metadata": False})
    assert safe["app"] == "Slack"
    assert safe["window_title"] == ""
    assert set(safe["metadata"]) == {"gateway_sync"}


@pytest.mark.parametrize("identity", [
    {"app": "msedge.exe", "window_title": "SECRET (InPrivate)"},
    {"app": "Chrome", "window_title": "Work", "metadata": {
        "page": {"hostname": "web.whatsapp.com"}}},
    {"app": "Excluded", "window_title": "SECRET", "metadata": {
        "excluded": True, "excluded_by": "personal_chat_default"}},
])
def test_direct_device_upload_projection_never_transmits_private_content(identity):
    from connector.cloud_privacy import project_event_for_upload

    raw = {"event_id": "evt-1", "source": "browser_extension",
           "event_type": "browser_click", **deepcopy(identity)}
    raw.setdefault("metadata", {})["target"] = {"label": "SECRET"}
    raw["metadata"]["resource_reference"] = {"resource_ref": "owg:r:secret"}
    original = deepcopy(raw)
    safe = project_event_for_upload(raw, secret="synthetic-device-secret-for-test")
    assert safe["event_id"] == "evt-1"
    assert safe["app"] == "Excluded"
    assert safe["window_title"] == ""
    assert safe["metadata"]["excluded"] is True
    assert "target" not in safe["metadata"]
    assert "resource_reference" not in safe["metadata"]
    assert "SECRET" not in str(safe)
    assert raw == original


@pytest.mark.parametrize("entry", ["redact_for_display", "redact_for_display_now"])
@pytest.mark.parametrize("active_ai_request", [False, True])
def test_local_presentation_enforces_exclusions_before_optional_redaction(monkeypatch, entry, active_ai_request):
    from server import privacy_pipeline, ai_context

    # Test the non-optional boundary in isolation from name dictionaries.
    monkeypatch.setattr(privacy_pipeline, "_redactor", lambda value: value)
    monkeypatch.setattr(ai_context, "ai_request_active", lambda: active_ai_request)
    ordinary = {"event_id": "work", "app": "Slack", "window_title": "Work ticket"}
    chat = {"event_id": "chat", "app": "Chrome", "window_title": "Work",
            "metadata": {"page": {"hostname": "web.whatsapp.com"},
                         "target": {"label": "PRIVATE CHAT SECRET"}}}
    private = {"event_id": "private", "app": "msedge.exe", "window_title": "Work",
               "metadata": {"page": {"title": "SECRET (InPrivate)"}}}
    raw = {"rows": [ordinary, chat, private], "next_cursor": "next"}
    original = deepcopy(raw)
    safe = getattr(privacy_pipeline, entry)(raw)
    assert safe["next_cursor"] == "next"
    assert safe["rows"][0] == ordinary
    assert [row["event_id"] for row in safe["rows"]] == ["work", "chat", "private"]
    assert safe["rows"][1]["app"] == safe["rows"][2]["app"] == "Excluded"
    assert "SECRET" not in str(safe)
    assert raw == original


@pytest.mark.parametrize("outer", [list, tuple])
@pytest.mark.parametrize("points_type", [list, tuple])
def test_pointer_trajectory_disclosure_handles_both_sequence_types(outer, points_type):
    from server.privacy_pipeline import summarize_pointer_trajectories

    points = points_type([points_type([0, .1, .2]), points_type([45, .2, .3])])
    raw = {"rows": outer([{"event_id": "point-event",
                           "event_type": "browser_pointer_trajectory",
                           "metadata": {"points": points, "sample_hz": 10}}])}
    original = deepcopy(raw)
    safe = summarize_pointer_trajectories(raw)
    assert isinstance(safe["rows"], outer)
    assert safe["rows"][0]["event_id"] == "point-event"
    assert safe["rows"][0]["metadata"] == {
        "sample_hz": 10, "point_count": 2, "duration_ms": 45, "raw_points_shared": False,
    }
    assert summarize_pointer_trajectories(safe) == safe
    assert raw == original


@pytest.mark.parametrize("event,reason", [
    ({"app": "Browser", "window_title": "SECRET (InPrivate)",
      "metadata": {"container_app": "msedge.exe"}}, "private_browser_window"),
    ({"app": "Workspace", "window_title": "SECRET",
      "metadata": {"container_app": "Signal.exe"}}, "personal_chat_default"),
])
def test_original_container_identity_survives_normalized_aliases(event, reason):
    from shared.core.private_browsing import explicit_surface_exclusion_reason

    assert explicit_surface_exclusion_reason(event) == reason
    ordinary = dict(event, window_title="Work ticket", metadata={"container_app": "Slack"})
    assert explicit_surface_exclusion_reason(ordinary) is None


@pytest.mark.parametrize("derive", ["normalize_event", "contextualize_event"])
@pytest.mark.parametrize("identity,reason", [
    ({"app": "msedge.exe", "window_title": "SECRET (InPrivate)"}, "private_browser_window"),
    ({"app": "Signal.exe", "window_title": "SECRET"}, "personal_chat_default"),
    ({"app": "Excluded", "window_title": "SECRET",
      "metadata": {"excluded": True, "excluded_by": "private_browser_window"}},
     "private_browser_window"),
])
def test_standalone_derivation_cannot_reintroduce_explicitly_excluded_text(derive, identity, reason):
    from shared.core import normalizer, contextualizer

    raw = {"event_id": "e1", "source": "desktop", "observed_at": "2026-12-01T10:00:00Z",
           "event_type": "focus_span", "duration_seconds": 4.0, "session_id": "s1",
           **deepcopy(identity)}
    raw.setdefault("metadata", {})["target"] = {"label": "SECRET"}
    raw["metadata"]["page"] = {"hostname": "example.org", "title": "SECRET"}
    original = deepcopy(raw)
    fn = normalizer.normalize_event if derive == "normalize_event" else contextualizer.contextualize_event
    safe = fn(raw)
    assert safe["event_id"] == "e1"
    assert safe["session_id"] == "s1"
    assert safe.get("app", safe.get("surface")) == "Excluded"
    assert safe["metadata"]["excluded"] is True
    assert safe["metadata"]["excluded_by"] == reason
    assert "SECRET" not in str(safe)
    assert raw == original


@pytest.mark.parametrize("metadata", [None, {}, {"excluded": False},
    {"page": {"hostname": "example.org", "title": "SYNTHETIC_SECRET"},
     "target": {"label": "SYNTHETIC_SECRET"}},
    {"excluded_by": "private_browser_window", "excluded": False}])
def test_browser_excluded_sentinel_survives_metadata_stripping(metadata):
    from shared.core.browser_privacy import harden_browser_event, reharden_synced_browser_event
    from shared.core.private_browsing import browser_or_explicit_exclusion_reason

    raw = {"event_id": "e1", "app": "Excluded", "window_title": "SYNTHETIC_SECRET",
           "event_type": "browser_click", "source": "browser_extension",
           "metadata": deepcopy(metadata), "screenshot_path": "/SYNTHETIC_SECRET"}
    original = deepcopy(raw)
    assert browser_or_explicit_exclusion_reason(raw) == "previously_excluded"
    for harden in (lambda event: harden_browser_event(event, {}), reharden_synced_browser_event):
        result = harden(raw)
        assert result["app"] == "Excluded"
        assert result["window_title"] == ""
        assert result["metadata"]["excluded"] is True
        assert result["metadata"]["excluded_by"] == "previously_excluded"
        assert result["metadata"]["action"] == "click"
        assert result["screenshot_path"] is None
        assert "SYNTHETIC_SECRET" not in repr(result)
        assert harden(result) == result
    assert raw == original


@pytest.mark.parametrize("share_metadata", [False, True])
def test_excluded_browser_sentinel_is_safe_through_sync_projection(share_metadata):
    from connector.policy import prepare_event_for_gateway
    from connector.cloud_privacy import project_event_for_upload
    from shared.core.browser_privacy import reharden_synced_browser_event

    raw = {"event_id": "e1", "app": "Excluded", "window_title": "SYNTHETIC_SECRET",
           "event_type": "browser_click", "source": "browser_extension",
           "metadata": {"target": {"label": "SYNTHETIC_SECRET"}}}
    assert prepare_event_for_gateway(raw, {}) is None
    prepared = prepare_event_for_gateway(raw, {"share_excluded": True, "share_metadata": share_metadata})
    assert prepared["app"] == "Excluded"
    if not share_metadata:
        assert set(prepared["metadata"]) == {"gateway_sync"}
    assert "SYNTHETIC_SECRET" not in repr(prepared)
    # Test the direct device projection independently of sharing policy.
    for event in (raw, prepared):
        projected = project_event_for_upload(event, secret="synthetic-regression-secret")
        assert "SYNTHETIC_SECRET" not in repr(projected)
        stored = reharden_synced_browser_event(projected)
        assert stored["metadata"]["excluded"] is True
        assert stored["metadata"]["excluded_by"] == "previously_excluded"
        assert stored["metadata"]["gateway_sync"] == projected["metadata"]["gateway_sync"]
        assert reharden_synced_browser_event(stored) == stored


def test_exclusion_keeps_only_bounded_sync_provenance_without_forging_attestation():
    from shared.core.browser_privacy import reharden_synced_browser_event

    raw = {"app": "Excluded", "event_type": "browser_click", "metadata": {
        "gateway_sync": {"source": "SYNTHETIC_SECRET", "device_redaction_version": "SYNTHETIC_SECRET",
                         "raw_metadata_preserved": True, "preview_text_dropped": "SYNTHETIC_SECRET",
                         "additional": "SYNTHETIC_SECRET"}}}
    safe = reharden_synced_browser_event(raw)
    assert safe["metadata"]["gateway_sync"] == {"raw_metadata_preserved": False}
    assert "SYNTHETIC_SECRET" not in repr(safe)
    assert reharden_synced_browser_event(safe) == safe


@pytest.mark.parametrize("event", [
    {"app": "Excluded", "event_type": "focus_span", "source": "desktop",
     "metadata": {"excluded": True, "time": 12}},
    {"app": "Chrome", "event_type": "browser_click", "metadata": {}},
    {"app": "Excluded tools", "event_type": "browser_click", "metadata": {}},
])
def test_metadata_independent_exclusion_requires_exact_browser_sentinel(event):
    from shared.core.private_browsing import browser_or_explicit_exclusion_reason
    assert browser_or_explicit_exclusion_reason(event) is None


@pytest.mark.parametrize("derive", ["normalize_event", "contextualize_event"])
@pytest.mark.parametrize("metadata", [{}, {"target": {"label": "SYNTHETIC_SECRET"}}, None])
def test_stripped_browser_exclusion_safe_in_standalone_derivation(derive, metadata):
    from shared.core import normalizer, contextualizer

    raw = {"event_id": "e1", "app": "Excluded", "source": "browser_extension",
           "event_type": "browser_click", "window_title": "SYNTHETIC_SECRET",
           "observed_at": "2026-12-01T10:00:00Z", "duration_seconds": 4,
           "metadata": deepcopy(metadata)}
    original = deepcopy(raw)
    module = normalizer if derive == "normalize_event" else contextualizer
    safe = getattr(module, derive)(raw)
    assert safe.get("app", safe.get("surface")) == "Excluded"
    assert safe["metadata"]["excluded"] is True
    assert safe["metadata"]["excluded_by"] == "previously_excluded"
    assert "SYNTHETIC_SECRET" not in repr(safe)
    assert raw == original


@pytest.mark.parametrize("metadata,expected", [
    ({"event_type": "browser_click"}, "previously_excluded"),
    ({"event_type": "browser_click", "excluded": True, "excluded_by": "never_record_list"},
     "never_record_list"),
    ({"event_type": "focus_span", "excluded": True, "excluded_by": "never_record_list"}, None),
])
def test_browser_exclusion_classifier_understands_context_event_schema(metadata, expected):
    from shared.core.private_browsing import browser_or_explicit_exclusion_reason

    assert browser_or_explicit_exclusion_reason({
        "surface": "Excluded", "metadata": metadata,
    }) == expected
