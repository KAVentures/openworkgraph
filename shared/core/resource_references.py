from __future__ import annotations

"""Validation and privacy minimization for observed business-resource references.

Browser sensors may recognize an allowlisted SaaS object before generic URL
sanitization removes its identifier. This module accepts only narrowly structured
references and never accepts or returns a full URL, query string, fragment, page
content, or arbitrary label.

The browser-side reference is deliberately not the persisted correlation token.
The paired browser derives a bounded sensor fingerprint with the installation's
browser-pairing secret. Before persistence the local server HMACs that fingerprint
again with a separate installation-local API secret. This prevents a copied local
DB token from being reversed by enumerating short Jira/GitHub/Linear identifiers.
"""

import hashlib
import hmac
import re
from typing import Any

_ALLOWED_KINDS: dict[str, set[str]] = {
    "gmail": {"thread_locator"},
    "google_drive": {"document", "spreadsheet", "presentation", "file"},
    "github": {"pull_request", "issue"},
    "stripe": {"invoice", "refund"},
    "salesforce": {"record"},
    "jira": {"issue"},
    "linear": {"issue"},
    "chatgpt": {"conversation"},
    "claude": {"conversation"},
    "hubspot": {"record"},
    "zendesk": {"ticket"},
    "servicenow": {"record"},
    "notion": {"page"},
    "asana": {"task"},
    "outlook": {"message"},
    "slack": {"channel", "message"},
    "teams": {"channel", "message"},
    "sharepoint": {"document"},
    "onedrive": {"document"},
    "confluence": {"page"},
    "figma": {"file"},
    "trello": {"card", "board"},
    "freshdesk": {"ticket"},
    "pipedrive": {"deal", "person", "organization"},
    "gitlab": {"merge_request", "issue"},
    "azure_devops": {"work_item", "pull_request"},
    "clickup": {"task"},
    "monday": {"item"},
}

_GITLAB_RE = re.compile(
    r"^(?:merge_request|issue):[A-Za-z0-9_.-]{1,100}(?:/[A-Za-z0-9_.-]{1,100}){1,9}![1-9][0-9]{0,9}$")
_AZURE_DEVOPS_RE = re.compile(r"^(?:work_item|pull_request):[A-Za-z0-9][A-Za-z0-9-]{0,49}![1-9][0-9]{0,9}$")

_SENSOR_REF_RE = re.compile(r"^owg:e:[0-9a-f]{24}$")
_STORED_REF_RE = re.compile(r"^owg:r:[0-9a-f]{32}$")
_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$")
_DNS_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_CONVERSATION_RE = re.compile(
    r"^conversation:[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,200}$")
_ISSUE_KEY_RE = re.compile(r"^[A-Z][A-Z0-9]{1,20}-[1-9][0-9]{0,10}$")
_SALESFORCE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,79}:[A-Za-z0-9]{15}(?:[A-Za-z0-9]{3})?$")
_GITHUB_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}/(?:pull|issues)/[1-9][0-9]{0,9}$")
_STRIPE_ID_RE = re.compile(r"^(?:invoice:in_|refund:re_)[A-Za-z0-9]{10,90}$")
_HUBSPOT_HOST_RE = re.compile(r"^app(?:-[a-z0-9]{1,20})?\.hubspot\.com$")
# portal:objectTypeId:recordId; legacy contact/company/deal/ticket routes map to the same type IDs.
_HUBSPOT_RE = re.compile(r"^[1-9][0-9]{0,11}:[0-9]{1,2}-[0-9]{1,12}:[1-9][0-9]{0,19}$")
_HUBSPOT_LEGACY_TYPES = {"contact": "0-1", "company": "0-2", "deal": "0-3", "ticket": "0-5"}
_ZENDESK_RE = re.compile(r"^ticket:[1-9][0-9]{0,15}$")
_SERVICENOW_RE = re.compile(r"^[a-z][a-z0-9_]{0,79}:[0-9a-f]{32}$")
_NOTION_RE = re.compile(r"^page:[0-9a-f]{32}$")
_ASANA_RE = re.compile(r"^task:[1-9][0-9]{0,19}$")
# /0/<reserved>/<id> routes are not tasks (home, inbox, portfolios, ...).
_ASANA_RESERVED = frozenset({"home", "inbox", "portfolio", "portfolios", "search", "goals", "goal",
                             "my-tasks", "reporting", "dashboard", "team", "profile", "workload"})
