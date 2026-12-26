from __future__ import annotations

from typing import Any

from shared.core.private_browsing import browser_or_explicit_exclusion_reason, excluded_evidence_record
from shared.recording_limits import OPEN as OPEN_RECORDING_LIMITS
from shared.recording_limits import normalize as normalize_recording_limits
from shared.recording_limits import strictest
from shared.core.sensitive_identifiers import sanitize_event_identifiers

DEFAULT_LOCAL_POLICY: dict[str, Any] = {
    "share_excluded": False,
    "share_window_titles": True,
    "share_metadata": True,
    "allow_agent_events": False,
    "allow_agent_session_messages": False,
    "allowed_event_types": [],
    "strip_metadata_keys": [],
    # Organization can require that AI context (MCP) is always Redacted.
    "force_redacted_ai_context": False,
    # What the organization lets this computer record. They only take away.
    **OPEN_RECORDING_LIMITS,
}


def normalize_policy(value: dict[str, Any] | None) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    result = dict(DEFAULT_LOCAL_POLICY)
    for key in ("share_excluded", "share_window_titles", "share_metadata", "allow_agent_events", "allow_agent_session_messages", "force_redacted_ai_context"):
        if key in source:
            result[key] = bool(source[key])
    for key in ("allowed_event_types", "strip_metadata_keys"):
        raw = source.get(key)
        if isinstance(raw, list):
            result[key] = sorted({str(x).strip() for x in raw if str(x).strip()})
    result.update(normalize_recording_limits(source))
    return result


def _restrict_allowlist(local: list[str], remote: list[str]) -> tuple[list[str], bool]:
    """Return the narrowest allowlist and whether it explicitly denies all.

    Existing configuration semantics are preserved: an empty allowlist on either
    side means that side is unrestricted. The only ambiguous case was two
    non-empty, disjoint allowlists: their empty intersection must mean *share
    nothing*, not unrestricted. ``deny_all`` carries that internal result without
    changing the public config format.
    """
    a = {str(x) for x in local if str(x)}
    b = {str(x) for x in remote if str(x)}
    if a and b:
        intersection = sorted(a & b)
        return intersection, not bool(intersection)
    return sorted(a or b), False


def _effective_sensitive_channel(local_policy: dict[str, Any] | None, organization_policy: dict[str, Any] | None, key: str) -> bool:
    local_source = local_policy if isinstance(local_policy, dict) else {}
    remote_source = organization_policy if isinstance(organization_policy, dict) else {}
    return bool(local_source.get(key, False)) and bool(remote_source.get(key, True))


def _effective_agent_sharing(
    local_policy: dict[str, Any] | None,
    organization_policy: dict[str, Any] | None,
) -> bool:
    """Return the restrictive effective agent-sharing choice.

    Agent evidence requires an explicit endpoint-local opt-in. A missing local key
    therefore fails closed. The organization side is a narrowing layer: a missing
    organization key means that the organization imposes no additional restriction,
    while an explicit organization False still disables sharing. This preserves the
    rule that a remote organization can never broaden the endpoint's local choice.
    """
    local_source = local_policy if isinstance(local_policy, dict) else {}
    remote_source = organization_policy if isinstance(organization_policy, dict) else {}
    local_allows = bool(local_source.get("allow_agent_events", False))
    remote_allows = bool(remote_source.get("allow_agent_events", True))
    return local_allows and remote_allows


def merge_policies(local_policy: dict[str, Any] | None, organization_policy: dict[str, Any] | None) -> dict[str, Any]:
    """Combine policies so a remote organization can never broaden the local floor."""
    local = normalize_policy(local_policy)
    remote = normalize_policy(organization_policy)
    allowed_event_types, deny_all_event_types = _restrict_allowlist(
        local["allowed_event_types"], remote["allowed_event_types"]
    )
    return {
        "share_excluded": bool(local["share_excluded"] and remote["share_excluded"]),
        "share_window_titles": bool(local["share_window_titles"] and remote["share_window_titles"]),
        "share_metadata": bool(local["share_metadata"] and remote["share_metadata"]),
        "allow_agent_events": _effective_agent_sharing(local_policy, organization_policy),
        "allow_agent_session_messages": _effective_sensitive_channel(local_policy, organization_policy, "allow_agent_session_messages"),
        "allowed_event_types": allowed_event_types,
        "_deny_all_event_types": deny_all_event_types,
        "strip_metadata_keys": sorted(set(local["strip_metadata_keys"]) | set(remote["strip_metadata_keys"])),
        # Restrictive direction: either side can force Redacted AI context.
        "force_redacted_ai_context": bool(local["force_redacted_ai_context"] or remote["force_redacted_ai_context"]),
        **strictest(normalize_recording_limits(local), normalize_recording_limits(remote)),
    }


def _strip_keys(value: Any, blocked: set[str]) -> Any:
    if isinstance(value, dict):
        return {str(k): _strip_keys(v, blocked) for k, v in value.items() if str(k).casefold() not in blocked}
    if isinstance(value, list):
        return [_strip_keys(x, blocked) for x in value]
    return value


# Evidence that stays on the employee's computer whatever the organization policy
# says. Away spans record when someone stepped away; sharing them would turn
# OpenWorkGraph into presence monitoring.
LOCAL_ONLY_EVENT_TYPES = frozenset({"away_span"})


def prepare_event_for_gateway(event: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any] | None:
    # Decide on the original evidence before policy stripping can erase a
    # private title or personal-chat hostname. Sharing excluded activity only
    # permits its structural envelope, never the underlying private content.
    reason = browser_or_explicit_exclusion_reason(event)
    if reason is not None:
        event = excluded_evidence_record(event, reason=reason)
    metadata = event.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    if str(event.get("event_type") or "").casefold() in LOCAL_ONLY_EVENT_TYPES:
        return None
    is_agent = (str(event.get("source") or "").casefold() == "agent"
                or str(event.get("event_type") or "").casefold().startswith("agent_")
                or str(metadata.get("actor_kind") or "").casefold() == "agent"
                or str(metadata.get("source") or "").casefold() == "agent")
    if is_agent and policy.get("allow_agent_events") is not True:
        return None
    if (event.get("app") == "Excluded" or bool(metadata.get("excluded"))) and not policy.get("share_excluded", False):
        return None
    if policy.get("_deny_all_event_types", False):
        return None
    allowed = {str(x) for x in policy.get("allowed_event_types") or []}
    if allowed and str(event.get("event_type") or "") not in allowed:
        return None

    # Sanitize before adding synchronization provenance and applying the final
    # metadata restriction. The sanitizer may re-project an excluded event;
    # doing it last would drop the receipt or restore exclusion metadata when
    # the caller explicitly disabled metadata sharing.
    result = sanitize_event_identifiers(event)
    result.pop("screenshot_path", None)
    metadata = result.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    if not policy.get("share_window_titles", True):
        result["window_title"] = ""
    if not policy.get("share_metadata", True):
        result["metadata"] = {"gateway_sync": {"source": "local_privacy_hardened_store", "raw_metadata_preserved": False}}
    else:
        blocked = {str(x).casefold() for x in policy.get("strip_metadata_keys") or []}
        safe_metadata = _strip_keys(metadata, blocked)
        if not isinstance(safe_metadata, dict):
            safe_metadata = {}
        safe_metadata["gateway_sync"] = {
            "source": "local_privacy_hardened_store",
            "raw_metadata_preserved": reason is None and not bool(blocked),
        }
        result["metadata"] = safe_metadata

    return result
