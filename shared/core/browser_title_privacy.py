from __future__ import annotations

"""Storage-time protection for window, tab and control titles.

Titles carry most of the context that makes work evidence useful ("Re: Contract
renewal Q4 - Gmail", "Q4 pipeline - Customer tracker - Google Sheets"). They
also often carry personal data. Before anything is stored, every title (browser
tabs and desktop apps alike) keeps its text, and only sensitive details are
replaced with stable tokens:

* people's names -> ``PERSON_x`` (name lexicon plus context cues)
* email addresses and phone numbers -> ``EMAIL_x`` / ``PHONE_x``
* personal identity numbers, IBANs, payment cards, credentials and explicitly
  labelled personal IDs -> typed tokens (``sensitive_identifiers``)

Everything else stays: subjects, document and project names, company and
product names, business references, dates and amounts. Tokens are keyed to this
installation, so the same person gets the same token again ("same person"
without "who"), and already-tokenized text is left unchanged, so this is
idempotent. Browser events also keep the recognised work surface
(``page.surface``) used for workflow grouping.
"""

import copy
import re
from typing import Any

from .browser_utils import is_browser_app
from .normalizer import safe_surface

_TARGET_TEXT_KEYS = ("label", "name", "text", "title", "aria_label", "placeholder")
MAX_CAPTURE_TITLE_CHARS = 2000


def cap_title_text(value: Any, *, max_chars: int = MAX_CAPTURE_TITLE_CHARS) -> str:
    """Bound an untrusted title before expensive privacy/learning passes.

    Retain the start for document context and a small tail for app identity.
    An explicit marker discloses that source content was discarded. This
    applies only to titles/labels, not the separately opted-in work-text path.
    """
    raw = str(value or "")
    budget = max(80, min(int(max_chars), MAX_CAPTURE_TITLE_CHARS))
    if len(raw) <= budget:
        return raw
    # Never retain a partial opaque identifier at either cut edge: a fragment
    # of a secret could evade the subsequent credential recognizer.
    # The 240-char browser page-title budget has the same explicit marker as
    # the normal 2,000-char desktop title budget.
    keep_head = min(1750, budget - 65)
    keep_tail = min(160, budget - keep_head - 40)
    head_end = max(raw.rfind(char, 0, keep_head) for char in (" ", chr(10), chr(9), "|"))
    head = raw[:head_end] if head_end >= 0 else ""
    tail_start = min(
        (pos + 1 for char in (" ", chr(10), chr(9), "|")
         if (pos := raw.find(char, len(raw) - keep_tail)) >= 0),
        default=len(raw),
    )
    tail = raw[tail_start:]
    discarded = len(raw) - len(head) - len(tail)
    return head + f" …[truncated {discarded} chars]… " + tail


def cap_event_title_surfaces(event: dict[str, Any]) -> dict[str, Any]:
    """Cap title-like ingest fields, preserving all ordinary event metadata."""
    out = dict(event)
    if isinstance(out.get("window_title"), str):
        out["window_title"] = cap_title_text(out["window_title"])
    meta = out.get("metadata")
    if not isinstance(meta, dict):
        return out
    meta = dict(meta)
    for group in ("page", "target"):
        node = meta.get(group)
        if not isinstance(node, dict):
            continue
        node = dict(node)
        keys = ("title",) if group == "page" else _TARGET_TEXT_KEYS
        for key in keys:
            if isinstance(node.get(key), str):
                node[key] = cap_title_text(node[key])
        meta[group] = node
    out["metadata"] = meta
    return out


_SETTINGS_CACHE: dict[str, Any] = {}


def _minimize_url_titles() -> bool:
    """Provider-minimize URL-shaped titles unless the user allowed rich locators."""
    try:
        from server.browser_signal_settings import SETTINGS_PATH, load_settings

        try:
            stamp = SETTINGS_PATH.stat().st_mtime_ns
        except OSError:
            stamp = None
        if _SETTINGS_CACHE.get("stamp", object()) != (SETTINGS_PATH, stamp):
            settings = load_settings()
            _SETTINGS_CACHE.update(stamp=(SETTINGS_PATH, stamp), minimize=not (
                settings.get("business_object_references") and settings.get("resource_reference_locators")))
        return bool(_SETTINGS_CACHE["minimize"])
    except Exception:
        return True  # fail toward masking


