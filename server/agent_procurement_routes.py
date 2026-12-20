"""Local, ephemeral agent procurement reviews of exact saved process revisions."""
from __future__ import annotations

import sqlite3
from typing import Literal, get_args, get_type_hints

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import agent_procurement as single
from shared import agent_procurement_trials as trials
from shared import agent_procurement_selection as selection
from shared import agent_procurement_outcomes as outcomes
from shared import agent_procurement_operating_cost as economics
from shared import agent_procurement_case_robustness as robustness
from shared import agent_procurement_router_rehearsal as routing
from shared import agent_procurement_router_change as change
from shared import agent_procurement_router_pilot as pilot
from shared import agent_procurement_router_monitor as monitor
from . import agent_procurement_deployment as deployment
from . import agent_procurement_monitor_journal as journal
from . import agent_procurement_monitor_telemetry as telemetry
from . import agent_procurement_finance as finance
from . import agent_procurement_corroboration as corroboration
from . import agent_procurement_source_outcome as source_outcome
from . import agent_procurement_source_finance as source_finance
from . import agent_procurement_monitor_schedule as monitor_schedule
from .agent_procurement_http import _envelope, _require_dashboard
from . import procurement_surface_policy
from .local_process_catalog import catalog

router = APIRouter()


def _inspect(operation, workflow_id, revision, payload):
    keys={"document","plan"} if operation=="review" else {"document"}
    if not isinstance(payload,dict) or set(payload)!=keys or any(not isinstance(v,str) for v in payload.values()):
        raise HTTPException(422,"Supply the selected procurement JSON document(s) as text")
    try:
        document=single.loads(payload["document"])
        # Retained evidence must remain inspectable/removable even after the
        # associated reviewed process is deleted. These actions do not use a
        # process packet; writes that enable consent still check current scope.
        retained_only=operation in ("router-journal-list","router-journal-detail","router-journal-forget",
                                    "router-journal-schedule","router-producer-revoke")
        packet=None if retained_only else catalog.export(workflow_id,revision)
        if operation=="compare":
            result=single.compare(packet,document)
        elif operation=="freeze":
            result=trials.freeze(packet,document)
        elif operation=="review":
            result=trials.review(packet,single.loads(payload["plan"]),document)
        elif operation=="operating-cost":
            result=economics.operation(packet,document)
        elif operation=="case-robustness":
            result=robustness.operation(packet,document)
        elif operation in ("router-freeze","router-review"):
            if operation=="router-freeze" and catalog.get(workflow_id)["revision"]!=revision:
                raise HTTPException(409,"Open the latest saved process revision before freezing router rehearsal")
            result=routing.operation(packet,operation,document)
        elif operation in ("router-change-freeze","router-change-assess","router-change-decide"):
            if operation!="router-change-assess" and catalog.get(workflow_id)["revision"]!=revision:
                raise HTTPException(409,"Open the latest saved process revision before router change review")
            result=change.operation(packet,operation,document)
        elif operation in ("router-pilot-freeze","router-pilot-review","router-pilot-decide"):
            if operation!="router-pilot-review" and catalog.get(workflow_id)["revision"]!=revision:
                raise HTTPException(409,"Open latest saved process revision before pilot decision")
            result=pilot.operation(packet,operation,document)
        elif operation in ("router-monitor-freeze","router-monitor-review","router-monitor-decide"):
            if operation!="router-monitor-review" and catalog.get(workflow_id)["revision"]!=revision:
                raise HTTPException(409,"Open latest saved process revision before monitoring decision")
            result=monitor.operation(packet,operation,document)
        elif operation=="router-producer-grant":
            result=telemetry.grant(workflow_id,revision,document)
        elif operation=="router-producer-manifest":
            result=telemetry.manifest(workflow_id,revision,document)
        elif operation=="router-producer-revoke":
            result=telemetry.revoke(workflow_id,revision,document)
        elif operation=="router-journal-schedule":
            result=monitor_schedule.configure(workflow_id,revision,document)
        elif operation=="router-source-finance-check":
            result=source_finance.check(workflow_id,revision,document)
        elif operation=="router-source-outcome-bind":
            result=source_outcome.bind(workflow_id,revision,document)
        elif operation=="router-source-outcome-check":
            result=source_outcome.check(workflow_id,revision,document)
        elif operation=="router-corroboration-require":
            result=corroboration.require(workflow_id,revision,document)
        elif operation=="router-corroboration-manifest":
            result=corroboration.manifest(workflow_id,revision,document)
        elif operation=="router-corroboration-record":
            result=corroboration.record(workflow_id,revision,document)
        elif operation=="router-finance-reconcile":
            result=finance.record(workflow_id,revision,document)
        elif operation.startswith("router-journal-"):
            result=journal.operation(packet,workflow_id,revision,operation,document)
        elif operation in ("deployment-review","deployment-decide"):
            if catalog.get(workflow_id)["revision"]!=revision:
                raise HTTPException(409,"Open the latest saved process revision before deployment review")
            result=deployment.operation(packet,operation,document)
        elif operation in ("outcome-review","rollout-review"):
            keys={"decision_bundle","preflight","outcome_plan","observations"}
            if operation=="rollout-review":
                keys.add("request")
                if catalog.get(workflow_id)["revision"]!=revision:
                    raise HTTPException(409,"Open the latest saved process revision before rollout review")
            if not isinstance(document,dict) or set(document)!=keys:
                raise ValueError("exact outcome review bundle required")
            args=(packet,document["decision_bundle"],document["preflight"],document["outcome_plan"],document["observations"])
            result=(outcomes.review(*args) if operation=="outcome-review" else outcomes.decide(*args,document["request"]))
        else:
            if operation in ("nominate","decide") and catalog.get(workflow_id)["revision"]!=revision:
                raise HTTPException(409,"Open the latest saved process revision before nomination or decision")
            result=selection.operation(packet,operation,document)
        try:
            latest=catalog.get(workflow_id)["revision"]
        except LookupError:
            if not retained_only:raise
            latest=None
        if operation in ("nominate","decide","rollout-review","deployment-review","deployment-decide","router-freeze","router-change-freeze","router-change-decide","router-pilot-freeze","router-pilot-decide","router-monitor-freeze","router-monitor-decide") and latest!=revision:
            raise HTTPException(409,"Saved process revision changed during review; reopen the latest revision")
    except sqlite3.Error:
        raise HTTPException(503,"Local procurement storage temporarily unavailable") from None
    except journal.JournalError as exc:
        raise HTTPException(exc.status,str(exc)) from None
    except LookupError:
        raise HTTPException(404,"Saved process revision not found") from None
    except (ValueError,KeyError,TypeError,RecursionError,OverflowError):
        # Validation errors can contain submitted text. Never echo it into the
        # local UI, logs or model context.
        raise HTTPException(422,"Invalid or incompatible procurement documents for this exact saved revision") from None
    return {
        "result":result,"workflow_id":workflow_id,"revision":revision,
        "latest_revision_at_inspection":latest,
        "references_latest_revision_at_inspection":latest==revision,
        "result_persisted":bool(result.get("result_persisted",False)),"execution_authorized":False,
    }


