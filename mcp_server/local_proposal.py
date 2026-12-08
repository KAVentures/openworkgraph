"""Local MCP proposal boundary: the reviewed bundle is the protected bundle."""
from __future__ import annotations

import json
import math
from typing import Any, Callable

from shared import external_ai_proposal

MAX_PROPOSAL_BYTES = 1_000_000


def decode_local_proposal(raw: str, pin: str) -> dict[str, Any]:
    """Reject ambiguous JSON and mismatched pins before reading evidence."""
    if len(raw) > MAX_PROPOSAL_BYTES or len(raw.encode("utf-8")) > MAX_PROPOSAL_BYTES:
        raise ValueError("Proposal byte budget exceeded")

    def pairs(items):
        output = {}
        for key, value in items:
            if key in output:
                raise ValueError("Duplicate proposal key")
            output[key] = value
        return output

    def constant(_):
        raise ValueError("Nonfinite proposal number")

    def finite(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError("Nonfinite proposal number")
        return result

    proposal = json.loads(raw, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite)
    if (not isinstance(pin, str) or not external_ai_proposal.HEX.fullmatch(pin)
            or not isinstance(proposal, dict)
            or set(proposal) != {"format", "evidence_sha256", "sections"}
            or proposal["format"] != external_ai_proposal.FORMAT
            or proposal["evidence_sha256"] != pin
            or not isinstance(proposal["sections"], dict)
            or set(proposal["sections"]) != set(external_ai_proposal.SECTIONS)):
        raise ValueError("Invalid proposal envelope or integrity pin")
    # Bound decoded complexity and reject malformed Unicode before a costly
    # source read. Avoid recursively traversing attacker-controlled values.
    pending = [(proposal, 1)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        if depth > 32 or count + len(pending) > 50_000:
            raise ValueError("Proposal complexity budget exceeded")
        if isinstance(item, dict):
            for key in item:
                key.encode("utf-8")
            children = item.values()
        elif isinstance(item, list):
            children = item
        else:
            if isinstance(item, str):
                item.encode("utf-8")
            continue
        if count + len(pending) + len(children) > 50_000:
            raise ValueError("Proposal complexity budget exceeded")
        pending.extend((child, depth + 1) for child in children)
    return proposal


def project_local_proposal(
    bundle: dict[str, Any], *, protect: Callable[[Any], dict[str, Any]], detail: str | None,
) -> dict[str, Any]:
    """Return one exact model-visible evidence bundle.

    The canonical occurrence inventory must survive projection unchanged;
    otherwise no citation can be safely translated back to its source.
    A projection may suppress or truncate descriptive evidence text, but
    must never silently change identifiers, coverage or membership flags.
    """
    source_inventory = external_ai_proposal.inventory(bundle)
    source_ids = tuple(bundle["provenance"]["selected_execution_ids"])
    source_limited = bundle["provenance"]["source_limit_reached"]
    visible = protect(bundle)
    if detail:
        visible["detail_level"] = detail
    if (external_ai_proposal.inventory(visible) != source_inventory
            or tuple(visible["provenance"]["selected_execution_ids"]) != source_ids
            or visible["provenance"]["source_limit_reached"] != source_limited):
        raise ValueError("Proposal citation inventory changed during protection")
    return visible
