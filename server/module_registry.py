"""First-party local API module composition and static ownership inventory.

No dynamic third-party imports or authorization decisions. Route handlers keep
their existing security checks. A manifest is a migration boundary, not a
claim that every capability of that product area has been isolated.
"""
from __future__ import annotations

import argparse
import posixpath
import re
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from shared.compact_mcp_catalog import (
    GOVERNANCE_TOOLS, OPEN_WORK_TOOLS, PROCESS_INTELLIGENCE_TOOLS,
)


def _effective_routes(routes: Any) -> Any:
    """Resolve included routers on newer FastAPI; older versions flatten them."""
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:
        return routes
    return iter_route_contexts(routes)


@dataclass(frozen=True)
class ModuleManifest:
    key: str
    title: str
    router_modules: tuple[str, ...]
    dashboard_assets: tuple[str, ...]
    docs: tuple[str, ...]
    tests: tuple[str, ...]
    mcp_tools: tuple[str, ...] = ()
    dashboard_card_id: str | None = None
    dashboard_panel_id: str | None = None
    local_disable_supported: bool = False
    # Public static script URL (distinct from its source-tree file path).
    dashboard_script_url: str | None = None
    # Additional or standalone static routes, not root-page scripts.
    auxiliary_static_routes: tuple[str, ...] = ()
    # Other local HTTP surfaces required by this enabled feature.
    requires_enabled: tuple[str, ...] = ()
    # Optional root-loaded script extending an existing card, not a second card.
    dashboard_extension_of: str | None = None
    # Required dashboard-only migration: HTTP implementation remains in the
    # existing registrar outside this local router composition group.
    dashboard_only: bool = False
    # Root-page companion slots: (static URL, source path). Existing HTTP
    # registrars can remain outside the owning module's local router group.
    companion_scripts: tuple[tuple[str, str], ...] = ()