def _protect_text(text: Any) -> str:
    """Keep the text; tokenize names, contact details and personal identifiers.

    Fails closed: if any privacy pass raises, the text is dropped (stored as an
    empty string) rather than stored partly processed.
    """
    raw = cap_title_text(text)
    if not raw.strip():
        return raw
    try:
        from .sensitive_identifiers import redact_sensitive_identifiers
        from server.ai_context import contextual_text_redactor
        from server.privacy_pipeline import redact_for_display_now

        def run(text: str) -> str:
            text = redact_sensitive_identifiers(text, redact_adjacent_name=True)
            text = contextual_text_redactor()(text)
            return redact_for_display_now(text)

        from .text_variants import detect_on_plain

        # The whole pass runs on a plain copy, so a fullwidth "@" or a
        # non-breaking hyphen cannot split an address or number before it is
        # recognised; text with nothing to hide keeps its original spelling.
        value = detect_on_plain(raw, lambda text: run(_split_joined_words(text, run)))
    except Exception:
        return ""
    return value if isinstance(value, str) else ""


# File names and slugs join words with "_" or "-" ("Offer_Letter_Priya_Raman.pdf").
# Two words joined by "_" are a handle or slug as well ("anna_svensson"); two
# joined by "-" are left to the hyphenated-name rules ("Anna-Karin").
_JOINED_WORDS_RE = re.compile(
    r"(?<![\w-])[A-Za-z][A-Za-z0-9]*(?:(?:(-)[A-Za-z0-9]+)(?:-[A-Za-z0-9]+)+|(?:(_)[A-Za-z0-9]+)+)(?![\w-])"
)
_PERSON_TOKEN_RE = re.compile(r"\bPERSON_[0-9A-F]{6}\b")


# Account-style dotted names in file names and handles ("payroll_jane.doe_2026.xlsx").
_DOTTED_NAME_RE = re.compile(r"(?<![A-Za-z0-9.@])([A-Za-z]{2,})\.([A-Za-z]{2,})(?![A-Za-z0-9@])")


def _split_dotted_names(text: str, run: Any) -> str:
    """Tokenize first.last only when both halves read as a full name when capitalized."""
    def repl(m: re.Match[str]) -> str:
        spaced = f"{m.group(1).capitalize()} {m.group(2).capitalize()}"
        protected = run(spaced)
        if isinstance(protected, str) and _PERSON_TOKEN_RE.fullmatch(protected.strip()):
            return protected.strip()
        return m.group(0)
    return _DOTTED_NAME_RE.sub(repl, text)


def _split_joined_words(text: str, run: Any) -> str:
    """Tokenize names inside joined words; other joined words stay as written."""
    text = _split_dotted_names(text, run)
    def repl(m: re.Match[str]) -> str:
        sep = m.group(1) or m.group(2)
        spaced = m.group(0).replace(sep, " ")
        protected = run(spaced)
        if not isinstance(protected, str) or not _PERSON_TOKEN_RE.search(protected):
            return m.group(0)
        return protected.replace(" ", sep)
    return _JOINED_WORDS_RE.sub(repl, text)


def protect_path(path: Any) -> str:
    """URL path with name slugs and identifiers tokenized ("/people/anna-svensson")."""
    raw = str(path or "")
    if not raw:
        return raw
    try:
        from server.ai_context import _redact_slug_component

        return "/".join(_redact_slug_component(part, protect_text) for part in raw.split("/"))
    except Exception:
        return ""  # fail closed: never store a path we could not check


def _protect_url(value: str) -> str:
    from urllib.parse import urlsplit, urlunsplit
    try:
        parts = urlsplit(value)
    except ValueError:
        return value
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return value
    return urlunsplit((parts.scheme, parts.netloc, protect_path(parts.path), parts.query, parts.fragment))


