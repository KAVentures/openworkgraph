"""Local read-only pilot decision support; reuse the original evidence reviewer."""
import json
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_native_pilot_decision as pilot
from shared import ai_native_usage as usage
from shared import native_shadow_roster as native
from shared import joint_shadow_source_review as joint
from . import project_source_checks as checks
from . import automation_pipeline as pipeline
from .joint_shadow_source_routes import require_dashboard, decode, original, joint_payload

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / 'dashboard' / 'ai_native_pilot_decision.js'
MAX_REQUEST_BYTES = 28 * 1024 * 1024
MAX_SMALL = 256 * 1024
MAX_DECLARATIONS = 1024 * 1024


async def body(request, limit):
    require_dashboard(request)
    if request.headers.get('content-type','').split(';')[0].strip().lower() != 'application/json':
        raise HTTPException(415, 'JSON request required')
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>limit:
            raise HTTPException(413, 'Pilot request exceeds byte budget')
        raw.extend(chunk)
    require_dashboard(request)
    try:
        return decode(raw.decode('utf-8'))
    except (ValueError,TypeError,RecursionError,OverflowError):
        raise HTTPException(422,'Invalid pilot request') from None


def freeze(data):
    pilot.exact(data, ('plan_json','plan_sha256','criteria','confirm_freeze'), 'criteria request')
    pilot.require(data['confirm_freeze'] is True, 'Explicit criteria confirmation required')
    plan = original(data['plan_json'],MAX_SMALL)
    native.validate_plan(plan,data['plan_sha256'])
    return pilot.criteria(plan,plan['package_sha256'],data['criteria'])


def evaluate(idea_id,project_id,data):
    pilot.exact(data, ('joint_input','expected_joint_review_sha256','criteria_json','criteria_sha256',
                       'declarations_json'), 'pilot review request')
    payload=joint_payload(data['joint_input'])
    native.validate_plan(payload['plan'],payload['plan_sha256'])
    frozen=original(data['criteria_json'],MAX_SMALL)
    pilot.validate_criteria(frozen,data['criteria_sha256'],payload['plan'])
    declarations=original(data['declarations_json'],MAX_DECLARATIONS)
    pilot.exact(declarations, ('reviews','costs','fixed'), 'pilot declarations')
    observed=joint.review(idea_id,project_id,payload,options=checks.options,reconcile=checks.review_export)
    pilot.require(observed['review_sha256']==data['expected_joint_review_sha256'],
                  'Joint evidence changed; review original evidence again')
    return pilot.compare(frozen,data['criteria_sha256'],payload['plan'],observed,idea_id,project_id,
                         declarations['reviews'],declarations['costs'],declarations['fixed'])


async def respond(request, operation, *args):
    try:
        result=await run_in_threadpool(operation,*args)
    except (pipeline.PipelineError,ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError):
        raise HTTPException(422,'Pilot review refused; check exact roster, criteria, evidence and declarations') from None
    require_dashboard(request)
    return JSONResponse(result,headers={'Cache-Control':'no-store'})


@router.get('/ai-native-pilot-decision.js')
def script():
    return FileResponse(SCRIPT,media_type='application/javascript')


@router.post('/v1/ai-native-pilot/criteria')
async def freeze_criteria(request:Request):
    return await respond(request,freeze,await body(request,MAX_SMALL*2))


@router.post('/v1/automation-pipeline/{idea_id}/projects/{project_id}/pilot-decision')
async def review(request:Request,idea_id:str,project_id:str):
    return await respond(request,evaluate,idea_id,project_id,await body(request,MAX_REQUEST_BYTES))


def reconcile_usage(data):
    pilot.exact(data, ('plan_json','plan_sha256','criteria_json','criteria_sha256','ledger_json'),
                'usage reconciliation request')
    plan=original(data['plan_json'],MAX_SMALL)
    native.validate_plan(plan,data['plan_sha256'])
    frozen=original(data['criteria_json'],MAX_SMALL)
    ledger=original(data['ledger_json'],usage.MAX_BYTES)
    result=usage.reconcile(frozen,data['criteria_sha256'],plan,ledger)
    return {'format':'openworkgraph.ai-native-usage-reconciliation-result.v1',
            'criteria_sha256':data['criteria_sha256'],'report_sha256':result['report_sha256'],
            'report_json':json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False),
            'components':usage.model_components(result,result['report_sha256']),
            'provider_receipt_count':result['overall']['receipt_count'],
            'unallocated_count':result['unallocated']['receipt_count'],
            'unknown_cost_count':result['overall']['unknown_cost_receipts'],
            'case_statuses':[{'case_id':row['case_id'],'arm':row['arm'],'blockers':row['blockers'],
                              'request_count':row['summary']['receipt_count']}
                             for row in result['cases']],
            'execution_authorized':False,'billing_verified':False}


@router.get('/ai-native-pilot-usage.js')
def usage_script():
    return FileResponse(SCRIPT.with_name('ai_native_pilot_usage.js'),media_type='application/javascript')


@router.post('/v1/ai-native-pilot/usage-reconcile')
async def usage_reconciliation(request:Request):
    return await respond(request,reconcile_usage,await body(request,MAX_REQUEST_BYTES))


@router.get('/ai-native-pilot-editor.js')
def editor_script():
    return FileResponse(SCRIPT.with_name('ai_native_pilot_editor.js'),media_type='application/javascript')
