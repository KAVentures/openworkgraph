"""Local proposal structural identity shared by HTTP and MCP projections."""
from __future__ import annotations

from typing import Any


def proposal_evidence_identity(bundle: dict[str, Any]) -> str:
    """Fingerprint only citation identity and structural coverage, not text.

    Both local privacy projection boundaries must preserve exact occurrence
    identity, order and coverage. Never return this comparison fingerprint
    or restore identifiers that a privacy rule removed.
    """
    from shared.external_ai_proposal import inventory, digest

    _, coverage = inventory(bundle)
    provenance = bundle["provenance"]
    selector = bundle["selector"]
    count = provenance["source_event_rows_considered"]
    limit = provenance["source_event_limit"]
    if type(count) is not int or type(limit) is not int or not 0 <= count <= limit or limit < 1:
        raise ValueError("Invalid proposal source coverage")
    return digest({
        "selected_execution_ids": provenance["selected_execution_ids"],
        "selector": {key: selector[key] for key in
                     ("selection_mode", "execution_ids", "selected_execution_count")},
        "source_event_limit": provenance["source_event_limit"],
        "source_event_rows_considered": provenance["source_event_rows_considered"],
        "source_limit_reached": provenance["source_limit_reached"],
        "requested_window": provenance["requested_window"],
        "coverage": coverage,
        "occurrences": [
            {"execution_id": run["execution_id"],
             "event_refs": [event["event_ref"] for event in run["events"]]}
            for run in bundle["canonical_evidence"]
        ],
    })