MANIFESTS = (
    ModuleManifest(
        "event-log", "Event log mining",
        ("server.event_log_routes", "server.event_log_object_lead_time_routes",
         "server.event_log_object_binding_routes", "server.event_log_relationship_comparison_routes"),
        ("dashboard/event_log_workspace.js",),
        ("docs/EVENT_LOG_WORKSPACE.md",),
        ("tests/test_event_log_workspace.py",),
        dashboard_card_id="owgEventLogCard", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/event-log-workspace.js",
        # Process intelligence has a separate manifest and authorization boundary.
        companion_scripts=(
            ("/prediction-triage-policy.js", "dashboard/prediction_triage_policy.js"),
            ("/event-log-linked-attributes.js", "dashboard/event_log_linked_attributes.js"),
            ("/event-log-quality-trends.js", "dashboard/event_log_quality_trends.js"),
            ("/event-log-case-mix.js", "dashboard/event_log_case_mix.js"),
            ("/prediction-calibration.js", "dashboard/prediction_calibration.js"),
            ("/event-log-signals.js", "dashboard/event_log_signals.js"),
            ("/event-log-predictions.js", "dashboard/event_log_predictions.js"),
            ("/event-log-domain-packs.js", "dashboard/event_log_domain_packs.js"),
            ("/event-log-object-review.js", "dashboard/event_log_object_review.js"),
            ("/event-log-conformance.js", "dashboard/event_log_conformance.js"),
            ("/event-log-analysis.js", "dashboard/event_log_analysis.js"),
            ("/event-log-temporal.js", "dashboard/event_log_temporal.js"),
            ("/event-log-comparison.js", "dashboard/event_log_comparison.js"),
            ("/event-log-organization.js", "dashboard/event_log_organization.js"),
            ("/event-log-case-filter.js", "dashboard/event_log_case_filter.js"),
        ),
    ),
    ModuleManifest(
        "event-log-model-review", "Process model verification and conversion",
        ("server.event_log_model_review_routes",),
        (),
        ("docs/EVENT_LOG_WORKSPACE.md",),
        ("tests/test_event_log_petri_soundness.py", "tests/test_event_log_model_review_routes.py"),
        # Shared event-log dashboard controls are not yet independently isolated.
    ),
    ModuleManifest(
        "event-log-file-preparation", "Event log file preparation",
        ("server.event_log_file_preparation_routes",),
        (),
        ("docs/EVENT_LOG_WORKSPACE.md",),
        ("tests/test_event_log_ocel_sqlite_import.py", "tests/test_event_log_file_preparation_routes.py"),
        # Shared import workbench controls remain enabled.
    ),
    ModuleManifest(
        "event-log-simulation", "Event log simulation and scenario analysis",
        ("server.event_log_simulation_routes",),
        ("dashboard/event_log_simulation.js",),
        ("docs/EVENT_LOG_WORKSPACE.md",),
        ("tests/test_event_log_simulation.py", "tests/test_event_log_simulation_routes.py",
         "tests/js/event_log_simulation_module.test.mjs"),
        requires_enabled=("event-log",),
        dashboard_script_url="/event-log-simulation.js",
        dashboard_extension_of="event-log",
        local_disable_supported=True,
        companion_scripts=(
            ("/simulation-report-compare.js", "dashboard/simulation_report_compare.js"),
        ),
    ),
    ModuleManifest(
        "event-log-object-review", "Object-centric process review",
        ("server.event_log_object_review_routes",),
        ("dashboard/synchronized_object_replay.html", "dashboard/synchronized_object_replay.js"),
        ("docs/EVENT_LOG_WORKSPACE.md",),
        ("tests/test_event_log_object_process_model.py", "tests/test_event_log_object_review_routes.py"),
        auxiliary_static_routes=("/synchronized-object-replay", "/synchronized-object-replay.js"),
        requires_enabled=("event-log",),
        # Shared object review controls remain in the event-log workspace.
    ),
    ModuleManifest(
        "event-log-cost-review", "Event log cost model management",
        ("server.event_log_cost_review_routes",),
        ("dashboard/event_log_cost_review.js",),
        ("docs/EVENT_LOG_WORKSPACE.md",),
        ("tests/test_event_log_cost_models.py", "tests/test_event_log_cost_review_routes.py",
         "tests/js/event_log_cost_review_module.test.mjs"),
        requires_enabled=("event-log",),
        dashboard_script_url="/event-log-cost-review.js",
        dashboard_extension_of="event-log",
        # Retained pricing-model management remains available.
    ),
    ModuleManifest(
        "event-log-cost-analysis", "Optional event log cost analysis",
        ("server.event_log_cost_analysis_routes",),
        (),
        ("docs/EVENT_LOG_WORKSPACE.md",),
        ("tests/test_event_log_cost_review_routes.py",),
        requires_enabled=("event-log-cost-review",),
        local_disable_supported=True,
    ),
    ModuleManifest(
        "focus-report", "Focus report",
        ("server.focus_report_routes",),
        ("dashboard/focus_report.js",),
        ("docs/FOCUS_REPORT.md",),
        ("tests/test_focus_report.py",),
        dashboard_card_id="owgFocusReport", dashboard_panel_id="panel-export",
        dashboard_script_url="/focus-report.js",
        local_disable_supported=True,
    ),
    ModuleManifest(
        "communications", "Communications mining",
        ("server.communications_routes",),
        ("dashboard/communications_mining.js", "dashboard/communications_response_comparison.html",
         "dashboard/communications_response_comparison.js", "dashboard/communications_response_comparison_ui.js",
         "dashboard/communications_label_sensitivity.js", "dashboard/communications_label_sensitivity_ui.js"),
        ("docs/COMMUNICATIONS_MINING.md",),
        ("tests/test_communications_mining.py",),
        dashboard_card_id="owgCommsCard", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/communications-mining.js",
        auxiliary_static_routes=("/communications-response-comparison",
                                 "/communications_response_comparison.js",
                                 "/communications_response_comparison_ui.js",
                                 "/communications-label-sensitivity.js",
                                 "/communications-label-sensitivity-ui.js"),
        local_disable_supported=True,
    ),
    ModuleManifest(
        "automation-monitoring", "Automation monitoring",
        ("server.automation_monitoring_routes",),
        ("dashboard/automation_monitoring.js", "dashboard/automation_incident_batch.js",
         "dashboard/automation_run_concurrency.js"),
        ("docs/AUTOMATION_MONITORING.md",),
        ("tests/test_automation_monitoring.py",),
        dashboard_card_id="owgMonitorCard", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/automation-monitoring.js",
        auxiliary_static_routes=("/automation-incident-batch.js", "/automation-run-concurrency.js"),
        local_disable_supported=True,
        requires_enabled=("automation-report-channels",),
    ),
    ModuleManifest(
        "automation-report-channels", "Automation signed report channels",
        ("server.automation_report_routes",),
        (),
        ("docs/AUTOMATION_MONITORING.md",),
        ("tests/test_automation_report_channels.py",),
        # Producers and owner revocation controls must remain reachable.
    ),
    ModuleManifest(
        "offline-work-log", "Offline work declarations",
        ("server.offline_work_routes",),
        ("dashboard/offline_work_log.js",),
        ("docs/OFFLINE_WORK_LOG.md",),
        ("tests/test_offline_work_dashboard.py",),
        dashboard_card_id="owgOfflineWorkLog", dashboard_panel_id="panel-export",
        dashboard_script_url="/offline-work-log.js",
        local_disable_supported=True,
    ),
    ModuleManifest(
        "human-agent-scorecard", "Reviewed human and agent comparisons",
        ("server.human_agent_scorecard_routes",),
        ("dashboard/human_agent_scorecard.js", "dashboard/human_agent_scorecard.html", "dashboard/scorecard_packet.js"),
        ("docs/HUMAN_AGENT_SCORECARD.md",),
        ("tests/test_human_agent_scorecard.py", "tests/test_human_agent_scorecard_routes.py",
         "tests/browser/human_agent_scorecard.cjs", "tests/browser/scorecard_packet.cjs"),
        auxiliary_static_routes=("/human-agent-scorecard", "/scorecard-packet.js"),
        dashboard_card_id="owgHumanAgentScorecard", dashboard_panel_id="panel-export",
        dashboard_script_url="/human-agent-scorecard.js",
        local_disable_supported=True,
    ),
    ModuleManifest(
        "time-allocation", "Time allocation",
        ("server.time_allocation_routes",),
        ("dashboard/time_allocation.js",),
        ("docs/TIME_ALLOCATION.md",),
        ("tests/test_time_allocation.py", "tests/browser/time_allocation.cjs"),
        dashboard_card_id="owgTimeAllocation", dashboard_panel_id="panel-export",
        dashboard_script_url="/time-allocation.js",
        local_disable_supported=True,
    ),
    ModuleManifest(
        "automation-pipeline", "Automation opportunity pipeline",
        ("server.automation_pipeline_routes",),
        ("dashboard/automation_pipeline.js", "dashboard/investment_stress.js",
         "dashboard/deadline_schedule_ui.js", "dashboard/deadline_schedule.js",
         "dashboard/deadline_windows.js", "dashboard/project_source_cohort.js"),
        ("docs/AUTOMATION_PIPELINE.md",),
        ("tests/test_automation_pipeline.py", "tests/browser/automation_pipeline.cjs"),
        dashboard_card_id="owgPipelineCard", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/automation-pipeline.js",
        auxiliary_static_routes=("/investment-stress.js", "/deadline-schedule-ui.js",
                                 "/deadline-schedule.js", "/deadline-windows.js",
                                 "/project-source-cohort.js", "/joint-shadow-source-review.js",
                                 "/ai-implementation-campaign.js", "/ai-implementation-campaign-outcomes.js",
                                 "/native-skill-download.js", "/ai-opportunity-handoff.js"),
        # Cross-feature project and saved-process links are not isolated.
    ),
    ModuleManifest(
        "pipeline-analysis", "Optional pipeline planning analysis",
        ("server.automation_pipeline_analysis_routes",),
        (),
        ("docs/AUTOMATION_PIPELINE.md",),
        ("tests/test_automation_pipeline.py",),
        local_disable_supported=True,
        requires_enabled=("automation-pipeline",),
    ),
    ModuleManifest(
        "sap-o2c-management", "SAP order-to-cash connection management",
        ("server.sap_o2c_routes",),
        ("dashboard/sap_o2c.js",),
        ("docs/SAP_ORDER_TO_CASH.md",),
        ("tests/test_sap_o2c.py", "tests/browser/sap_o2c.cjs"),
        dashboard_card_id="owgSapCard", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/sap-o2c.js",
        # Retained connection disconnect must remain reachable.
    ),
    ModuleManifest(
        "sap-o2c", "SAP order-to-cash configuration and manual read",
        ("server.sap_o2c_read_routes",),
        (),
        ("docs/SAP_ORDER_TO_CASH.md",),
        ("tests/test_sap_o2c.py",),
        requires_enabled=("sap-o2c-management",),
        local_disable_supported=True,
    ),
    ModuleManifest(
        "process-pdd", "Process document package",
        ("server.process_pdd_routes",),
        ("dashboard/process_pdd.js",),
        ("docs/PDD_PACKAGE.md",),
        ("tests/test_process_pdd_package.py", "tests/test_process_pdd_catalog.py", "tests/browser/process_pdd.cjs"),
        dashboard_card_id="owgPddCard", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/process-pdd.js",
        local_disable_supported=True,
    ),
    ModuleManifest(
        "agent-procurement", "Agent procurement",
        ("server.agent_procurement_routes",),
        (),
        ("docs/AGENT_PROCUREMENT.md", "docs/AGENT_PROCUREMENT_HTTP.md"),
        ("tests/test_agent_procurement_routes.py",),
        requires_enabled=("procurement-producer",),
    ),
    ModuleManifest(
        "procurement-producer", "Procurement monitoring producer transport",
        ("server.agent_procurement_producer_routes",),
        (),
        ("docs/AGENT_PROCUREMENT_HTTP.md",),
        ("tests/test_agent_procurement_monitor_telemetry.py", "tests/test_agent_procurement_routes.py"),
    ),
    ModuleManifest(
        "procurement-workforce", "Procurement workforce governance",
        ("server.agent_procurement_workforce_routes",),
        (),
        ("docs/AGENT_PROCUREMENT_HTTP.md",),
        ("tests/test_agent_procurement_routes.py", "tests/test_agent_procurement_workforce_exchange.py"),
    ),
    ModuleManifest(
        "review-choice", "Human handoff review and revocation",
        ("server.review_choice_routes",),
        ("dashboard/review_choice_workbench.js",),
        ("docs/AUTOMATION_PIPELINE.md",),
        ("tests/test_review_choice_workbench.py",),
        dashboard_card_id="owgReviewChoiceWorkbench", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/review-choice-workbench.js",
        requires_enabled=("automation-pipeline",),
        # Recovery and withdrawal of saved approvals must remain reachable.
    ),
    ModuleManifest(
        "process-intelligence", "Process intelligence and agent sharing controls",
        ("server.process_intelligence_routes",),
        (),
        ("docs/PROCESS_INTELLIGENCE_FOR_AGENTS.md", "docs/EVENT_LOG_WORKSPACE.md"),
        ("tests/test_module_registry_usage.py",),
        requires_enabled=("event-log",),
        # Shared-log access, sharing withdrawal and existing MCP callers remain reachable.
        mcp_tools=tuple(sorted(PROCESS_INTELLIGENCE_TOOLS)),
    ),
    ModuleManifest(
        "m365-operator-audit", "Microsoft 365 operator audit and recovery",
        ("server.m365_operator_audit_routes",),
        (),
        ("docs/MODULE_COMPOSITION_PILOT.md",),
        ("tests/test_m365_operator_audit_routes.py",),
        # Reviewed checkpoints and recovery controls are not independently disableable.
    ),
    ModuleManifest(
        "process-catalog", "Reviewed process catalog dashboard",
        (),
        ("dashboard/process_catalog.js",),
        ("docs/MODULE_COMPOSITION_PILOT.md",),
        ("tests/test_process_catalog.py",),
        dashboard_card_id="owgProcessCatalog", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/process-catalog.js",
        dashboard_only=True,
        companion_scripts=(
            ("/process-graph.js", "gateway/process_graph.js"),
            ("/process-rule-editor.js", "gateway/process_rule_editor.js"),
            ("/process-decision-editor.js", "gateway/process_decision_editor.js"),
            ("/process-catalog-workforce.js", "dashboard/process_catalog_workforce.js"),
        ),
    ),
    ModuleManifest(
        "workflow-groupings", "Reviewed workflow groupings dashboard",
        (),
        ("dashboard/workflow_groupings.js",),
        ("docs/MODULE_COMPOSITION_PILOT.md",),
        ("tests/test_workflow_groupings.py",),
        dashboard_card_id="owgWorkflowGroups", dashboard_panel_id="panel-overview",
        dashboard_script_url="/workflow-groupings.js",
        dashboard_only=True,
    ),
    ModuleManifest(
        "agent-preflight", "Reviewed agent project preflight dashboard",
        (),
        ("dashboard/agent_preflight.js",),
        ("docs/AGENT_STARTER.md",),
        ("tests/test_module_registry_usage.py",),
        dashboard_card_id="owgAgentPreflight", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/agent-preflight.js",
        dashboard_only=True,
    ),
    ModuleManifest(
        "saved-knowledge", "Rules and procedures saved for AI apps dashboard",
        (),
        ("dashboard/saved_knowledge.js",),
        ("docs/REMEMBERED_RULES.md", "docs/WORK_BRIEFING.md", "docs/JOB_FREEDOM.md"),
        ("tests/test_remembered_rules.py", "tests/test_work_briefing.py", "tests/test_learning_access.py",
         "tests/test_setting_change.py", "tests/test_ai_setup.py",
         "tests/test_job_freedom.py", "tests/test_job_notes.py", "tests/test_job_reasons.py"),
        dashboard_card_id="owgSavedKnowledge", dashboard_panel_id="panel-connect",
        dashboard_script_url="/saved-knowledge.js",
        dashboard_only=True,
    ),
    ModuleManifest(
        "open-work-dependencies", "Reviewed open work dependencies dashboard",
        (),
        ("dashboard/open_work_dependencies.js",),
        ("docs/MODULE_COMPOSITION_PILOT.md",),
        ("tests/test_module_registry_usage.py",),
        dashboard_card_id="owgDurableDependencyView", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/open_work_dependencies.js",
        dashboard_only=True,
    ),
    ModuleManifest(
        "process-mining", "Local process mining workbench dashboard",
        (),
        ("dashboard/process_mining.js",),
        ("docs/MODULE_COMPOSITION_PILOT.md",),
        ("tests/test_module_registry_usage.py",),
        dashboard_card_id="owgProcessCSV", dashboard_panel_id="panel-evidence",
        dashboard_script_url="/process-mining.js",
        dashboard_only=True,
        companion_scripts=(
            ("/process-csv-mapping.js", "dashboard/process_csv_mapping.js"),
            ("/process-case-join.js", "dashboard/process_case_join.js"),
            ("/process-designer.js", "dashboard/process_designer.js"),
            ("/process-decisions.js", "dashboard/process_decisions.js"),
            ("/agent-starter.js", "dashboard/agent_starter.js"),
            ("/opportunity-review.js", "dashboard/opportunity_review.js"),
        ),
    ),
)

