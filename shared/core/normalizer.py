from __future__ import annotations

"""Privacy-safe operational normalization.

Raw evidence remains untouched. This module derives a content-minimized
representation for task inference, MCP/API, and long-lived operational analytics.
Identity fields are preserved so multi-device/actor data never collapses together.
"""

import hashlib
import re
from typing import Any

from .browser_utils import is_browser_app
from .semantic_actions import safe_target_text_fields


def _clean(value: Any, limit: int = 500) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _pseudonym(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="ignore")).hexdigest()[:8]


def _domain_is(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


# Ordered stable provider labels; a domain suffix is accepted only at a
# DNS label boundary. The observed hostname takes precedence over page text.
_DOMAIN_SURFACES = (
    ("lovable.dev", "Lovable"), ("github.com", "GitHub"),
    ("drive.google.com", "Google Drive"),
    ("notion.so", "Notion"), ("notion.com", "Notion"),
    ("slack.com", "Slack"), ("sharepoint.com", "SharePoint"),
    ("figma.com", "Figma"), ("linear.app", "Linear"),
    ("zendesk.com", "Zendesk"), ("shopify.com", "Shopify"),
    ("myshopify.com", "Shopify"), ("netsuite.com", "NetSuite"),
    ("stripe.com", "Stripe"), ("fortnox.se", "Fortnox"),
    ("salesforce.com", "Salesforce"), ("force.com", "Salesforce"),
    ("hubspot.com", "HubSpot"),
    ("service-now.com", "ServiceNow"), ("asana.com", "Asana"),
    ("onedrive.live.com", "OneDrive"), ("1drv.ms", "OneDrive"),
    ("dropbox.com", "Dropbox"), ("box.com", "Box"),
    ("trello.com", "Trello"), ("miro.com", "Miro"),
    ("airtable.com", "Airtable"), ("canva.com", "Canva"),
    ("freshdesk.com", "Freshdesk"), ("pipedrive.com", "Pipedrive"),
    ("monday.com", "monday.com"), ("zoom.us", "Zoom"),
    ("gitlab.com", "GitLab"), ("dev.azure.com", "Azure DevOps"), ("clickup.com", "ClickUp"),
)

# Retain the previous title-only precedence for old observations.
_TITLE_SURFACES = (
    ("chatgpt", "ChatGPT"), ("lovable", "Lovable"), ("github", "GitHub"),
    ("gmail", "Gmail"), ("google drive", "Google Drive"), ("notion", "Notion"),
    ("slack", "Slack"), ("microsoft teams", "Microsoft Teams"),
    ("outlook", "Outlook"), ("sharepoint", "SharePoint"), ("figma", "Figma"),
    ("linear", "Linear"), ("zendesk", "Zendesk"),
    ("salesforce", "Salesforce"), ("hubspot", "HubSpot"),
    ("google docs", "Google Docs"), ("google sheets", "Google Sheets"),
    ("google slides", "Google Slides"),
)

# Public product names that may be shown in workflow views. Any other app or site there stays "Work surface N".
PRODUCT_SURFACES = {name.casefold(): name for name in (
    *(name for _, name in _DOMAIN_SURFACES), *(name for _, name in _TITLE_SURFACES),
    "Google Forms", "Google Calendar", "Google Meet", "Jira", "Confluence", "Microsoft 365", "OneNote",
    "Microsoft Excel", "Microsoft Word", "Microsoft PowerPoint", "Microsoft Outlook", "Microsoft OneNote", "Microsoft Access",
    "Visual Studio Code", "Cursor", "Finder", "Notes", "Preview", "Numbers", "Pages", "Keynote", "Adobe Acrobat", "SAP Logon",
)}


def safe_surface(*, app: str = "", hostname: str = "", pathname: str = "", title: str = "") -> str:
    host = _clean(hostname).lower().strip(".")
    path = _clean(pathname, 300).lower()
    low_title = _clean(title).lower()
    if host:
        if host in {"chatgpt.com", "chat.openai.com"}:
            return "ChatGPT"
        if host == "mail.google.com":
            return "Gmail"
        if host == "docs.google.com":
            for prefix, label in (
                ("/spreadsheets", "Google Sheets"), ("/document", "Google Docs"),
                ("/presentation", "Google Slides"), ("/forms", "Google Forms"),
            ):
                if path == prefix or path.startswith(prefix + "/"):
                    return label
            for marker, label in (
                ("google sheets", "Google Sheets"), ("google docs", "Google Docs"),
                ("google slides", "Google Slides"), ("google forms", "Google Forms"),
            ):
                if marker in low_title:
                    return label
            return "Google Workspace"
        if host in {"teams.microsoft.com", "teams.cloud.microsoft"}:
            return "Microsoft Teams"
        if host in {"outlook.office.com", "outlook.office365.com", "outlook.live.com"}:
            return "Outlook"
        if host in {"office.com", "www.office.com", "microsoft365.com", "www.microsoft365.com"}:
            return "Microsoft 365"
        if _domain_is(host, "atlassian.net"):
            if path == "/jira" or path.startswith(("/jira/", "/browse/")):
                return "Jira"
            if path == "/wiki" or path.startswith("/wiki/"):
                return "Confluence"
            if "confluence" in low_title:
                return "Confluence"
            if "jira" in low_title:
                return "Jira"
            return "Atlassian"
        for domain, label in _DOMAIN_SURFACES:
            if _domain_is(host, domain):
                return label
        # A known observed work site is not a different provider merely
        # because its page title mentions that provider. Preserve distinct
        # unknown sites for downstream report-scoped aliasing.
        if app and not is_browser_app(app):
            return _clean(app, 120) or "Unknown"
        return host[4:] if host.startswith("www.") else host

    # Legacy title-only browser observations have no stronger site signal.
    # Preserve the old heuristic in that case, not as provider verification.
    for marker, label in _TITLE_SURFACES:
        if (re.search(r"\blinear\b", low_title) if marker == "linear" else marker in low_title):
            return label
    if app and not is_browser_app(app):
        return _clean(app, 120) or "Unknown"
    return "Browser" if is_browser_app(app) else (_clean(app, 120) or "Unknown")


def browser_window_site(event: dict[str, Any]) -> str:
    """The site a browser window showed, when the desktop recorder read its address; "" otherwise."""
    if not is_browser_app(str(event.get("app") or "")):
        return ""
    metadata = event.get("metadata")
    page = metadata.get("page") if isinstance(metadata, dict) else None
    page = page if isinstance(page, dict) else {}
    host = str(page.get("hostname") or event.get("page_host") or "")
    return safe_surface(app=str(event.get("app") or ""), hostname=host, pathname=str(page.get("pathname") or ""),
                        title=str(event.get("window_title") or "")) if host else ""


_ACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^\s*create\s+(new\s+)?repository\b|^\s*create\s+repo\b", re.I), "Create repository"),
    (re.compile(r"^\s*new\s+repository\b|^\s*new\s+repo\b", re.I), "New repository"),
    (re.compile(r"^\s*(submit\s+(new\s+)?issue|create\s+issue)\b", re.I), "Submit new issue"),
    (re.compile(r"^\s*new\s+issue\b", re.I), "New issue"),
    (re.compile(r"^\s*approve\s+invoice\b", re.I), "Approve invoice"),
    (re.compile(r"^\s*(complete|finish)\s+case\b", re.I), "Complete case"),
    (re.compile(r"^\s*upload\s+attachment\b", re.I), "Upload attachment"),
    (re.compile(r"^\s*confirm\s+details\b", re.I), "Confirm details"),
    (re.compile(r"^\s*open\s+email\b", re.I), "Open email"),
    (re.compile(r"^\s*open\s+message\b", re.I), "Open message"),
    (re.compile(r"^\s*open\s+account\b", re.I), "Open account"),
    (re.compile(r"^\s*update\s+status\b", re.I), "Update status"),
    (re.compile(r"^\s*compose\b|^\s*new\s+(message|email)\b", re.I), "Compose"),
    (re.compile(r"^\s*reply\b", re.I), "Reply"),
    (re.compile(r"^\s*forward\b", re.I), "Forward"),
    (re.compile(r"^\s*send\b", re.I), "Send"),
    (re.compile(r"^\s*save\b", re.I), "Save"),
    (re.compile(r"^\s*submit\b", re.I), "Submit"),
    (re.compile(r"^\s*publish\b", re.I), "Publish"),
    (re.compile(r"^\s*approve\b", re.I), "Approve"),
    (re.compile(r"^\s*(reject|decline)\b", re.I), "Reject"),
    (re.compile(r"^\s*(complete|finish)\b", re.I), "Complete"),
    (re.compile(r"^\s*merge\b", re.I), "Merge"),
    (re.compile(r"^\s*deploy\b", re.I), "Deploy"),
    (re.compile(r"^\s*upload\b", re.I), "Upload"),
    (re.compile(r"^\s*download\b", re.I), "Download"),
    (re.compile(r"^\s*confirm\b", re.I), "Confirm"),
    (re.compile(r"^\s*invite\b", re.I), "Invite"),
    (re.compile(r"^\s*search\b", re.I), "Search"),
    (re.compile(r"^\s*(sign\s*in|log\s*in)\b", re.I), "Sign in"),
]