_OUTLOOK_HOSTS = {"outlook.office.com", "outlook.office365.com", "outlook.live.com"}
# Exchange item IDs as they appear in the path (base64url-like, percent-encoded padding).
_OUTLOOK_RE = re.compile(r"^message:[A-Za-z0-9_%-]{20,400}$")
_SLACK_CHANNEL_RE = re.compile(r"^channel:T[A-Z0-9]{8,12}:[CDG][A-Z0-9]{8,12}$")
_SLACK_MESSAGE_RE = re.compile(r"^message:[CDG][A-Z0-9]{8,12}:[0-9]{10}\.[0-9]{6}$")
_TEAMS_THREAD = r"19:[A-Za-z0-9_.-]{10,200}@thread\.(?:tacv2|skype|v2)"
_TEAMS_CHANNEL_RE = re.compile(r"^channel:" + _TEAMS_THREAD + r"$")
_TEAMS_MESSAGE_RE = re.compile(r"^message:" + _TEAMS_THREAD + r":[1-9][0-9]{9,19}$")
_SHAREPOINT_HOST_RE = re.compile(r"^[a-z0-9-]{1,63}(?:-my)?\.sharepoint\.com$")
_SHAREPOINT_RE = re.compile(r"^document:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
# OneDrive personal item IDs: <16-hex drive id>!<item number>.
_ONEDRIVE_RE = re.compile(r"^document:[0-9a-f]{16}![1-9][0-9]{0,11}$")
_LINEAR_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}:[A-Z][A-Z0-9]{1,20}-[1-9][0-9]{0,10}$")

_SENSOR_NAMESPACE = "openworkgraph-resource-reference-sensor-v1:"
_STORE_NAMESPACE = "openworkgraph-resource-reference-store-v1:"


def _host_allowed(provider: str, host: str) -> bool:
    if (not host or len(host) > 253 or not _HOST_RE.fullmatch(host)
            or not all(_DNS_LABEL_RE.fullmatch(label) for label in host.split("."))):
        return False
    if provider == "gmail":
        return host == "mail.google.com"
    if provider == "google_drive":
        return host in {"docs.google.com", "drive.google.com"}
    if provider == "github":
        return host == "github.com"
    if provider == "stripe":
        return host == "dashboard.stripe.com"
    if provider == "salesforce":
        return host.endswith(".salesforce.com") or host.endswith(".force.com")
    if provider == "jira":
        return host.endswith(".atlassian.net")
    if provider == "linear":
        return host == "linear.app"
    if provider == "chatgpt":
        return host in {"chatgpt.com", "chat.openai.com"}
    if provider == "claude":
        return host == "claude.ai"
    if provider == "hubspot":
        return bool(_HUBSPOT_HOST_RE.fullmatch(host))
    if provider == "zendesk":
        return host.endswith(".zendesk.com") and host.count(".") == 2
    if provider == "servicenow":
        return host.endswith(".service-now.com") and host.count(".") == 2
    if provider == "notion":
        return host in {"www.notion.so", "notion.so"}
    if provider == "asana":
        return host == "app.asana.com"
    if provider == "outlook":
        return host in _OUTLOOK_HOSTS
    if provider == "figma":
        return host in {"www.figma.com", "figma.com"}
    if provider == "trello":
        return host == "trello.com"
    if provider == "freshdesk":
        return host.endswith(".freshdesk.com") and host.count(".") == 2
    if provider == "pipedrive":
        return host.endswith(".pipedrive.com") and host.count(".") == 2
    if provider == "gitlab":
        return host == "gitlab.com"
    if provider == "azure_devops":
        return host == "dev.azure.com"
    if provider == "clickup":
        return host == "app.clickup.com"
    if provider == "monday":
        return (host.endswith(".monday.com") and host.count(".") == 2
                and host.split(".")[0] not in {"www", "auth", "api", "support"})
    if provider == "confluence":
        return host.endswith(".atlassian.net") and host.count(".") == 2
    if provider == "onedrive":
        return host == "onedrive.live.com"
    if provider == "sharepoint":
        return bool(_SHAREPOINT_HOST_RE.fullmatch(host))
    if provider == "teams":
        return host in {"teams.microsoft.com", "teams.cloud.microsoft"}
    if provider == "slack":
        return host == "app.slack.com" or (host.endswith(".slack.com") and host.count(".") == 2
                                           and host != "api.slack.com")
    return False