MODULE_KEYS = frozenset(manifest.key for manifest in MANIFESTS)
DASHBOARD_MODULE_KEYS = frozenset(item.key for item in MANIFESTS if item.dashboard_card_id)


def validate_dependencies(manifests: tuple[ModuleManifest, ...],
                          disabled: frozenset[str] = frozenset()) -> None:
    """Validate declared local HTTP dependencies, without implicit enabling."""
    graph = {item.key: item.requires_enabled for item in manifests}
    if len(graph) != len(manifests):
        raise ValueError("duplicate module keys")
    active: set[str] = set()
    complete: set[str] = set()

    def visit(key: str) -> None:
        if key in active:
            raise ValueError("module dependency cycle")
        if key in complete:
            return
        if key not in graph:
            raise ValueError("unknown module dependency")
        active.add(key)
        for dependency in graph[key]:
            if key not in disabled and dependency in disabled:
                raise ValueError("enabled module requires disabled module")
            visit(dependency)
        active.remove(key)
        complete.add(key)

    for key in graph:
        visit(key)


def parse_disabled_modules(value: str) -> frozenset[str]:
    """Accept only explicitly inventoried and disable-tested local modules."""
    keys = frozenset(part.strip() for part in value.split(",") if part.strip())
    supported = frozenset(item.key for item in MANIFESTS if item.local_disable_supported)
    if not keys <= supported:
        raise ValueError("unsupported local module disable setting")
    validate_dependencies(MANIFESTS, keys)
    return keys


