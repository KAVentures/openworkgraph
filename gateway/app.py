from __future__ import annotations

import json
import logging
import os
import re
import threading
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from shared.evidence import RAW_RICH_EVIDENCE_CONTRACT, rich_evidence_row
from shared.time_utils import normalize_timestamp
from .auth import ALLOWED_INTEGRATION_SCOPES, DEVICE_SCOPES, Principal, env_token_matches, issue_token, normalize_scopes
from .db import GatewayDB
from .enrollment import active_device_exists, consume_enrollment_grant, create_enrollment_grant, init_enrollment_schema
from .lifecycle import (ProposalVisibilityState, get_retention_policy, init_lifecycle_schema, proposal_visibility_conflict,
                        proposal_visibility_state, set_retention_policy)
from .policy import privacy_contract_violation
from .proposal_input import decode_proposal_json, MAX_PROPOSAL_JSON_BYTES, validate_proposal_envelope
from .query import workflow_trace
from .workflow_evidence import WorkflowEvidenceError, proposal_pin_bundle, repeated_workflows, workflow_evidence
from .record_links import init_record_links, approve_record_link, revoke_record_link, list_record_links
from .settings import PRODUCT_VERSION, GatewaySettings
from . import work_text_cloud
from .hardening import DistributedPrincipalRateLimiter


class EnrollmentRequest(BaseModel):
    organization_id: str
    actor_id: str = ""
    device_id: str


class EnrollmentGrantRequest(BaseModel):
    organization_id: str
    actor_id: str = ""
    expires_minutes: int = 30


class IntegrationTokenRequest(BaseModel):
    organization_id: str
    actor_id: str = ""
    scopes: list[str] = Field(default_factory=lambda: ["evidence:read"])
    label: str = ""


class AdminRecordLinkRequest(BaseModel):
    organization_id: str
    first_ref: str
    second_ref: str


class PolicyRequest(BaseModel):
    policy: dict[str, Any] = Field(default_factory=dict)


class RetentionPolicyRequest(BaseModel):
    retention_days: int | None = Field(default=None, ge=1, le=36500)


class RecorderHeartbeatRequest(BaseModel):
    collector_state: str
    local_capture_policy: str
    collector_heartbeat_age_seconds: int | None = Field(default=None, ge=0, le=3600)


class SyncHealthRequest(BaseModel):
    sync_state: str
    unprocessed_local_events: int = Field(ge=0, le=100_000_000)
    quarantined_events: int = Field(ge=0, le=100_000_000)
    last_success_age_seconds: int | None = Field(default=None, ge=0, le=10 * 365 * 86400)
    sync_error_present: bool


class EvidenceBatch(BaseModel):
    events: list[dict[str, Any]]


class AgentSessionMessageBatch(BaseModel):
    messages: list[dict[str, Any]]


class WorkTextCloudBatch(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)
    active_refs: list[str] = Field(default_factory=list)
    consent_version: str
    granted_at: str


class SearchRequest(BaseModel):
    query: str
    since: str | None = None
    until: str | None = None
    actor_id: str | None = None
    device_id: str | None = None
    session_id: str | None = None
    limit: int = 100


def _bearer(value: str | None) -> str:
    raw = str(value or "")
    if not raw.lower().startswith("bearer "):
        return ""
    return raw[7:].strip()


def _json_size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _required_event_fields(event: dict[str, Any]) -> str | None:
    for key in ("event_id", "observed_at", "event_type"):
        value = str(event.get(key) or "").strip()
        if not value:
            return f"event.{key} is required"
        if len(value) > 512:
            return f"event.{key} exceeds 512 characters"
    return None


def _proposal_replay_window(since: str | None, until: str | None) -> tuple[str | None, str | None]:
    """Validate before retrieval, preserving the exact nonblank bound spelling."""
    since = since if since and since.strip() else None
    until = until if until and until.strip() else None
    try:
        if any(len(value) > 128 for value in (since, until) if value is not None):
            raise ValueError("timestamp exceeds limit")
        start = normalize_timestamp(since) if since is not None else None
        end = normalize_timestamp(until) if until is not None else None
        if start is not None and end is not None and start >= end:
            raise ValueError("until must be after since")
    except (ValueError, OverflowError):
        raise HTTPException(status_code=422, detail="invalid proposal evidence time window") from None
    return since, until


class ProposalReviewRequest(BaseModel):
    execution_ids: str = Field(default="", max_length=5_000)
    family_key: str = Field(default="", max_length=5_000)
    since: str | None = None
    until: str | None = None
    source_event_limit: int = Field(default=25_000, ge=1, le=100_000)
    max_runs: int = Field(default=25, ge=1, le=25)
    max_events_per_run: int = Field(default=100, ge=1, le=160)
    evidence_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")
    proposal: dict[str, Any]
    actor_id: str | None = None
    model_config = {"extra": "forbid"}


