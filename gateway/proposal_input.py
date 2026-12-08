"""Untrusted proposal input boundary shared by Gateway REST and hosted MCP."""
from __future__ import annotations

import json
from typing import Any

MAX_PROPOSAL_JSON_BYTES = 1_000_000
MAX_PROPOSAL_JSON_DEPTH = 32
MAX_PROPOSAL_JSON_NODES = 50_000


def decode_proposal_json(raw: bytes | bytearray | str) -> dict[str, Any]:
    """Decode a bounded JSON object without duplicate keys or nonfinite numbers.

    Reject pathological nesting and container sizes before callers perform
    schema validation or query the evidence store. Error messages are static:
    attacker-controlled values or private claims must not be echoed.
    """
    if isinstance(raw, str):
        if len(raw) > MAX_PROPOSAL_JSON_BYTES:
            raise ValueError("proposal JSON byte budget exceeded")
        raw = raw.encode("utf-8")
    if len(raw) > MAX_PROPOSAL_JSON_BYTES:
        raise ValueError("proposal JSON byte budget exceeded")

    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate proposal JSON key")
            result[key] = value
        return result

    def reject_constant(_value):
        raise ValueError("nonfinite proposal JSON number")

    def finite_float(value):
        import math
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("nonfinite proposal JSON number")
        return number

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs,
                           parse_constant=reject_constant, parse_float=finite_float)
    except (ValueError, TypeError, RecursionError, OverflowError) as exc:
        raise ValueError("invalid proposal JSON") from exc
    if not isinstance(value, dict):
        raise ValueError("proposal JSON must be an object")

    pending = [(value, 1)]
    nodes = 0
    while pending:
        item, depth = pending.pop()
        nodes += 1
        if nodes + len(pending) > MAX_PROPOSAL_JSON_NODES or depth > MAX_PROPOSAL_JSON_DEPTH:
            raise ValueError("proposal JSON complexity budget exceeded")
        if isinstance(item, dict):
            children = item.values()
        elif isinstance(item, list):
            children = item
        else:
            # JSON escapes may encode unpaired surrogates despite valid UTF-8.
            # Reject these rather than failing during a later response encode.
            if isinstance(item, str):
                try:
                    item.encode("utf-8")
                except UnicodeEncodeError as exc:
                    raise ValueError("invalid proposal JSON string") from exc
            continue
        if nodes + len(pending) + len(children) > MAX_PROPOSAL_JSON_NODES:
            raise ValueError("proposal JSON complexity budget exceeded")
        if isinstance(item, dict):
            for key in item:
                try:
                    key.encode("utf-8")
                except UnicodeEncodeError as exc:
                    raise ValueError("invalid proposal JSON key") from exc
        pending.extend((child, depth + 1) for child in children)
    return value


def validate_proposal_envelope(proposal: Any, evidence_sha256: str) -> None:
    """Cheap structural preflight; citation membership is still reviewed later."""
    from shared.external_ai_proposal import FORMAT, HEX, SECTIONS

    if (not isinstance(evidence_sha256, str) or not HEX.fullmatch(evidence_sha256)
            or not isinstance(proposal, dict)
            or set(proposal) != {"format", "evidence_sha256", "sections"}
            or proposal["format"] != FORMAT
            or proposal["evidence_sha256"] != evidence_sha256):
        raise ValueError("invalid proposal envelope or integrity pin")
    sections = proposal["sections"]
    if not isinstance(sections, dict) or set(sections) != set(SECTIONS):
        raise ValueError("invalid proposal sections")
    for section in SECTIONS:
        entries = sections[section]
        if not isinstance(entries, list) or not 1 <= len(entries) <= 20:
            raise ValueError("invalid proposal section entry count")
        for entry in entries:
            if (not isinstance(entry, dict)
                    or set(entry) != {"kind", "text", "citations"}
                    or not isinstance(entry["kind"], str)
                    or not isinstance(entry["text"], str)
                    or len(entry["text"]) > 2000
                    or not isinstance(entry["citations"], list)
                    or len(entry["citations"]) > 20):
                raise ValueError("invalid proposal entry")
