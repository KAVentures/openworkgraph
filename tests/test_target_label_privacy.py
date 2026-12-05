"""Cross-projection target label safety and evidence attribution contracts."""
from copy import deepcopy

import pytest

from shared.core.contextualizer import contextualize_event
from shared.core.normalizer import normalize_event, safe_action_label
from shared.core.semantic_actions import safe_semantic_action_label, safe_target_text_fields


def _event(target):
    return {
        "event_id": "observed-1", "observed_at": "2026-01-01T10:00:00Z",
        "event_type": "browser_click", "app": "Chrome", "window_title": "Work queue",
        "metadata": {"source": "browser", "action": "click", "target": target},
    }


@pytest.mark.parametrize("target", [
    {"label": "Send", "secure": True},
    {"label": "Send", "type": "PASSWORD"},
    {"label": "Send", "subrole": "AXSecureTextField"},
    {"label": "Approve", "description": "password control"},
    {"label": "Send", "help": "x"*300 + " one-time code"},
    {"label": "Skicka", "identifier": "lösenord"},
    {"label": "Godkänn", "title": "engångskod"},
    {"label": "Save", "name": "credit card"},
    {"label": "Send", "description": {"untrusted": "text"}},
    {"label": ["Send"]},
    {"label": "Send", "title": "x"*4097},
])
def test_secure_or_malformed_control_label_is_omitted_in_every_projection(target):
    raw = _event(target)
    original = deepcopy(raw)
    assert safe_target_text_fields(target) == ()
    assert safe_action_label(target) == ""
    assert safe_semantic_action_label(target) == ""
    operational = normalize_event(raw)
    assert not operational["metadata"].get("target", {}).get("label")
    assert not operational["metadata"].get("target", {}).get("title")
    context = contextualize_event(raw)
    assert context["target_label"] == ""
    assert context["event_id"] == operational["event_id"] == raw["event_id"]
    assert raw == original


@pytest.mark.parametrize("target,operational,semantic,rich", [
    ({"label": "Approve invoice 123"}, "Approve invoice", "Approve invoice", "Approve invoice 123"),
    ({"title": "Open account Example"}, "Open account", "Open account", "Open account Example"),
    ({"label": "New repository"}, "New repository", "Create repository", "New repository"),
    ({"label": "Skicka meddelande"}, "", "Send", "Skicka meddelande"),
    ({"label": "Öppna konto"}, "", "Open account", "Öppna konto"),
    ({"label": "Send", "description": "invoice approval"}, "Send", "Send", "Send"),
    ({"label": "Approve", "description": "invoice"}, "Approve", "Approve", "Approve"),
    ({"label": "Open", "description": "account"}, "", "", "Open"),
    ({"label": "Open invoice and account"}, "", "", "Open invoice and account"),
    ({"label": "Open ärende"}, "", "Open ticket", "Open ärende"),
    ({"label": "   ", "title": "Save  draft"}, "Save", "Save", "Save draft"),
])
def test_safe_labels_keep_existing_vocabulary_without_combining_unrelated_fields(target, operational, semantic, rich):
    event = _event(target)
    original = deepcopy(event)
    assert safe_action_label(target) == operational
    assert safe_semantic_action_label(target) == semantic
    projected = normalize_event(event)
    assert projected["metadata"].get("target", {}).get("label", "") == operational
    assert contextualize_event(event)["target_label"] == rich
    assert event == original


@pytest.mark.parametrize("target", [None, [], ["Send"], "Send", 7, True])
def test_malformed_target_container_is_not_interpreted_as_a_label(target):
    assert safe_target_text_fields(target) == ()
    assert safe_action_label(target) == ""
    assert safe_semantic_action_label(target) == ""
    assert contextualize_event(_event(target))["target_label"] == ""
    assert not normalize_event(_event(target))["metadata"].get("target")


def test_fixed_labels_never_copy_arbitrary_modifiers_and_target_values_are_not_inspected():
    target = {"label": "Send private customer message", "value": "password",
              "typed_value": "secret", "role": "button"}
    event = _event(target)
    assert safe_semantic_action_label(target) == safe_action_label(target) == "Send"
    context = contextualize_event(event)
    assert context["target_label"] == "Send private customer message"
    assert "secret" not in repr(context)
    assert "secret" not in repr(normalize_event(event))


@pytest.mark.parametrize("host,title,expected", [
    ("mail.google.com", "GitHub pull request notification", "Gmail"),
    ("dashboard.stripe.com", "Invoice from Salesforce", "Stripe"),
    ("acme.zendesk.com", "ChatGPT support discussion", "Zendesk"),
    ("acme.atlassian.net", "Confluence note linked in Jira", "Jira"),
    ("support.customer.internal", "Github repository notification", "support.customer.internal"),
    ("notlovable.dev", "Lovable clone", "notlovable.dev"),
    ("notslack.com", "", "notslack.com"),
    ("notsalesforce.com", "Salesforce", "notsalesforce.com"),
    ("notforce.com", "", "notforce.com"),
    ("notfigma.com", "", "notfigma.com"),
    ("notlinear.app", "Linear", "notlinear.app"),
    ("nothubspot.com", "HubSpot", "nothubspot.com"),
    ("notsharepoint.com", "", "notsharepoint.com"),
    ("notnotion.so", "", "notnotion.so"),
    ("notatlassian.net", "Jira", "notatlassian.net"),
    ("www.github.com", "Gmail", "GitHub"),
    ("DASHBOARD.STRIPE.COM.", "ChatGPT", "Stripe"),
])
def test_observed_site_identity_precedes_unrelated_title_and_suffix_lookalikes(host, title, expected):
    from shared.core.normalizer import safe_surface
    event = _event({"label": "Save"})
    event["metadata"]["page"] = {"hostname": host, "title": title, "pathname": "/jira/issue/1"}
    assert safe_surface(app="Chrome", hostname=host, title=title, pathname="/jira/issue/1") == expected
    assert normalize_event(event)["app"] == expected
    assert contextualize_event(event)["surface"] == expected


@pytest.mark.parametrize("path,title,expected", [
    ("/document/d/example", "Google Sheets link", "Google Docs"),
    ("/spreadsheets/d/example", "Google Docs title", "Google Sheets"),
    ("/presentation/d/example", "Google Forms", "Google Slides"),
    ("/forms/d/example", "Google Docs", "Google Forms"),
    ("/documentary", "", "Google Workspace"),
    ("/", "Google Sheets", "Google Sheets"),
])
def test_workspace_observed_route_precedes_title(path, title, expected):
    from shared.core.normalizer import safe_surface
    assert safe_surface(app="Chrome", hostname="docs.google.com", pathname=path, title=title) == expected


def test_legacy_title_only_heuristic_and_native_app_fallback_remain_available():
    from shared.core.normalizer import safe_surface
    for title, expected in [
        ("Gmail - Inbox", "Gmail"),
        ("ChatGPT discussion of Google Docs", "ChatGPT"),
        ("Lovable GitHub link", "Lovable"),
        ("Linear task", "Linear"),
        ("nonlinear regression", "Browser"),
        ("Google Docs draft", "Google Docs"),
        ("Unknown title", "Browser"),
    ]:
        assert safe_surface(app="Chrome", title=title) == expected
    assert safe_surface(app="Native Inventory Tool", title="Quarterly report") == "Native Inventory Tool"
