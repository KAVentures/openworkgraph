"""Local dashboard-only human-reviewed plain knowledge publication.

Reuses the existing owner-scoped append-only store. Rechecks the exact
prior revision AND content digest inside a local SQLite write transaction.
No new tables, graph edits, grouping edits, source/model calls or execution.
"""
import json
import sqlite3
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_knowledge_publication as publication
from shared import ai_implementation_review as contract
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_knowledge_publication.js"
REVIEW_FIELDS = {"sources", "proposal_json", "title", "description", "expected_preview_sha256"}
PREVIEW_FIELDS = REVIEW_FIELDS | {"expected_inventory_sha256", "draft"}
COMMIT_FIELDS = PREVIEW_FIELDS | {"expected_publication_preview_sha256", "confirm_publish", "confirm_omissions_reviewed"}


def store_owner():
    from . import local_process_catalog as local
    return local.knowledge, local.catalog.owner


def read_current(store, owner, key):
    page = store.list(owner, key, limit=1)
    rows = page["workflows"]
    publication.require(len(rows) <= 1 and page["has_more"] is False, "Current reviewed knowledge is ambiguous")
    return rows[0] if rows else None


def current_in_transaction(store, conn, owner, key):
    row = store.db._execute(conn, """SELECT revision, payload FROM workflow_knowledge
        WHERE owner = ? AND workflow_id = ? ORDER BY revision DESC LIMIT 1""", (owner, key)).fetchone()
    return json.loads(row[1]) | {"revision": int(row[0])} if row else None


def basis(payload):
    sources = payload["sources"]
    raw = payload["proposal_json"]
    publication.require(isinstance(sources, list) and 1 <= len(sources) <= contract.MAX_BUNDLES and
        all(isinstance(s, str) for s in sources) and isinstance(raw, str) and 0 < len(raw.encode("utf-8")) <= publication.MAX_PROPOSAL_BYTES,
        "Exact original evidence and reviewed proposal required")
    return {"sources": [batch.decode(s) for s in sources], "proposal": batch.decode(raw),
            "title": payload["title"], "description": payload["description"]}


def target_document(payload):
    publication.exact(payload, {"workflow_id"}, "knowledge publication target")
    key = publication.workflow_id(payload["workflow_id"])
    store, owner = store_owner()
    return publication.target(key, read_current(store, owner, key))


def inventory_document(payload):
    publication.exact(payload, REVIEW_FIELDS, "reviewed proposal citation inventory")
    return publication.inventory(basis(payload), payload["expected_preview_sha256"])


def preview_document(payload):
    publication.exact(payload, PREVIEW_FIELDS, "knowledge publication preview")
    draft = publication.normalize_draft(payload["draft"])
    store, owner = store_owner()
    return publication.prepare(basis(payload), payload["expected_preview_sha256"], payload["expected_inventory_sha256"],
        draft, read_current(store, owner, draft["workflow_id"]))


def commit_document(payload, request):
    publication.exact(payload, COMMIT_FIELDS, "knowledge publication commit")
    draft = publication.normalize_draft(payload["draft"])
    original = basis(payload)
    store, owner = store_owner()
    # First reject invalid/mismatched previews outside the write transaction.
    # This avoids holding the local database writer lock during ordinary
    # incorrect submissions; the authoritative exact check is repeated below.
    current = read_current(store, owner, draft["workflow_id"])
    publication.confirm(original, payload["expected_preview_sha256"], payload["expected_inventory_sha256"], draft, current,
        payload["expected_publication_preview_sha256"], confirm_publish=payload["confirm_publish"],
        confirm_omissions_reviewed=payload["confirm_omissions_reviewed"])
    batch.require_dashboard(request)
    store.initialize()
    with store.db.connect() as conn:
        # The local process catalog uses SQLite. BEGIN IMMEDIATE prevents
        # concurrent delete/recreate or same-revision ABA between our digest
        # check and the existing append-only save. Never fall back to a
        # nontransactional write on a different database adapter.
        publication.require(isinstance(conn, sqlite3.Connection), "Local transactional knowledge store required")
        conn.execute("BEGIN IMMEDIATE")
        exact_current = current_in_transaction(store, conn, owner, draft["workflow_id"])
        # The original documents and preview were already replayed outside the
        # lock. Recheck exact current record before append; the reviewed
        # payload is immutable request data and the exact prior is equivalent.
        publication.require(publication.target_summary(draft["workflow_id"], exact_current) ==
                            publication.target_summary(draft["workflow_id"], current),
                            "Current reviewed knowledge changed; review again")
        req, preview = publication.confirm(original, payload["expected_preview_sha256"], payload["expected_inventory_sha256"],
            draft, exact_current, payload["expected_publication_preview_sha256"], confirm_publish=payload["confirm_publish"],
            confirm_omissions_reviewed=payload["confirm_omissions_reviewed"])
        batch.require_dashboard(request)
        saved = store.save_in_transaction(conn, owner, req)
        result = publication.saved_result(saved, preview)
        batch.require_dashboard(request)
        return result


async def process(request, operation):
    payload = await batch.body(request)
    try:
        if operation == "commit":
            result = await run_in_threadpool(commit_document, payload, request)
        else:
            func = {"inventory": inventory_document, "target": target_document, "preview": preview_document}[operation]
            result = await run_in_threadpool(func, payload)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError, sqlite3.Error):
        raise HTTPException(422, "Reviewed knowledge publication refused; reload exact proposal, target revision and review pins") from None
    if operation != "commit":
        batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/knowledge-publication-inventory")
async def inventory(request: Request):
    return await process(request, "inventory")


@router.post("/v1/ai-opportunity-handoff/knowledge-publication-target")
async def target(request: Request):
    return await process(request, "target")


@router.post("/v1/ai-opportunity-handoff/knowledge-publication-preview")
async def preview(request: Request):
    return await process(request, "preview")


@router.post("/v1/ai-opportunity-handoff/knowledge-publication-commit")
async def commit(request: Request):
    return await process(request, "commit")


@router.get("/ai-implementation-knowledge-publication.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
