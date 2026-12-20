"""Complete static HTTP inventory of the three Gateway application layers.

The additive module registry enforces router inclusion; this inventory also
covers direct-install handlers and deliberate endpoint replacements. It is
not an authorization boundary and does not inspect request data.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from .module_registry import (
    GATEWAY_MODULES, ENTERPRISE_MODULES, _route_counts, validate_disabled_human_modules,
)


@dataclass(frozen=True)
class GatewayRouteGroup:
    key: str
    layer: str
    source: str
    routes: tuple[tuple[str, str], ...]
    replaces: tuple[tuple[str, str, str], ...] = ()


DIRECT_GROUPS = (
    GatewayRouteGroup("core", "core", "gateway/app.py", (
        ("GET", "/health"),
        ("GET", "/v1/capabilities"),
        ("POST", "/v1/admin/enrollment-codes"),
        ("POST", "/v1/devices/enroll"),
        ("POST", "/v1/device/revoke"),
        ("POST", "/v1/admin/integration-tokens"),
        ("DELETE", "/v1/admin/tokens/{token_id}"),
        ("PUT", "/v1/admin/policy/{organization_id}"),
        ("GET", "/v1/admin/retention/{organization_id}"),
        ("PUT", "/v1/admin/retention/{organization_id}"),
        ("GET", "/v1/admin/audit/{organization_id}"),
        ("POST", "/v1/device/work-text-sync"),
        ("POST", "/v1/device/work-text-revoke"),
        ("GET", "/v1/device-policy"),
        ("POST", "/v1/device/recorder-heartbeat"),
        ("POST", "/v1/device/sync-health"),
        ("POST", "/v1/evidence/batch"),
        ("POST", "/v1/agent-session-messages/batch"),
        ("GET", "/v1/agent-session-messages"),
        ("GET", "/v1/workflow-trace"),
        ("GET", "/v1/record-graph/export"),
        ("POST", "/v1/admin/record-links"),
        ("DELETE", "/v1/admin/record-links/{organization_id}/{link_id}"),
        ("GET", "/v1/record-graph/links"),
        ("POST", "/v1/search"),
        ("GET", "/v1/context/current"),
        ("GET", "/v1/workflow-evidence/families"),
        ("GET", "/v1/workflow-evidence"),
        ("POST", "/v1/workflow-evidence/proposal-review"),
        ("GET", "/v1/transfers"),
    ), ()),
    GatewayRouteGroup("declared-policy", "enterprise", "gateway/declared_policy_distribution.py", (
        ("PUT", "/v1/admin/declared-policy/{organization_id}"),
        ("GET", "/v1/admin/declared-policy/{organization_id}/history"),
        ("GET", "/v1/device-declared-policy"),
    ), ()),
    GatewayRouteGroup("organization-admin", "enterprise", "gateway/organization_admin.py", (
        ("POST", "/v1/admin/enrollment-links"),
        ("GET", "/v1/admin/enrollment-links/{organization_id}"),
        ("DELETE", "/v1/admin/enrollment-links/{grant_id}"),
        ("GET", "/v1/admin/manager-insights/{organization_id}"),
        ("GET", "/v1/admin/team-insights/{organization_id}"),
        ("GET", "/v1/admin/team-coverage/{organization_id}"),
        ("GET", "/v1/admin/device-activity/{organization_id}"),
        ("GET", "/v1/devices/join-preview"),
        ("POST", "/v1/devices/enroll"),
        ("GET", "/v1/admin/policy/{organization_id}"),
        ("GET", "/admin/qrcode.js"),
        ("GET", "/admin"),
    ), (
        ("POST", "/v1/devices/enroll", "core"),
    )),
    GatewayRouteGroup("scim-provisioning", "enterprise", "gateway/scim_routes.py", (
        ("GET", "/admin/scim.js"),
        ("GET", "/v1/admin/scim-providers/{organization}"),
        ("POST", "/v1/admin/scim-providers/{organization}"),
        ("PATCH", "/v1/admin/scim-providers/{organization}/{provider_id}"),
        ("POST", "/v1/admin/scim-providers/{organization}/{provider_id}/revoke"),
        ("POST", "/v1/admin/scim-providers/{organization}/{provider_id}/assignment-preview"),
        ("GET", "/v1/admin/scim-providers/{organization}/{provider_id}/assignments/{employee_id}"),
        ("POST", "/v1/admin/scim-providers/{organization}/{provider_id}/assignments/{employee_id}"),
        ("GET", "/v1/admin/scim-providers/{organization}/{provider_id}/client-policy"),
        ("PATCH", "/v1/admin/scim-providers/{organization}/{provider_id}/client-policy"),
        ("GET", "/v1/admin/scim-providers/{organization}/{provider_id}/group-name-policy"),
        ("PATCH", "/v1/admin/scim-providers/{organization}/{provider_id}/group-name-policy"),
        ("GET", "/scim/v2/{provider_id}/ServiceProviderConfig"),
        ("GET", "/scim/v2/{provider_id}/Schemas"),
        ("GET", "/scim/v2/{provider_id}/Schemas/{schema_id}"),
        ("GET", "/scim/v2/{provider_id}/ResourceTypes"),
        ("GET", "/scim/v2/{provider_id}/ResourceTypes/User"),
        ("GET", "/scim/v2/{provider_id}/ResourceTypes/Group"),
        ("GET", "/scim/v2/{provider_id}/Groups"),
        ("GET", "/scim/v2/{provider_id}/Groups/{group_id}"),
        ("POST", "/scim/v2/{provider_id}/Groups/.search"),
        ("POST", "/scim/v2/{provider_id}/Groups"),
        ("PUT", "/scim/v2/{provider_id}/Groups/{group_id}"),
        ("PATCH", "/scim/v2/{provider_id}/Groups/{group_id}"),
        ("DELETE", "/scim/v2/{provider_id}/Groups/{group_id}"),
        ("GET", "/scim/v2/{provider_id}/Users"),
        ("GET", "/scim/v2/{provider_id}/Users/{user_id}"),
        ("POST", "/scim/v2/{provider_id}/Users/.search"),
        ("POST", "/scim/v2/{provider_id}/Users"),
        ("PUT", "/scim/v2/{provider_id}/Users/{user_id}"),
        ("PATCH", "/scim/v2/{provider_id}/Users/{user_id}"),
        ("DELETE", "/scim/v2/{provider_id}/Users/{user_id}"),
        ("POST", "/scim/v2/{provider_id}/Bulk"),
        ("GET", "/scim/v2/{provider_id}/{unsupported:path}"),
        ("HEAD", "/scim/v2/{provider_id}/{unsupported:path}"),
        ("POST", "/scim/v2/{provider_id}/{unsupported:path}"),
        ("PUT", "/scim/v2/{provider_id}/{unsupported:path}"),
        ("PATCH", "/scim/v2/{provider_id}/{unsupported:path}"),
        ("DELETE", "/scim/v2/{provider_id}/{unsupported:path}"),
        ("OPTIONS", "/scim/v2/{provider_id}/{unsupported:path}"),
    ), ()),
    GatewayRouteGroup("identity", "enterprise", "gateway/identity_routes.py", (
        ("GET", "/v1/admin/auth/state"),
        ("POST", "/v1/admin/auth/bootstrap"),
        ("POST", "/v1/admin/auth/setup/start"),
        ("POST", "/v1/admin/auth/setup/complete"),
        ("POST", "/v1/admin/auth/login"),
        ("POST", "/v1/admin/auth/logout"),
        ("GET", "/v1/admin/auth/me"),
        ("GET", "/v1/admin/accounts"),
        ("POST", "/v1/admin/accounts"),
        ("PATCH", "/v1/admin/accounts/{admin_id}"),
        ("POST", "/v1/admin/accounts/{admin_id}/reset"),
        ("GET", "/v1/admin/people/{organization_id}"),
        ("POST", "/v1/admin/employees/{organization_id}"),
        ("POST", "/v1/admin/employees/{organization_id}/import"),
        ("POST", "/v1/admin/employees/{organization_id}/{employee_id}/offboard"),
        ("POST", "/v1/admin/employees/{organization_id}/{employee_id}/invites"),
        ("GET", "/v1/admin/personal-invites/{organization_id}"),
        ("DELETE", "/v1/admin/personal-invites/{organization_id}/{invite_id}"),
        ("POST", "/v1/admin/devices/{organization_id}/{device_id}/link"),
        ("GET", "/v1/admin/identity-settings/{organization_id}"),
        ("PUT", "/v1/admin/identity-settings/{organization_id}"),
        ("GET", "/v1/devices/join-preview"),
        ("POST", "/v1/devices/enroll"),
        ("POST", "/v1/devices/me-link"),
        ("POST", "/v1/me/session"),
        ("GET", "/v1/me/overview"),
        ("GET", "/v1/me/evidence"),
        ("GET", "/v1/me/access-log"),
        ("POST", "/v1/me/logout"),
        ("POST", "/v1/sso/start"),
        ("GET", "/sso/callback"),
        ("GET", "/"),
        ("GET", "/me"),
        ("GET", "/join/verify"),
    ), (
        ("POST", "/v1/devices/enroll", "organization-admin"),
        ("GET", "/v1/devices/join-preview", "organization-admin"),
    )),
    GatewayRouteGroup("enterprise-runtime", "enterprise", "gateway/enterprise_app.py", (
        ("GET", "/health"),
        ("GET", "/v1/capabilities"),
        ("GET", "/v1/admin/runtime"),
        ("GET", "/v1/admin/tokens/{organization_id}"),
        ("GET", "/v1/admin/devices/{organization_id}"),
        ("DELETE", "/v1/admin/devices/{organization_id}/{device_id}"),
    ), (
        ("GET", "/health", "core"),
        ("GET", "/v1/capabilities", "core"),
    )),
    GatewayRouteGroup("human-access", "human", "gateway/human_access.py", (
        ("GET", "/v1/human/me"),
        ("PUT", "/v1/admin/access/{organization_id}/actors/{actor_id}/teams"),
        ("GET", "/v1/admin/access/{organization_id}/actors/{actor_id}/teams"),
        ("GET", "/v1/human/workflow-trace"),
        ("GET", "/v1/human/search"),
        ("GET", "/v1/human/pseudonymous/workflow-trace"),
        ("GET", "/v1/human/aggregate/team-patterns"),
        ("GET", "/v1/human/aggregate/team-coverage"),
        ("GET", "/v1/human/aggregate/patterns"),
    ), ()),
    GatewayRouteGroup("human-runtime", "human", "gateway/human_enterprise_app.py", (
        ("GET", "/health"),
        ("GET", "/v1/capabilities"),
        ("GET", "/v1/admin/runtime"),
    ), (
        ("GET", "/health", "enterprise-runtime"),
        ("GET", "/v1/capabilities", "enterprise-runtime"),
        ("GET", "/v1/admin/runtime", "enterprise-runtime"),
    )),
)
LAYERS = ("core", "enterprise", "human")


def expected_route_owners(layer: str, *, groups: tuple[GatewayRouteGroup, ...] = DIRECT_GROUPS,
                          disabled: frozenset[str] = frozenset()) -> dict[tuple[str, str], str]:
    """Resolve the explicit ownership chain, rejecting accidental replacement."""
    if layer not in LAYERS:
        raise ValueError("unknown Gateway application layer")
    validate_disabled_human_modules(disabled)
    if disabled and layer != "human":
        raise ValueError("Gateway disable setting applies only to human layer")
    selected = set(LAYERS[:LAYERS.index(layer) + 1])
    owners: dict[tuple[str, str], str] = {}
    seen: set[str] = set()
    for group in groups:
        if group.layer not in LAYERS or group.key in seen:
            raise ValueError("invalid or duplicate Gateway route group")
        seen.add(group.key)
        if group.layer not in selected:
            continue
        replacements = {(method, path): old for method, path, old in group.replaces}
        if (len(replacements) != len(group.replaces) or not replacements.keys() <= set(group.routes)
                or len(group.routes) != len(set(group.routes))):
            raise ValueError("invalid Gateway replacement inventory")
        for route in group.routes:
            if route in replacements:
                if owners.get(route) != replacements[route]:
                    raise ValueError("Gateway route replacement has wrong predecessor")
            elif route in owners:
                raise ValueError("unapproved Gateway route replacement")
            owners[route] = group.key
    for module in GATEWAY_MODULES:
        active = layer != "core" and (module.key in ENTERPRISE_MODULES or layer == "human")
        if active and module.key not in disabled:
            for route in module.routes:
                if route in owners:
                    raise ValueError("Gateway additive route ownership collision")
                owners[route] = module.key
    return owners


def capture_framework_routes(app: Any) -> None:
    """Snapshot only the framework's own routes before product registration."""
    app.state.gateway_framework_routes = _route_counts(app.routes)


def assert_route_inventory(app: Any, layer: str, *, disabled: frozenset[str] = frozenset()) -> None:
    """Fail closed on missing, unexpected or duplicated exact HTTP templates.

    Mounts (including the separately authenticated remote MCP transport) and
    middleware are not method/path routes and are outside this check.
    """
    owners = expected_route_owners(layer, disabled=disabled)
    expected = Counter(app.state.gateway_framework_routes)
    if set(expected) & owners.keys():
        raise ValueError("Gateway product route collides with framework route")
    expected.update(owners.keys())
    actual = _route_counts(app.routes)
    if actual != expected:
        missing = sorted((expected - actual).elements())
        extra = sorted((actual - expected).elements())
        raise ValueError(f"Gateway {layer} route inventory mismatch: missing={missing}, extra={extra}")
    app.state.gateway_route_owners = owners