def _locator_valid(provider: str, kind: str, locator: str) -> bool:
    if not locator or len(locator) > 320 or any(ch in locator for ch in "?#\r\n"):
        return False
    if provider == "gmail" and kind == "thread_locator":
        return locator.startswith("web-thread:") and bool(re.fullmatch(r"web-thread:[A-Za-z0-9_-]{12,80}", locator))
    if provider == "google_drive":
        prefix = {
            "document": "document:",
            "spreadsheet": "spreadsheet:",
            "presentation": "presentation:",
            "file": "file:",
        }.get(kind, "")
        return bool(prefix and locator.startswith(prefix) and _SAFE_ID_RE.fullmatch(locator[len(prefix):]))
    if provider == "github":
        if not _GITHUB_RE.fullmatch(locator):
            return False
        owner, repo, route, _number = locator.split("/")
        return (owner not in {".", ".."} and repo not in {".", ".."}
                and route == {"pull_request": "pull", "issue": "issues"}.get(kind))
    if provider == "stripe" and kind in {"invoice", "refund"}:
        return bool(_STRIPE_ID_RE.fullmatch(locator) and locator.startswith(kind + ":"))
    if provider == "salesforce" and kind == "record":
        return bool(_SALESFORCE_RE.fullmatch(locator))
    if provider == "jira" and kind == "issue":
        return bool(_ISSUE_KEY_RE.fullmatch(locator))
    if provider == "linear" and kind == "issue":
        return bool(_LINEAR_RE.fullmatch(locator))
    if provider in {"chatgpt", "claude"} and kind == "conversation":
        return bool(_CONVERSATION_RE.fullmatch(locator))
    if provider == "hubspot" and kind == "record":
        return bool(_HUBSPOT_RE.fullmatch(locator))
    if provider == "zendesk" and kind == "ticket":
        return bool(_ZENDESK_RE.fullmatch(locator))
    if provider == "servicenow" and kind == "record":
        return bool(_SERVICENOW_RE.fullmatch(locator))
    if provider == "notion" and kind == "page":
        return bool(_NOTION_RE.fullmatch(locator))
    if provider == "asana" and kind == "task":
        return bool(_ASANA_RE.fullmatch(locator))
    if provider == "outlook" and kind == "message":
        return bool(_OUTLOOK_RE.fullmatch(locator))
    if provider == "teams" and kind == "channel":
        return bool(_TEAMS_CHANNEL_RE.fullmatch(locator))
    if provider == "teams" and kind == "message":
        return bool(_TEAMS_MESSAGE_RE.fullmatch(locator))
    if provider == "slack" and kind == "channel":
        return bool(_SLACK_CHANNEL_RE.fullmatch(locator))
    if provider == "figma" and kind == "file":
        return bool(re.fullmatch(r"file:[A-Za-z0-9]{10,40}", locator))
    if provider == "trello" and kind in {"card", "board"}:
        return bool(re.fullmatch(kind + r":[A-Za-z0-9]{8}", locator))
    if provider == "freshdesk" and kind == "ticket":
        return bool(re.fullmatch(r"ticket:[1-9][0-9]{0,15}", locator))
    if provider == "pipedrive" and kind in {"deal", "person", "organization"}:
        return bool(re.fullmatch(kind + r":[1-9][0-9]{0,15}", locator))
    if provider == "gitlab" and kind in {"merge_request", "issue"}:
        if not (locator.startswith(kind + ":") and _GITLAB_RE.fullmatch(locator)):
            return False
        namespace = locator[len(kind) + 1:].rsplit("!", 1)[0]
        return not any(part in {".", ".."} for part in namespace.split("/"))
    if provider == "azure_devops" and kind in {"work_item", "pull_request"}:
        return locator.startswith(kind + ":") and bool(_AZURE_DEVOPS_RE.fullmatch(locator))
    if provider == "clickup" and kind == "task":
        return bool(re.fullmatch(r"task:[a-z0-9]{6,12}", locator))
    if provider == "monday" and kind == "item":
        return bool(re.fullmatch(r"item:[1-9][0-9]{0,19}", locator))
    if provider == "confluence" and kind == "page":
        return bool(re.fullmatch(r"page:[1-9][0-9]{0,19}", locator))
    if provider == "onedrive" and kind == "document":
        return bool(_ONEDRIVE_RE.fullmatch(locator))
    if provider == "sharepoint" and kind == "document":
        return bool(_SHAREPOINT_RE.fullmatch(locator))
    if provider == "slack" and kind == "message":
        return bool(_SLACK_MESSAGE_RE.fullmatch(locator))
    return False