def disabled_dashboard_scripts(disabled: frozenset[str]) -> tuple[str, ...]:
    """Root-page script URLs to omit, not a list of HTTP routes to unmount."""
    supported = {item.key for item in MANIFESTS if item.local_disable_supported}
    if not disabled <= supported:
        raise ValueError("unsupported local module disable setting")
    return tuple(url for item in MANIFESTS if item.key in disabled
                 for url in (item.dashboard_script_url, *(url for url, _ in item.companion_scripts))
                 if url is not None)


def feature_inventory(disabled: frozenset[str] = frozenset()) -> dict[str, bool]:
    """Static feature availability, including modules without a root card.

    This is not permission to access records or to execute an automation.
    """
    return {item.key: item.key not in disabled for item in MANIFESTS}


def dashboard_companions(disabled: frozenset[str] = frozenset()) -> dict[str, str]:
    """Map validated companion script URL stems to their enabled owners."""
    return {url[1:-3]: item.key for item in MANIFESTS if item.key not in disabled
            for url, _ in item.companion_scripts}


def dashboard_inventory(disabled: frozenset[str] = frozenset()) -> dict[str, dict[str, str]]:
    """Static enabled mount points only; no work data or permissions."""
    return {
        item.key: {"card": item.dashboard_card_id, "panel": item.dashboard_panel_id}
        for item in MANIFESTS
        if item.key not in disabled and item.dashboard_card_id is not None and item.dashboard_panel_id is not None
    }


