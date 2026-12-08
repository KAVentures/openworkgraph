"""Local human-only enterprise connector operations and REST feed routes."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from . import enterprise_rest_feed as rest
from . import google_workspace_audit as google
from . import slack_native_feed as slack
from . import salesforce_history_feed as sf
from . import servicenow_operations_feed as sn
from . import sap_procurement_feed as sap
from . import dataverse_audit_feed as dv
from . import hubspot_history_feed as hs
from . import enterprise_sql_feed as sql
from . import enterprise_connector_operations as operations
from .event_log_routes import _json_body
from .local_auth import dashboard_session_valid

router=APIRouter()
DASH=Path(__file__).resolve().parents[1]/"dashboard"
HEADERS={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}


def require(request):
    auth=request.headers.get("authorization","")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403,"Explicit local dashboard session required")


async def call(request,fn,*args,**kwargs):
    require(request)
    try:
        result=await run_in_threadpool(fn,*args,**kwargs)
    except rest.FeedError as error:
        raise HTTPException(error.status,error.code) from None
    require(request)
    return JSONResponse(result,headers=HEADERS)


@router.get("/enterprise-connectors")
def page():
    return FileResponse(DASH/"enterprise_connectors.html",media_type="text/html",headers={
        **HEADERS,"Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"})


@router.get("/enterprise-connectors.js")
def script():
    return FileResponse(DASH/"enterprise_connectors.js",media_type="application/javascript",headers=HEADERS)


@router.get("/enterprise-bundle-import")
def bundle_page():
    return FileResponse(DASH/"enterprise_bundle_import.html",media_type="text/html",headers={
        **HEADERS,"Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"})


@router.get("/enterprise-bundle-import.js")
def bundle_script():
    return FileResponse(DASH/"enterprise_bundle_import.js",media_type="application/javascript",headers=HEADERS)


async def _bundle_bytes(request):
    from shared.connector_bundle_import import MAX_BYTES
    require(request)
    if request.headers.get("content-type","").split(";",1)[0].strip().lower()!="application/json":
        raise HTTPException(415,"Connector bundle must be JSON")
    if request.headers.get("content-encoding","identity").lower()!="identity":
        raise HTTPException(415,"Compressed connector uploads are not supported")
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>MAX_BYTES:
            raise HTTPException(413,"Connector bundle exceeds byte budget")
        raw.extend(chunk)
    require(request)
    return bytes(raw)


@router.get("/v1/enterprise-connectors/bundle-import")
async def bundle_inventory(request:Request):
    from . import enterprise_connector_bundle_import as importer
    return await call(request,importer.inventory)


@router.get("/v1/enterprise-connectors/bundle-import/{log_id}/receipts")
async def bundle_history(request:Request,log_id:str):
    from . import enterprise_connector_bundle_import as importer
    return await call(request,importer.history,log_id)


@router.post("/v1/enterprise-connectors/bundle-import/preview")
async def bundle_preview(request:Request,target:str|None=Query(default=None,max_length=64)):
    from . import enterprise_connector_bundle_import as importer
    if request.headers.get("x-owg-bundle-inspection-confirmed")!="true":
        require(request)
        raise HTTPException(403,"Explicit local bundle inspection approval required")
    return await call(request,importer.preview,await _bundle_bytes(request),target)


@router.post("/v1/enterprise-connectors/bundle-import/retain")
async def bundle_retain(request:Request,target:str|None=Query(default=None,max_length=64),
                        expected_revision:int=Query(default=0,ge=0,le=100),name:str|None=Query(default=None,max_length=100)):
    from . import enterprise_connector_bundle_import as importer
    require(request)
    if request.headers.get("x-owg-local-storage-confirmed")!="true" or request.headers.get("x-owg-bundle-origin-reviewed")!="true":
        raise HTTPException(403,"Explicit local retention and origin review required")
    return await call(request,importer.retain,await _bundle_bytes(request),
        file_sha256=request.headers.get("x-owg-bundle-file-sha256"),
        canonical_bundle_sha256=request.headers.get("x-owg-bundle-canonical-sha256"),
        request_id=request.headers.get("x-owg-bundle-request-id"),target=target,
        expected_revision=expected_revision,name=name,confirm_retention=True,confirm_origin_review=True,
        confirm_linkage_review=request.headers.get("x-owg-bundle-linkage-reviewed")=="true",
        confirm_quality_review=request.headers.get("x-owg-bundle-quality-reviewed")=="true")


@router.get("/v1/enterprise-connectors")
async def inventory(request:Request,freshness_hours:int=Query(default=24,ge=1,le=720)):
    return await call(request,operations.inventory,freshness_hours)


@router.get("/v1/enterprise-connectors/rest")
async def rest_inventory(request:Request):
    return await call(request,rest.inventory)


@router.post("/v1/enterprise-connectors/rest")
async def rest_create(request:Request):
    require(request)
    body=await _json_body(request,"REST feed configuration",strict=True,limit=8192)
    return await call(request,rest.create,body)


@router.get("/v1/enterprise-connectors/sql/catalog")
async def sql_catalog(request:Request):
    return await call(request,sql.catalog)


@router.post("/v1/enterprise-connectors/sql")
async def sql_create(request:Request):
    require(request)
    body=await _json_body(request,"SQL feed configuration",strict=True,limit=4096)
    return await call(request,sql.create,body)


@router.get("/v1/enterprise-connectors/hubspot/catalog")
async def hubspot_catalog(request:Request):
    return await call(request,hs.catalog_public)


@router.post("/v1/enterprise-connectors/hubspot")
async def hubspot_create(request:Request):
    require(request)
    body=await _json_body(request,"HubSpot history profile",strict=True,limit=32768)
    return await call(request,hs.create,body)


@router.get("/v1/enterprise-connectors/dataverse/catalog")
async def dataverse_catalog(request:Request):
    return await call(request,dv.catalog_public)


@router.post("/v1/enterprise-connectors/dataverse")
async def dataverse_create(request:Request):
    require(request)
    body=await _json_body(request,"Dataverse audit profile",strict=True,limit=65536)
    return await call(request,dv.create,body)


@router.get("/v1/enterprise-connectors/sap/catalog")
async def sap_catalog(request:Request):
    return await call(request,sap.catalog_public)


@router.post("/v1/enterprise-connectors/sap")
async def sap_create(request:Request):
    require(request)
    body=await _json_body(request,"SAP procurement profile",strict=True,limit=16384)
    return await call(request,sap.create,body)


@router.post("/v1/enterprise-connectors/servicenow")
async def servicenow_create(request:Request):
    require(request)
    body=await _json_body(request,"ServiceNow operations profile",strict=True,limit=65536)
    return await call(request,sn.create,body)


@router.post("/v1/enterprise-connectors/salesforce")
async def salesforce_create(request:Request):
    require(request)
    body=await _json_body(request,"Salesforce history profile",strict=True,limit=32768)
    return await call(request,sf.create,body)


@router.post("/v1/enterprise-connectors/slack")
async def slack_create(request:Request):
    require(request)
    body=await _json_body(request,"Slack native feed profile",strict=True,limit=8192)
    return await call(request,slack.create,body)


@router.post("/v1/enterprise-connectors/google")
async def google_create(request:Request):
    require(request)
    body=await _json_body(request,"Google Workspace audit profile",strict=True,limit=8192)
    return await call(request,google.create,body)


@router.post("/v1/enterprise-connectors/rest/{profile_id}/rotate-credential")
async def rotate_credential(request:Request,profile_id:str):
    from .enterprise_connector_rotation import rotate
    require(request)
    body=await _json_body(request,"Reviewed connector credential rotation",strict=True,limit=1024)
    return await call(request,rotate,profile_id,body)


@router.post("/v1/enterprise-connectors/rest/{profile_id}/historical-preview")
async def historical_preview(request:Request,profile_id:str):
    from . import enterprise_connector_history as history
    require(request)
    body=await _json_body(request,"Historical connector window",strict=True,limit=2048)
    return await call(request,history.preview,profile_id,body)


@router.post("/v1/enterprise-connectors/rest/{profile_id}/historical-execute")
async def historical_execute(request:Request,profile_id:str):
    from . import enterprise_connector_history as history
    require(request)
    body=await _json_body(request,"Reviewed historical connector read",strict=True,limit=2048)
    return await call(request,history.execute,profile_id,body)


@router.post("/v1/enterprise-connectors/rest/{profile_id}/historical-reconcile")
async def historical_reconcile(request:Request,profile_id:str):
    from . import enterprise_connector_history as history
    require(request)
    body=await _json_body(request,"Expired historical connector run",strict=True,limit=1024)
    return await call(request,history.reconcile,profile_id,body)


@router.post("/v1/enterprise-connectors/rest/{profile_id}/run")
async def rest_run(request:Request,profile_id:str):
    require(request)
    body=await _json_body(request,"REST feed run",strict=True,limit=1024)
    if not isinstance(body,dict) or set(body)!={"revision","confirm_reads","confirm_retention"}:
        raise HTTPException(422,"Exact revision and separate confirmations required")
    return await call(request,rest.run,profile_id,body["revision"],
                      confirm_reads=body["confirm_reads"],confirm_retention=body["confirm_retention"])


@router.post("/v1/enterprise-connectors/rest/{profile_id}/state")
async def rest_state(request:Request,profile_id:str):
    require(request)
    body=await _json_body(request,"REST feed state",strict=True,limit=1024)
    if not isinstance(body,dict) or set(body)!={"revision","enabled","confirm_change"} or body["confirm_change"] is not True:
        raise HTTPException(422,"Exact revision and explicit confirmation required")
    return await call(request,rest.change,profile_id,body["revision"],body["enabled"])


@router.post("/v1/enterprise-connectors/rest/{profile_id}/remove")
async def rest_remove(request:Request,profile_id:str):
    require(request)
    body=await _json_body(request,"REST feed removal",strict=True,limit=1024)
    if not isinstance(body,dict) or set(body)!={"revision","confirm_remove"} or body["confirm_remove"] is not True:
        raise HTTPException(422,"Exact revision and explicit removal confirmation required")
    return await call(request,rest.delete,profile_id,body["revision"])