def _protect_url_fields(value: Any, *, top: bool = True) -> Any:
    """Tokenize names, emails and personal numbers in URL-valued metadata paths.

    Link targets and frame URLs can carry the same personal details as the page
    path (/share/<email>/calendar). ``page`` and ``resource_reference`` have
    their own handling and are left alone.
    """
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, child in value.items():
            low = str(key).casefold()
            if top and low in {"page", "resource_reference", "privacy"}:
                out[key] = child
            elif isinstance(child, str) and ("url" in low or low in {"href", "uri", "frame_url"}):
                out[key] = _protect_url(child)
            else:
                out[key] = _protect_url_fields(child, top=False)
        return out
    if isinstance(value, list):
        return [_protect_url_fields(item, top=False) for item in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return _protect_url(value)
    return value


# "@janedoe" in a web page title (X, Instagram, Mastodon, Slack) names a person.
# Applied to desktop chat and mail apps too, never to code editors, where
# "@Override" or "@types/node" are code.
_HANDLE_DESKTOP_APPS = (
    "slack", "teams", "discord", "outlook", "mail", "thunderbird", "telegram",
    "whatsapp", "signal", "messages", "element", "mattermost", "zoom", "webex",
    "superhuman", "spark", "mimestream", "skype", "rocket.chat", "zulip",
)


def _is_handle_app(app: str) -> bool:
    a = app.casefold()
    return any(name in a for name in _HANDLE_DESKTOP_APPS)
_TITLE_HANDLE_RE = re.compile(r"(?<![\w@./:+-])@([A-Za-z0-9_](?:[A-Za-z0-9_.-]{0,38}[A-Za-z0-9_])?)(?![\w@/])")


def mask_title_handles(text: str) -> str:
    from .sensitive_identifiers import stable_token
    return _TITLE_HANDLE_RE.sub(lambda m: "@" + stable_token("PERSON", m.group(1).casefold()), text)


def protect_titles_at_rest(event: dict[str, Any], *, cache: dict[str, str] | None = None) -> dict[str, Any]:
    """Apply ``protect_text`` to an event's titles and control labels before storage.

    ``cache`` lets a bulk caller (the upgrade migration) protect each distinct
    text once.
    """
    if cache is not None:
        def protect_text(text: Any) -> str:  # noqa: F811  (cached variant for bulk use)
            key = str(text or "")
            if key not in cache:
                cache[key] = _protect_text(key)
            return cache[key]
    else:
        protect_text = _protect_text
    e = copy.deepcopy(cap_event_title_surfaces(event))
    meta = e.get("metadata") if isinstance(e.get("metadata"), dict) else None
    if str(e.get("source") or (meta or {}).get("source") or "") == "agent":
        return e  # agent evidence carries no titles; its fields are allowlisted separately
    app = str(e.get("app") or "")
    original_title = str(e.get("window_title") or "")
    if original_title and is_browser_app(app):
        from .browser_privacy import mask_url_shaped_title
        original_title = mask_url_shaped_title(original_title, minimize=_minimize_url_titles())
        original_title = mask_title_handles(original_title)
    elif original_title and _is_handle_app(app):
        original_title = mask_title_handles(original_title)
    if original_title and ("http" in original_title or "/" in original_title):
        # A URL written inside a title ("Shared: https://acme.atlassian.net/wiki/...")
        # gets the same masking as a visited page, in browser and desktop titles.
        from .browser_privacy import mask_urls_in_text
        original_title = mask_urls_in_text(original_title, person_only=not _minimize_url_titles())
    if original_title:
        e["window_title"] = protect_text(original_title)
    if meta is None:
        return e
    meta = copy.deepcopy(meta)
    page = meta.get("page") if isinstance(meta.get("page"), dict) else None
    if page is not None:
        page = dict(page)
        raw_page_title = str(page.get("title") or original_title or "")
        if is_browser_app(app) or page.get("hostname"):
            # The recognised work surface (Gmail, Salesforce, ...) for grouping.
            page["surface"] = safe_surface(
                app=app, hostname=str(page.get("hostname") or ""),
                pathname=str(page.get("pathname") or ""), title=raw_page_title,
            ) or page.get("surface") or "Browser"
        if page.get("title"):
            from .browser_privacy import mask_urls_in_text
            page["title"] = protect_text(mask_title_handles(mask_urls_in_text(
                str(page["title"]), person_only=not _minimize_url_titles())))
        if page.get("pathname"):
            page["pathname"] = protect_path(page["pathname"])
        meta["page"] = page
    target = meta.get("target") if isinstance(meta.get("target"), dict) else None
    if target is not None:
        target = dict(target)
        for key in _TARGET_TEXT_KEYS:
            if isinstance(target.get(key), str) and target[key]:
                from .browser_privacy import mask_urls_in_text
                label = mask_urls_in_text(target[key], person_only=not _minimize_url_titles())
                if is_browser_app(app) or _is_handle_app(app):
                    label = mask_title_handles(label)
                target[key] = protect_text(label)
        meta["target"] = target
    if is_browser_app(app) and not e.get("window_title") and page:
        e["window_title"] = str(page.get("surface") or "")
    meta = _protect_url_fields(meta)
    privacy = dict(meta.get("privacy") or {}) if isinstance(meta.get("privacy"), dict) else {}
    privacy["titles"] = "kept_with_sensitive_details_tokenized"
    meta["privacy"] = privacy
    e["metadata"] = meta
    return e


protect_text = _protect_text

# Kept for callers of the pre-v0.108 name.
minimize_browser_title_at_rest = protect_titles_at_rest

__all__ = ["cap_title_text", "cap_event_title_surfaces", "minimize_browser_title_at_rest", "protect_path", "protect_text", "protect_titles_at_rest"]
