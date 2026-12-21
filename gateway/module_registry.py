"""Explicit ownership of additive first-party Gateway router groups.

Core handlers and deliberate endpoint replacements remain in their current
factories. This registry validates the additive routers before inclusion; it
does not authenticate requests or authorize an organization or business action.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GatewayModule:
    key: str
    source: str
    routes: tuple[tuple[str, str], ...]
    requires: tuple[str, ...] = ()
    startup_disable_supported: bool = False


GATEWAY_MODULES = (
    GatewayModule("connector-jobs", "gateway/connector_job_routes.py", (
        ("GET", "/v1/admin/connector-jobs/{organization_id}/fleet"),
        ("POST", "/v1/admin/connector-jobs/{organization_id}/fleet/preview"),
        ("POST", "/v1/admin/connector-jobs/{organization_id}/fleet/apply"),
        ("GET", "/v1/admin/connector-jobs/{organization_id}"),
        ("POST", "/v1/admin/connector-jobs"),
        ("GET", "/v1/admin/connector-jobs/{organization_id}/{job_id}/history"),
        ("POST", "/v1/admin/connector-jobs/{organization_id}/{job_id}/state"),
        ("POST", "/v1/admin/connector-jobs/{organization_id}/{job_id}/rotate"),
        ("POST", "/v1/admin/connector-jobs/{organization_id}/{job_id}/rebind"),
        ("POST", "/v1/connector-worker/inspect"),
        ("POST", "/v1/connector-worker/readiness"),
        ("POST", "/v1/connector-worker/claim"),
        ("POST", "/v1/connector-worker/complete"),
        ("GET", "/admin/connector-jobs"),
    ), ()),
    GatewayModule("connector-events", "gateway/connector_event_routes.py", (
        ("GET", "/v1/admin/connector-events/{organization_id}"),
        ("POST", "/v1/admin/connector-events/{organization_id}/{job_id}/approve"),
        ("POST", "/v1/admin/connector-events/{organization_id}/export"),
        ("POST", "/v1/admin/connector-events/{organization_id}/export-csv"),
        ("GET", "/v1/connector-worker/event-publication"),
        ("POST", "/v1/connector-worker/event-publication"),
        ("GET", "/admin/connector-events"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-catalog"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-review"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-export-portable"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-export"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-export-csv"),
        ("GET", "/admin/connector-case-review"),
        ("POST", "/v1/admin/connector-events/{organization_id}/crosswalk-proposals"),
        ("GET", "/v1/admin/connector-events/{organization_id}/saved-reviews"),
        ("POST", "/v1/admin/connector-events/{organization_id}/saved-reviews"),
        ("GET", "/v1/admin/connector-events/{organization_id}/saved-reviews/{plan_id}/{revision}"),
        ("POST", "/v1/admin/connector-events/{organization_id}/saved-reviews/{plan_id}/delete"),
        ("GET", "/admin/connector-crosswalks"),
        ("POST", "/v1/admin/connector-events/{organization_id}/quality-review"),
        ("POST", "/v1/admin/connector-events/{organization_id}/quality-export"),
        ("POST", "/v1/admin/connector-events/{organization_id}/quality-export-csv"),
        ("GET", "/admin/connector-publication-quality"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-quality-export"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-conformance-catalog"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-conformance-review"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-conformance-worklist"),
        ("GET", "/v1/admin/connector-events/{organization_id}/exception-queues"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/page"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/change"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/export"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/delete"),
        ("GET", "/admin/connector-exception-triage"),
        ("POST", "/v1/admin/connector-events/{organization_id}/case-temporal-review"),
        ("GET", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/worklist"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/worklist-export"),
        ("GET", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/preview"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/{packet_id}/change"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/{packet_id}/export"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/{packet_id}/reassessment-preview"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/{packet_id}/reassessment-record"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/{packet_id}/mapping-guidance"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/{packet_id}/mapping-feasibility"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/{packet_id}/reassessment-catalog"),
        ("POST", "/v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups/{packet_id}/reassessment-build"),
        ("POST", "/v1/admin/connector-events/{organization_id}/{job_id}/{grant_id}/delete"),
    ), ("connector-jobs",)),
    GatewayModule("process-signin", "gateway/portal_signin.py", (
        ("GET", "/v1/human/processes/sign-in/config"),
        ("POST", "/v1/human/processes/sign-in"),
        ("GET", "/v1/human/processes/session/me"),
        ("POST", "/v1/human/processes/session/logout"),
    ), ()),
    GatewayModule("process-collaboration", "gateway/process_collaboration_routes.py", (
        ("GET", "/processes"),
        ("GET", "/process-graph.js"),
        ("GET", "/process-rule-editor.js"),
        ("GET", "/process-decision-editor.js"),
        ("GET", "/v1/human/processes"),
        ("POST", "/v1/human/processes"),
        ("GET", "/v1/human/processes/{workflow_id}"),
        ("POST", "/v1/human/processes/{workflow_id}"),
        ("POST", "/v1/human/processes/{workflow_id}/access"),
        ("POST", "/v1/human/processes/{workflow_id}/reviews"),
        ("POST", "/v1/human/processes/{workflow_id}/archive"),
        ("POST", "/v1/human/processes/{workflow_id}/forget"),
        ("GET", "/v1/human/processes/{workflow_id}/implementation-status"),
        ("GET", "/v1/human/processes/{workflow_id}/history"),
        ("POST", "/v1/human/processes/{workflow_id}/check-rules"),
        ("POST", "/v1/human/processes/{workflow_id}/shadow-review"),
        ("GET", "/v1/human/processes/{workflow_id}/export"),
    ), ("process-signin",)),
    GatewayModule("process-portfolio-reporting", "gateway/process_portfolio_routes.py", (
        ("GET", "/v1/human/process-readiness"),
        ("GET", "/v1/human/process-opportunities"),
    ), ("process-collaboration",), startup_disable_supported=True),
    GatewayModule("process-hierarchy", "gateway/process_hierarchy_routes.py", (
        ("GET", "/process-hierarchy-client.js"),
        ("GET", "/v1/human/process-hierarchies"),
        ("POST", "/v1/human/process-hierarchies/portfolio"),
        ("POST", "/v1/human/process-hierarchies/portfolio/export"),
        ("GET", "/v1/human/processes/{workflow_id}/hierarchy"),
        ("POST", "/v1/human/processes/{workflow_id}/hierarchy"),
        ("POST", "/v1/human/processes/{workflow_id}/hierarchy/delete"),
        ("POST", "/v1/human/processes/{workflow_id}/hierarchy/compare"),
        ("POST", "/v1/human/processes/{workflow_id}/hierarchy/reference-refresh"),
        ("GET", "/v1/human/processes/{workflow_id}/hierarchy/export"),
    ), ("process-collaboration",)),
    GatewayModule("process-benefit", "gateway/process_benefit_routes.py", (
        ("GET", "/process-benefit-client.js"),
        ("GET", "/v1/human/process-benefit-portfolio"),
        ("POST", "/v1/human/process-benefit-portfolio/estimate"),
        ("POST", "/v1/human/process-benefit-portfolio/export"),
        ("GET", "/v1/human/processes/{workflow_id}/benefits"),
        ("POST", "/v1/human/processes/{workflow_id}/benefits"),
        ("GET", "/v1/human/processes/{workflow_id}/benefits/export"),
        ("POST", "/v1/human/processes/{workflow_id}/benefits/delete"),
    ), ("process-collaboration",)),
    GatewayModule("process-value-measurement", "gateway/process_value_measurement_routes.py", (
        ("GET", "/process-value-measurement-client.js"),
        ("GET", "/v1/human/processes/{workflow_id}/value-measurements"),
        ("POST", "/v1/human/processes/{workflow_id}/value-measurements"),
        ("GET", "/v1/human/processes/{workflow_id}/value-measurements/export"),
        ("POST", "/v1/human/processes/{workflow_id}/value-measurements/delete"),
    ), ("process-collaboration",)),
    GatewayModule("process-opportunity", "gateway/process_opportunity_routes.py", (
        ("GET", "/process-opportunity-client.js"),
        ("GET", "/v1/human/process-opportunity-pipeline"),
        ("POST", "/v1/human/process-opportunity-pipeline/preview"),
        ("GET", "/v1/human/processes/{workflow_id}/opportunity"),
        ("POST", "/v1/human/processes/{workflow_id}/opportunity"),
        ("POST", "/v1/human/processes/{workflow_id}/opportunity/transition"),
        ("GET", "/v1/human/processes/{workflow_id}/opportunity/export"),
        ("POST", "/v1/human/processes/{workflow_id}/opportunity/delete"),
    ), ("process-collaboration",)),
    GatewayModule("process-dependency", "gateway/process_dependency_routes.py", (
        ("GET", "/process-dependency-client.js"),
        ("GET", "/v1/human/process-dependency-graph"),
        ("GET", "/v1/human/process-dependency-graph/export"),
        ("GET", "/v1/human/processes/{workflow_id}/dependencies/build-status"),
        ("GET", "/v1/human/processes/{workflow_id}/dependencies/build"),
        ("GET", "/v1/human/processes/{workflow_id}/dependencies"),
        ("POST", "/v1/human/processes/{workflow_id}/dependencies"),
        ("POST", "/v1/human/processes/{workflow_id}/dependencies/delete"),
        ("GET", "/v1/human/processes/{workflow_id}/dependencies/export"),
    ), ("process-collaboration",)),
    GatewayModule("process-implementation", "gateway/process_implementation_routes.py", (
        ("GET", "/process-implementation-client.js"),
        ("GET", "/v1/human/processes/{workflow_id}/implementation-plan"),
        ("POST", "/v1/human/processes/{workflow_id}/implementation-plan"),
        ("GET", "/v1/human/processes/{workflow_id}/implementation-plan/history"),
        ("POST", "/v1/human/processes/{workflow_id}/implementation-plan/history/compare"),
        ("POST", "/v1/human/processes/{workflow_id}/implementation-plan/reports"),
        ("POST", "/v1/human/processes/{workflow_id}/implementation-plan/freeze"),
        ("POST", "/v1/human/processes/{workflow_id}/implementation-plan/delete"),
        ("GET", "/v1/human/processes/{workflow_id}/implementation-plan/export"),
    ), ("process-collaboration",)),
    GatewayModule("process-opportunity-projects", "gateway/shared_opportunity_project_routes.py", (
        ("GET", "/shared-opportunity-project-client.js"),
        ("GET", "/v1/human/processes/{workflow_id}/opportunity-projects"),
        ("POST", "/v1/human/processes/{workflow_id}/opportunity-projects"),
        ("GET", "/v1/human/processes/{workflow_id}/opportunity-projects/{project_id}/manifest"),
        ("POST", "/v1/human/processes/{workflow_id}/opportunity-projects/{project_id}/regenerate"),
        ("POST", "/v1/human/processes/{workflow_id}/opportunity-projects/delete"),
    ), ("process-collaboration",)),
    GatewayModule("process-lineage", "gateway/process_lineage_routes.py", (
        ("GET", "/v1/human/processes/{workflow_id}/lineage"),
    ), ("process-collaboration",)),
    GatewayModule("process-procurement", "gateway/process_procurement_routes.py", (
        ("GET", "/process-procurement-client.js"),
        ("GET", "/v1/human/process-procurement-portfolio"),
        ("GET", "/v1/human/processes/{workflow_id}/procurement"),
        ("POST", "/v1/human/processes/{workflow_id}/procurement"),
        ("POST", "/v1/human/processes/{workflow_id}/procurement/decision"),
        ("POST", "/v1/human/processes/{workflow_id}/procurement/check-handoff"),
        ("POST", "/v1/human/processes/{workflow_id}/procurement/delete"),
    ), ("process-collaboration",)),
    GatewayModule("analysis-signin", "gateway/portal_signin.py", (
        ("GET", "/v1/human/analyses/sign-in/config"),
        ("POST", "/v1/human/analyses/sign-in"),
        ("GET", "/v1/human/analyses/session/me"),
        ("POST", "/v1/human/analyses/session/logout"),
    ), ()),
    GatewayModule("analysis-publications", "gateway/analysis_publication_routes.py", (
        ("GET", "/analyses"),
        ("GET", "/analysis-snapshot-client.js"),
        ("GET", "/analysis-bundle-client.js"),
        ("GET", "/v1/human/analyses"),
        ("POST", "/v1/human/analyses"),
        ("POST", "/v1/human/analyses/with-cases"),
        ("POST", "/v1/human/analyses/{view_id}/with-cases"),
        ("GET", "/v1/human/analyses/{view_id}"),
        ("POST", "/v1/human/analyses/{view_id}"),
        ("GET", "/v1/human/analyses/{view_id}/access"),
        ("POST", "/v1/human/analyses/{view_id}/access"),
        ("POST", "/v1/human/analyses/{view_id}/delete"),
        ("GET", "/v1/human/analyses/{view_id}/export"),
    ), ("analysis-signin",)),
    GatewayModule("analysis-revision-comparison", "gateway/analysis_revision_comparison_routes.py", (
        ("GET", "/v1/human/analyses/{view_id}/compare"),
        ("POST", "/v1/human/analysis-portfolio/compare"),
        ("GET", "/v1/human/analyses/{view_id}/history-review"),
        ("POST", "/v1/human/analyses/{view_id}/history-review"),
    ), ("analysis-publications",), startup_disable_supported=True),
    GatewayModule("analysis-case-data", "gateway/analysis_case_routes.py", (
        ("GET", "/analysis-cases-client.js"),
        ("POST", "/v1/human/analyses/{view_id}/case-data"),
        ("GET", "/v1/human/analyses/{view_id}/case-data"),
        ("GET", "/v1/human/analyses/{view_id}/case-data/cases/{case_code}"),
        ("GET", "/v1/human/analyses/{view_id}/case-data/access"),
        ("POST", "/v1/human/analyses/{view_id}/case-data/access"),
        ("POST", "/v1/human/analyses/{view_id}/case-data/delete"),
        ("GET", "/v1/human/analyses/{view_id}/case-data/export"),
    ), ("analysis-publications",)),
    GatewayModule("analysis-case-queries", "gateway/analysis_case_query_routes.py", (
        ("GET", "/analysis-case-queries-client.js"),
        ("GET", "/v1/human/analyses/{view_id}/case-data/queries"),
        ("GET", "/v1/human/analyses/{view_id}/case-data/queries/{query_id}"),
        ("GET", "/v1/human/analyses/{view_id}/case-data/queries/{query_id}/export"),
        ("POST", "/v1/human/analyses/{view_id}/case-data/queries/{query_id}/delete"),
    ), ("analysis-case-data",)),
    GatewayModule("analysis-case-query-authoring", "gateway/analysis_case_query_authoring_routes.py", (
        ("POST", "/v1/human/analyses/{view_id}/case-data/query"),
        ("POST", "/v1/human/analyses/{view_id}/case-data/queries"),
        ("POST", "/v1/human/analyses/{view_id}/case-data/queries/{query_id}"),
    ), ("analysis-case-queries",), startup_disable_supported=True),
)


def _route_counts(routes: Any) -> Counter[tuple[str, str]]:
    # Newer FastAPI versions defer included routers; inspect effective routes.
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:
        effective = routes
    else:
        effective = iter_route_contexts(routes)
    return Counter(
        (method, route.path)
        for route in effective
        if isinstance(getattr(route, "path", None), str)
        for method in (getattr(route, "methods", ()) or ())
    )


class GatewayRegistry:
    def __init__(self, modules: tuple[GatewayModule, ...] = GATEWAY_MODULES):
        self.modules = {module.key: module for module in modules}
        if len(self.modules) != len(modules):
            raise ValueError("duplicate Gateway module key")
        declared = [route for module in modules for route in module.routes]
        if len(declared) != len(set(declared)):
            raise ValueError("duplicate Gateway route ownership")
        preceding: set[str] = set()
        for module in modules:
            if not set(module.requires) <= preceding:
                raise ValueError("unknown or out-of-order Gateway dependency")
            preceding.add(module.key)
        self.mounted: set[str] = set()

    def include(self, app: Any, key: str, router: Any) -> None:
        module = self.modules.get(key)
        if module is None or key in self.mounted:
            raise ValueError("unknown or already mounted Gateway module")
        if not set(module.requires) <= self.mounted:
            raise ValueError("Gateway module dependencies not mounted")
        actual = _route_counts(router.routes)
        if actual != Counter(module.routes):
            raise ValueError("Gateway module router differs from its manifest: " + key)
        existing = _route_counts(app.routes)
        if any(existing[route] for route in actual):
            raise ValueError("Gateway module route already exists: " + key)
        app.include_router(router)
        self.mounted.add(key)

    def assert_present(self, app: Any, expected_keys: set[str]) -> None:
        if self.mounted != expected_keys:
            raise ValueError("Gateway module composition incomplete")
        actual = _route_counts(app.routes)
        for key in expected_keys:
            if any(actual[route] != 1 for route in self.modules[key].routes):
                raise ValueError("missing or duplicate mounted Gateway route: " + key)


ENTERPRISE_MODULES = frozenset({"connector-jobs", "connector-events"})
HUMAN_MODULES = frozenset(module.key for module in GATEWAY_MODULES) - ENTERPRISE_MODULES


DISABLEABLE_HUMAN_MODULES = frozenset(
    module.key for module in GATEWAY_MODULES if module.startup_disable_supported
)


def validate_disabled_human_modules(disabled: frozenset[str]) -> frozenset[str]:
    """Accept only tested optional leaf modules; never silently disable a dependent."""
    if not disabled <= DISABLEABLE_HUMAN_MODULES:
        raise ValueError("unsupported Gateway human module disable setting")
    for module in GATEWAY_MODULES:
        if module.key not in disabled and disabled.intersection(module.requires):
            raise ValueError("enabled Gateway module requires disabled module")
    return disabled


def parse_disabled_human_modules(value: str) -> frozenset[str]:
    return validate_disabled_human_modules(frozenset(
        part.strip() for part in value.split(",") if part.strip()
    ))
