from __future__ import annotations

"""Derived workflow navigation over privacy-hardened Gateway evidence.

The local and Gateway paths intentionally reuse the same deterministic workflow
projection. Gateway data is only the subset the endpoint already opted to sync;
canonical local evidence remains authoritative when richer local evidence exists.
"""

from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any

from shared.core.browser_privacy import reharden_synced_browser_event
from shared.evidence import rich_evidence_row
from shared.time_utils import normalize_query_bound, normalize_timestamp

from server.repeated_passages import MEANING, repeated_passages
from server.workflow_evidence import (
    WorkflowEvidenceError,
    LOW_SPECIFICITY_QUALITY_FLOOR,
    build_workflow_evidence,
    list_workflow_evidence_candidates,
)
from .db import PROPOSAL_SOURCE_BYTE_LIMIT, ProposalSourceBudgetExceeded
from .lifecycle import effective_since
from .query import workflow_trace


def stable_proposal_window(
    db: Any, *, organization_id: str, actor_id: str | None,
    since: str | None, until: str | None, retention: dict[str, Any],
) -> tuple[str | None, str]:
    """Resolve explicit replay bounds without widening the authorized scope."""
    cutoff = retention.get("cutoff")
    pin_start = bool(cutoff and (since is None or
                     normalize_timestamp(since) < normalize_timestamp(cutoff)))
    if not pin_start and until is not None:
        return since, until
    page = workflow_trace(db, organization_id=organization_id, actor_id=actor_id,
                          since=since, until=until, limit=1)
    if pin_start:
        rows = page.get("rows") or []
        if not rows or not rows[0].get("observed_at"):
            raise WorkflowEvidenceError("no retained evidence to freeze; narrow or refresh selection")
        since = normalize_timestamp(rows[0]["observed_at"])
    if until is None:
        until = page.get("snapshot_until")
        if not until:
            raise WorkflowEvidenceError("evidence snapshot unavailable; prepare again")
        until = normalize_timestamp(until)
    if since is not None and normalize_timestamp(since) >= normalize_timestamp(until):
        raise WorkflowEvidenceError("cannot establish nonempty fixed evidence window")
    return since, until


def fixed_proposal_window_metadata(
    bundle: dict[str, Any], original: dict[str, str | None],
    since: str | None, until: str | None,
) -> dict[str, Any]:
    """Describe the pinned interval; refuse if retention overtook it."""
    coverage = bundle["provenance"]["gateway_source_coverage"]
    if since is not None and coverage.get("effective_since") != normalize_timestamp(since):
        raise WorkflowEvidenceError("fixed evidence window is no longer retained; prepare again")
    return {
        "original_requested_window": original,
        "effective_requested_window": {"since": since, "until": until},
        "lower_bound_may_exclude_later_backfill": since != original["since"],
        "later_events_outside_fixed_window_excluded": until != original["until"],
        "database_snapshot_or_authorization_lock": False,
        "interpretation": "Replays the explicit time window, not a frozen database. "
                          "Late arrivals inside it can invalidate the pin. "
                          "Reprepare when earlier or later evidence is needed.",
    }