# Hosts that serve the same object under several names. Fingerprints use one
# canonical host so the same message/page yields one resource_ref.
_EQUIVALENT_HOSTS = {
    "outlook": "outlook.office.com",
    "teams": "teams.microsoft.com",
    "notion": "www.notion.so",
}


def _canonical_host(provider: str, host: str) -> str:
    return _EQUIVALENT_HOSTS.get(provider, host)


def _canonical(provider: str, kind: str, host: str, locator: str) -> str:
    return "|".join((provider, kind, _canonical_host(provider, host), locator))


def _browser_pairing_secret() -> bytes:
    # Lazy imports avoid coupling the standalone validation module to server
    # startup while still reusing OWG's existing high-entropy installation key.
    from server.local_auth import ensure_browser_secret

    return ensure_browser_secret().encode("utf-8")


def _storage_secret() -> bytes:
    from server.local_auth import ensure_api_token

    return ensure_api_token().encode("utf-8")


def _sensor_resource_ref(provider: str, kind: str, host: str, locator: str) -> str:
    canonical = _canonical(provider, kind, host, locator)
    digest = hmac.new(
        _browser_pairing_secret(),
        (_SENSOR_NAMESPACE + canonical).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"owg:e:{digest[:24]}"


def _stored_resource_ref(sensor_ref: str) -> str:
    digest = hmac.new(
        _storage_secret(),
        (_STORE_NAMESPACE + sensor_ref).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"owg:r:{digest[:32]}"


def normalize_resource_reference(
    value: Any,
    *,
    include_locator: bool,
    allow_persisted: bool = False,
) -> dict[str, str] | None:
    """Return a bounded persistence-safe reference or ``None`` for untrusted input.

    A browser-originated ``owg:e:…`` fingerprint is never persisted verbatim.
    The server converts it into an installation-keyed ``owg:r:…`` token. When a
    validated locator is available (Rich enterprise mode), the server derives the
    expected browser fingerprint itself and rejects a conflicting supplied value.

    Persisted-format ``owg:r:…`` values are rejected by default. They are accepted
    unchanged only when a caller explicitly marks the value as already persisted,
    which keeps local storage re-hardening idempotent without allowing a browser
    producer to bypass the re-keying boundary.
    """
    if not isinstance(value, dict):
        return None
    provider = str(value.get("provider") or "").strip().lower()
    kind = str(value.get("resource_kind") or "").strip().lower()
    host = str(value.get("host") or "").strip().lower()
    if provider not in _ALLOWED_KINDS or kind not in _ALLOWED_KINDS[provider] or not _host_allowed(provider, host):
        return None
    if provider == "google_drive":
        # A Drive file and a Workspace editor document use distinct locator
        # namespaces. Do not bind a supplied locator to the wrong origin.
        if (kind == "file") != (host == "drive.google.com"):
            return None

    locator = str(value.get("resolver_locator") or "").strip()
    supplied_ref = str(value.get("resource_ref") or "").strip().lower()

    if locator:
        if not _locator_valid(provider, kind, locator):
            return None
        sensor_ref = _sensor_resource_ref(provider, kind, host, locator)
        stored_ref = _stored_resource_ref(sensor_ref)
        # Re-hardening an already persisted rich reference must not erase
        # its linkage. Accept only the exact independently recomputed stored
        # token, and only at the existing explicitly persisted boundary.
        if supplied_ref and supplied_ref != sensor_ref:
            if not allow_persisted or supplied_ref != stored_ref:
                return None
    elif _SENSOR_REF_RE.fullmatch(supplied_ref):
        stored_ref = _stored_resource_ref(supplied_ref)
    elif allow_persisted and _STORED_REF_RE.fullmatch(supplied_ref):
        stored_ref = supplied_ref
    else:
        return None

    out = {
        "provider": provider,
        "resource_kind": kind,
        "host": host,
        "resource_ref": stored_ref,
        "resolution": "observed",
    }
    if include_locator and locator:
        out["resolver_locator"] = locator
    return out


def remember_normalized_reference(reference: dict[str, str] | None, raw_value: Any) -> None:
    """Keep the validated real locator in the local-only resolver dictionary."""
    if not reference or not isinstance(raw_value, dict):
        return
    locator = str(raw_value.get("resolver_locator") or "").strip()
    if not locator:
        return
    provider = str(reference.get("provider") or "")
    kind = str(reference.get("resource_kind") or "")
    host = str(reference.get("host") or "")
    if not _locator_valid(provider, kind, locator) or not _host_allowed(provider, host):
        return
    from server.local_reference_lookup import remember_resource_reference

    remember_resource_reference(reference, locator)


def resource_reference_from_url(
    raw_url: str,
    *,
    include_locator: bool = False,
    remember_locator: bool = False,
) -> dict[str, str] | None:
    """Parse an allowlisted business object without retaining the full URL."""
    from urllib.parse import urlsplit

    if not isinstance(raw_url, str) or not raw_url or len(raw_url) > 16384:
        return None
    # Reject ambiguous URL spellings before either parser can silently
    # discard control characters or reinterpret backslashes as separators.
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_url) or "\\" in raw_url:
        return None
    try:
        parsed = urlsplit(raw_url.strip(" "))
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        # Require an ASCII DNS authority; WHATWG otherwise percent-decodes
        # or IDNA-normalizes host text that Python interprets differently.
        if (not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]+)?", parsed.netloc)
                or parsed.username is not None or parsed.password is not None):
            return None
        default_port = 443 if parsed.scheme == "https" else 80
        if parsed.port not in (None, default_port):
            return None
        host = parsed.hostname.lower()
    except (ValueError, UnicodeError):
        return None
    # A trailing DNS dot or ambiguous path is not a canonical provider URL.
    # Do not let browser URL normalization manufacture a different reference.
    if host.endswith(".") or any(
        re.fullmatch(r"(?:\.|%2e){1,2}", part, re.IGNORECASE)
        for part in parsed.path.split("/")
    ):
        return None
    parts = [part for part in parsed.path.split("/") if part]
    provider = kind = locator = ""

    if host == "docs.google.com" and len(parts) >= 3 and parts[1] == "d":
        mapping = {
            "document": "document",
            "spreadsheets": "spreadsheet",
            "presentation": "presentation",
        }
        kind = mapping.get(parts[0], "")
        if kind and _SAFE_ID_RE.fullmatch(parts[2]):
            provider, locator = "google_drive", f"{kind}:{parts[2]}"
    elif (
        host == "drive.google.com"
        and len(parts) >= 3
        and parts[:2] == ["file", "d"]
        and _SAFE_ID_RE.fullmatch(parts[2])
    ):
        provider, kind, locator = "google_drive", "file", f"file:{parts[2]}"
    elif (
        host == "github.com"
        and len(parts) >= 4
        and re.fullmatch(r"[1-9][0-9]{0,9}", parts[3])
        and parts[2] in {"pull", "issues"}
    ):
        provider = "github"
        kind = "pull_request" if parts[2] == "pull" else "issue"
        locator = f"{parts[0]}/{parts[1]}/{parts[2]}/{parts[3]}"
    elif host == "dashboard.stripe.com" and not parsed.query and not parsed.fragment:
        # Native Stripe dashboard references only, never customer-hosted
        # invoice URLs or receipt tokens. Do not accept arbitrary path tails.
        stripe_parts = parts
        if stripe_parts and re.fullmatch(r"acct_[A-Za-z0-9]{8,90}", stripe_parts[0]):
            stripe_parts = stripe_parts[1:]
        if stripe_parts and stripe_parts[0] == "test":
            stripe_parts = stripe_parts[1:]
        if len(stripe_parts) == 2 and stripe_parts[0] == "invoices":
            if re.fullmatch(r"in_[A-Za-z0-9]{10,90}", stripe_parts[1]):
                provider, kind, locator = "stripe", "invoice", "invoice:" + stripe_parts[1]
        elif len(stripe_parts) == 2 and stripe_parts[0] == "refunds":
            if re.fullmatch(r"re_[A-Za-z0-9]{10,90}", stripe_parts[1]):
                provider, kind, locator = "stripe", "refund", "refund:" + stripe_parts[1]
    elif (host.endswith(".salesforce.com") or host.endswith(".force.com")) and "r" in parts:
        index = parts.index("r")
        if index + 2 < len(parts):
            candidate = f"{parts[index + 1]}:{parts[index + 2]}"
            if _SALESFORCE_RE.fullmatch(candidate):
                provider, kind, locator = "salesforce", "record", candidate
    elif (host.endswith(".atlassian.net") and "browse" in parts
          and parts.index("browse") + 1 < len(parts)
          and _ISSUE_KEY_RE.fullmatch(parts[parts.index("browse") + 1])):
        # The key check is part of the condition so other Atlassian routes
        # (a Confluence space named "browse") fall through, as in the extension.
        provider, kind, locator = "jira", "issue", parts[parts.index("browse") + 1]
    elif host == "linear.app" and "issue" in parts:
        index = parts.index("issue")
        if index > 0 and index + 1 < len(parts):
            candidate = f"{parts[index - 1]}:{parts[index + 1]}"
            if _LINEAR_RE.fullmatch(candidate):
                provider, kind, locator = "linear", "issue", candidate
    elif host in {"chatgpt.com", "chat.openai.com", "claude.ai"} and not parsed.query and not parsed.fragment:
        if len(parts) == 2 and (
            (host in {"chatgpt.com", "chat.openai.com"} and parts[0] == "c")
            or (host == "claude.ai" and parts[0] == "chat")
        ) and re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
            parts[1], re.IGNORECASE,
        ):
            provider, kind = ("claude" if host == "claude.ai" else "chatgpt"), "conversation"
            locator = "conversation:" + parts[1].lower()
    elif _HUBSPOT_HOST_RE.fullmatch(host) and len(parts) >= 4 and parts[0] == "contacts":
        portal = parts[1]
        if len(parts) >= 5 and parts[2] == "record":
            object_type, record_id = parts[3], parts[4]
        else:
            object_type, record_id = _HUBSPOT_LEGACY_TYPES.get(parts[2], ""), parts[3]
        candidate = f"{portal}:{object_type}:{record_id}"
        if object_type and _HUBSPOT_RE.fullmatch(candidate):
            provider, kind, locator = "hubspot", "record", candidate
    elif host.endswith(".zendesk.com") and len(parts) >= 3 and parts[:2] == ["agent", "tickets"]:
        candidate = "ticket:" + parts[2]
        if _ZENDESK_RE.fullmatch(candidate):
            provider, kind, locator = "zendesk", "ticket", candidate
    elif host.endswith(".service-now.com") and len(parts) >= 5 and parts[0] == "now" and "record" in parts:
        # Workspace routes only (/now/<workspace...>/record/<table>/<sys_id>); classic
        # nav_to.do?uri=... carries the record in the query and is not parsed.
        index = parts.index("record")
        if index + 2 < len(parts):
            candidate = f"{parts[index + 1]}:{parts[index + 2].lower()}"
            if _SERVICENOW_RE.fullmatch(candidate):
                provider, kind, locator = "servicenow", "record", candidate
    elif host in {"www.notion.so", "notion.so"} and 1 <= len(parts) <= 2:
        # The slug carries the page title; only the trailing page ID is kept.
        match = re.fullmatch(r"(?:.*-)?([0-9a-f]{32})", parts[-1])
        if match:
            provider, kind, locator = "notion", "page", "page:" + match.group(1)
    elif host == "app.asana.com" and parts:
        task = ""
        if parts[0] == "0" and len(parts) >= 3 and parts[1] not in _ASANA_RESERVED:
            task = parts[2]
        elif parts[0] == "1" and "task" in parts:
            index = parts.index("task")
            task = parts[index + 1] if index + 1 < len(parts) else ""
        if re.fullmatch(r"[1-9][0-9]{0,19}", task):
            provider, kind, locator = "asana", "task", "task:" + task
    elif host in _OUTLOOK_HOSTS and len(parts) >= 3 and parts[0] == "mail":
        item = ""
        if "id" in parts[1:]:
            index = parts.index("id", 1)
            item = parts[index + 1] if index + 1 < len(parts) else ""
        elif parts[1:3] == ["deeplink", "read"] and len(parts) >= 4:
            item = parts[3]
        if item and _OUTLOOK_RE.fullmatch("message:" + item):
            provider, kind, locator = "outlook", "message", "message:" + item
    elif host in {"teams.microsoft.com", "teams.cloud.microsoft"} and len(parts) >= 3 and parts[0] == "l":
        from urllib.parse import unquote
        thread = unquote(parts[2])
        if parts[1] == "message" and len(parts) >= 4:
            candidate = f"message:{thread}:{parts[3]}"
            if _TEAMS_MESSAGE_RE.fullmatch(candidate):
                provider, kind, locator = "teams", "message", candidate
        elif parts[1] == "channel":
            # The trailing segment is the channel display name; never kept.
            candidate = f"channel:{thread}"
            if _TEAMS_CHANNEL_RE.fullmatch(candidate):
                provider, kind, locator = "teams", "channel", candidate
    elif _SHAREPOINT_HOST_RE.fullmatch(host) and parts and parts[-1].lower() == "doc.aspx":
        # Office web documents: only the sourcedoc GUID (a file identifier, not
        # content) is read from the query; every other parameter is ignored.
        from urllib.parse import parse_qs
        values = parse_qs(parsed.query, keep_blank_values=True).get("sourcedoc") or []
        guid = re.sub(r"^\{|\}$", "", values[0]).lower() if len(values) == 1 else ""
        if _SHAREPOINT_RE.fullmatch("document:" + guid):
            provider, kind, locator = "sharepoint", "document", "document:" + guid
    elif (host in {"www.figma.com", "figma.com"} and len(parts) >= 2
          and parts[0] in {"file", "design", "board", "proto", "slides", "deck"}
          and re.fullmatch(r"[A-Za-z0-9]{10,40}", parts[1])):
        # The file key identifies the file; the title slug is not kept.
        provider, kind, locator = "figma", "file", "file:" + parts[1]
    elif (host == "trello.com" and len(parts) >= 2 and parts[0] in {"b", "c"}
          and re.fullmatch(r"[A-Za-z0-9]{8}", parts[1])):
        kind = "board" if parts[0] == "b" else "card"
        provider, locator = "trello", f"{kind}:{parts[1]}"
    elif (host.endswith(".freshdesk.com") and host.count(".") == 2 and len(parts) >= 3
          and parts[:2] == ["a", "tickets"] and re.fullmatch(r"[1-9][0-9]{0,15}", parts[2])):
        provider, kind, locator = "freshdesk", "ticket", "ticket:" + parts[2]
    elif (host.endswith(".pipedrive.com") and host.count(".") == 2 and len(parts) >= 2
          and parts[0] in {"deal", "person", "organization"} and re.fullmatch(r"[1-9][0-9]{0,15}", parts[1])):
        provider, kind, locator = "pipedrive", parts[0], f"{parts[0]}:{parts[1]}"
    elif host == "gitlab.com" and "-" in parts:
        # namespace (with subgroups)/project/-/merge_requests|issues/N
        dash = parts.index("-")
        if (2 <= dash <= 10 and len(parts) >= dash + 3 and parts[dash + 1] in {"merge_requests", "issues"}
                and re.fullmatch(r"[1-9][0-9]{0,9}", parts[dash + 2])):
            kind = "merge_request" if parts[dash + 1] == "merge_requests" else "issue"
            candidate = f"{kind}:{'/'.join(parts[:dash])}!{parts[dash + 2]}"
            if _GITLAB_RE.fullmatch(candidate):
                provider, locator = "gitlab", candidate
    elif host == "dev.azure.com" and len(parts) >= 4:
        # Work item and pull request numbers are unique per organization; the
        # project and repository names are not kept.
        org = parts[0]
        if len(parts) >= 5 and parts[2:4] == ["_workitems", "edit"]:
            candidate = f"work_item:{org}!{parts[4]}"
        elif len(parts) >= 6 and parts[2] == "_git" and parts[4] == "pullrequest":
            candidate = f"pull_request:{org}!{parts[5]}"
        else:
            candidate = ""
        if _AZURE_DEVOPS_RE.fullmatch(candidate):
            provider, kind, locator = "azure_devops", candidate.split(":", 1)[0], candidate
    elif host == "app.clickup.com" and len(parts) == 2 and parts[0] == "t" and re.fullmatch(r"[a-z0-9]{6,12}", parts[1]):
        provider, kind, locator = "clickup", "task", "task:" + parts[1]
    elif (_host_allowed("monday", host) and len(parts) >= 4 and parts[0] == "boards" and parts[2] == "pulses"
          and re.fullmatch(r"[1-9][0-9]{0,19}", parts[1]) and re.fullmatch(r"[1-9][0-9]{0,19}", parts[3])):
        provider, kind, locator = "monday", "item", "item:" + parts[3]
    elif (host.endswith(".atlassian.net") and host.count(".") == 2 and len(parts) >= 5
          and parts[:2] == ["wiki", "spaces"] and parts[3] == "pages" and re.fullmatch(r"[1-9][0-9]{0,19}", parts[4])):
        # Only the numeric page ID is kept; the space key and title slug are not.
        provider, kind, locator = "confluence", "page", "page:" + parts[4]
    elif host == "onedrive.live.com" and len(parts) == 1 and parts[0].lower() in {"edit.aspx", "view.aspx", "edit", "view"}:
        # Only the resid file identifier is read; every other parameter is ignored.
        from urllib.parse import parse_qs
        values = parse_qs(parsed.query, keep_blank_values=True).get("resid") or []
        candidate = "document:" + (values[0].lower() if len(values) == 1 else "")
        if _ONEDRIVE_RE.fullmatch(candidate):
            provider, kind, locator = "onedrive", "document", candidate
    elif host == "app.slack.com" and len(parts) >= 3 and parts[0] == "client":
        candidate = f"channel:{parts[1]}:{parts[2]}"
        if _SLACK_CHANNEL_RE.fullmatch(candidate):
            provider, kind, locator = "slack", "channel", candidate
    elif (host.endswith(".slack.com") and host.count(".") == 2 and host not in {"app.slack.com", "api.slack.com"}
          and len(parts) == 3 and parts[0] == "archives" and re.fullmatch(r"p[0-9]{16}", parts[2])):
        candidate = f"message:{parts[1]}:{parts[2][1:11]}.{parts[2][11:]}"
        if _SLACK_MESSAGE_RE.fullmatch(candidate):
            provider, kind, locator = "slack", "message", candidate
    elif host == "mail.google.com":
        fragment = str(parsed.fragment or "").lstrip("#")
        fragments = [part for part in fragment.split("/") if part]
        direct = {
            "inbox", "all", "sent", "drafts", "spam", "trash",
            "starred", "snoozed", "important",
        }
        token = ""
        if len(fragments) == 2 and fragments[0].lower() in direct:
            token = fragments[1]
        elif len(fragments) >= 3 and fragments[0].lower() == "search":
            token = fragments[-1]
        if re.fullmatch(r"[A-Za-z0-9_-]{12,80}", token or ""):
            provider, kind = "gmail", "thread_locator"
            locator = f"web-thread:{token}"

    if not (provider and kind and locator):
        return None
    # The shared validator checks the complete tuple before deriving its
    # fingerprint. URL parsing does not need to compute the sensor HMAC twice.
    reference = normalize_resource_reference(
        {
            "provider": provider,
            "resource_kind": kind,
            "host": host,
            "resolver_locator": locator,
        },
        include_locator=include_locator,
    )
    if remember_locator:
        remember_normalized_reference(reference, {"resolver_locator": locator})
    return reference


__all__ = [
    "normalize_resource_reference",
    "remember_normalized_reference",
    "resource_reference_from_url",
]