@router.post("/v1/process-catalog/procurement/{operation}")
async def inspect_procurement(request: Request, operation: Literal["compare","freeze","review","nominate","assess","decide","outcome-review","rollout-review","deployment-review","deployment-decide","operating-cost","case-robustness","router-freeze","router-review","router-change-freeze","router-change-assess","router-change-decide","router-pilot-freeze","router-pilot-review","router-pilot-decide","router-monitor-freeze","router-monitor-review","router-monitor-decide","router-journal-list","router-journal-append","router-journal-refresh","router-journal-schedule","router-journal-detail","router-journal-decide","router-journal-forget","router-producer-grant","router-producer-revoke","router-producer-manifest","router-finance-reconcile","router-corroboration-require","router-corroboration-manifest","router-corroboration-record","router-source-outcome-bind","router-source-outcome-check","router-source-finance-check"],
                              workflow_id: str = Query(pattern=r"^[A-Za-z0-9_-]{1,80}$"),
                              revision: int = Query(ge=1,le=2**31-1)):
    _require_dashboard(request)
    if operation.startswith(("router-producer-","router-corroboration-","router-source-outcome-","router-source-finance-")) and str(request.headers.get("X-OpenWorkGraph-Context") or "").strip().lower()=="ai":
        raise HTTPException(403,"Producer credentials require an explicit dashboard operator")
    if not procurement_surface_policy.operation_enabled(operation):
        raise HTTPException(404, "Procurement analysis is disabled")
    payload=await _envelope(request)
    _require_dashboard(request)
    result=await run_in_threadpool(_inspect,operation,workflow_id,revision,payload)
    return JSONResponse(result,headers={"Cache-Control":"no-store"})


# Refuse startup if a new HTTP operation is not explicitly classified.
procurement_surface_policy.validate_operation_inventory(
    get_args(get_type_hints(inspect_procurement)["operation"]))