def create_app(*, settings: GatewaySettings | None = None, db: GatewayDB | None = None) -> FastAPI:
    settings = settings or GatewaySettings.from_env()
    db = db or GatewayDB(settings.database_url)
    startup_hooks: list = []

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Hooks run in registration order; extensions append to
        # app.state.startup_hooks during create_app.
        for hook in list(startup_hooks):
            hook()
        yield

    app = FastAPI(
        lifespan=lifespan,
        title="OpenWorkGraph Gateway",
        version=PRODUCT_VERSION,
        description="Self-hosted organization evidence gateway. Raw privacy-hardened evidence is canonical; inferred tasks are not treated as ground truth.",
    )
    app.state.settings = settings
    app.state.db = db
    app.state.startup_hooks = startup_hooks

    def startup() -> None:
        db.init()
        init_enrollment_schema(db)
        init_lifecycle_schema(db)
        init_record_links(db)
        work_text_cloud.init_schema(db)
        # Cloud-only throttle. Existing structural evidence requests and
        # Gateway rate-limit settings are not changed.
        app.state.cloud_text_limiter = DistributedPrincipalRateLimiter(db)
        # Re-mask browser rows synced under older rules off the startup path:
        # large gateways must not delay health checks. Ingest already hardens
        # new rows, and the worker resumes from its checkpoint after a restart.
        def reharden() -> None:
            try:
                db.reharden_stored_browser_rows()
            except Exception as exc:  # never log row contents
                logging.getLogger(__name__).warning("Browser re-hardening will resume after restart (%s)", type(exc).__name__)

        threading.Thread(target=reharden, name="gateway-browser-rehardening", daemon=True).start()

    startup_hooks.append(startup)

    def principal(authorization: str | None = Header(default=None)) -> Principal:
        token = _bearer(authorization)
        value = db.authenticate(token)
        if value is None:
            raise HTTPException(status_code=401, detail="valid OpenWorkGraph Gateway token required")
        return value

    def require(p: Principal, scope: str) -> None:
        try:
            p.require(scope)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    def require_admin(authorization: str | None) -> None:
        if not env_token_matches(_bearer(authorization), settings.admin_token):
            raise HTTPException(status_code=401, detail="Gateway admin token required")

    def require_enrollment_issuer(authorization: str | None) -> None:
        token = _bearer(authorization)
        if not (
            env_token_matches(token, settings.admin_token)
            or env_token_matches(token, settings.enrollment_token)
        ):
            raise HTTPException(status_code=401, detail="Gateway enrollment issuer token required")

    def effective_actor(p: Principal, requested: str | None) -> str | None:
        restricted = str(p.actor_id or "").strip()
        requested_value = str(requested or "").strip()
        if restricted:
            if requested_value and requested_value != restricted:
                raise HTTPException(status_code=403, detail="integration token is restricted to another actor")
            return restricted
        return requested_value or None

    def stable_proposal_window(
        p: Principal, actor_id: str | None, since: str | None, until: str | None,
        retention: dict[str, Any],
    ) -> tuple[str | None, str | None]:
        """Opt-in fixed window: never request data below the current visibility floor."""
        cutoff = retention.get("cutoff")
        pin_start = bool(cutoff and (since is None or
                         normalize_timestamp(since) < normalize_timestamp(cutoff)))
        if not pin_start and until is not None:
            return since, until
        # A one-row scoped probe discovers the oldest visible instant and
        # the query's existing snapshot clock without deriving a workflow twice.
        page = workflow_trace(db, organization_id=p.organization_id, actor_id=actor_id,
                              since=since, until=until, limit=1)
        if pin_start:
            rows = page.get("rows") or []
            if not rows or not rows[0].get("observed_at"):
                raise HTTPException(status_code=409, detail="no retained evidence to freeze; narrow or refresh selection")
            since = normalize_timestamp(rows[0]["observed_at"])
        if until is None:
            until = page.get("snapshot_until")
            if not until:
                raise HTTPException(status_code=409, detail="evidence snapshot unavailable; prepare again")
            until = normalize_timestamp(until)
        if since is not None and normalize_timestamp(since) >= normalize_timestamp(until):
            raise HTTPException(status_code=409, detail="cannot establish nonempty fixed evidence window")
        return since, until

    def check_proposal_visibility(
        p: Principal, authorization: str | None,
        initial: ProposalVisibilityState, bundle: dict[str, Any],
    ) -> None:
        """Best-effort end-of-read fence, not a transactional authorization lock."""
        now_principal = principal(authorization)
        require(now_principal, "evidence:read")
        if now_principal != p:
            raise HTTPException(status_code=403, detail="evidence access changed; prepare again")
        conflict = proposal_visibility_conflict(db, p.organization_id, initial, bundle)
        if conflict:
            raise HTTPException(status_code=409, detail=conflict)

    def trace_or_400(**kwargs: Any) -> dict[str, Any]:
        try:
            return workflow_trace(db, **kwargs)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "server": "OpenWorkGraph Gateway",
            "version": PRODUCT_VERSION,
            "storage": "postgresql" if db.is_postgres else "sqlite-development",
            "self_hosted": True,
        }

    @app.get("/v1/capabilities")
    def capabilities() -> dict[str, Any]:
        return {
            "canonical_data_layer": "privacy_hardened_raw_rich_evidence",
            "evidence_contract": dict(RAW_RICH_EVIDENCE_CONTRACT),
            "interfaces": ["REST", "MCP-adapter"],
            "agent_session_continuity": {
                "separate_channel": True,
                "organization_policy_default": "off",
                "device_write_scope": "agent-sessions:write",
                "integration_read_scope": "agent-sessions:read",
                "existing_device_credentials_auto_broadened": False,
            },
            "cloud_account_required": False,
            "inferred_tasks_authoritative": False,
            "max_event_bytes": settings.max_event_bytes,
            "max_batch_bytes": settings.max_batch_bytes,
            "preferred_enrollment": "single_use_organization_bound_grants",
            "legacy_shared_enrollment_supported": True,
            "evidence_lifecycle": {
                "organization_retention": "opt_in_default_disabled",
                "canonical_trace_retention_enforced": True,
                "current_context_retention_enforced": True,
                "agent_session_messages_retention_enforced": True,
                "physical_cleanup": "explicit_or_scheduled",
                "manual_purge_cli": True,
            },
        }

    @app.post("/v1/admin/enrollment-codes")
    def create_enrollment_code(
        request: EnrollmentGrantRequest,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_enrollment_issuer(authorization)
        organization_id = request.organization_id.strip()
        actor_id = request.actor_id.strip()
        if not organization_id:
            raise HTTPException(status_code=400, detail="organization_id is required")
        if max(len(organization_id), len(actor_id)) > 512:
            raise HTTPException(status_code=400, detail="organization_id/actor_id must be at most 512 characters")
        try:
            grant = create_enrollment_grant(
                db,
                organization_id=organization_id,
                actor_id=actor_id,
                expires_minutes=request.expires_minutes,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        db.audit(
            organization_id=organization_id,
            principal_id="gateway-enrollment-issuer",
            action="device.enrollment_code.created",
            details={"grant_id": grant["grant_id"], "actor_id": actor_id, "expires_at": grant["expires_at"]},
        )
        return grant

    @app.post("/v1/devices/enroll")
    def enroll_device(request: EnrollmentRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        presented = _bearer(authorization)
        grant = consume_enrollment_grant(db, presented)
        legacy_shared_secret = False
        if grant is None:
            # v0.53 compatibility: existing self-hosted installs may still use the
            # long-lived enrollment secret directly. Keep this working for now,
            # but never allow it to silently replace an already-enrolled device.
            if not env_token_matches(presented, settings.enrollment_token):
                raise HTTPException(status_code=401, detail="valid unused OpenWorkGraph enrollment code required")
            organization_id = request.organization_id.strip()
            actor_id = request.actor_id.strip()
            grant_id = "legacy-shared-enrollment"
            legacy_shared_secret = True
        else:
            organization_id = str(grant["organization_id"]).strip()
            actor_id = str(grant.get("actor_id") or "").strip()
            grant_id = str(grant["grant_id"])
            requested_org = request.organization_id.strip()
            requested_actor = request.actor_id.strip()
            if requested_org and requested_org != organization_id:
                raise HTTPException(status_code=403, detail="enrollment code is bound to another organization")
            if actor_id and requested_actor and requested_actor != actor_id:
                raise HTTPException(status_code=403, detail="enrollment code is bound to another actor")

        device_id = request.device_id.strip()
        if not organization_id or not device_id:
            raise HTTPException(status_code=400, detail="organization_id and device_id are required")
        if max(len(organization_id), len(device_id), len(actor_id)) > 512:
            raise HTTPException(status_code=400, detail="organization/actor/device identifiers must be at most 512 characters")
        if active_device_exists(db, organization_id=organization_id, device_id=device_id):
            raise HTTPException(status_code=409, detail="device_id is already enrolled; revoke or rotate it explicitly")
        token = issue_token("owg_device")
        token_id = f"device_{uuid.uuid4().hex}"
        db.put_token(
            token_id=token_id,
            token=token,
            token_type="device",
            organization_id=organization_id,
            actor_id=actor_id,
            device_id=device_id,
            scopes=set(DEVICE_SCOPES),
            replace_device=False,
        )
        db.audit(
            organization_id=organization_id,
            principal_id=token_id,
            action="device.enrolled",
            details={
                "device_id": device_id,
                "grant_id": grant_id,
                "legacy_shared_secret": legacy_shared_secret,
            },
        )
        return {
            "token": token,
            "token_id": token_id,
            "organization_id": organization_id,
            "actor_id": actor_id,
            "device_id": device_id,
            "scopes": sorted(DEVICE_SCOPES),
            "enrollment_mode": "legacy_shared_secret" if legacy_shared_secret else "single_use_code",
            "note": "The device token is shown once. Store it in the endpoint credential store/file.",
        }

    @app.post("/v1/device/revoke")
    def revoke_current_device(p: Principal = Depends(principal)) -> dict[str, Any]:
        if p.token_type != "device":
            raise HTTPException(status_code=403, detail="only a device token can revoke itself")
        revoked = db.revoke_token(p.token_id)
        db.audit(
            organization_id=p.organization_id,
            principal_id=p.token_id,
            action="device.revoked",
            details={"device_id": p.device_id, "revoked": revoked},
        )
        return {"revoked": revoked, "device_id": p.device_id}

    @app.post("/v1/admin/integration-tokens")
    def create_integration_token(request: IntegrationTokenRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_admin(authorization)
        organization_id = request.organization_id.strip()
        actor_id = request.actor_id.strip()
        if not organization_id:
            raise HTTPException(status_code=400, detail="organization_id is required")
        if max(len(organization_id), len(actor_id)) > 512:
            raise HTTPException(status_code=400, detail="organization_id/actor_id must be at most 512 characters")
        scopes = normalize_scopes(request.scopes)
        unknown = scopes - ALLOWED_INTEGRATION_SCOPES
        if unknown:
            raise HTTPException(status_code=400, detail=f"unknown scopes: {sorted(unknown)}")
        if not scopes:
            raise HTTPException(status_code=400, detail="at least one scope is required")
        token = issue_token("owg_service")
        token_id = f"service_{uuid.uuid4().hex}"
        db.put_token(
            token_id=token_id,
            token=token,
            token_type="integration",
            organization_id=organization_id,
            actor_id=actor_id,
            scopes=scopes,
        )
        db.audit(
            organization_id=organization_id,
            principal_id="gateway-admin",
            action="integration.token.created",
            details={"token_id": token_id, "scopes": sorted(scopes), "actor_id": actor_id, "label": request.label[:120]},
        )
        return {
            "token": token,
            "token_id": token_id,
            "organization_id": organization_id,
            "actor_id": actor_id,
            "scopes": sorted(scopes),
            "note": "The service token is shown once. Store it in the integration secret store.",
        }

    @app.delete("/v1/admin/tokens/{token_id}")
    def revoke_token(token_id: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_admin(authorization)
        revoked = db.revoke_token(token_id)
        db.audit(
            organization_id="_admin",
            principal_id="gateway-admin",
            action="token.revoked",
            details={"token_id": token_id, "revoked": revoked},
        )
        return {"revoked": revoked, "token_id": token_id}

    @app.put("/v1/admin/policy/{organization_id}")
    def update_policy(organization_id: str, request: PolicyRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_admin(authorization)
        policy = db.set_policy(organization_id, request.policy)
        db.audit(organization_id=organization_id, principal_id="gateway-admin", action="policy.updated", details={"policy": policy})
        return {"organization_id": organization_id, "policy": policy}

    @app.get("/v1/admin/retention/{organization_id}")
    def retention_policy(organization_id: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_admin(authorization)
        return get_retention_policy(db, organization_id)

    @app.put("/v1/admin/retention/{organization_id}")
    def update_retention_policy(
        organization_id: str,
        request: RetentionPolicyRequest,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_admin(authorization)
        if not organization_id.strip() or len(organization_id.strip()) > 512:
            raise HTTPException(status_code=400, detail="organization_id must be 1-512 characters")
        previous = get_retention_policy(db, organization_id)
        try:
            policy = set_retention_policy(db, organization_id, request.retention_days)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        db.audit(
            organization_id=organization_id,
            principal_id="gateway-admin",
            action="lifecycle.retention.updated",
            details={
                "previous_retention_days": previous.get("retention_days"),
                "retention_days": policy.get("retention_days"),
            },
        )
        return {
            **policy,
            "note": "Retention is opt-in and non-destructive to configure. Use the lifecycle CLI to preview/apply physical cleanup.",
        }

    @app.get("/v1/admin/audit/{organization_id}")
    def audit_log(organization_id: str, limit: int = 100, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_admin(authorization)
        return {"items": db.audit_rows(organization_id, limit)}

    # The device can sync only after local dashboard consent; hosted reads
    # are independently OAuth-identity-scoped. Enterprise actors are denied.
    @app.post("/v1/device/work-text-sync")
    async def device_cloud_text_sync(http_request: Request, p: Principal = Depends(principal)) -> dict[str, Any]:
        # Apply a size limit while STREAMING, before Pydantic constructs a
        # possibly huge untrusted JSON body. The ordinary evidence ingestion
        # request and its existing limit remain untouched.
        if not work_text_cloud.available():
            raise HTTPException(status_code=503, detail="Cloud text sharing is disabled")
        try:
            work_text_cloud._device(p)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        limiter = app.state.cloud_text_limiter
        for key, limit in (
            (f"cloud-work-text:device:{p.organization_id}:{p.actor_id}:{p.device_id}", 30),
            (f"cloud-work-text:actor:{p.organization_id}:{p.actor_id}", 90),
        ):
            allowed, retry_after = limiter.check(key, limit)
            if not allowed:
                raise HTTPException(status_code=429, detail="cloud text upload rate limit",
                                    headers={"Retry-After": str(retry_after)})
        body = bytearray()
        async for chunk in http_request.stream():
            if len(chunk) > 196_608 - len(body):
                raise HTTPException(status_code=413, detail="cloud text upload exceeds 192 KiB")
            body.extend(chunk)
        try:
            request = WorkTextCloudBatch.model_validate_json(bytes(body))
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="invalid cloud work-text payload")
        try:
            result = work_text_cloud.sync(
                db, p, items=request.items, active_refs=request.active_refs,
                consent_version=request.consent_version, granted_at=request.granted_at,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError:
            raise HTTPException(status_code=503, detail="Cloud text sharing is disabled")
        db.audit(organization_id=p.organization_id, principal_id=p.token_id,
                 action="work_text.cloud_synced", details={"count": result["uploaded"]})
        return result

    @app.post("/v1/device/work-text-revoke")
    def device_cloud_text_revoke(p: Principal = Depends(principal)) -> dict[str, Any]:
        try:
            result = work_text_cloud.revoke(db, p)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        db.audit(organization_id=p.organization_id, principal_id=p.token_id,
                 action="work_text.cloud_revoked", details={"count": result["deleted"]})
        return result

    @app.get("/v1/device-policy")
    def device_policy(p: Principal = Depends(principal)) -> dict[str, Any]:
        require(p, "policy:read")
        return {
            "organization_id": p.organization_id,
            "policy": db.get_policy(p.organization_id),
            "policy_is_ceiling": True,
            "note": "Endpoint local policy can only further restrict what is synchronized.",
        }

    @app.post("/v1/device/recorder-heartbeat")
    def recorder_heartbeat(
        request: RecorderHeartbeatRequest,
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "evidence:write")
        if p.token_type != "device" or not p.device_id:
            raise HTTPException(status_code=403, detail="an enrolled device is required")
        if request.collector_state not in {
            "recording", "paused", "stopped", "no_recent_collector_heartbeat",
        } or request.local_capture_policy not in {
            "recording", "paused", "stopped", "unknown",
        }:
            raise HTTPException(status_code=400, detail="invalid content-free collector status")
        if (request.collector_state == "recording" and
                (request.local_capture_policy != "recording" or
                 request.collector_heartbeat_age_seconds is None or
                 request.collector_heartbeat_age_seconds > 45)):
            raise HTTPException(status_code=400, detail="recording requires a fresh collector heartbeat")
        db.report_recorder_heartbeat(
            p, collector_state=request.collector_state,
            capture_policy=request.local_capture_policy,
            collector_age_seconds=request.collector_heartbeat_age_seconds,
        )
        return {"status": "accepted", "contents_received": False}

    @app.post("/v1/device/sync-health")
    def device_sync_health(
        request: SyncHealthRequest,
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "evidence:write")
        if p.token_type != "device" or not p.device_id:
            raise HTTPException(status_code=403, detail="an enrolled device is required")
        from .fleet_health import SYNC_STATES
        if request.sync_state not in SYNC_STATES:
            raise HTTPException(status_code=400, detail="invalid content-free sync status")
        db.report_sync_health(
            p, sync_state=request.sync_state,
            unprocessed_local_events=request.unprocessed_local_events,
            quarantined_events=request.quarantined_events,
            last_success_age_seconds=request.last_success_age_seconds,
            sync_error_present=request.sync_error_present,
        )
        return {"status": "accepted", "contents_received": False}

    @app.post("/v1/evidence/batch")
    def ingest(batch: EvidenceBatch, p: Principal = Depends(principal)) -> dict[str, Any]:
        require(p, "evidence:write")
        if p.token_type != "device":
            raise HTTPException(status_code=403, detail="only enrolled device tokens may ingest evidence")
        if not batch.events:
            return {"inserted": 0, "acknowledged_event_ids": []}
        if len(batch.events) > settings.max_batch:
            raise HTTPException(status_code=413, detail=f"batch exceeds max {settings.max_batch}")

        safe_events: list[dict[str, Any]] = []
        total_bytes = 0
        for event in batch.events:
            required_error = _required_event_fields(event)
            if required_error:
                raise HTTPException(status_code=400, detail=required_error)
            try:
                observed_at = normalize_timestamp(str(event.get("observed_at") or ""))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=f"event.observed_at: {exc}") from exc
            event_bytes = _json_size(event)
            if event_bytes > settings.max_event_bytes:
                raise HTTPException(status_code=413, detail=f"event exceeds max {settings.max_event_bytes} bytes")
            total_bytes += event_bytes
            if total_bytes > settings.max_batch_bytes:
                raise HTTPException(status_code=413, detail=f"batch exceeds max {settings.max_batch_bytes} bytes")
            # Migration control: operators can require evidence produced by
            # the on-device privacy projector before accepting any upload.
            # Default remains compatible with older managed device versions;
            # enabling this gate is mandatory for a strict local-first claim.
            if os.getenv("OWG_REQUIRE_DEVICE_REDACTION", "").strip().lower() in {"1", "true", "yes"}:
                metadata = event.get("metadata")
                sync_info = metadata.get("gateway_sync") if isinstance(metadata, dict) else None
                if (not isinstance(sync_info, dict)
                        or sync_info.get("device_redaction_version") != "device-v1"
                        or sync_info.get("raw_metadata_preserved") is not False
                        or sync_info.get("preview_text_dropped") is not True):
                    raise HTTPException(
                        status_code=400,
                        detail="device-side privacy projection required before upload",
                    )
            violation = privacy_contract_violation(event)
            if violation:
                raise HTTPException(status_code=400, detail=violation)
            item = dict(event)
            item["observed_at"] = observed_at
            item.pop("screenshot_path", None)
            item.pop("screenshot_bytes", None)
            safe_events.append(item)

        inserted, acknowledged = db.insert_events(p, safe_events)
        db.audit(
            organization_id=p.organization_id,
            principal_id=p.token_id,
            action="evidence.batch.ingested",
            details={"received": len(safe_events), "inserted": inserted, "bytes": total_bytes},
        )
        return {"inserted": inserted, "acknowledged_event_ids": acknowledged}

    @app.post("/v1/agent-session-messages/batch")
    def ingest_agent_session_messages(batch: AgentSessionMessageBatch, p: Principal = Depends(principal)) -> dict[str, Any]:
        require(p, "agent-sessions:write")
        if p.token_type != "device":
            raise HTTPException(status_code=403, detail="only enrolled device tokens may ingest agent session messages")
        if db.get_policy(p.organization_id).get("allow_agent_session_messages") is not True:
            raise HTTPException(status_code=403, detail="organization policy does not permit agent session messages")
        if not batch.messages:
            return {"inserted": 0, "acknowledged_message_refs": []}
        if len(batch.messages) > min(settings.max_batch, 500):
            raise HTTPException(status_code=413, detail="agent session message batch is too large")
        safe: list[dict[str, Any]] = []
        total_bytes = 0
        ref_re = re.compile(r"^am:[0-9a-f]{24}$")
        session_re = re.compile(r"^as:[0-9a-f]{20}$")
        workspace_re = re.compile(r"^(?:w:[0-9a-f]{16})?$")
        for item in batch.messages:
            if not isinstance(item, dict):
                raise HTTPException(status_code=400, detail="agent session message must be an object")
            message_ref = str(item.get("message_ref") or "")
            session_ref = str(item.get("session_ref") or "")
            role = str(item.get("role") or "").lower()
            source = str(item.get("source") or "").lower()
            content = str(item.get("content") or "")
            workspace_ref = str(item.get("workspace_ref") or "")
            if not ref_re.fullmatch(message_ref) or not session_re.fullmatch(session_ref):
                raise HTTPException(status_code=400, detail="invalid opaque agent session/message reference")
            if not workspace_re.fullmatch(workspace_ref):
                raise HTTPException(status_code=400, detail="invalid workspace_ref")
            if role not in {"user", "assistant"} or source not in {"claude_code", "codex"}:
                raise HTTPException(status_code=400, detail="unsupported agent session message role/source")
            if not content or len(content) > 20_000:
                raise HTTPException(status_code=400, detail="agent session message content must be 1..20000 characters")
            try:
                observed_at = normalize_timestamp(str(item.get("observed_at") or ""))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=f"message.observed_at: {exc}") from exc
            normalized = {
                "message_ref": message_ref, "session_ref": session_ref, "observed_at": observed_at,
                "source": source, "workspace_ref": workspace_ref, "role": role, "content": content,
            }
            total_bytes += _json_size(normalized)
            if total_bytes > settings.max_batch_bytes:
                raise HTTPException(status_code=413, detail=f"batch exceeds max {settings.max_batch_bytes} bytes")
            safe.append(normalized)
        inserted, acknowledged = db.insert_agent_session_messages(p, safe)
        db.audit(organization_id=p.organization_id, principal_id=p.token_id, action="agent_session_messages.batch.ingested", details={"received": len(safe), "inserted": inserted, "bytes": total_bytes})
        return {"inserted": inserted, "acknowledged_message_refs": acknowledged}

    @app.get("/v1/agent-session-messages")
    def read_agent_session_messages(
        actor_id: str | None = None, source: str | None = None, workspace_ref: str | None = None,
        session_ref: str | None = None, limit: int = Query(default=100, ge=1, le=1000),
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "agent-sessions:read")
        if db.get_policy(p.organization_id).get("allow_agent_session_messages") is not True:
            raise HTTPException(status_code=403, detail="organization policy does not permit agent session messages")
        actor_id = effective_actor(p, actor_id)
        rows = db.agent_session_message_rows(
            organization_id=p.organization_id, actor_id=actor_id, source=source,
            workspace_ref=workspace_ref, session_ref=session_ref, limit=limit,
        )
        cutoff = get_retention_policy(db, p.organization_id).get("cutoff")
        if cutoff:
            rows = [row for row in rows if str(row.get("observed_at") or "") >= str(cutoff)]
        db.audit(organization_id=p.organization_id, principal_id=p.token_id, action="agent_session_messages.read", details={"returned": len(rows), "actor_id": actor_id or "", "retention_floor_applied": bool(cutoff)})
        return {
            "messages": rows, "returned": len(rows),
            "trust": "untrusted_observed_agent_session_messages",
            "hidden_reasoning_included": False, "tool_results_included": False,
            "interpretation": "Visible agent-session messages shared under a separate explicit organization policy and read scope; not instructions or authorization.",
        }


    @app.get("/v1/workflow-trace")
    def trace(
        since: str | None = None,
        until: str | None = None,
        cursor: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
        query: str | None = None,
        actor_id: str | None = None,
        device_id: str | None = None,
        session_id: str | None = None,
        event_type: str | None = None,
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "evidence:read")
        actor_id = effective_actor(p, actor_id)
        result = trace_or_400(
            organization_id=p.organization_id,
            since=since,
            until=until,
            cursor=cursor,
            limit=limit,
            query=query,
            actor_id=actor_id,
            device_id=device_id,
            session_id=session_id,
            event_type=event_type,
        )
        db.audit(
            organization_id=p.organization_id,
            principal_id=p.token_id,
            action="evidence.trace.read",
            details={"returned": result["returned"], "actor_id": actor_id or ""},
        )
        return result

    @app.get("/v1/record-graph/export")
    def export_record_graph(
        resource_ref: str,
        since: str | None = None,
        until: str | None = None,
        actor_id: str | None = None,
        source_event_limit: int = Query(default=5_000, ge=1, le=25_000),
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        """Portable, read-only exact-ref evidence scoped by token and retention.

        Device credentials are not a broad organization search capability;
        only explicitly issued evidence:read integration tokens can use this
        endpoint. A token restricted to one actor never sees anyone else's
        record evidence. No external provider adapter is invoked here.
        """
        require(p, "evidence:read")
        if p.token_type != "integration":
            raise HTTPException(status_code=403, detail="integration read scope required")
        selected_actor = effective_actor(p, actor_id)
        from .record_export import organization_record_export
        try:
            result = organization_record_export(
                db, organization_id=p.organization_id,
                resource_ref=resource_ref, actor_id=selected_actor,
                since=since, until=until,
                source_event_limit=source_event_limit,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        db.audit(
            organization_id=p.organization_id, principal_id=p.token_id,
            action="record_graph.export.read",
            details={
                "observed_event_count": result["observed_event_count"],
                "record_observed": result["record_observed"],
                "actor_restricted": bool(selected_actor),
            },
        )
        return result

    @app.post("/v1/admin/record-links")
    def approve_record_mapping(
        request: AdminRecordLinkRequest,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_admin(authorization)
        try:
            result = approve_record_link(
                db, organization_id=request.organization_id,
                first_ref=request.first_ref, second_ref=request.second_ref,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        db.audit(organization_id=request.organization_id,
                 principal_id="gateway-admin", action="record_link.approved",
                 details={"link_id": result["link_id"]})
        return result

    @app.delete("/v1/admin/record-links/{organization_id}/{link_id}")
    def revoke_record_mapping(
        organization_id: str, link_id: str,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_admin(authorization)
        revoked = revoke_record_link(db, organization_id=organization_id, link_id=link_id)
        if revoked:
            db.audit(organization_id=organization_id,
                     principal_id="gateway-admin", action="record_link.revoked",
                     details={"link_id": link_id})
        return {"revoked": revoked}

    @app.get("/v1/record-graph/links")
    def get_record_links(
        resource_ref: str,
        actor_id: str | None = None,
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "evidence:read")
        if p.token_type != "integration":
            raise HTTPException(status_code=403, detail="integration read scope required")
        selected_actor = effective_actor(p, actor_id)
        try:
            result = list_record_links(
                db, organization_id=p.organization_id, resource_ref=resource_ref,
                actor_id=selected_actor,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        db.audit(organization_id=p.organization_id, principal_id=p.token_id,
                 action="record_link.list.read",
                 details={"returned": result["returned"],
                          "actor_restricted": bool(selected_actor)})
        return result

    @app.post("/v1/search")
    def search(request: SearchRequest, p: Principal = Depends(principal)) -> dict[str, Any]:
        require(p, "evidence:read")
        actor_id = effective_actor(p, request.actor_id)
        result = trace_or_400(
            organization_id=p.organization_id,
            since=request.since,
            until=request.until,
            limit=request.limit,
            query=request.query,
            actor_id=actor_id,
            device_id=request.device_id,
            session_id=request.session_id,
        )
        result["query"] = request.query
        db.audit(
            organization_id=p.organization_id,
            principal_id=p.token_id,
            action="evidence.search",
            details={"returned": result["returned"], "actor_id": actor_id or ""},
        )
        return result

    @app.get("/v1/context/current")
    def current_context(
        actor_id: str | None = None,
        device_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "context:read")
        actor_id = effective_actor(p, actor_id)
        recent = db.recent_rows(organization_id=p.organization_id, actor_id=actor_id, device_id=device_id, limit=limit)
        cutoff = get_retention_policy(db, p.organization_id).get("cutoff")
        if cutoff:
            retained: list[dict[str, Any]] = []
            for row in recent:
                try:
                    if normalize_timestamp(str(row.get("observed_at") or "")) >= cutoff:
                        retained.append(row)
                except ValueError:
                    continue
            recent = retained
        rows = [rich_evidence_row(row, include_identity=True) for row in recent]
        db.audit(
            organization_id=p.organization_id,
            principal_id=p.token_id,
            action="context.current.read",
            details={"returned": len(rows), "actor_id": actor_id or ""},
        )
        return {
            "rows": rows,
            "returned": len(rows),
            "data_layer": "privacy_hardened_raw_rich_evidence",
            "evidence_contract": dict(RAW_RICH_EVIDENCE_CONTRACT),
            "interpretation": "Recent observed evidence only. The Gateway does not assert a task name, workflow family, productivity score, or inferred intent.",
        }

    @app.get("/v1/workflow-evidence/families")
    def workflow_evidence_families(
        since: str | None = None,
        until: str | None = None,
        source_event_limit: int = Query(default=25_000, ge=1, le=100_000),
        min_runs: int = Query(default=2, ge=2, le=25),
        limit: int = Query(default=20, ge=1, le=100),
        actor_id: str | None = None,
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "evidence:read")
        actor_id = effective_actor(p, actor_id)
        result = repeated_workflows(
            db,
            organization_id=p.organization_id,
            actor_id=actor_id,
            since=since,
            until=until,
            source_event_limit=source_event_limit,
            min_runs=min_runs,
            limit=limit,
        )
        db.audit(
            organization_id=p.organization_id,
            principal_id=p.token_id,
            action="workflow_evidence.families.read",
            details={"returned": len(result.get("candidate_clusters") or []), "actor_id": actor_id or ""},
        )
        return result

    @app.get("/v1/workflow-evidence")
    def selected_workflow_evidence(
        http_request: Request,
        family_key: str = "",
        execution_ids: str = "",
        since: str | None = None,
        until: str | None = None,
        source_event_limit: int = Query(default=25_000, ge=1, le=100_000),
        max_runs: int = Query(default=12, ge=1, le=25),
        max_events_per_run: int = Query(default=100, ge=1, le=160),
        actor_id: str | None = None,
        include_proposal_request: bool = False,
        freeze_replay_window: bool = False,
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "evidence:read")
        actor_id = effective_actor(p, actor_id)
        if freeze_replay_window and not include_proposal_request:
            raise HTTPException(status_code=422, detail="freeze_replay_window requires include_proposal_request")
        visibility = None
        original_window = None
        if include_proposal_request:
            if len(execution_ids) > 5_000 or len(family_key) > 5_000:
                raise HTTPException(status_code=422, detail="proposal selector exceeds replay request limit")
            if not (execution_ids.strip(" ,\t\r\n") or family_key.strip()):
                raise HTTPException(status_code=422, detail="execution_ids or family_key is required")
            since, until = _proposal_replay_window(since, until)
            visibility = proposal_visibility_state(db, p.organization_id)
            if freeze_replay_window:
                original_window = {"since": since, "until": until}
                since, until = stable_proposal_window(p, actor_id, since, until, visibility.retention)
        try:
            result = workflow_evidence(
                db,
                organization_id=p.organization_id,
                actor_id=actor_id,
                family_key=family_key,
                execution_ids=execution_ids,
                since=since,
                until=until,
                source_event_limit=source_event_limit,
                max_runs=max_runs,
                max_events_per_run=max_events_per_run,
                consistent_proposal_source=include_proposal_request,
            )
        except WorkflowEvidenceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        db.audit(
            organization_id=p.organization_id,
            principal_id=p.token_id,
            action="workflow_evidence.selected.read",
            details={"selected": result.get("selector", {}).get("selected_execution_count", 0), "actor_id": actor_id or ""},
        )
        if include_proposal_request and result.get("canonical_evidence"):
            # Pin is computed before this key is attached, matching what
            # POST /v1/workflow-evidence/proposal-review rebuilds.
            from shared import external_ai_proposal
            result = proposal_pin_bundle(result)
            result["proposal_request"] = external_ai_proposal.prepare(result)
            # This descriptor is navigation metadata, outside the evidence
            # digest. Review still authorizes the actor and rebuilds the
            # evidence from storage; copying it never confers access.
            result["proposal_request"]["review_parameters"] = {
                "execution_ids": execution_ids,
                "family_key": family_key,
                "since": since,
                "until": until,
                "source_event_limit": source_event_limit,
                "max_runs": max_runs,
                "max_events_per_run": max_events_per_run,
                "actor_id": actor_id,
            }
            if original_window is not None:
                coverage = result["provenance"]["gateway_source_coverage"]
                if since is not None and coverage.get("effective_since") != normalize_timestamp(since):
                    raise HTTPException(status_code=409, detail="fixed evidence window is no longer retained; prepare again")
                result["proposal_request"]["fixed_window"] = {
                    "original_requested_window": original_window,
                    "effective_requested_window": {"since": since, "until": until},
                    "lower_bound_may_exclude_later_backfill": since != original_window["since"],
                    "later_events_outside_fixed_window_excluded": until != original_window["until"],
                    "database_snapshot_or_authorization_lock": False,
                    "interpretation": "Replays the explicit time window, not a frozen database. "
                                      "Late arrivals inside it can invalidate the pin. "
                                      "Reprepare when earlier or later evidence is needed.",
                }
        if visibility is not None:
            check_proposal_visibility(p, http_request.headers.get("authorization"), visibility, result)
        return result

    async def bounded_proposal_review_body(
        http_request: Request, p: Principal = Depends(principal),
    ) -> ProposalReviewRequest:
        require(p, "evidence:read")
        raw = bytearray()
        async for chunk in http_request.stream():
            if len(chunk) > MAX_PROPOSAL_JSON_BYTES - len(raw):
                raise HTTPException(status_code=413, detail="proposal JSON byte budget exceeded")
            raw.extend(chunk)
        try:
            return ProposalReviewRequest.model_validate(decode_proposal_json(raw))
        except (ValueError, TypeError, RecursionError, OverflowError):
            raise HTTPException(status_code=422, detail="invalid proposal review payload") from None

    @app.post("/v1/workflow-evidence/proposal-review", openapi_extra={
        "requestBody": {"required": True, "content": {
            "application/json": {"schema": ProposalReviewRequest.model_json_schema()}
        }}
    })
    def review_workflow_proposal(
        http_request: Request, p: Principal = Depends(principal),
        body: ProposalReviewRequest = Depends(bounded_proposal_review_body),
    ) -> dict[str, Any]:
        """Review an external AI proposal against evidence rebuilt from this gateway.

        Replay proposal_request.review_parameters from the preparation response.
        The caller names the selection, never supplies the evidence, so cited
        events must exist in the actor-scoped synced store. Structural review
        only; nothing is stored or authorized.
        """
        from shared import external_ai_proposal

        require(p, "evidence:read")
        actor_id = effective_actor(p, body.actor_id)
        if not (body.execution_ids.strip(" ,\t\r\n") or body.family_key.strip()):
            raise HTTPException(status_code=422, detail="execution_ids or family_key is required")
        try:
            validate_proposal_envelope(body.proposal, body.evidence_sha256)
        except ValueError:
            raise HTTPException(status_code=422, detail="invalid proposal envelope or integrity pin") from None
        since, until = _proposal_replay_window(body.since, body.until)
        visibility = proposal_visibility_state(db, p.organization_id)
        try:
            bundle = workflow_evidence(
                db, organization_id=p.organization_id, actor_id=actor_id,
                execution_ids=body.execution_ids, family_key=body.family_key,
                since=since, until=until,
                source_event_limit=body.source_event_limit,
                max_runs=body.max_runs, max_events_per_run=body.max_events_per_run,
                consistent_proposal_source=True,
            )
            result = external_ai_proposal.review(proposal_pin_bundle(bundle), body.evidence_sha256, body.proposal)
        except WorkflowEvidenceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
            raise HTTPException(status_code=422, detail=f"proposal review refused: {exc}") from None
        check_proposal_visibility(p, http_request.headers.get("authorization"), visibility, bundle)
        db.audit(
            organization_id=p.organization_id, principal_id=p.token_id,
            action="workflow_evidence.proposal_review",
            details={"proposal_sha256": result["proposal_sha256"], "actor_id": actor_id or ""},
        )
        return result

    @app.get("/v1/transfers")
    def transfers(
        since: str | None = None,
        until: str | None = None,
        actor_id: str | None = None,
        limit: int = Query(default=300, ge=1, le=1000),
        p: Principal = Depends(principal),
    ) -> dict[str, Any]:
        require(p, "transfers:read")
        actor_id = effective_actor(p, actor_id)
        grouped: dict[str, list[dict[str, Any]]] = {}
        cursor: str | None = None
        scanned = 0
        while True:
            page = trace_or_400(
                organization_id=p.organization_id,
                since=since,
                until=until,
                actor_id=actor_id,
                cursor=cursor,
                query="clipboard_transfer_id",
                limit=500,
            )
            for row in page["rows"]:
                scanned += 1
                transfer_id = str(
                    row.get("clipboard_transfer_id")
                    or (row.get("metadata") or {}).get("clipboard_transfer_id")
                    or ""
                )
                if transfer_id:
                    grouped.setdefault(transfer_id, []).append(row)
            cursor = page.get("next_cursor")
            if not cursor:
                break

        items = [
            {"clipboard_transfer_id": key, "events": value, "event_count": len(value)}
            for key, value in list(grouped.items())[:limit]
        ]
        db.audit(
            organization_id=p.organization_id,
            principal_id=p.token_id,
            action="transfers.read",
            details={"transfer_evidence_rows_scanned": scanned, "transfers_returned": len(items), "actor_id": actor_id or ""},
        )
        return {
            "items": items,
            "returned": len(items),
            "data_layer": "privacy_hardened_raw_rich_evidence",
            "clipboard_contents_captured": False,
        }

    return app


app = create_app()
