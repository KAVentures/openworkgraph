from __future__ import annotations

import os
from dataclasses import replace
from typing import Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException

from .auth import env_token_matches
from .enterprise_app import _take_get_endpoint, create_enterprise_app
from .hardening import HardeningSettings, PooledGatewayDB
from .human_access import HumanAccessSettings, install_human_access
from .identity_routes import install_roster_mapping
from .policy import deployment_contributor_floor
from .settings import PRODUCT_VERSION, GatewaySettings
from .module_registry import (
    ENTERPRISE_MODULES, HUMAN_MODULES, parse_disabled_human_modules, validate_disabled_human_modules,
)
from .route_inventory import assert_route_inventory

GATEWAY_VERSION = PRODUCT_VERSION


def _bearer(value: str | None) -> str:
    raw = str(value or "")
    return raw[7:].strip() if raw.lower().startswith("bearer ") else ""


def create_human_enterprise_app(
    *,
    settings: GatewaySettings | None = None,
    hardening: HardeningSettings | None = None,
    human_access: HumanAccessSettings | None = None,
    db: PooledGatewayDB | None = None,
    verifier: Any | None = None,
    disabled_modules: frozenset[str] | None = None,
) -> FastAPI:
    disabled = (parse_disabled_human_modules(os.getenv("OWG_GATEWAY_DISABLED_HUMAN_MODULES", ""))
                if disabled_modules is None else validate_disabled_human_modules(disabled_modules))
    comparison_enabled = "analysis-revision-comparison" not in disabled
    query_authoring_enabled = "analysis-case-query-authoring" not in disabled
    process_reporting_enabled = "process-portfolio-reporting" not in disabled
    settings = settings or GatewaySettings.from_env()
    hardening = hardening or HardeningSettings.from_env()
    human_access = human_access or HumanAccessSettings.from_env()
    # An injected human-access configuration cannot relax a deployment floor.
    floor = deployment_contributor_floor()
    if human_access.aggregate_min_actors < floor:
        human_access = replace(human_access, aggregate_min_actors=floor)
    db = db or PooledGatewayDB(
        settings.database_url,
        pool_min_size=hardening.postgres_pool_min_size,
        pool_max_size=hardening.postgres_pool_max_size,
        pool_timeout_seconds=hardening.postgres_pool_timeout_seconds,
    )

    app = create_enterprise_app(settings=settings, hardening=hardening, db=db)
    app.version = GATEWAY_VERSION
    registry = app.state.gateway_module_registry

    def require_admin(authorization: str | None) -> None:
        if not env_token_matches(_bearer(authorization), settings.admin_token):
            raise HTTPException(status_code=401, detail="Gateway admin token required")

    install_human_access(
        app,
        db=db,
        settings=human_access,
        require_admin=require_admin,
        verifier=verifier,
    )

    install_roster_mapping(app, db)

    from shared.lifespan import extend_lifespan
    from .process_collaboration import OrganizationProcessStore
    from .process_collaboration_routes import (
        build_process_router, build_process_extension_routers, build_process_reporting_router,
    )
    process_store = OrganizationProcessStore(db)
    extend_lifespan(app, startup=process_store.initialize)
    from .process_signin import ProcessSessionStore, build_process_signin_router
    process_sessions = ProcessSessionStore(db,human_access)
    extend_lifespan(app,startup=process_sessions.initialize)
    sign_in_router, process_human = build_process_signin_router(app,process_sessions,human_access,app.state.human_principal_dependency)
    registry.include(app, "process-signin", sign_in_router)
    registry.include(app, "process-collaboration", build_process_router(
        process_store, process_human, include_extensions=False, include_reporting=False,
        reporting_enabled=process_reporting_enabled))
    if process_reporting_enabled:
        registry.include(app, "process-portfolio-reporting",
                         build_process_reporting_router(process_store, process_human))
    for key, router in build_process_extension_routers(process_store, process_human):
        registry.include(app, key, router)
    app.state.organization_process_store = process_store
    from .analysis_publications import AnalysisPublications
    from .analysis_publication_routes import build_router, retention_hooks
    analysis_store = AnalysisPublications(db)
    analysis_start, analysis_stop = retention_hooks(analysis_store)
    extend_lifespan(app, startup=analysis_start, shutdown=analysis_stop)
    from .analysis_signin import AnalysisSessionStore, build_analysis_signin_router
    analysis_sessions = AnalysisSessionStore(db,human_access)
    extend_lifespan(app,startup=analysis_sessions.initialize)
    analysis_signin, analysis_human = build_analysis_signin_router(app,analysis_sessions,human_access,app.state.human_principal_dependency)
    registry.include(app, "analysis-signin", analysis_signin)
    registry.include(app, "analysis-publications", build_router(
        analysis_store, analysis_human, comparison_enabled=comparison_enabled,
        query_authoring_enabled=query_authoring_enabled))
    if comparison_enabled:
        from .analysis_revision_comparison_routes import build_router as build_comparison_router
        registry.include(app, "analysis-revision-comparison", build_comparison_router(analysis_store, analysis_human))
    app.state.analysis_publications = analysis_store
    from .analysis_case_data import CaseData
    from .analysis_case_routes import build_router as build_case_router
    app.state.analysis_case_data = CaseData(analysis_store)
    registry.include(app, "analysis-case-data", build_case_router(app.state.analysis_case_data, analysis_human))
    from .analysis_case_queries import CaseQueries
    from .analysis_case_query_routes import build_retained_router
    app.state.analysis_case_queries = CaseQueries(app.state.analysis_case_data)
    registry.include(app, "analysis-case-queries", build_retained_router(
        app.state.analysis_case_queries, analysis_human, authoring_enabled=query_authoring_enabled))
    if query_authoring_enabled:
        from .analysis_case_query_authoring_routes import build_router as build_authoring_router
        registry.include(app, "analysis-case-query-authoring",
                         build_authoring_router(app.state.analysis_case_queries, analysis_human))

    previous_health = _take_get_endpoint(app, "/health")
    previous_capabilities = _take_get_endpoint(app, "/v1/capabilities")
    previous_runtime = _take_get_endpoint(app, "/v1/admin/runtime")

    @app.get("/health")
    def health() -> dict[str, Any]:
        payload = dict(previous_health() if previous_health else {"status": "ok"})
        payload["version"] = GATEWAY_VERSION
        payload["human_oidc_enabled"] = bool(human_access.enabled)
        return payload

    @app.get("/v1/capabilities")
    def capabilities() -> dict[str, Any]:
        payload = dict(previous_capabilities() if previous_capabilities else {})
        payload["human_access"] = {
            "shared_analyses": {
                "revision_comparison_enabled": comparison_enabled,
                "case_query_authoring_enabled": query_authoring_enabled,
                "explicit_group_scopes_required": True,
                "explicit_view_membership_required": True,
                "minimized_numeric_snapshots_only": True,
                "raw_logs_shared": False,
                "source_freshness_independently_verified": False,
                "retention_max_days": 90,
                "retention_cleanup_batch": 100,
                "retention_cleanup_interval_seconds": 60,
            },
            "process_collaboration": {
                "portfolio_reporting_enabled": process_reporting_enabled,
                "explicit_group_scopes_required": True,
                "personal_evidence_published_automatically": False,
                "independent_revision_review": True,
                "implementation_export_requires_independent_review": True,
                "review_grants_execution_authority": False,
            },
            "oidc": "configured" if human_access.enabled else "disabled_by_default",
            "service_token_compatibility": True,
            "self_read_default": bool(human_access.self_read_enabled),
            "group_scoped_authorization": True,
            "team_scoped_raw_evidence": True,
            "organization_raw_evidence_requires_explicit_scope": True,
            "aggregate_read": {
                "thresholded": True,
                "minimum_actors": human_access.aggregate_min_actors,
                "actor_identifiers_returned": False,
                "window": "complete_utc_iso_weeks",
                "values_rounded": True,
                "exact_cohort_size_returned": False,
            },
            "pseudonymous_trace": {
                "separate_explicit_scope": True,
                "claimed_anonymous": False,
                "cursor_pagination": True,
            },
        }
        return payload

    @app.get("/v1/admin/runtime")
    def runtime(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_admin(authorization)
        payload = dict(previous_runtime(authorization) if previous_runtime else {})
        payload["version"] = GATEWAY_VERSION
        payload["human_oidc"] = {
            "enabled": bool(human_access.enabled),
            "aggregate_min_actors": human_access.aggregate_min_actors,
            "aggregate_window": "complete_utc_iso_weeks",
            "aggregate_values_rounded": True,
            "pseudonymous_scope_configured": any(
                "pseudonymous:evidence:read" in scopes
                for scopes in (human_access.group_scope_map or {}).values()
            ),
        }
        return payload

    if human_access.mcp_resource_url:
        from .conversation_mcp import create_conversation_mcp
        remote_mcp, transport = create_conversation_mcp(db, human_access, app.state.human_oidc_verifier)
        previous_lifespan = app.router.lifespan_context

        @asynccontextmanager
        async def with_remote_mcp(instance):
            async with previous_lifespan(instance) as state:
                async with remote_mcp.session_manager.run():
                    yield state

        app.router.lifespan_context = with_remote_mcp
        app.state.conversation_mcp = remote_mcp
        app.mount("/", transport)

    registry.assert_present(app, set((ENTERPRISE_MODULES | HUMAN_MODULES) - disabled))
    assert_route_inventory(app, "human", disabled=disabled)
    app.state.gateway_disabled_human_modules = disabled
    return app


app = create_human_enterprise_app()
