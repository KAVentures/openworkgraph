"""Local owner-reviewed workforce evidence, exchange and governance HTTP routes."""
from __future__ import annotations

import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import agent_procurement as single
from . import agent_procurement_monitor_journal as journal
from . import agent_procurement_workforce_overview as workforce
from . import agent_procurement_workforce_allocation as allocation
from . import agent_procurement_workforce_exchange as exchange
from . import agent_procurement_workforce_signing as signing
from . import agent_procurement_workforce_trust as trust
from . import agent_procurement_workforce_inbox as inbox
from . import agent_procurement_workforce_dossier as dossier
from . import agent_procurement_workforce_audit_review as audit_review
from . import agent_procurement_workforce_remediation as remediation
from . import agent_procurement_workforce_remediation_tickets as remediation_tickets
from . import agent_procurement_workforce_jira_handoff as jira_handoff
from .agent_procurement_http import _envelope, _require_dashboard

router = APIRouter()


@router.get("/v1/process-catalog/procurement-workforce/overview")
async def workforce_overview(request: Request):
    _require_dashboard(request)
    try:
        result=await run_in_threadpool(workforce.overview)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except journal.JournalError as exc:
        raise HTTPException(exc.status,str(exc)) from None
    except (sqlite3.Error,ValueError,TypeError,KeyError,RecursionError,OverflowError):
        raise HTTPException(503,"Local workforce monitoring overview unavailable") from None


@router.post("/v1/process-catalog/procurement-workforce/allocation")
async def workforce_allocation(request: Request):
    _require_dashboard(request)
    payload=await _envelope(request)
    _require_dashboard(request)
    try:
        if not isinstance(payload,dict) or set(payload)!={"document"} or not isinstance(payload["document"],str):
            raise ValueError("exact JSON-text document required")
        result=await run_in_threadpool(lambda:allocation.assess(single.loads(payload["document"])))
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except LookupError:
        raise HTTPException(404,"Saved process revision not found") from None
    except sqlite3.Error:
        raise HTTPException(503,"Local procurement storage temporarily unavailable") from None
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
        raise HTTPException(422,"Invalid, stale, overlapping or oversized workforce allocation evidence") from None


@router.post("/v1/process-catalog/procurement-workforce/exchange/{action}")
async def workforce_exchange(request: Request,action: Literal["export","review","identity","signed-export","signed-review","trust-status","trust-configure","registered-review","inbox-status","inbox-admit","inbox-review","inbox-forget","inbox-retire","inbox-dossier","audit-verify","audit-timeline","audit-triage","audit-reconcile","remediation-create","remediation-list","remediation-status","remediation-change","remediation-forget","remediation-continuity-preview","remediation-continuity-carry","remediation-ticket-status","remediation-ticket-bind","remediation-ticket-check","remediation-jira-preview","remediation-jira-dispatch","remediation-jira-status"]):
    _require_dashboard(request)
    if str(request.headers.get("X-OpenWorkGraph-Context") or "").strip().lower()=="ai":
        raise HTTPException(403,"Exchange requires explicit dashboard operator")
    payload=await _envelope(request)
    _require_dashboard(request)
    try:
        if not isinstance(payload,dict) or set(payload)!={"document"} or not isinstance(payload["document"],str):
            raise ValueError("exact JSON-text document required")
        document=single.loads(payload["document"])
        fn={"export":exchange.export,"review":exchange.review,"identity":signing.identity,
            "signed-export":signing.signed_export,"signed-review":signing.signed_review,
            "trust-status":trust.status,"trust-configure":trust.configure,"registered-review":trust.review,"inbox-status":inbox.status,
            "inbox-admit":inbox.admit,"inbox-review":inbox.review,"inbox-forget":inbox.forget,"inbox-retire":inbox.retire,"inbox-dossier":dossier.freeze_inbox,
            "audit-verify":audit_review.verify,"audit-timeline":audit_review.review_timeline,
            "audit-triage":audit_review.record_triage,
            "audit-reconcile":audit_review.reconcile_receipts,
            "remediation-create":audit_review.create_remediation,"remediation-list":remediation.list_registers,
            "remediation-status":remediation.status,"remediation-change":remediation.change,
            "remediation-forget":remediation.forget,
            "remediation-continuity-preview":audit_review.preview_continuity,
            "remediation-continuity-carry":audit_review.carry_continuity,
            "remediation-ticket-status":remediation_tickets.status,
            "remediation-ticket-bind":remediation_tickets.bind,
            "remediation-ticket-check":remediation_tickets.check,
            "remediation-jira-preview":jira_handoff.preview,
            "remediation-jira-dispatch":jira_handoff.dispatch,
            "remediation-jira-status":jira_handoff.status}[action]
        result=await run_in_threadpool(fn,document)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except journal.JournalError as exc:
        raise HTTPException(exc.status,str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(503,"Local workforce evidence unavailable") from None
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
        raise HTTPException(422,"Invalid or incompatible workforce exchange evidence") from None
