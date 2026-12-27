from __future__ import annotations

"""Deciding when a same-app window title is a different document.

Titles change for many reasons that are not a new document: unread counts,
unsaved markers, "Edited" suffixes, progress percentages, "Not Responding".
``document_key`` removes that noise so only material changes count, and the
collector additionally requires the new title to persist for a few polls.
"""

import re

_BADGE = r"(?:[\(\[]\s*\d{1,5}\+?\s*(?:unread|new|olästa|nya)?\s*[\)\]])"
# Programs that are busy turn one of these at the start of the title (terminals, build tools, AI agents).
_SPINNER = r"(?:[\u2800-\u28ff✢✳✶✻✽◐◓◑◒⏳⌛]+(?=\s))"
_LEADING = re.compile(rf"^\s*(?:{_BADGE}|[•●◉∙*✱]+|{_SPINNER})\s*", re.I)
_INNER_BADGE = re.compile(rf"\s*{_BADGE}", re.I)
_TRAILING = re.compile(
    r"\s*(?:"
    r"[—–-]\s*(?:edited|modified|saved|saving…?|autosaved|not responding|redigerad|sparad|svarar inte)"
    r"|\(\s*(?:not responding|read-only|edited|svarar inte|skrivskyddad)\s*\)"
    r"|[•●*]"
    r"|\d{1,3}\s?%"
    r")\s*$",
    re.I,
)


def document_key(title: str) -> str:
    """A normalized title for comparing documents within one application."""
    text = re.sub(r"\s+", " ", str(title or "")).strip()
    previous = None
    while previous != text:
        previous = text
        text = _LEADING.sub("", text)
        text = _TRAILING.sub("", text)
        text = _INNER_BADGE.sub("", text).strip()
    return text.casefold()


def is_material_change(current_key: str, candidate_key: str) -> bool:
    """A switch to an empty title (a dialog, an untitled moment) is not a document change."""
    return bool(candidate_key) and candidate_key != current_key


_FILE_REF = re.compile(r"owg:f:[0-9a-f]{24}")


def _observed_file(state: dict) -> str:
    """Return only the native collector's stable, opaque file identity."""
    if state.get("excluded"):
        return ""
    context = state.get("business_context")
    if not isinstance(context, dict):
        return ""
    file = context.get("file_reference")
    if not isinstance(file, dict):
        return ""
    ref = file.get("file_ref")
    return ref if isinstance(ref, str) and _FILE_REF.fullmatch(ref) else ""


def document_boundary_candidate(current: dict, observed: dict) -> tuple[tuple[str, str], str] | None:
    """Return a debounce identity and reason, not a verified business action.

    A file reference names the path, not its current content version. Hash
    changes within the same file are not document switches. Newly available
    or unavailable references are evidence-coverage boundaries rather than
    asserted switches. Preserve the existing title fallback for observations
    with no reference and for material title changes within the same file.
    """
    if current.get("excluded") or observed.get("excluded"):
        return None
    before, after = _observed_file(current), _observed_file(observed)
    title = str(observed.get("document_key") or "")
    if before and after and before != after:
        return ("file", after), "document_change"
    if after and not before:
        return ("file", after), "document_reference_observed"
    if before and not after:
        return ("reference_unavailable", title), "document_reference_unavailable"
    if is_material_change(str(current.get("document_key") or ""), title):
        return ("title", title), "document_change"
    return None
