"""Local proposal source refusal for retained rows overlapping range tombstones."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from shared import evidence_deletion


def require_clean_proposal_source(rows: Iterable[dict[str, Any]]) -> None:
    """Fail closed before workflow derivation, never silently filter rows.

    The canonical query remains bounded and unchanged. An incomplete purge
    must not turn deleted observations into new proposal evidence or summaries.
    The existing overlap classifier handles point and duration observations.
    """
    try:
        state = evidence_deletion.read_state()
        if not state["intervals"]:
            return
        for row in rows:
            if evidence_deletion.event_intersects_deleted_range(row, state=state):
                raise ValueError("Selected source overlaps a deleted evidence range")
    except (evidence_deletion.DeletionStateUnavailable, OSError, ValueError, TypeError, KeyError, OverflowError):
        raise ValueError("Local proposal source could not be established as outside deleted ranges") from None
