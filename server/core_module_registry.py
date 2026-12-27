"""Mandatory local router ownership, independent of optional usage counters.

These groups retain their existing auth, consent and recovery semantics.
They cannot be disabled by the optional local-module setting.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from collections import Counter
from dataclasses import dataclass
from typing import Any

from .module_registry import _effective_routes


@dataclass(frozen=True)
class CoreRouterManifest:
    key: str
    source: str
    routes: tuple[tuple[str, str], ...]


AGENT_MODULES = (
    CoreRouterManifest("agent-ingestion", "server.agent_routes", (
        ("POST", "/agent-ingest/v1/events"),
        ("POST", "/agent-ingest/v1/otel"),
        ("POST", "/agent-ingest/v1/codex-otel"),
        ("POST", "/agent-ingest/v1/claude-otel"),
        ("POST", "/agent-ingest/otlp/{source}/{token}/v1/{signal}"),
        ("GET", "/v1/agent-telemetry/diagnostics"),
        ("GET", "/v1/agent-workflows"),
    )),
    CoreRouterManifest("procedural-memory", "server.procedural_memory_routes", (
        ("GET", "/v1/procedural-memory"),
        ("GET", "/v1/procedural-memory/similar-runs"),
        ("GET", "/v1/procedural-memory/failure-patterns"),
        ("GET", "/v1/procedural-memory/next-steps"),
        ("GET", "/v1/procedural-memory/approval-patterns"),
        ("GET", "/v1/procedural-memory/context-pack"),
        ("GET", "/v1/procedural-memory/readable-feedback"),
    )),
    CoreRouterManifest("declared-policy", "server.declared_policy_routes", (
        ("GET", "/v1/declared-policies"),
        ("GET", "/v1/declared-policies/source-drift"),
        ("GET", "/v1/declared-policies/compare"),
        ("GET", "/v1/procedural-memory/governed-context-pack"),
    )),
    CoreRouterManifest("task-context", "server.task_context_routes", (
        ("GET", "/v1/task-context"),
    )),
    CoreRouterManifest("context-execution", "server.context_execution_routes", (
        ("GET", "/v1/task-context/executions"),
    )),
    CoreRouterManifest("agent-execution-trace", "server.agent_execution_trace_routes", (
        ("GET", "/v1/agent-execution-traces"),
        ("GET", "/v1/browser-ai-runs"),
        ("GET", "/native-shadow-review.js"),
        ("GET", "/v1/native-shadow-review/snapshot"),
        ("POST", "/v1/native-shadow-review/review"),
        ("GET", "/native-shadow-roster.js"),
        ("POST", "/v1/native-shadow-roster/freeze"),
        ("POST", "/v1/native-shadow-roster/review"),
    )),
    CoreRouterManifest("context-outcome", "server.context_outcome_routes", (
        ("GET", "/v1/task-context/outcome-associations"),
    )),
    CoreRouterManifest("shadow-enforcement", "server.shadow_enforcement_routes", (
        ("GET", "/v1/shadow-enforcement/outcome-associations"),
    )),
    CoreRouterManifest("policy-action", "server.policy_action_routes", (
        ("POST", "/v1/declared-policies/action-advisory"),
    )),
    CoreRouterManifest("policy-guard", "server.policy_guard_routes", (
        ("POST", "/policy-guard/v1/action-advisory"),
    )),
)


SOURCE_MODULES = (
    CoreRouterManifest("local-source", "server.local_source_routes", (
        ("GET", "/v1/local-source/stripe"),
        ("POST", "/v1/local-source/stripe"),
        ("DELETE", "/v1/local-source/stripe"),
        ("GET", "/v1/process-mining/jira-case"),
        ("POST", "/v1/process-mining/jira-selected-cases"),
        ("POST", "/v1/process-mining/github-selected-cases"),
        ("POST", "/v1/process-mining/zendesk-selected-cases"),
        ("POST", "/v1/process-mining/stripe-selected-invoices"),
        ("GET", "/v1/open-work/stripe-preview"),
        ("GET", "/v1/open-work/stripe-preview/case"),
        ("GET", "/v1/open-work/github-preview"),
        ("GET", "/v1/local-open-work/mcp-tools"),
        ("POST", "/v1/local-open-work/mcp-tools"),
        ("GET", "/v1/open-work/reviews"),
        ("POST", "/v1/open-work/reviews"),
        ("DELETE", "/v1/open-work/reviews/{work_item_ref}"),
    )),
    CoreRouterManifest("retained-jira", "server.jira_retained_routes", (
        ("GET", "/v1/event-log-sources/jira"),
        ("POST", "/v1/event-log-sources/jira"),
        ("POST", "/v1/event-log-sources/jira/{profile_id}/run"),
        ("POST", "/v1/event-log-sources/jira/{profile_id}/credential"),
        ("POST", "/v1/event-log-sources/jira/{profile_id}/enabled"),
        ("DELETE", "/v1/event-log-sources/jira/{profile_id}"),
    )),
    CoreRouterManifest("local-scheduler", "server.local_scheduler_routes", (
        ("GET", "/v1/schedules"),
        ("POST", "/v1/schedules"),
        ("POST", "/v1/schedules/update"),
        ("POST", "/v1/schedules/delete"),
        ("GET", "/v1/schedules/signal-delivery-portfolio"),
        ("POST", "/v1/schedules/signal-delivery-portfolio/pause-all"),
        ("POST", "/v1/schedules/signal-delivery-portfolio/dismiss-batch"),
        ("GET", "/v1/schedules/signal-delivery/{log_id}"),
        ("POST", "/v1/schedules/signal-delivery/{log_id}"),
        ("POST", "/v1/schedules/signal-delivery/{log_id}/resume"),
        ("POST", "/v1/schedules/signal-delivery/{log_id}/pause"),
        ("POST", "/v1/schedules/signal-delivery/{log_id}/dismiss"),
        ("POST", "/v1/schedules/signal-delivery/{log_id}/remove"),
    )),
    CoreRouterManifest("open-work-handoff", "server.open_work_handoff_routes", (
        ("GET", "/v1/open-work/dispatch"),
        ("POST", "/v1/open-work/dispatch/settings"),
        ("POST", "/v1/open-work/dispatch/offers"),
        ("POST", "/v1/open-work/dispatch/offers/withdraw"),
        ("POST", "/v1/open-work/dispatch/offers/acknowledge"),
        ("GET", "/v1/open-work/dispatch/agent"),
        ("POST", "/v1/open-work/dispatch/agent/claim"),
        ("POST", "/v1/open-work/dispatch/agent/release"),
        ("POST", "/v1/open-work/dispatch/agent/report"),
        ("GET", "/v1/open-work/dispatch/grants"),
        ("POST", "/v1/open-work/dispatch/grants"),
        ("POST", "/v1/open-work/dispatch/grants/revoke"),
        ("GET", "/v1/open-work/dispatch/granted"),
        ("POST", "/v1/open-work/dispatch/granted/claim"),
        ("POST", "/v1/open-work/dispatch/granted/release"),
        ("POST", "/v1/open-work/dispatch/granted/report"),
        ("GET", "/v1/open-work/dispatch/granted/case-context"),
    )),
    CoreRouterManifest("connector-oauth", "server.connector_oauth_routes", (
        ("GET", "/v1/connector-oauth"),
        ("POST", "/v1/connector-oauth/begin"),
        ("POST", "/v1/connector-oauth/disconnect"),
        ("GET", "/v1/connector-oauth/callback"),
    )),
    CoreRouterManifest("enterprise-connectors", "server.enterprise_connector_routes", (
        ("GET", "/enterprise-connectors"),
        ("GET", "/enterprise-connectors.js"),
        ("GET", "/v1/enterprise-connectors"),
        ("GET", "/v1/enterprise-connectors/rest"),
        ("POST", "/v1/enterprise-connectors/rest"),
        ("GET", "/v1/enterprise-connectors/sql/catalog"),
        ("POST", "/v1/enterprise-connectors/sql"),
        ("GET", "/v1/enterprise-connectors/bigquery/catalog"),
        ("POST", "/v1/enterprise-connectors/bigquery"),
        ("GET", "/v1/enterprise-connectors/oracle_fusion/catalog"),
        ("POST", "/v1/enterprise-connectors/oracle_fusion"),
        ("GET", "/v1/enterprise-connectors/workday/catalog"),
        ("POST", "/v1/enterprise-connectors/workday"),
        ("GET", "/v1/enterprise-connectors/netsuite/catalog"),
        ("POST", "/v1/enterprise-connectors/netsuite"),
        ("GET", "/v1/enterprise-connectors/snowflake/catalog"),
        ("POST", "/v1/enterprise-connectors/snowflake"),
        ("GET", "/v1/enterprise-connectors/databricks/catalog"),
        ("POST", "/v1/enterprise-connectors/databricks"),
        ("GET", "/v1/enterprise-connectors/hubspot/catalog"),
        ("POST", "/v1/enterprise-connectors/hubspot"),
        ("GET", "/v1/enterprise-connectors/dataverse/catalog"),
        ("POST", "/v1/enterprise-connectors/dataverse"),
        ("GET", "/v1/enterprise-connectors/sap/catalog"),
        ("POST", "/v1/enterprise-connectors/sap"),
        ("POST", "/v1/enterprise-connectors/servicenow"),
        ("POST", "/v1/enterprise-connectors/salesforce"),
        ("POST", "/v1/enterprise-connectors/slack"),
        ("POST", "/v1/enterprise-connectors/google"),
        ("POST", "/v1/enterprise-connectors/rest/{profile_id}/rotate-credential"),
        ("POST", "/v1/enterprise-connectors/rest/{profile_id}/run"),
        ("POST", "/v1/enterprise-connectors/rest/{profile_id}/state"),
        ("POST", "/v1/enterprise-connectors/rest/{profile_id}/remove"),
        ("GET", "/v1/enterprise-connectors/tuning"),
        ("POST", "/v1/enterprise-connectors/tuning/preview"),
        ("POST", "/v1/enterprise-connectors/tuning/apply"),
        ("GET", "/v1/enterprise-connectors/run-history"),
        ("GET", "/v1/enterprise-connectors/onboarding"),
        ("GET", "/v1/enterprise-connectors/integrity"),
        ("POST", "/v1/enterprise-connectors/integrity/preview"),
        ("POST", "/v1/enterprise-connectors/integrity/apply"),
        ("POST", "/v1/enterprise-connectors/zendesk"),
        ("GET", "/v1/enterprise-connectors/coverage"),
        ("POST", "/v1/enterprise-connectors/coverage/review"),
        ("GET", "/v1/enterprise-connectors/case-exclusions"),
        ("POST", "/v1/enterprise-connectors/case-exclusions/preview"),
        ("POST", "/v1/enterprise-connectors/case-exclusions/apply"),
        ("POST", "/v1/enterprise-connectors/rest/{profile_id}/historical-preview"),
        ("POST", "/v1/enterprise-connectors/rest/{profile_id}/historical-execute"),
        ("POST", "/v1/enterprise-connectors/rest/{profile_id}/historical-reconcile"),
        ("GET", "/v1/enterprise-connectors/service-levels"),
        ("POST", "/v1/enterprise-connectors/service-levels/save"),
        ("POST", "/v1/enterprise-connectors/service-levels/evaluate"),
        ("POST", "/v1/enterprise-connectors/service-levels/acknowledge"),
        ("GET", "/v1/enterprise-connectors/catchup"),
        ("POST", "/v1/enterprise-connectors/catchup/preview"),
        ("POST", "/v1/enterprise-connectors/catchup/execute"),
        ("GET", "/v1/enterprise-connectors/routine-reconciliation"),
        ("POST", "/v1/enterprise-connectors/routine-reconciliation/preview"),
        ("POST", "/v1/enterprise-connectors/routine-reconciliation/apply"),
        ("GET", "/v1/enterprise-connectors/routine-reconciliation/{profile_id}/receipts"),
        ("GET", "/enterprise-bundle-import"),
        ("GET", "/enterprise-bundle-import.js"),
        ("GET", "/v1/enterprise-connectors/bundle-import"),
        ("GET", "/v1/enterprise-connectors/bundle-import/{log_id}/receipts"),
        ("POST", "/v1/enterprise-connectors/bundle-import/preview"),
        ("POST", "/v1/enterprise-connectors/bundle-import/retain"),
    )),
)
DECLARATION_MODULES = (
    CoreRouterManifest("open-work-declarations", "server.open_work_declaration_routes", (
        ("GET", "/open_work_dependencies.js"),
        ("GET", "/v1/open-work/declarations"),
        ("GET", "/v1/open-work/declarations/graph"),
        ("POST", "/v1/open-work/declarations/impact"),
        ("POST", "/v1/open-work/declarations/dossier"),
        ("POST", "/v1/open-work/declarations/dependency-status"),
        ("POST", "/v1/open-work/declarations/evidence-graph"),
        ("POST", "/v1/open-work/declarations/portfolio-status"),
        ("POST", "/v1/open-work/declarations/status-checkpoint"),
        ("POST", "/v1/open-work/declarations/operation-link"),
        ("POST", "/v1/open-work/declarations/verify-operation"),
        ("POST", "/v1/open-work/declarations/dependency-operations"),
        ("POST", "/v1/open-work/declarations/batch-revision-impact"),
        ("POST", "/v1/open-work/declarations/batch-revision"),
        ("POST", "/v1/open-work/declarations/batch"),
        ("POST", "/v1/open-work/declarations"),
        ("DELETE", "/v1/open-work/declarations"),
        ("POST", "/v1/open-work/declarations/operation-timeline"),
        ("POST", "/v1/open-work/declarations/operation-ledger/check"),
        ("POST", "/v1/open-work/declarations/operation-ledger/history"),
        ("POST", "/v1/open-work/declarations/operation-ledger/dispute"),
        ("POST", "/v1/open-work/declarations/operation-ledger/dependency-history"),
        ("POST", "/v1/open-work/declarations/human-outcomes/assess"),
        ("POST", "/v1/open-work/declarations/human-outcomes/assess-dependency-batch"),
        ("POST", "/v1/open-work/declarations/human-outcomes/history"),
        ("POST", "/v1/open-work/declarations/human-outcomes/correct"),
        ("POST", "/v1/open-work/declarations/human-outcomes/dependency-history"),
        ("POST", "/v1/open-work/declarations/human-outcomes/evidence-triage"),
        ("POST", "/v1/open-work/declarations/human-outcomes/compare-imported-run"),
        ("POST", "/v1/open-work/declarations/human-outcomes/imported-run-binding"),
        ("POST", "/v1/open-work/declarations/human-outcomes/revoke-case-run-bindings"),
        ("POST", "/v1/open-work/declarations/human-outcomes/progress-checkpoint"),
        ("POST", "/v1/open-work/declarations/human-outcomes/progress-compare"),
        ("POST", "/v1/open-work/declarations/human-outcomes/review-packet"),
        ("POST", "/v1/open-work/declarations/human-outcomes/verify-review-packet"),
        ("POST", "/v1/open-work/declarations/human-outcomes/fresh-evidence-triage"),
        ("POST", "/v1/open-work/declarations/human-outcomes/portfolio-triage"),
        ("POST", "/v1/open-work/declarations/source-goals/verify-payment"),
        ("POST", "/v1/open-work/declarations/source-goals/payment-history"),
        ("POST", "/v1/open-work/declarations/source-goals/renew-record-link"),
        ("POST", "/v1/open-work/declarations/source-goals/preview-dependency-payments"),
        ("POST", "/v1/open-work/declarations/source-goals/verify-dependency-payments"),
        ("POST", "/v1/open-work/declarations/source-goals/preview-portfolio-payments"),
        ("POST", "/v1/open-work/declarations/source-goals/verify-portfolio-payments"),
        ("POST", "/v1/open-work/declarations/human-outcomes/case-run-bindings"),
        ("POST", "/v1/open-work/declarations/human-outcomes/verify-bound-run-source"),
        ("POST", "/v1/open-work/declarations/human-outcomes/bound-run-evidence-history"),
        ("POST", "/v1/open-work/declarations/human-outcomes/bound-run-receipt-journal"),
        ("GET", "/v1/open-work/declarations/durable-dependencies"),
        ("POST", "/v1/open-work/declarations/human-outcomes/attempt-receipts"),
        ("POST", "/v1/open-work/declarations/human-outcomes/case-review"),
        ("POST", "/v1/open-work/declarations/human-outcomes/bound-provider-review"),
        ("POST", "/v1/open-work/declarations/human-outcomes/bound-provider-event"),
    )),
)
CAPTURED_CONTENT_MODULES = (
    CoreRouterManifest("captured-content", "server.captured_content_routes", (
        ("GET", "/v1/captured-content/policy"),
        ("POST", "/v1/captured-content/policy"),
        ("GET", "/v1/recording-level"),
        ("PUT", "/v1/recording-level"),
        ("POST", "/v1/captured-content"),
        ("GET", "/v1/captured-content/meeting"),
        ("POST", "/v1/captured-content/meeting/model"),
        ("POST", "/v1/captured-content/meeting/open"),
        ("POST", "/v1/captured-content/meeting/ask"),
        ("GET", "/v1/captured-content"),
        ("GET", "/v1/captured-content/ai"),
        ("DELETE", "/v1/captured-content"),
        ("DELETE", "/v1/captured-content/{item_id}"),
    )),
)
EVIDENCE_MODULES = (
    CoreRouterManifest("workflow-evidence", "server.workflow_evidence_routes", (
        ("GET", "/process-mining.js"),
        ("GET", "/process-csv-mapping.js"),
        ("GET", "/process-case-join.js"),
        ("GET", "/workflow-groupings.js"),
        ("GET", "/opportunity-review.js"),
        ("GET", "/process-decisions.js"),
        ("GET", "/process-designer.js"),
        ("POST", "/v1/process-mining/preview"),
        ("POST", "/v1/process-mining/datasets"),
        ("GET", "/v1/process-mining/datasets"),
        ("GET", "/v1/process-mining/datasets/report"),
        ("GET", "/v1/process-mining/datasets/cases"),
        ("GET", "/v1/process-mining/datasets/cohort"),
        ("GET", "/v1/process-mining/datasets/compare"),
        ("POST", "/v1/process-mining/datasets/cohorts/compare"),
        ("GET", "/v1/process-mining/datasets/events"),
        ("POST", "/v1/process-mining/datasets/forget"),
        ("GET", "/process-graph.js"),
        ("GET", "/agent-starter.js"),
        ("POST", "/v1/process-design/starter"),
        ("GET", "/agent-preflight.js"),
        ("POST", "/v1/process-design/preflight"),
        ("GET", "/v1/record-graph/state-receipt"),
        ("GET", "/v1/record-graph/operation-receipt"),
        ("GET", "/v1/case-context"),
        ("GET", "/v1/record-graph"),
        ("GET", "/v1/workflow-evidence/families"),
        ("GET", "/v1/workflow-evidence/briefing"),
        ("POST", "/v1/learning-access/ask"),
        ("POST", "/v1/setting-change/ask"),
        ("POST", "/v1/learning-access/open"),
        ("GET", "/learning-access"),
        ("GET", "/learning-access.js"),
        ("POST", "/learning-access/question"),
        ("POST", "/learning-access/answer"),
        ("GET", "/v1/workflow-evidence"),
        ("GET", "/v1/workflow-evidence/export"),
        ("POST", "/v1/workflow-evidence/proposal-review"),
        ("GET", "/v1/workflow-knowledge"),
        ("POST", "/v1/workflow-knowledge"),
        ("POST", "/v1/workflow-knowledge/rule"),
        ("GET", "/saved-knowledge.js"),
        ("POST", "/v1/workflow-knowledge/forget"),
        ("GET", "/v1/job-freedom"),
        ("POST", "/v1/job-freedom/result"),
        ("GET", "/v1/job-freedom/look-again"),
        ("POST", "/v1/job-freedom/notes"),
        ("POST", "/v1/job-freedom/level"),
        ("GET", "/v1/workflow-evidence/event-log/source"),
        ("POST", "/v1/workflow-evidence/event-log/observations"),
        ("POST", "/v1/workflow-evidence/event-log/recheck"),
        ("POST", "/v1/workflow-evidence/event-log/preview"),
        ("POST", "/v1/workflow-evidence/event-log/create"),
        ("GET", "/v1/workflow-groupings"),
        ("GET", "/v1/workflow-groupings/revision"),
        ("GET", "/v1/workflow-groupings/history"),
        ("POST", "/v1/workflow-groupings"),
        ("POST", "/v1/workflow-groupings/move"),
        ("POST", "/v1/workflow-groupings/forget"),
        ("GET", "/process-catalog.js"),
        ("POST", "/v1/process-catalog/import-bpmn"),
        ("POST", "/v1/process-catalog/import-bpmn/inspect"),
        ("POST", "/v1/process-catalog/import-dmn"),
        ("POST", "/v1/process-catalog/import-dmn/inspect"),
        ("POST", "/v1/process-catalog/import-dmn/batch"),
        ("GET", "/process-decision-editor.js"),
        ("GET", "/process-catalog-workforce.js"),
        ("GET", "/process-rule-editor.js"),
        ("POST", "/v1/process-catalog/check-rules"),
        ("POST", "/v1/process-catalog/check-current-source-rules"),
        ("GET", "/v1/process-catalog"),
        ("POST", "/v1/process-catalog/policy-regression"),
        ("POST", "/v1/process-catalog"),
        ("GET", "/v1/process-catalog/decision-domain/suggestions"),
        ("POST", "/v1/process-catalog/decision-domain"),
        ("POST", "/v1/process-catalog/decision-domain/compare"),
        ("GET", "/v1/process-catalog/revision"),
        ("GET", "/v1/process-catalog/token-assurance"),
        ("GET", "/v1/process-catalog/history"),
        ("GET", "/v1/process-catalog/policy-impact"),
        ("GET", "/v1/process-catalog/export"),
        ("GET", "/v1/process-catalog/prerequisites"),
        ("POST", "/v1/process-catalog/prerequisites"),
        ("POST", "/v1/process-catalog/forget"),
        ("GET", "/v1/process-catalog/agent-project"),
        ("GET", "/v1/semantic-linker"),
        ("PUT", "/v1/semantic-linker"),
        ("POST", "/v1/process-catalog/clarify"),
    )),
    CoreRouterManifest("process-policy-window", "server.process_policy_window_routes", (
        ("GET", "/policy-window-review.js"),
        ("POST", "/v1/process-catalog/clarify/effective-window-review"),
    )),
    CoreRouterManifest("workflow-policy-review", "server.workflow_evidence_routes", (
        ("POST", "/v1/process-catalog/clarify/effective-timeline"),
        ("POST", "/v1/process-catalog/clarify/effective-date-review"),
        ("POST", "/v1/process-catalog/clarify/source-revision-review"),
        ("POST", "/v1/process-catalog/clarify/decide"),
        ("GET", "/v1/process-catalog/clarify/decisions"),
        ("GET", "/v1/process-catalog/rule-library"),
        ("GET", "/v1/process-catalog/rule-library/set"),
        ("POST", "/v1/process-catalog/rule-library"),
        ("POST", "/v1/process-catalog/rule-library/link"),
        ("POST", "/v1/process-catalog/rule-library/upgrade-review"),
        ("GET", "/v1/process-catalog/rule-library/drift"),
        ("GET", "/v1/process-catalog/opportunities"),
        ("POST", "/v1/process-catalog/shadow-review"),
        ("POST", "/v1/process-catalog/check-outcome"),
        ("POST", "/v1/event-logs/{log_id}/process-conformance"),
    )),
)
DISCOVERY_MODULES = (
    CoreRouterManifest("discovery-mode", "server.discovery_routes", (
        ("GET", "/v1/discovery"),
        ("POST", "/v1/discovery/start"),
        ("POST", "/v1/discovery/finish"),
        ("POST", "/v1/discovery/deactivate"),
        ("POST", "/v1/discovery/selection"),
        ("POST", "/v1/discovery/implementation-context"),
        ("POST", "/v1/discovery/handoff-purpose"),
        ("POST", "/v1/discovery/questions"),
        ("POST", "/v1/discovery/questions/{question_id}"),
        ("POST", "/v1/discovery/approve-share"),
        ("POST", "/v1/discovery/purge"),
        ("GET", "/v1/discovery/package"),
        ("GET", "/v1/discovery/export"),
        ("GET", "/discovery-mode.js"),
    )),
)
AI_CONTEXT_MODULES = (
    CoreRouterManifest("ai-context-settings", "server.ai_context_routes", (
        ("GET", "/v1/ai-context"),
        ("POST", "/v1/ai-context"),
    )),
)
CORE_MODULES = (AGENT_MODULES + EVIDENCE_MODULES + SOURCE_MODULES + DECLARATION_MODULES
                + CAPTURED_CONTENT_MODULES
                + DISCOVERY_MODULES + AI_CONTEXT_MODULES)


def route_counts(routes: Any) -> Counter[tuple[str, str]]:
    return Counter(
        (method, route.path)
        for route in _effective_routes(routes)
        if isinstance(getattr(route, "path", None), str)
        for method in (getattr(route, "methods", ()) or ())
    )


def validate_core_manifests(manifests: tuple[CoreRouterManifest, ...]) -> None:
    keys = [manifest.key for manifest in manifests]
    claims = [route for manifest in manifests for route in manifest.routes]
    if len(keys) != len(set(keys)) or len(claims) != len(set(claims)):
        raise ValueError("duplicate mandatory local route ownership")


def include_core_routers(app: Any, manifests: tuple[CoreRouterManifest, ...], routers: Any) -> None:
    """Preflight all routers, then include them in the historical order."""
    validate_core_manifests(manifests)
    items = tuple(routers)
    if tuple(key for key, _ in items) != tuple(manifest.key for manifest in manifests):
        raise ValueError("mandatory local router composition differs from manifest order")
    existing = route_counts(app.routes)
    for manifest, (_, router) in zip(manifests, items):
        expected = Counter(manifest.routes)
        actual = route_counts(router.routes)
        if actual != expected:
            raise ValueError(
                "mandatory local router differs from manifest: " + manifest.key
                + f"; missing={dict(expected - actual)}, unexpected={dict(actual - expected)}"
            )
        if any(existing[route] for route in expected):
            raise ValueError("mandatory local route already registered: " + manifest.key)
    for _, router in items:
        app.include_router(router)


def assert_core_routes_present(app: Any, manifests: tuple[CoreRouterManifest, ...] = CORE_MODULES) -> None:
    """Catch missing or shadowed mandatory routes after all layers are mounted."""
    validate_core_manifests(manifests)
    actual = route_counts(app.routes)
    for manifest in manifests:
        if any(actual[route] != 1 for route in manifest.routes):
            raise ValueError("missing or duplicate mandatory local route: " + manifest.key)


def agent_router_modules():
    """The standalone aggregate remains available; production mounts its slices."""
    from . import agent_routes
    yield "agent-ingestion", agent_routes.base_router
    from . import procedural_memory_routes
    yield "procedural-memory", procedural_memory_routes.router
    from . import declared_policy_routes
    yield "declared-policy", declared_policy_routes.router
    from . import task_context_routes
    yield "task-context", task_context_routes.router
    from . import context_execution_routes
    yield "context-execution", context_execution_routes.router
    from . import agent_execution_trace_routes
    yield "agent-execution-trace", agent_execution_trace_routes.router
    from . import context_outcome_routes
    yield "context-outcome", context_outcome_routes.router
    from . import shadow_enforcement_routes
    yield "shadow-enforcement", shadow_enforcement_routes.router
    from . import policy_action_routes
    yield "policy-action", policy_action_routes.router
    from . import policy_guard_routes
    yield "policy-guard", policy_guard_routes.router


def source_router_modules():
    from . import local_source_routes
    yield "local-source", local_source_routes.base_router
    from . import jira_retained_routes
    yield "retained-jira", jira_retained_routes.router
    from . import local_scheduler_routes
    yield "local-scheduler", local_scheduler_routes.router
    from . import open_work_handoff_routes
    yield "open-work-handoff", open_work_handoff_routes.router
    from . import connector_oauth_routes
    yield "connector-oauth", connector_oauth_routes.router
    from . import enterprise_connector_routes
    yield "enterprise-connectors", enterprise_connector_routes.router


def declaration_router_modules():
    from . import open_work_declaration_routes
    yield "open-work-declarations", open_work_declaration_routes.router


def captured_content_router_modules():
    from . import captured_content_routes
    yield "captured-content", captured_content_routes.router


def evidence_router_modules():
    from . import workflow_evidence_routes
    yield "workflow-evidence", workflow_evidence_routes.before_policy_router
    from . import process_policy_window_routes
    yield "process-policy-window", process_policy_window_routes.router
    yield "workflow-policy-review", workflow_evidence_routes.after_policy_router


def discovery_router_modules():
    from . import discovery_routes
    yield "discovery-mode", discovery_routes.router


def render_core_index() -> str:
    """Generate a static source and HTTP ownership reference, not usage data."""
    validate_core_manifests(CORE_MODULES)
    lines = ["# Mandatory local module inventory", "",
             "Generated from `server/core_module_registry.py`. Do not edit by hand.",
             "Mandatory recovery and security groups are not optional disable targets.",
             "This is an exact route inventory, not an authorization or semantic-overlap audit.",
             "Regenerate: `python -m server.core_module_registry --write`.", "",
             f"{len(CORE_MODULES)} groups; {sum(len(m.routes) for m in CORE_MODULES)} method/path pairs.", "",
             "Composition tests: [tests/test_core_module_registry.py](../tests/test_core_module_registry.py).", ""]
    for module in CORE_MODULES:
        path = module.source.replace(".", "/") + ".py"
        lines.extend([f"## {module.key}", "",
                      f"- Source: [{path}](../{path})",
                      f"- Exact HTTP method/path pairs: {len(module.routes)}",
                      "- Startup disable: not supported", ""])
        lines.extend(f"- `{method} {route}`" for method, route in module.routes)
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the mandatory local module index.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    expected = render_core_index()
    index = Path(__file__).resolve().parents[1] / "docs" / "CORE_MODULE_INDEX.md"
    if args.write:
        index.write_text(expected, encoding="utf-8")
    elif args.check:
        if not index.is_file() or index.read_text(encoding="utf-8") != expected:
            print("Mandatory module index is stale; run python -m server.core_module_registry --write")
            return 1
    else:
        print(expected, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
