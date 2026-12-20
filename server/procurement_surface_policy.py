"""Startup-scoped optional procurement analysis policy.

This is a product-surface switch, not permission to read/write evidence or
a way to stop producers. Retained-data and producer controls remain intact.
"""
from __future__ import annotations

import os

ANALYSIS_OPERATIONS = frozenset((
    "compare",
    "freeze",
    "review",
    "nominate",
    "assess",
    "decide",
    "outcome-review",
    "rollout-review",
    "deployment-review",
    "deployment-decide",
    "operating-cost",
    "case-robustness",
    "router-freeze",
    "router-review",
    "router-change-freeze",
    "router-change-assess",
    "router-change-decide",
    "router-pilot-freeze",
    "router-pilot-review",
    "router-pilot-decide",
    "router-monitor-freeze",
    "router-monitor-review",
    "router-monitor-decide",
))
MANAGEMENT_OPERATIONS = frozenset((
    "router-journal-list",
    "router-journal-append",
    "router-journal-refresh",
    "router-journal-schedule",
    "router-journal-detail",
    "router-journal-decide",
    "router-journal-forget",
    "router-producer-grant",
    "router-producer-revoke",
    "router-producer-manifest",
    "router-finance-reconcile",
    "router-corroboration-require",
    "router-corroboration-manifest",
    "router-corroboration-record",
    "router-source-outcome-bind",
    "router-source-outcome-check",
    "router-source-finance-check",
))


def analysis_enabled_from_env(value: str) -> bool:
    if value not in ("", "0", "1"):
        raise ValueError("invalid OWG_DISABLED_PROCUREMENT_ANALYSIS setting; use 0 or 1")
    return value != "1"


ANALYSIS_ENABLED = analysis_enabled_from_env(os.environ.get("OWG_DISABLED_PROCUREMENT_ANALYSIS", ""))


def validate_operation_inventory(operations: tuple[str, ...]) -> None:
    if (ANALYSIS_OPERATIONS & MANAGEMENT_OPERATIONS
            or len(operations) != len(set(operations))
            or set(operations) != ANALYSIS_OPERATIONS | MANAGEMENT_OPERATIONS):
        raise ValueError("procurement operation inventory is incomplete or ambiguous")


def operation_enabled(operation: str) -> bool:
    return (operation in MANAGEMENT_OPERATIONS
            or (ANALYSIS_ENABLED and operation in ANALYSIS_OPERATIONS))


def dashboard_policy() -> dict:
    return {
        "analysisEnabled": ANALYSIS_ENABLED,
        "analysisOperations": sorted(ANALYSIS_OPERATIONS),
        "managementOperations": sorted(MANAGEMENT_OPERATIONS),
    }
