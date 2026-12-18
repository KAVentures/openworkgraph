"""Optional shared case-query evaluation and new revision authoring.

The mandatory retained-query router owns existing-record read/export/delete.
Authorization and explicit review remain enforced by the same store methods.
"""
from fastapi import APIRouter, Depends, HTTPException, Path, Query as Parameter, Request
from starlette.concurrency import run_in_threadpool
from .analysis_case_queries import Evaluate, Save
from .analysis_case_query_routes import BASE, QUERY_ID
from .analysis_publication_routes import ID, body, response


def build_router(store,human):
    router=APIRouter();base=BASE

    @router.post(base+'/query')
    async def evaluate(request:Request,view_id:str=Path(pattern=ID),parent_revision:int=Parameter(ge=1,le=10),p=Depends(human)):
        await run_in_threadpool(response,store.read_preflight,p,view_id,parent_revision)
        parsed=await body(request,Evaluate,16*1024)
        if parsed.parent_revision!=parent_revision:raise HTTPException(422,'Parent revision differs from the request')
        return await run_in_threadpool(response,store.evaluate,p,view_id,parsed)

    @router.post(base+'/queries')
    async def save(request:Request,view_id:str=Path(pattern=ID),parent_revision:int=Parameter(ge=1,le=10),p=Depends(human)):
        await run_in_threadpool(response,store.preflight,p,view_id,parent_revision)
        parsed=await body(request,Save,16*1024)
        if parsed.parent_revision!=parent_revision:
            raise HTTPException(422,'Parent revision differs from the request')
        return await run_in_threadpool(response,store.save,p,view_id,parsed)

    @router.post(base+'/queries/{query_id}')
    async def update(request:Request,view_id:str=Path(pattern=ID),query_id:str=Path(pattern=QUERY_ID),parent_revision:int=Parameter(ge=1,le=10),p=Depends(human)):
        await run_in_threadpool(response,store.preflight,p,view_id,parent_revision)
        parsed=await body(request,Save,16*1024)
        if parsed.parent_revision!=parent_revision:
            raise HTTPException(422,'Parent revision differs from the request')
        return await run_in_threadpool(response,store.save,p,view_id,parsed,query_id)

    return router
