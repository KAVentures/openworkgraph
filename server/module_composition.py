"""Explicit first-party local router order.

Static imports preserve packaged-build discovery, and yielding each module
preserves the former interleaved import/mount order. Only secure_app mutates
the application; the module registry checks ownership and feature policy.
"""
from __future__ import annotations

from collections.abc import Iterator
from types import ModuleType


# Every router in this explicit local composition group now has a manifest.
# Keep the empty compatibility constant for the composition caller.
LEGACY_LOCAL_ROUTERS: frozenset[str] = frozenset()


def local_router_modules() -> Iterator[ModuleType]:
    """Maintain fixed route precedence, including fixed paths before catch-alls."""
    from . import sap_o2c_routes
    yield sap_o2c_routes

    from . import sap_o2c_read_routes
    yield sap_o2c_read_routes

    from . import event_log_model_review_routes
    yield event_log_model_review_routes

    from . import event_log_file_preparation_routes
    yield event_log_file_preparation_routes

    from . import event_log_simulation_routes
    yield event_log_simulation_routes

    from . import event_log_object_review_routes
    yield event_log_object_review_routes

    from . import event_log_cost_review_routes
    yield event_log_cost_review_routes

    from . import event_log_cost_analysis_routes
    yield event_log_cost_analysis_routes

    from . import event_log_routes
    yield event_log_routes

    from . import process_intelligence_routes
    yield process_intelligence_routes

    from . import m365_operator_audit_routes
    yield m365_operator_audit_routes

    from . import event_log_object_lead_time_routes
    yield event_log_object_lead_time_routes

    from . import event_log_object_binding_routes
    yield event_log_object_binding_routes

    from . import event_log_relationship_comparison_routes
    yield event_log_relationship_comparison_routes

    from . import automation_monitoring_routes
    yield automation_monitoring_routes

    from . import automation_report_routes
    yield automation_report_routes

    from . import communications_routes
    yield communications_routes

    from . import focus_report_routes
    yield focus_report_routes

    from . import offline_work_routes
    yield offline_work_routes

    from . import process_pdd_routes
    yield process_pdd_routes

    from . import agent_procurement_routes
    yield agent_procurement_routes

    from . import agent_procurement_producer_routes
    yield agent_procurement_producer_routes

    from . import agent_procurement_workforce_routes
    yield agent_procurement_workforce_routes

    from . import automation_pipeline_analysis_routes
    yield automation_pipeline_analysis_routes

    from . import automation_pipeline_routes
    yield automation_pipeline_routes

    from . import review_choice_routes
    yield review_choice_routes

    from . import time_allocation_routes
    yield time_allocation_routes

    from . import human_agent_scorecard_routes
    yield human_agent_scorecard_routes
