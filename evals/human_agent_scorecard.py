"""Offline CLI and compatibility imports for the packaged scorecard."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.human_agent_scorecard import ARMS, MAX_CASES, MAX_INPUT_BYTES, METRICS, OUTCOMES, scorecard

__all__ = ["ARMS", "MAX_CASES", "MAX_INPUT_BYTES", "METRICS", "OUTCOMES", "scorecard"]


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Review a local paired human/agent scorecard")
    parser.add_argument("--packet", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.packet.open("rb") as source:
            raw = source.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("packet exceeds input size limit")
        result = scorecard(json.loads(raw, object_pairs_hook=_unique_pairs))
    except (OSError, ValueError, RecursionError, UnicodeError):
        parser.exit(2, "Invalid or unreadable scorecard packet; no report produced.\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
