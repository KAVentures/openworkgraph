from __future__ import annotations

import os
from typing import Any

from shared.recording_limits import OPEN as OPEN_RECORDING_LIMITS
from shared.recording_limits import valid as valid_recording_limit

DEFAULT_ORGANIZATION_POLICY: dict[str, Any] = {
    # Explicit rollout after device compatibility review. Legacy ingestion
    # remains unchanged until the organization opts into server enforcement.
    "enforce_upload_ceiling": False,
    "aggregate_min_contributors": 3,
    "share_excluded": False,
    "share_window_titles": True,
    "share_metadata": True,
    "allowed_event_types": [],
    "strip_metadata_keys": [],
    # Require Redacted AI context (MCP) on every enrolled device.
    "force_redacted_ai_context": False,
    # Structural agent evidence is shared only when BOTH this organization
    # ceiling and the endpoint-local opt-in allow it. Off by default.
    "allow_agent_events": False,
    # Visible agent session messages are a separate, higher-sensitivity channel.
    # They remain disabled unless both endpoint and organization opt in.
    "allow_agent_session_messages": False,
    # What enrolled computers may record. These only take away: none can turn recording on.
    **OPEN_RECORDING_LIMITS,
}

# One choice in the admin console, built around the data-protection principles European workplaces have to follow:
# collect little, keep it briefly, and do not show it to managers per person. It does not make a deployment lawful.
PRIVACY_FIRST: dict[str, Any] = {
    "recording_max_level": "standard",
    "recording_block_screens": True,
    "recording_block_sound": True,
    "recording_max_days": 7,
    "share_excluded": False,
    "share_window_titles": False,
    "allow_agent_session_messages": False,
    "force_redacted_ai_context": True,
    "aggregate_min_contributors": 5,
}

FORBIDDEN_CONTENT_KEYS = {
    "typed_text",
    "typed_value",
    "typed_values",
    "input_value",
    "field_value",
    "password",
    "password_value",
    "clipboard_text",
    "clipboard_content",
    "clipboard_contents",
    "key_identity",
    "key_identities",
}

FORBIDDEN_TRUE_FLAGS = {
    "typed_text_captured",
    "typed_values_captured",
    "clipboard_content_captured",
    "clipboard_contents_captured",
    "key_identity_captured",
    "key_identities_captured",
    "screenshot_bytes_captured",
}


def normalize_policy(value: dict[str, Any] | None) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    result = dict(DEFAULT_ORGANIZATION_POLICY)
    if source.get("enforce_upload_ceiling") is True:
        # A string such as "false" must never broaden a strict policy.
        for key, default in DEFAULT_ORGANIZATION_POLICY.items():
            if key not in source:
                continue
            value = source[key]
            if type(default) is bool and type(value) is not bool:
                raise ValueError("strict policy boolean must be a boolean")
            if isinstance(default, list) and (not isinstance(value, list)
                    or any(type(item) is not str or not item.strip() for item in value)):
                raise ValueError("strict policy list must contain nonempty strings")
    for key in (
        "share_excluded",
        "share_window_titles",
        "share_metadata",
        "force_redacted_ai_context",
        "allow_agent_events",
        "allow_agent_session_messages",
    ):
        if key in source:
            result[key] = bool(source[key])
    if "enforce_upload_ceiling" in source:
        if type(source["enforce_upload_ceiling"]) is not bool:
            raise ValueError("enforce_upload_ceiling must be a boolean")
        result["enforce_upload_ceiling"] = source["enforce_upload_ceiling"]
    if "aggregate_min_contributors" in source:
        floor = source["aggregate_min_contributors"]
        if type(floor) is not int or not 3 <= floor <= 1000:
            raise ValueError("aggregate_min_contributors must be an integer from 3 to 1000")
        result["aggregate_min_contributors"] = floor
    for key in OPEN_RECORDING_LIMITS:
        if key in source:
            if not valid_recording_limit(key, source[key]):
                raise ValueError(f"{key} is not valid")
            result[key] = source[key]
    for key in ("allowed_event_types", "strip_metadata_keys"):
        raw = source.get(key)
        if isinstance(raw, list):
            result[key] = sorted({str(x).strip() for x in raw if str(x).strip()})
    return result