# Static slots retain their legacy script as a fallback for direct-file fixtures.
# The served dashboard derives its actual enabled script tags from manifests.
_SCRIPT_SLOT = re.compile(
    r'<!-- owg-module:([a-z0-9-]+(?::[a-z0-9-]+)?) -->\s*'
    r'<script src="([^"]+)"></script>\s*<!-- /owg-module -->'
)


class _DashboardScriptInventory(HTMLParser):
    """Count actual script tags rather than matching an exact serialization.

    The dashboard is served at the origin root. Treat equivalent relative
    paths, query strings and encoded path spellings conservatively as the
    same asset. This is a source consistency check, not an HTML sanitizer
    or a substitute for the server's route and authorization checks.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.paths: Counter[str] = Counter()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "script":
            return
        sources = [value for name, value in attrs if name == "src"]
        if len(sources) > 1:
            raise ValueError("ambiguous dashboard script source")
        if not sources or sources[0] is None:
            return
        try:
            # Browser HTTP URL processing also treats backslashes as slashes.
            source = sources[0].strip().replace("\\", "/")
            path = unquote(urlsplit(source).path)
        except ValueError as exc:
            raise ValueError("invalid dashboard script source") from exc
        self.paths[posixpath.normpath("/" + path.lstrip("/"))] += 1


def dashboard_scripts_html(html: str, disabled: frozenset[str] = frozenset()) -> str:
    """Render inventoried script slots in their original dependency order.

    Reject drift rather than silently loading a missing, duplicated or unknown
    module. Only static, first-party manifest paths are emitted. This does not
    alter or reorder the core bootstrap or inline shell scripts.
    """
    scripts: dict[str, tuple[str, str]] = {}
    for item in MANIFESTS:
        if item.dashboard_script_url:
            scripts[item.key] = (item.key, item.dashboard_script_url)
        for url, _ in item.companion_scripts:
            slot = f"{item.key}:{url[1:-3]}"
            if slot in scripts:
                raise ValueError("duplicate dashboard companion slot")
            scripts[slot] = (item.key, url)
    seen: set[str] = set()

    def render(match: re.Match[str]) -> str:
        slot, fallback = match.groups()
        if slot in seen or slot not in scripts or fallback != scripts[slot][1]:
            raise ValueError("invalid or duplicate dashboard module slot")
        seen.add(slot)
        key, url = scripts[slot]
        return "" if key in disabled else f'<script src="{url}"></script>'

    rendered = _SCRIPT_SLOT.sub(render, html)
    if seen != set(scripts) or "<!-- owg-module:" in rendered or "<!-- /owg-module -->" in rendered:
        raise ValueError("incomplete dashboard module slots")
    inventory = _DashboardScriptInventory()
    inventory.feed(rendered)
    inventory.close()
    for key, url in scripts.values():
        expected = 0 if key in disabled else 1
        if inventory.paths[url] != expected:
            raise ValueError("dashboard module script loaded outside its slot")
    # The registry bootstrap is the only external script in this template
    # without a feature slot. Inline shell scripts are intentionally separate.
    expected_paths = {url for key, url in scripts.values() if key not in disabled}
    expected_paths.add("/dashboard-module-registry.js")
    if set(inventory.paths) != expected_paths or inventory.paths["/dashboard-module-registry.js"] != 1:
        raise ValueError("unowned or duplicate dashboard script")
    return rendered


class ModuleRegistry:
    def __init__(self, manifests: tuple[ModuleManifest, ...] = MANIFESTS):
        self._manifests = {item.key: item for item in manifests}
        if len(self._manifests) != len(manifests):
            raise ValueError("duplicate module keys")
        scripts: set[str] = set()
        mounts: set[str] = set()
        mcp_claims: set[str] = set()
        optional_mcp_tools = GOVERNANCE_TOOLS | OPEN_WORK_TOOLS | PROCESS_INTELLIGENCE_TOOLS
        for item in manifests:
            for tool in item.mcp_tools:
                if tool not in optional_mcp_tools or tool in mcp_claims:
                    raise ValueError("invalid or duplicate optional MCP tool ownership")
                mcp_claims.add(tool)
            if item.mcp_tools and item.local_disable_supported:
                raise ValueError("MCP-owning module needs an integrated disable policy")
            card_fields = (item.dashboard_card_id, item.dashboard_panel_id, item.dashboard_script_url)
            if item.dashboard_only:
                if (item.router_modules or item.local_disable_supported or not all(card_fields)
                        or item.dashboard_extension_of is not None or item.auxiliary_static_routes
                        or item.mcp_tools):
                    raise ValueError("invalid dashboard-only manifest")
            elif not item.router_modules:
                raise ValueError("module without router needs explicit dashboard-only ownership")
            if item.dashboard_extension_of is not None:
                parent = self._manifests.get(item.dashboard_extension_of)
                if (parent is None or parent is item or not parent.dashboard_card_id
                        or item.dashboard_extension_of not in item.requires_enabled
                        or item.dashboard_card_id or item.dashboard_panel_id
                        or not item.dashboard_script_url or not item.dashboard_assets
                        or len(item.router_modules) != 1):
                    raise ValueError("invalid dashboard extension mount")
                if item.dashboard_script_url in scripts:
                    raise ValueError("duplicate dashboard module mount")
                scripts.add(item.dashboard_script_url)
            elif any(card_fields) and not all(card_fields):
                raise ValueError("incomplete dashboard module mount")
            if item.dashboard_card_id:
                if item.dashboard_card_id in mounts or item.dashboard_script_url in scripts:
                    raise ValueError("duplicate dashboard module mount")
                if not item.dashboard_assets:
                    raise ValueError("dashboard mount has no inventoried asset")
                mounts.add(item.dashboard_card_id)
                scripts.add(item.dashboard_script_url)
            if item.auxiliary_static_routes:
                if len(item.router_modules) != 1 or not item.dashboard_assets:
                    raise ValueError("auxiliary static routes need one explicit router and inventoried assets")
                for path in item.auxiliary_static_routes:
                    if not path.startswith("/") or path.startswith("/v1/") or any(c in path for c in "{}?#") or path in scripts:
                        raise ValueError("invalid or duplicate auxiliary static route")
                    scripts.add(path)
            for url, asset in item.companion_scripts:
                if (not item.dashboard_script_url
                        or not re.fullmatch(r"/[a-z0-9-]+\.js", url)
                        or asset not in tuple(prefix + url[1:-3].replace("-", "_") + ".js"
                                              for prefix in ("dashboard/", "gateway/"))
                        or url in scripts or url == "/dashboard-module-registry.js"):
                    raise ValueError("invalid or duplicate dashboard companion")
                scripts.add(url)
            if (item.local_disable_supported and item.dashboard_assets and not all(card_fields)
                    and item.dashboard_extension_of is None):
                raise ValueError("disableable dashboard module has no complete mount")
        self._declared: dict[str, str] = {}
        for item in manifests:
            for name in item.router_modules:
                if name in self._declared:
                    raise ValueError("router declared more than once")
                self._declared[name] = item.key
        self._mounted: set[str] = set()
        self._route_owners: dict[tuple[str, str], str] = {}

    def claim(self, module_key: str, router_module: str, router: Any) -> Any:
        """Validate ownership and return the router for explicit app composition.

        The registry never mutates an application; the existing secure-app
        composition root alone decides which validated routers to include.
        """
        if self._declared.get(router_module) != module_key:
            raise ValueError("router not declared for module")
        if router_module in self._mounted:
            raise ValueError("router already mounted")
        routes = set()
        effective_routes = tuple(_effective_routes(router.routes))
        for route in effective_routes:
            path = getattr(route, "path", "")
            # Never collect asset loads, raw paths, or unknown endpoints.
            if isinstance(path, str) and path.startswith("/v1/"):
                for method in getattr(route, "methods", ()) or ():
                    route_key = (method, path)
                    if route_key in routes:
                        raise ValueError("duplicate module route template")
                    routes.add(route_key)
        manifest = self._manifests[module_key]
        if len(manifest.router_modules) == 1:
            # Validate standalone assets as well as root dashboard scripts.
            static_paths = ((manifest.dashboard_script_url,) if manifest.dashboard_script_url else ())
            if manifest.local_disable_supported:
                static_paths += tuple(url for url, _ in manifest.companion_scripts)
            for expected_script in (*static_paths, *manifest.auxiliary_static_routes):
                if not any(getattr(route, "path", "") == expected_script
                           and "GET" in (getattr(route, "methods", ()) or ())
                           for route in effective_routes):
                    raise ValueError("declared dashboard script route is missing")
        for route_key in routes:
            owner = self._route_owners.get(route_key)
            if owner is not None:
                raise ValueError("route ownership collision")
        self._mounted.add(router_module)
        self._route_owners.update(dict.fromkeys(routes, module_key))
        return router

    def compose(self, modules: Any, disabled: frozenset[str], *,
                legacy: frozenset[str] = frozenset()) -> Any:
        """Yield validated first-party routers in the explicit composition order.

        The caller supplies static module objects, never request/config import
        paths. Disabled modules are still inventoried to detect stray mounts.
        Legacy core modules are explicitly allowlisted and always mounted.
        """
        supported = {key for key, item in self._manifests.items() if item.local_disable_supported}
        if not disabled <= supported:
            raise ValueError("unsupported local module disable setting")
        validate_dependencies(tuple(self._manifests.values()), disabled)
        if legacy & self._declared.keys():
            raise ValueError("legacy router also declared by a manifest")
        seen_legacy: set[str] = set()
        for module in modules:
            name = module.__name__
            if name in legacy:
                if name in seen_legacy:
                    raise ValueError("legacy router repeated")
                seen_legacy.add(name)
                yield module.router
                continue
            key = self._declared.get(name)
            if key is None:
                raise ValueError("router absent from local composition inventory")
            router = self.claim(key, name, module.router)
            if key not in disabled:
                yield router
        self.assert_complete()
        if seen_legacy != legacy:
            raise ValueError("legacy router missing from local composition")

    def assert_enabled_routes_present(self, application_routes: Any, disabled: frozenset[str]) -> None:
        """Catch missing enabled API templates and inventoried static assets."""
        self.assert_complete()
        expected = {route for route, key in self._route_owners.items() if key not in disabled}
        for key, manifest in self._manifests.items():
            if key not in disabled:
                for path in (manifest.dashboard_script_url, *manifest.auxiliary_static_routes,
                             *(url for url, _ in manifest.companion_scripts)):
                    if path is not None:
                        expected.add(("GET", path))
        present = Counter(
            (method, getattr(route, "path", ""))
            for route in _effective_routes(application_routes)
            for method in (getattr(route, "methods", ()) or ())
        )
        if any(present[route] == 0 for route in expected):
            raise ValueError("enabled module route missing from application")
        if any(present[route] > 1 for route in expected):
            raise ValueError("enabled module route registered more than once")

    def owner(self, method: str, route_template: str) -> str | None:
        """Look up a registered template; never pass a raw request URL here."""
        return self._route_owners.get((method, route_template))

    def assert_complete(self) -> None:
        if self._mounted != set(self._declared):
            raise ValueError("declared module routers were not mounted")

    def assert_disabled_routes_absent(self, application_routes: Any, disabled: frozenset[str]) -> None:
        """Check exact claimed templates and inventoried static routes after composition.

        This catches accidental duplicate registration outside the registry.
        It is not a general audit of aliases, dynamic mounts or permissions.
        The actual HTTP authorization checks remain independent.
        """
        self.assert_complete()
        supported = {key for key, item in self._manifests.items() if item.local_disable_supported}
        if not disabled <= supported:
            raise ValueError("unsupported local module disable setting")
        if not disabled:
            return
        forbidden = {route for route, owner in self._route_owners.items() if owner in disabled}
        for key in disabled:
            manifest = self._manifests[key]
            for path in (manifest.dashboard_script_url, *manifest.auxiliary_static_routes,
                         *(url for url, _ in manifest.companion_scripts)):
                if path is not None:
                    forbidden.add(("GET", path))
        for route in _effective_routes(application_routes):
            path = getattr(route, "path", "")
            methods = getattr(route, "methods", ()) or ()
            if any((method, path) in forbidden for method in methods):
                raise ValueError("disabled module route remains registered")


def render_index() -> str:
    """Generate a human-readable inventory without work evidence or authority."""
    lines = ["# First-party module inventory", "",
             "Generated from `server/module_registry.py`. Do not edit by hand.",
             "Partial local API migration; not a complete feature or security boundary.",
             "Regenerate: `python -m server.module_registry --write`.", ""]
    def links(paths: tuple[str, ...]) -> str:
        return ", ".join(f"[{path}](../{path})" for path in paths)
    for item in MANIFESTS:
        lines.extend([f"## {item.title}", "",
                      f"- Key: `{item.key}`",
                      "- Routers: " + (", ".join(item.router_modules) or "existing registrar; dashboard-only inventory"),
                      "- Dashboard assets: " + (links(item.dashboard_assets) or "not inventoried"),
                      "- Dashboard script: " + (item.dashboard_script_url or "not inventoried"),
                      *(["- Dashboard companions: " + ", ".join(
                          f"{url} ({links((asset,))})" for url, asset in item.companion_scripts)]
                        if item.companion_scripts else []),
                      "- Auxiliary static routes: " + (", ".join(item.auxiliary_static_routes) or "none inventoried"),
                      "- Dashboard mount: " + (f"{item.dashboard_panel_id}/{item.dashboard_card_id}" if item.dashboard_card_id
                                                else f"extension of {item.dashboard_extension_of}" if item.dashboard_extension_of
                                                else "not inventoried"),
                      "- Local startup disable: " + ("supported" if item.local_disable_supported else "not yet supported"),
                      "- Requires enabled modules: " + (", ".join(item.requires_enabled) or "none declared"),
                      "- Documentation: " + links(item.docs),
                      "- Tests: " + links(item.tests),
                      "- MCP tools: " + (", ".join(item.mcp_tools) or "none owned in this slice"), ""])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the first-party module index.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Update docs/MODULE_INDEX.md.")
    mode.add_argument("--check", action="store_true", help="Fail if the checked-in index is stale.")
    args = parser.parse_args(argv)
    expected = render_index()
    index = Path(__file__).resolve().parents[1] / "docs" / "MODULE_INDEX.md"
    if args.write:
        index.write_text(expected, encoding="utf-8")
    elif args.check:
        if not index.is_file() or index.read_text(encoding="utf-8") != expected:
            print("Module documentation index is stale; run python -m server.module_registry --write")
            return 1
    else:
        print(expected, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
