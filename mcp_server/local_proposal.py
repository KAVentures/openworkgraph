"""Local MCP proposal boundary: the reviewed bundle is the protected bundle."""
from __future__ import annotations

from typing import Any, Callable

from mcp.server.mcpserver.exceptions import ToolError

from shared import external_ai_proposal
from shared.local_proposal_identity import proposal_evidence_identity
from shared.local_proposal_json import decode_strict_json_object
from shared.local_proposal_limits import ProposalResponseTooLarge
from shared.time_utils import normalize_optional_timestamp

_CHANGED = ("the protected evidence is no longer what the proposal was written from. Either review_parameters were not "
            "all passed back unchanged, or evidence was deleted, expired, revoked or masked since. Prepare again")


class ProposalRefused(ToolError, ValueError):
    """A refusal whose reason the MCP client may read; other exceptions reach it only as "Error executing tool"."""


def refused(exc: Exception) -> ProposalRefused:
    """Name the failed check. Our checks raise plain ValueErrors with fixed texts; other errors may quote evidence."""
    reason = str(exc) if type(exc) in (ValueError, ProposalResponseTooLarge) else ""
    if reason == "Evidence pin mismatch":
        reason += ": " + _CHANGED
    if not 0 < len(reason) <= 400:
        reason = "the evidence could not be checked; prepare again"
    return ProposalRefused("Proposal review refused: " + reason)


MAX_PROPOSAL_BYTES = 1_000_000


def decode_local_proposal(raw: str, pin: str) -> dict[str, Any]:
    """Reject ambiguous JSON and mismatched pins before reading evidence."""
    if len(raw) > MAX_PROPOSAL_BYTES or len(raw.encode("utf-8")) > MAX_PROPOSAL_BYTES:
        raise ValueError("Proposal byte budget exceeded")

    proposal = decode_strict_json_object(raw, max_depth=32, max_nodes=50_000)
    if (not isinstance(pin, str) or not external_ai_proposal.HEX.fullmatch(pin)
            or not isinstance(proposal, dict)
            or set(proposal) != {"format", "evidence_sha256", "sections"}
            or proposal["format"] != external_ai_proposal.FORMAT
            or proposal["evidence_sha256"] != pin
            or not isinstance(proposal["sections"], dict)
            or set(proposal["sections"]) != set(external_ai_proposal.SECTIONS)):
        raise ValueError("Invalid proposal envelope or integrity pin")
    return proposal


def project_local_proposal(
    bundle: dict[str, Any], *, protect: Callable[[Any], dict[str, Any]], detail: str | None,
) -> dict[str, Any]:
    """Return one exact model-visible evidence bundle.

    The canonical occurrence inventory must survive projection unchanged;
    otherwise no citation can be safely translated back to its source.
    A projection may suppress or truncate descriptive evidence text, but
    must never silently change identifiers, coverage or membership flags.
    """
    source_identity = proposal_evidence_identity(bundle)
    visible = protect(bundle)
    if detail:
        visible["detail_level"] = detail
    if proposal_evidence_identity(visible) != source_identity:
        raise ValueError("Proposal citation inventory changed during protection")
    return visible


def validate_local_replay_selection(bundle: dict[str, Any], effective_params: dict[str, Any]) -> None:
    """Refuse a response that does not represent the exact authorized query.

    Execution selection is ordered and deduplicated by the server, then
    bounded by max_runs. Do not accept a missing or substituted run simply
    because the remaining evidence has a valid internal citation inventory.
    """
    provenance = bundle["provenance"]
    selector = bundle["selector"]
    requested = list(dict.fromkeys(
        token.strip().lower()
        for token in effective_params["execution_ids"].split(",")
        if token.strip()
    ))
    expected = requested[:effective_params["max_runs"]]
    if (not expected
            or provenance["selected_execution_ids"] != expected
            or selector["selection_mode"] != "explicit_executions"
            or selector["execution_ids"] != expected
            or selector["selected_execution_count"] != len(expected)):
        raise ValueError("Proposal source does not match the selected executions")
    window = provenance["requested_window"]
    if any(normalize_optional_timestamp(window.get(key)) != normalize_optional_timestamp(effective_params.get(key))
           for key in ("since", "until")):
        raise ValueError("Proposal source does not match the authorized evidence window")
    if type(provenance["source_event_limit"]) is not int or provenance["source_event_limit"] != effective_params["source_event_limit"]:
        raise ValueError("Proposal source does not match the requested source budget")
    if "stored_through" in effective_params and provenance.get("stored_through") != effective_params["stored_through"]:
        raise ValueError("Proposal source does not end at the prepared evidence row")
    if [run["execution_id"] for run in bundle["canonical_evidence"]] != expected:
        raise ValueError("Proposal source does not match the ordered canonical executions")
    if any(len(run["events"]) > effective_params["max_events_per_run"]
           for run in bundle["canonical_evidence"]):
        raise ValueError("Proposal source exceeds the requested excerpt budget")


def local_replay_parameters(bundle: dict[str, Any], effective_params: dict[str, Any]) -> dict[str, Any]:
    """Trusted, minimal replay descriptor; caller text is not copied through."""
    return {
        "execution_ids": ",".join(bundle["provenance"]["selected_execution_ids"]),
        "since": normalize_optional_timestamp(effective_params.get("since")),
        "until": normalize_optional_timestamp(effective_params.get("until")),
        "source_event_limit": effective_params["source_event_limit"],
        "max_runs": effective_params["max_runs"],
        "max_events_per_run": effective_params["max_events_per_run"],
        **({"stored_through": effective_params["stored_through"]} if "stored_through" in effective_params else {}),
    }
