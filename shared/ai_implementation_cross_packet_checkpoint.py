"""Private cross-packet discovery workspace checkpoint.

The retained inputs are sensitive and never external-model context. Replay
the ordinary checkpoint producer, candidate inventory, and optionally the
exact reviewed comparison. Current portfolio mappings, a live write preview,
editor selection, confirmations and execution authority are never restored.
"""
from __future__ import annotations

from . import ai_implementation_cross_packet_portfolio as cross
from . import ai_implementation_review as contract

FORMAT = "openworkgraph.implementation-cross-packet-private-workspace.v1"
MAX_BYTES = 6 * 1024 * 1024
MAX_REQUEST = 8 * 1024 * 1024
FIELDS = {"items", "inventory_sha256", "worklist_json", "comparison_sha256"}
FLAGS = {
    "contains_private_original_checkpoints": True,
    "original_checkpoint_texts_preserved": True,
    "retained_inventory_replayed": True,
    "current_portfolio_snapshot_retained": False,
    "current_portfolio_snapshot_restored": False,
    "current_saved_idea_revisions_verified": False,
    "editor_selection_restored": False,
    "planning_write_preview_restored": False,
    "final_confirmation_restored": False,
    "credentials_scanned_or_redacted": False,
    "local_private_retention_required": True,
    **cross.FLAGS,
}


def replay(inputs):
    cross.exact(inputs, FIELDS, "private cross-packet workspace inputs")
    items = inputs["items"]
    inv, _ = cross.require_inventory(items, inputs["inventory_sha256"])
    work_raw, comparison_pin = inputs["worklist_json"], inputs["comparison_sha256"]
    cross.require((work_raw is None) == (comparison_pin is None),
                  "Retain a reviewed comparison only with its exact original scenario assumptions")
    result = {"inventory": inv, "comparison": None, "worklist": None}
    if work_raw is not None:
        cross.pin(comparison_pin)
        plan = cross.decode(work_raw, cross.MAX_PLAN_BYTES)
        comparison = cross.compare(items, inv["inventory_sha256"], plan, True)
        cross.require(comparison["comparison_sha256"] == comparison_pin, "Original reviewed scenario comparison changed")
        result["comparison"] = comparison
        result["worklist"] = plan
    return result


def create(inputs, confirmed):
    cross.require(confirmed is True, "Explicit private workspace checkpoint preparation required")
    result = replay(inputs)
    body = {"format": FORMAT, "inputs": inputs,
            "retained_stage": "reviewed_comparison" if result["comparison"] is not None else "reviewed_inventory",
            "retained_comparison_replayed": result["comparison"] is not None, **FLAGS}
    doc = {**body, "workspace_sha256": contract._digest(body)}
    raw = contract._json(doc)
    cross.require(len(raw) <= MAX_BYTES, "Private workspace exceeds 6 MiB")
    cross.require(len(contract._json({"workspace_json": raw.decode("utf-8"),
                                      "expected_workspace_sha256": doc["workspace_sha256"],
                                      "confirmed": True})) <= MAX_REQUEST,
                  "Private workspace would exceed the encoded restore request budget")
    return doc, result


def restore(raw, expected, confirmed):
    cross.require(confirmed is True, "Explicit private workspace replacement required")
    cross.pin(expected)
    value = cross.decode(raw, MAX_BYTES)
    cross.require(isinstance(value, dict) and value.get("format") == FORMAT and value.get("workspace_sha256") == expected,
                  "Original private workspace pin differs")
    cross.require(contract._digest({k: v for k, v in value.items() if k != "workspace_sha256"}) == expected,
                  "Private workspace changed")
    rebuilt, result = create(value["inputs"], True)
    cross.require(contract._json(rebuilt) == contract._json(value), "Private workspace differs from exact original inputs")
    return rebuilt, result