def safe_action_label(target: dict[str, Any] | None) -> str:
    fields = safe_target_text_fields(target)
    if not fields:
        return ""
    # Preserve the shipped operational label vocabulary. Match the first
    # actual label, never concatenated unrelated descriptive fields.
    for pattern, label in _ACTION_PATTERNS:
        if pattern.search(fields[0]):
            return label
    return ""


def _safe_target(target: dict[str, Any] | None) -> dict[str, Any]:
    target = target if isinstance(target, dict) else {}
    out: dict[str, Any] = {}
    for key in ("tag", "role", "subrole", "type"):
        value = _clean(target.get(key), 80)
        if value:
            out[key] = value
    if target.get("secure"):
        out["secure"] = True
    if target.get("contenteditable"):
        out["contenteditable"] = True
    label = safe_action_label(target)
    if label:
        out["label"] = label
        out["title"] = label
    return out


def _safe_agent_structure(meta: dict[str, Any]) -> dict[str, Any]:
    if str(meta.get("source") or "") != "agent" and str(meta.get("actor_kind") or "") != "agent":
        return {}
    out: dict[str, Any] = {"actor_kind": "agent"}
    for key in ("operation", "status", "observation_level"):
        value = _clean(meta.get(key), 120)
        if value:
            out[key] = value

    agent_raw = meta.get("agent") if isinstance(meta.get("agent"), dict) else {}
    agent = {k: _clean(agent_raw.get(k), 200) for k in ("name", "provider", "framework", "model")}
    out["agent"] = {k: v for k, v in agent.items() if v}

    trace_raw = meta.get("trace") if isinstance(meta.get("trace"), dict) else {}
    trace = {k: _clean(trace_raw.get(k), 240) for k in (
        "run_id", "trace_id", "span_id", "parent_span_id", "workflow_id", "trigger_event_id"
    )}
    out["trace"] = {k: v for k, v in trace.items() if v}

    tool_raw = meta.get("tool") if isinstance(meta.get("tool"), dict) else {}
    tool = {"name": _clean(tool_raw.get("name"), 200), "category": _clean(tool_raw.get("category"), 120)}
    out["tool"] = {k: v for k, v in tool.items() if v}

    usage_raw = meta.get("usage") if isinstance(meta.get("usage"), dict) else {}
    usage: dict[str, int] = {}
    for key in ("input_tokens", "output_tokens", "cached_input_tokens", "total_tokens"):
        try:
            value = int(usage_raw.get(key))
        except Exception:
            continue
        if 0 <= value <= 1_000_000_000:
            usage[key] = value
    if usage:
        out["usage"] = usage

    privacy_raw = meta.get("privacy") if isinstance(meta.get("privacy"), dict) else {}
    privacy_keys = (
        "prompt_content_captured", "model_response_content_captured", "tool_arguments_captured",
        "tool_result_content_captured", "chain_of_thought_captured", "raw_native_payload_captured",
    )
    out["agent_privacy"] = {key: bool(privacy_raw.get(key)) for key in privacy_keys}
    return out


