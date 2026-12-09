"""Byte budget for local proposal evidence responses (not ordinary navigation)."""
from __future__ import annotations

import json
from typing import Any

# Match the offline proposal reviewer's evidence-file limit. This bounds
# serialized evidence, not the memory used to reconstruct or redact it.
MAX_PROPOSAL_RESPONSE_BYTES = 16 * 1024 * 1024


class ProposalResponseTooLarge(ValueError):
    """The selected evidence cannot be delivered without exceeding the budget."""


def check_response_size(size: int) -> None:
    if size > MAX_PROPOSAL_RESPONSE_BYTES:
        raise ProposalResponseTooLarge("Local proposal response exceeds byte budget")


def append_response_chunk(buffer: bytearray, chunk: bytes) -> None:
    """Check before extending the accumulator; never return a truncated result."""
    check_response_size(len(buffer) + len(chunk))
    buffer.extend(chunk)


def check_proposal_object_size(value: Any) -> int:
    """Bound the canonical ASCII JSON object, without joining encoded chunks.

    Use the shared reviewer's JSON encoding conventions. This is a conservative
    serialized object budget, not a bound on MCP envelopes or Python memory.
    """
    encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=True, allow_nan=False)
    size = 0
    for chunk in encoder.iterencode(value):
        # ensure_ascii=True guarantees one byte per encoded character.
        size += len(chunk)
        check_response_size(size)
    return size