def _privacy_contract_violation(value: Any, path: str = "$") -> str | None:
    if isinstance(value, dict):
        privacy = value.get("privacy")
        if isinstance(privacy, dict):
            for key in ("typed_values", "clipboard_contents", "key_identities"):
                if privacy.get(key) is True:
                    return f"{path}.privacy.{key} contradicts the OpenWorkGraph privacy contract"
        for key, child in value.items():
            lowered = str(key).lower()
            if lowered in FORBIDDEN_CONTENT_KEYS and child not in (None, "", False, [], {}):
                return f"{path}.{key} contains content OpenWorkGraph must not ingest"
            if lowered in FORBIDDEN_TRUE_FLAGS and child is True:
                return f"{path}.{key}=true contradicts the OpenWorkGraph privacy contract"
            found = _privacy_contract_violation(child, f"{path}.{key}")
            if found:
                return found
    elif isinstance(value, list):
        for i, child in enumerate(value):
            found = _privacy_contract_violation(child, f"{path}[{i}]")
            if found:
                return found
    return None


def privacy_contract_violation(event: dict[str, Any]) -> str | None:
    if event.get("screenshot_bytes") not in (None, "", False, b""):
        return "$.screenshot_bytes is not accepted by the Gateway"
    return _privacy_contract_violation(event)


# Fixed provenance envelope only; never preserve arbitrary fields with this name.
_DEVICE_MARKER = {
    "source": "device_local_projection",
    "device_redaction_version": "device-v1",
    "raw_metadata_preserved": False,
    "preview_text_dropped": True,
}


def _strip_ceiling_keys(value: Any, blocked: set[str]) -> Any:
    if isinstance(value, dict):
        return {key: _strip_ceiling_keys(child, blocked)
                for key, child in value.items() if key.casefold() not in blocked}
    if isinstance(value, list):
        return [_strip_ceiling_keys(child, blocked) for child in value]
    return value


def enforce_structural_upload(event: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    """Enforce an opt-in organization storage ceiling on new structural uploads.

    Reject excluded event categories with a generic error, minimize accepted
    fields. Marker is a compatibility assertion, never device attestation.
    This is not a general redactor and does not rewrite historical rows.
    """
    if policy.get("enforce_upload_ceiling") is not True:
        return event
    metadata = event.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    marker = metadata.get("gateway_sync")
    if not isinstance(marker, dict) or any(
        type(marker.get(key)) is not type(value) or marker.get(key) != value
        for key, value in _DEVICE_MARKER.items()
    ):
        raise ValueError("organization upload ceiling requires current device projection")
    kind = str(event.get("event_type") or "")
    is_agent = (str(event.get("source") or "").casefold() == "agent"
                or kind.casefold().startswith("agent_")
                or str(metadata.get("actor_kind") or "").casefold() == "agent"
                or str(metadata.get("source") or "").casefold() == "agent")
    if (kind.casefold() == "away_span"
            or (is_agent and policy.get("allow_agent_events") is not True)
            or (bool(metadata.get("excluded")) and policy.get("share_excluded") is not True)
            or (policy.get("allowed_event_types") and kind not in policy["allowed_event_types"])):
        raise ValueError("organization upload ceiling excludes event category")

    # The current device projector has a fixed top-level structural contract.
    # Do not keep other top-level fields on the stricter path.
    result = {key: event[key] for key in (
        "event_id", "observed_at", "schema_version", "source", "session_id",
        "event_type", "duration_seconds", "sensor_id", "device_id", "app", "window_title",
    ) if key in event}
    if policy.get("share_window_titles") is not True:
        result["window_title"] = ""
    if policy.get("share_metadata") is not True:
        result["metadata"] = {"gateway_sync": dict(_DEVICE_MARKER)}
    else:
        blocked = {key.casefold() for key in policy.get("strip_metadata_keys", [])}
        safe = _strip_ceiling_keys(metadata, blocked)
        safe["gateway_sync"] = dict(_DEVICE_MARKER)
        result["metadata"] = safe
    return result


def deployment_contributor_floor(default: int = 3) -> int:
    """Read the deployment minimum once during Gateway construction."""
    raw = os.getenv("OWG_GATEWAY_AGGREGATE_MIN_ACTORS", "").strip()
    floor = int(raw) if raw else default
    if floor < 3:
        raise ValueError("OWG_GATEWAY_AGGREGATE_MIN_ACTORS must be at least 3")
    return floor


def aggregate_contributor_floor(db: Any, organization_id: str, requested: int = 3) -> int:
    """Combine the organization and existing report floors without reducing either."""
    floor = db.get_policy(organization_id).get("aggregate_min_contributors", 3)
    if type(floor) is not int or not 3 <= floor <= 1000:
        raise ValueError("invalid organization aggregate disclosure floor")
    return max(3, floor, int(requested))
