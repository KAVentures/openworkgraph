from __future__ import annotations

"""Evidence-based presentation privacy policy (v0.40).

The older presentation layer used application-name context plus title casing as a
proxy for personhood. That was too broad for enterprise/EHR data. This policy
keeps deterministic structured mail/person-field behavior, removes generic
title-case guessing, handles typed identifiers, and treats URL fields as
structured data rather than prose.
"""

import re
from typing import Any

from shared.core.browser_privacy import sanitize_pathname, sanitize_url_value
from shared.core.sensitive_identifiers import (
    _ALREADY_TOKEN_RE,
    ID_NAME_LABEL_RE,
    redact_sensitive_identifiers,
    structured_identifier_kind,
    tokenize_structured_identifier,
)

STRUCTURED_URL_FIELDS = {
    "url", "href", "uri", "frame_url", "resource_locator", "origin", "pathname",
}
HOST_FIELDS = {"hostname", "host"}
PROTECTED_FIELDS = {
    "event_id", "session_id", "device_id", "sensor_id", "organization_id",
    "actor_id", "schema_version", "browser_session_id", "work_session_id",
    "observed_at", "generated_at", "run_started_at", "resource_ref", "file_ref", "file_refs",
    "workspace_ref", "workspace_refs",
}
PATIENT_NAME_FIELDS = {
    "patient", "patient_name", "patientname", "patientnamn", "patient_display_name",
}

_WORD = r"[A-ZÅÄÖÉÜ][A-Za-zÅÄÖåäöÉéÜüÀ-ÖØ-öø-ÿ'’.-]*"
_PATIENT_LABEL_RE = re.compile(
    rf"(?P<prefix>\b(?i:patient|patientnamn|patient name|patientens namn)\s*[:\-]\s*)"
    # Records also list the patient surname first: "Patient: Holm, Sven".
    rf"(?P<name>{_WORD}(?:[ \t]+{_WORD}){{0,3}}(?:,[ \t]+{_WORD}(?=[ \t]*(?:$|[;(<\n]|\d)))?)(?![\w])"
)
# Clinic workflow labels that follow "Patient:" in record screens and are not names:
# "Patient: New Registration", "Patient: Walk In", "Patient: Test Patient".
_PATIENT_LABEL_NON_NAMES = frozenset(
    "new registration registrations walk walk-in in test patient patients unknown anonymous "
    "waiting list queue intake demo sample admission admissions discharge discharged referral referrals "
    "appointment appointments follow up follow-up search details overview record records information info "
    "portal selected none summary history registry lookup emergency urgent not found no "
    "nyregistrering ny registrering okänd okänt anonym väntelista kö inskrivning utskrivning remiss "
    "besök sök översikt journal uppgifter neuaufnahme neu aufnahme unbekannt suche übersicht".split()
)
_NAME_BEFORE_TOKEN_RE = re.compile(
    rf"(?P<name>{_WORD}(?:[ \t]+{_WORD}){{1,3}})\s*,?\s*"
    r"(?:(?i:personnummer|personnr|person\s*nr|pnr|samordningsnummer|samordningsnr|ssn)\s*[:=#-]?\s*)"
    r"(?P<token>PERSONNUMMER_[0-9A-F]{6})"
)
_NAME_DIRECT_TOKEN_RE = re.compile(
    rf"(?P<name>{_WORD}(?:[ \t]+{_WORD}){{1,3}})\s+(?P<token>PERSONNUMMER_[0-9A-F]{{6}})"
)
_PATIENT_CUE_RE = re.compile(
    r"\b(?:patient|patientnamn|patient\s+name|patientens\s+namn)\s*[:\-]?\s+",
    re.IGNORECASE,
)


def _sanitize_locator(value: str, field_name: str) -> str:
    low = field_name.casefold()
    if low in HOST_FIELDS:
        return value
    if low == "pathname":
        return sanitize_pathname(value)
    return sanitize_url_value(value)