def normalize_event(event: dict[str, Any]) -> dict[str, Any]:
    # Standalone rebuilds and direct callers must not derive searchable
    # context from explicitly excluded legacy evidence.
    from .private_browsing import browser_or_explicit_exclusion_reason

    if browser_or_explicit_exclusion_reason(event) is not None:
        from .browser_privacy import reharden_synced_browser_event

        event = reharden_synced_browser_event(event)
    e = dict(event)
    meta = dict(e.get("metadata") or {})
    page = dict(meta.get("page") or {}) if isinstance(meta.get("page"), dict) else {}
    raw_app = _clean(e.get("app"), 160) or "Unknown"
    raw_title = _clean(e.get("window_title"), 800)
    surface = safe_surface(
        app=raw_app,
        hostname=str(page.get("hostname") or ""),
        pathname=str(page.get("pathname") or ""),
        title=str(page.get("title") or raw_title),
    )

    normalized_meta: dict[str, Any] = {
        "source": e.get("source") or meta.get("source") or "desktop",
        "container_app": raw_app,
        "normalized": True,
        "privacy": {
            "raw_evidence_separate": True,
            "typed_values": False,
            "arbitrary_visible_text": False,
            "full_url_paths": False,
        },
    }
    if meta.get("excluded") is True:
        normalized_meta["excluded"] = True
        reason = meta.get("excluded_by")
        if reason in ("private_browser_window", "personal_chat_default", "never_record_list", "previously_excluded"):
            normalized_meta["excluded_by"] = reason
    agent_structure = _safe_agent_structure(meta)
    if agent_structure:
        normalized_meta.update(agent_structure)
        if agent_structure.get("operation"):
            normalized_meta["action"] = agent_structure["operation"]

    if isinstance(meta.get("activity"), dict):
        normalized_meta["activity"] = {
            k: v for k, v in meta["activity"].items()
            if k in {"foreground_seconds", "engaged_seconds", "idle_seconds", "active_input_seconds", "keypress_count", "click_count", "scroll_count", "input_events"}
        }

    action = _clean(meta.get("action"), 80)
    if action:
        normalized_meta["action"] = action
    for key in ("button", "dx", "dy", "excluded", "change_detection"):
        if key in meta:
            normalized_meta[key] = meta[key]

    target = _safe_target(meta.get("target") if isinstance(meta.get("target"), dict) else {})
    if target:
        normalized_meta["target"] = target

    if page or str(e.get("event_type") or "").startswith("browser_"):
        normalized_meta["page"] = {"title": surface, "surface": surface}

    return {
        "event_id": str(e.get("event_id") or ""),
        "observed_at": str(e.get("observed_at") or ""),
        "schema_version": str(e.get("schema_version") or "1.0"),
        "organization_id": str(e.get("organization_id") or ""),
        "actor_id": str(e.get("actor_id") or ""),
        "device_id": str(e.get("device_id") or ""),
        "sensor_id": str(e.get("sensor_id") or ""),
        "source": str(e.get("source") or meta.get("source") or "desktop"),
        "session_id": str(e.get("session_id") or ""),
        "app": surface,
        "window_title": surface,
        "event_type": str(e.get("event_type") or "unknown"),
        "duration_seconds": float(e.get("duration_seconds") or 0),
        "screenshot_path": None,
        "metadata": normalized_meta,
    }