def load_proposal_source_window(
    db: Any,
    *,
    organization_id: str,
    actor_id: str | None,
    since: str | None,
    until: str | None,
    limit: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """One bounded, scoped SELECT; no cursor-page mixing during ingestion.

    The query's statement snapshot is not a transaction spanning authentication,
    retention, derivation and response delivery. Those remain independently
    checked by the proposal route. Only privacy-hardened, projected evidence
    contributes to the source fingerprint; no additional payload is returned.
    """
    bounded = max(1, min(int(limit), 100_000))
    requested_since = normalize_query_bound(since)
    requested_until = normalize_query_bound(until, end=True)
    snapshot_until = requested_until or normalize_timestamp(datetime.now(timezone.utc).isoformat())
    floor = effective_since(db, organization_id, requested_since)
    try:
        candidates = db.trace_rows(
            organization_id=organization_id, actor_id=actor_id,
            since=floor, until=snapshot_until, limit=bounded + 1,
            single_statement_source=True,
        )
    except ProposalSourceBudgetExceeded as exc:
        raise WorkflowEvidenceError(str(exc)) from exc
    has_more = len(candidates) > bounded
    if has_more:
        candidates.pop()
    # Convert in place, releasing each storage row after projection. This
    # avoids keeping two complete bounded row lists live during derivation.
    fingerprint = sha256(b"openworkgraph.proposal-source.v1\n")
    projected_bytes = 0
    for index, row in enumerate(candidates):
        try:
            # The asynchronous migration may not yet have reached this legacy
            # row. Apply the same current masking to the read copy, then
            # derive convenience fields from the masked metadata, never the
            # stale values. The stored row remains unchanged by this read.
            try:
                metadata = json.loads(row.get("metadata_json") or "{}")
            except (ValueError, TypeError):
                metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            hardened = reharden_synced_browser_event({**row, "metadata": metadata})
            visible = rich_evidence_row(hardened, include_identity=True)
            candidates[index] = visible
            encoded = json.dumps(visible, sort_keys=True, ensure_ascii=True,
                                 separators=(",", ":"), allow_nan=False).encode("ascii")
            projected_bytes += len(encoded) + 1
            if projected_bytes > PROPOSAL_SOURCE_BYTE_LIMIT:
                raise ProposalSourceBudgetExceeded("proposal projection byte budget exceeded; narrow the evidence window or source_event_limit")
            fingerprint.update(encoded)
        except ProposalSourceBudgetExceeded as exc:
            raise WorkflowEvidenceError(str(exc)) from exc
        except (ValueError, TypeError, RecursionError, OverflowError) as exc:
            raise WorkflowEvidenceError("proposal source contains noncanonical evidence") from exc
        fingerprint.update(b"\n")
    coverage = {
        "source_event_rows_considered": len(candidates),
        "source_event_limit": bounded,
        "source_limit_reached": has_more,
        "selection_order": "oldest_first",
        "evidence_selection": "all_evidence",
        "ordinary_work_events_intentionally_excluded": False,
        "earlier_events_omitted_by_limit": False,
        "later_events_omitted_by_limit": has_more,
        "first_considered_at": candidates[0].get("observed_at") if candidates else None,
        "last_considered_at": candidates[-1].get("observed_at") if candidates else None,
        "snapshot_until": snapshot_until,
        "effective_since": floor,
        "rows_omitted_after_retention_floor_change": 0,
        "complete_work_history": False,
        "run_boundaries_may_be_incomplete": bool(has_more or since or until or floor),
        "run_boundaries_verified": False,
        "source_read_consistency": "single_database_statement",
        "considered_source_sha256": fingerprint.hexdigest(),
        "source_fingerprint_scope": "ordered_privacy_hardened_considered_rows_only",
    }
    return candidates, coverage


def load_gateway_evidence_window(
    db: Any,
    *,
    organization_id: str,
    actor_id: str | None,
    since: str | None,
    until: str | None,
    limit: int,
    recent_first: bool = False,
    agent_only: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Bounded chronological evidence and honest coverage of the selected slice.

    Recent-first selection is useful for resuming recent agent work. Return
    chronological rows for downstream derivation in both modes. Keep oldest-
    first selection for existing workflow discovery/ID compatibility.
    """
    bounded = max(1, min(int(limit), 100_000))
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    snapshot_until = None
    effective_floor = None
    floor_tightened = False
    has_more = False
    while len(rows) < bounded:
        page = workflow_trace(
            db,
            organization_id=organization_id,
            actor_id=actor_id,
            since=effective_floor or since,
            until=until,
            cursor=cursor,
            limit=min(500, bounded - len(rows)),
            **({"descending": True} if recent_first else {}),
            **({"agent_only": True} if agent_only else {}),
        )
        page_rows = [item for item in page.get("rows", []) if isinstance(item, dict)]
        page_floor = page.get("effective_since")
        if page_floor:
            page_floor = normalize_timestamp(page_floor)
            if effective_floor is None or page_floor > effective_floor:
                floor_tightened |= bool(rows)
                effective_floor = page_floor
        rows.extend(page_rows)
        snapshot_until = page.get("snapshot_until")
        has_more = bool(page.get("has_more"))
        following = str(page.get("next_cursor") or "") or None
        if not has_more:
            break
        if not page_rows or not following or following == cursor:
            raise RuntimeError("Gateway evidence pagination did not advance")
        cursor = following
    # Retention is rechecked on each page. Never return an accumulated
    # prefix that a later page established is outside the permitted window.
    omitted_after_floor_change = 0
    if floor_tightened and effective_floor:
        before = len(rows)
        rows = [row for row in rows if normalize_timestamp(row["observed_at"]) >= effective_floor]
        omitted_after_floor_change = before - len(rows)
    if recent_first:
        rows.reverse()
    coverage = {
        "source_event_rows_considered": len(rows),
        "source_event_limit": bounded,
        "source_limit_reached": has_more,
        "selection_order": "newest_first" if recent_first else "oldest_first",
        "evidence_selection": "agent_lifecycle_and_browser_references" if agent_only else "all_evidence",
        "ordinary_work_events_intentionally_excluded": agent_only,
        "earlier_events_omitted_by_limit": bool(has_more and recent_first),
        "later_events_omitted_by_limit": bool(has_more and not recent_first),
        "first_considered_at": rows[0].get("observed_at") if rows else None,
        "last_considered_at": rows[-1].get("observed_at") if rows else None,
        "snapshot_until": snapshot_until,
        "effective_since": effective_floor,
        "rows_omitted_after_retention_floor_change": omitted_after_floor_change,
        "complete_work_history": False,
        "run_boundaries_may_be_incomplete": bool(has_more or since or until or effective_floor),
        "run_boundaries_verified": False,
    }
    return rows, coverage


def load_gateway_evidence(
    db: Any,
    *,
    organization_id: str,
    actor_id: str | None,
    since: str | None,
    until: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    # Preserve the established list-returning API and selection order.
    return load_gateway_evidence_window(
        db, organization_id=organization_id, actor_id=actor_id,
        since=since, until=until, limit=limit,
    )[0]


def repeated_workflows(
    db: Any,
    *,
    organization_id: str,
    actor_id: str | None,
    since: str | None = None,
    until: str | None = None,
    source_event_limit: int = 25_000,
    min_runs: int = 2,
    limit: int = 20,
    include_low_specificity: bool = True,
) -> dict[str, Any]:
    raw, coverage = load_gateway_evidence_window(
        db,
        organization_id=organization_id,
        actor_id=actor_id,
        since=since,
        until=until,
        limit=source_event_limit,
    )
    result = list_workflow_evidence_candidates(
        since=since,
        until=until,
        source_event_limit=source_event_limit,
        min_runs=min_runs,
        limit=limit,
        min_cluster_quality=0.0 if include_low_specificity else LOW_SPECIFICITY_QUALITY_FLOOR,
        require_multi_surface=True,
        require_nonzero_duration=True,
        # Preserve cross-app sequences: host changes do not prove task changes.
        partition_host_switches=False,
        partition_idle_gaps=True,
        rank_by_quality=True,
        _raw_events=raw,
    )
    passages = repeated_passages(raw)
    if passages:
        result.update(repeated_passages=passages, repeated_passages_meaning=MEANING)
    result["gateway_source_coverage"] = coverage
    result["source_limit_reached"] = coverage["source_limit_reached"]
    result["gateway_projection"] = True
    result["source"] = "gateway_synced_privacy_hardened_evidence"
    result["local_evidence_may_be_richer"] = True
    return result


def workflow_evidence(
    db: Any,
    *,
    organization_id: str,
    actor_id: str | None,
    family_key: str = "",
    execution_ids: str = "",
    since: str | None = None,
    until: str | None = None,
    source_event_limit: int = 25_000,
    max_runs: int = 12,
    max_events_per_run: int = 100,
    consistent_proposal_source: bool = False,
    omit_derived_indexes: bool = False,
    exclude_execution_ids: str = "",
) -> dict[str, Any]:
    loader = load_proposal_source_window if consistent_proposal_source else load_gateway_evidence_window
    raw, coverage = loader(
        db,
        organization_id=organization_id,
        actor_id=actor_id,
        since=since,
        until=until,
        limit=source_event_limit,
    )
    def _build(*, mode: str) -> dict[str, Any]:
        return build_workflow_evidence(
            family_key=family_key,
            execution_ids=execution_ids,
            since=since,
            until=until,
            source_event_limit=source_event_limit,
            max_runs=max_runs,
            max_events_per_run=max_events_per_run,
            include_canonical_evidence=True,
            partition_host_switches=mode == "host",
            partition_idle_gaps=mode == "idle",
            omit_derived_indexes=omit_derived_indexes,
            exclude_execution_ids=exclude_execution_ids,
            _raw_events=raw,
        )

    # New discovery issues idle-partitioned IDs. Preserve older host-partition
    # and original unsplit IDs so stored references do not silently disappear.
    # All three modes operate on identical actor-scoped, bounded evidence.
    partition_mode = "idle"
    for candidate_mode in ("idle", "host", "unsplit"):
        try:
            result = _build(mode=candidate_mode)
            partition_mode = candidate_mode
            break
        except WorkflowEvidenceError as exc:
            recoverable = (
                (execution_ids or family_key) and
                ("unavailable in this bounded" in str(exc)
                 or "workflow family was not found" in str(exc))
            )
            if not recoverable or candidate_mode == "unsplit":
                raise
    legacy_reference_used = partition_mode == "unsplit"
    provenance = result.get("provenance") if isinstance(result.get("provenance"), dict) else {}
    provenance["source"] = "gateway_synced_privacy_hardened_evidence"
    provenance["canonical_local_store_may_be_richer"] = True
    provenance["legacy_unsplit_execution_reference_used"] = legacy_reference_used
    provenance["legacy_host_partition_reference_used"] = partition_mode == "host"
    provenance["execution_partition_mode"] = partition_mode
    provenance["gateway_source_coverage"] = coverage
    provenance["source_limit_reached"] = coverage["source_limit_reached"]
    result["provenance"] = provenance
    result["gateway_projection"] = True
    return result


def proposal_pin_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    """Return the shared normalized export that proposal review hashes."""
    from shared.external_ai_proposal import normalize_evidence_pin_bundle

    return normalize_evidence_pin_bundle(bundle)


__all__ = [
    "WorkflowEvidenceError",
    "load_gateway_evidence",
    "load_gateway_evidence_window",
    "repeated_workflows",
    "workflow_evidence",
]