def _redact_evidence_bound_names(text: str, presentation: Any) -> str:
    out = redact_sensitive_identifiers(text, redact_adjacent_name=True)

    def patient_repl(match: re.Match[str]) -> str:
        name = match.group("name")
        if _ALREADY_TOKEN_RE.fullmatch(name.split()[0]) or re.fullmatch(r"[A-Z][A-Z_]*", name):
            return match.group(0)  # "Patient: PERSON_266744" is already protected
        if all(word.casefold().strip(".") in _PATIENT_LABEL_NON_NAMES for word in name.replace(",", " ").split()):
            return match.group(0)
        stripped = name.rstrip(".")
        if stripped != name:  # "Patient: Sven-Erik Holm." keeps its full stop
            return match.group("prefix") + patient_repl_name(stripped) + name[len(stripped):]
        return match.group("prefix") + patient_repl_name(name)

    def patient_repl_name(name: str) -> str:
        if "," in name:
            last, first = (part.strip() for part in name.split(",", 1))
            name = f"{first} {last}"
        owner_aliases, _emails, _phones = presentation._owner_identity()
        return (
            "OWNER"
            if name.casefold() in owner_aliases
            else presentation._token("PERSON", name)
        )

    out = _PATIENT_LABEL_RE.sub(patient_repl, out)

    def token_name_repl(match: re.Match[str]) -> str:
        name = match.group("name")
        token = match.group("token")
        owner_aliases, _emails, _phones = presentation._owner_identity()
        replacement = (
            "OWNER"
            if name.casefold() in owner_aliases
            else presentation._token("PERSON", token)
        )
        whole = match.group(0)
        lead = ID_NAME_LABEL_RE.match(match.string, match.start("name"), match.end("name"))
        if lead and lead.end() < match.end("name"):
            # "Patient Ulla Berg PERSONNUMMER_x": the field label stays readable.
            name_start = lead.end()
            name = match.string[name_start:match.end("name")]
            replacement = "OWNER" if name.casefold() in owner_aliases else replacement
            rel_start = name_start - match.start(0)
            rel_end = match.end("name") - match.start(0)
            return whole[:rel_start] + replacement + whole[rel_end:]
        rel_start = match.start("name") - match.start(0)
        rel_end = match.end("name") - match.start(0)
        return whole[:rel_start] + replacement + whole[rel_end:]

    out = _NAME_BEFORE_TOKEN_RE.sub(token_name_repl, out)
    out = _NAME_DIRECT_TOKEN_RE.sub(token_name_repl, out)
    return out


def wrap_redactor(previous: Any, presentation: Any):
    """Compose typed identifier/URL protection around an existing redactor."""

    def preprocess(item: Any, *, field_name: str = "") -> Any:
        if isinstance(item, dict):
            return {key: preprocess(value, field_name=str(key)) for key, value in item.items()}
        if isinstance(item, list):
            return [preprocess(value, field_name=field_name) for value in item]
        if isinstance(item, tuple):
            return tuple(preprocess(value, field_name=field_name) for value in item)
        if not isinstance(item, str):
            return item

        low = field_name.casefold()
        if low in PROTECTED_FIELDS:
            return item
        if low in STRUCTURED_URL_FIELDS or low in HOST_FIELDS:
            return _sanitize_locator(item, low)
        if structured_identifier_kind(low):
            return tokenize_structured_identifier(low, item)

        out = _redact_evidence_bound_names(item, presentation)
        if low in PATIENT_NAME_FIELDS and presentation._looks_like_person_name(out, allow_single=True):
            owner_aliases, _emails, _phones = presentation._owner_identity()
            if out.casefold() in owner_aliases:
                return "OWNER"
            return presentation._token("PERSON", out)
        return out

    def redact_for_display(value: Any) -> Any:
        # Structured URL/identifier handling happens before the older redactor so
        # prose rules never get a chance to produce half-masked URL values.
        return previous(preprocess(value))

    redact_for_display._openworkgraph_typed_privacy_policy = True  # type: ignore[attr-defined]
    return redact_for_display


def install(presentation: Any) -> None:
    """Backward-compatible installer; production uses privacy_pipeline explicitly."""
    previous = presentation.redact_for_display
    if getattr(previous, "_openworkgraph_typed_privacy_policy", False):
        return
    presentation.redact_for_display = wrap_redactor(previous, presentation)
