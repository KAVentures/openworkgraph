"""Mandatory local router ownership, independent of optional usage counters.

These groups retain their existing auth, consent and recovery semantics.
They cannot be disabled by the optional local-module setting.
"""
from __future__ import annotations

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
        if route_counts(router.routes) != expected:
            raise ValueError("mandatory local router differs from manifest: " + manifest.key)
        if any(existing[route] for route in expected):
            raise ValueError("mandatory local route already registered: " + manifest.key)
    for _, router in items:
        app.include_router(router)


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
