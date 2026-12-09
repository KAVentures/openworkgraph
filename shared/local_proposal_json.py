"""Strict JSON decoding for local proposal inputs and protected responses."""
from __future__ import annotations

import json
import math
from typing import Any


def decode_strict_json_object(
    raw: str | bytes | bytearray, *, max_depth: int = 64, max_nodes: int = 1_000_000,
) -> dict[str, Any]:
    """Reject ambiguous JSON, nonfinite numbers, invalid Unicode and excess structure.

    Callers enforce their own serialized byte budgets before decoding. The
    traversal bounds the decoded object's depth and value count; it is not a
    bound on the decoder's transient memory use.
    """
    def pairs(items):
        output = {}
        for key, value in items:
            if key in output:
                raise ValueError("Duplicate proposal JSON key")
            output[key] = value
        return output

    def constant(_):
        raise ValueError("Nonfinite proposal JSON number")

    def finite(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError("Nonfinite proposal JSON number")
        return result

    text = raw if isinstance(raw, str) else raw.decode("utf-8")
    value = json.loads(text, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite)
    if not isinstance(value, dict):
        raise ValueError("Proposal JSON must be an object")
    pending = [(value, 1)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        if depth > max_depth or count + len(pending) > max_nodes:
            raise ValueError("Proposal JSON complexity budget exceeded")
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
        if count + len(pending) + len(children) > max_nodes:
            raise ValueError("Proposal JSON complexity budget exceeded")
        pending.extend((child, depth + 1) for child in children)
    return value
