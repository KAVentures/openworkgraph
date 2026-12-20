"""Queries remain human/case authorized on every read, write and export."""
from fastapi import APIRouter, Depends, HTTPException, Path, Query as Parameter, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from .analysis_case_queries import Remove
from .analysis_publication_routes import ID, body, response

QUERY_ID=r'^qry_[a-f0-9]{32}$'
BASE='/v1/human/analyses/{view_id}/case-data'


def build_retained_router(store,human,*,authoring_enabled=True):
    router=APIRouter();base=BASE

    @router.get('/analysis-case-queries-client.js',include_in_schema=False)
    def script():
        from pathlib import Path as FilePath
        return Response(FilePath(__file__).with_name('analysis_case_queries_client.js').read_text(encoding='utf-8'),media_type='application/javascript',
            headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

    @router.get(base+'/queries')
    def inventory(view_id:str=Path(pattern=ID),parent_revision:int=Parameter(ge=1,le=10),p=Depends(human)):
        if authoring_enabled:
            return response(store.inventory,p,view_id,parent_revision)
        def retained_inventory():
            return {**store.inventory(p,view_id,parent_revision),'can_write':False}
        return response(retained_inventory)

    @router.get(base+'/queries/{query_id}')
    def detail(view_id:str=Path(pattern=ID),query_id:str=Path(pattern=QUERY_ID),parent_revision:int=Parameter(ge=1,le=10),revision:int|None=Parameter(default=None,ge=1,le=10),p=Depends(human)):
        return response(store.detail,p,view_id,parent_revision,query_id,revision)

    @router.get(base+'/queries/{query_id}/export')
    def export(view_id:str=Path(pattern=ID),query_id:str=Path(pattern=QUERY_ID),parent_revision:int=Parameter(ge=1,le=10),revision:int=Parameter(ge=1,le=10),p=Depends(human)):
        result=response(store.detail,p,view_id,parent_revision,query_id,revision,exporting=True)
        result.headers['Content-Disposition']='attachment; filename="owg-shared-case-analysis.json"'
        return result

    @router.post(base+'/queries/{query_id}/delete')
    async def delete(request:Request,view_id:str=Path(pattern=ID),query_id:str=Path(pattern=QUERY_ID),parent_revision:int=Parameter(ge=1,le=10),p=Depends(human)):
        await run_in_threadpool(response,store.preflight,p,view_id,parent_revision,owner=True)
        parsed=await body(request,Remove,16*1024)
        if parsed.parent_revision!=parent_revision:
            raise HTTPException(422,'Parent revision differs from the request')
        return await run_in_threadpool(response,store.delete,p,view_id,query_id,parsed)
    return router


def build_router(store,human):
    """Compatibility entry point exposing the complete original HTTP surface."""
    from .analysis_case_query_authoring_routes import build_router as build_authoring_router
    router=build_retained_router(store,human)
    router.include_router(build_authoring_router(store,human))
    return router


def build_routers(store,human):
    """Compatibility helper for callers that require separate routers."""
    from .analysis_case_query_authoring_routes import build_router as build_authoring_router
    return build_retained_router(store,human), build_authoring_router(store,human)
