from __future__ import annotations

"""Small bilingual, privacy-safe semantic action vocabulary.

Returned labels are fixed canonical strings. Arbitrary modifiers, names and
resource text are never copied into the output.
"""

import re
from typing import Any


_LABEL_FIELDS = ("label", "title", "description", "help", "name", "identifier")
_SECURE_TEXT = re.compile(
    r"password|passcode|one[- ]?time|\botp\b|security code|credit card"
    r"|lösenord|engångskod|säkerhetskod|kreditkort",
    re.I,
)
_SECURE_TYPES = frozenset({"password", "secure", "securetext", "secure_text", "axsecuretextfield"})
_MAX_FIELD_LENGTH = 4096


def safe_target_text_fields(target: dict[str, Any] | None, *, limit: int = 180) -> tuple[str, ...]:
    """Ordered, bounded text fields for an observed non-secure control.

    Both minimized and richer projections use the same fail-closed guard.
    Only scalar strings participate; later fields may veto a secure control
    but cannot provide a missing object for an unrelated leading action.
    No raw target value or user-entered field contents are inspected.
    """
    if not isinstance(target, dict) or target.get("secure"):
        return ()
    for key in ("type", "role", "subrole"):
        value = target.get(key)
        if isinstance(value, str) and value.strip().casefold() in _SECURE_TYPES:
            return ()
    result = []
    for key in _LABEL_FIELDS:
        value = target.get(key)
        if value is None or value == "":
            continue
        if not isinstance(value, str) or len(value) > _MAX_FIELD_LENGTH:
            return ()
        # Inspect the complete bounded field before truncating a label.
        text = re.sub(r"\s+", " ", value).strip()
        if _SECURE_TEXT.search(text):
            return ()
        if text:
            result.append(text[:limit])
    return tuple(result)


_OBJECTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("email", re.compile(r"\b(?:e-?mail|email|mail|mejl)\b", re.I)),
    ("message", re.compile(r"\b(?:message|meddelande)\b", re.I)),
    ("account", re.compile(r"\b(?:account|konto)\b", re.I)),
    ("ticket", re.compile(r"\b(?:ticket|ärende)\b", re.I)),
    ("invoice", re.compile(r"\b(?:invoice|faktura)\b", re.I)),
    ("conversation", re.compile(r"\b(?:conversation|konversation|chatt)\b", re.I)),
    ("status", re.compile(r"\bstatus\b", re.I)),
    ("attachment", re.compile(r"\b(?:attachment|bilaga)\b", re.I)),
    ("repository", re.compile(r"\b(?:repository|repo)\b", re.I)),
    ("issue", re.compile(r"\b(?:issue|problemrapport)\b", re.I)),
    ("case", re.compile(r"\b(?:case|ärende)\b", re.I)),
)

_VERBS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("open", re.compile(r"^\s*(?:open|öppna)\b", re.I)),
    ("create", re.compile(r"^\s*(?:create|new|skapa|nytt|ny|nya)\b", re.I)),
    ("update", re.compile(r"^\s*(?:update|uppdatera)\b", re.I)),
    ("archive", re.compile(r"^\s*(?:archive|arkivera)\b", re.I)),
    ("delete", re.compile(r"^\s*(?:delete|remove|radera|ta\s+bort)\b", re.I)),
    ("send", re.compile(r"^\s*(?:send|skicka)\b", re.I)),
    ("save", re.compile(r"^\s*(?:save|spara)\b", re.I)),
    ("reply", re.compile(r"^\s*(?:reply|svara)\b", re.I)),
    ("forward", re.compile(r"^\s*(?:forward|vidarebefordra)\b", re.I)),
    ("approve", re.compile(r"^\s*(?:approve|godkänn(?:a)?)\b", re.I)),
    ("reject", re.compile(r"^\s*(?:reject|decline|avvisa|neka)\b", re.I)),
    ("complete", re.compile(r"^\s*(?:complete|finish|slutför(?:a)?|avsluta)\b", re.I)),
    ("upload", re.compile(r"^\s*(?:upload|ladda\s+upp)\b", re.I)),
    ("download", re.compile(r"^\s*(?:download|ladda\s+ner)\b", re.I)),
    ("confirm", re.compile(r"^\s*(?:confirm|bekräfta)\b", re.I)),
    ("search", re.compile(r"^\s*(?:search|sök)\b", re.I)),
)


def _object(text: str) -> str:
    matches = [name for name, pattern in _OBJECTS if pattern.search(text)]
    # Swedish "ärende" does not independently distinguish a case from a
    # ticket. Preserve the existing ticket convention for Open/Create,
    # but never select one of several different mentioned objects.
    if matches == ["ticket", "case"] and not re.search(r"\b(?:ticket|case)\b", text, re.I):
        return "ticket"
    return matches[0] if len(matches) == 1 else ""


def safe_semantic_action_label(target: dict[str, Any] | None) -> str:
    """Return one fixed semantic label or ``""`` when no safe mapping exists."""
    fields = safe_target_text_fields(target)
    if not fields:
        return ""
    text = fields[0]

    verb = ""
    for canonical, pattern in _VERBS:
        if pattern.search(text):
            verb = canonical
            break
    if not verb:
        return ""

    obj = _object(text)
    if verb == "open" and obj in {"email", "message", "account", "ticket", "invoice", "conversation"}:
        return f"Open {obj}"
    if verb == "create" and obj in {"email", "message", "account", "ticket", "invoice", "conversation", "repository", "issue", "case"}:
        return f"Create {obj}"
    if verb == "update" and obj == "status":
        return "Update status"
    if verb == "archive":
        return "Archive"
    if verb == "delete":
        return "Delete"
    if verb == "send":
        return "Send"
    if verb == "save":
        return "Save"
    if verb == "reply":
        return "Reply"
    if verb == "forward":
        return "Forward"
    if verb == "approve":
        return "Approve invoice" if obj == "invoice" else "Approve"
    if verb == "reject":
        return "Reject"
    if verb == "complete":
        return "Complete case" if obj == "case" else "Complete"
    if verb == "upload":
        return "Upload attachment" if obj == "attachment" else "Upload"
    if verb == "download":
        return "Download"
    if verb == "confirm":
        return "Confirm"
    if verb == "search":
        return "Search"
    return ""


__all__ = ["safe_semantic_action_label", "safe_target_text_fields"]
