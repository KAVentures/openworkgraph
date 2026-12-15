"""Owner-only preparation of explicitly submitted event-log files.

No retained log is created here. Temporary spooled conversion inputs use
the existing local data directory and are closed on success or failure.
The response is withheld if the dashboard session is no longer valid.
"""
from __future__ import annotations

import tempfile

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .db import DATA_DIR
from .local_auth import dashboard_session_valid

router = APIRouter()
XLSX_MAX_BYTES = 64 * 1024 * 1024
SQLITE_MAX_BYTES = 256 * 1024 * 1024


def _require_dashboard(request: Request) -> None:
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for event logs")



@router.post("/v1/event-logs/xlsx-to-csv")
async def convert_xlsx_event_log(request: Request, sheet: str | None = Query(default=None, max_length=200)):
    """Convert one worksheet of an .xlsx file to CSV for the ordinary CSV import. Nothing is stored."""
    from . import event_log_xlsx as xlsx
    _require_dashboard(request)
    with tempfile.SpooledTemporaryFile(max_size=8 << 20, dir=str(DATA_DIR)) as spool:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > XLSX_MAX_BYTES:
                raise HTTPException(413, "the workbook is larger than the supported limit")
            spool.write(chunk)
        spool.seek(0)
        try:
            result = await run_in_threadpool(xlsx.to_csv, spool, sheet)
        except xlsx.XlsxError as exc:
            raise HTTPException(422, str(exc)) from None
    # Conversion may outlive the dashboard session; refuse revoked results.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/sqlite-to-csv")
async def convert_sqlite_event_log(request: Request, table: str | None = Query(default=None, max_length=200)):
    """Convert one table of a SQLite database file to CSV for the ordinary CSV import. Nothing is stored."""
    from . import event_log_sqlite as sqlite_import
    _require_dashboard(request)
    with tempfile.SpooledTemporaryFile(max_size=8 << 20, dir=str(DATA_DIR)) as spool:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > SQLITE_MAX_BYTES:
                raise HTTPException(413, "the database is larger than the supported limit")
            spool.write(chunk)
        spool.seek(0)
        try:
            result = await run_in_threadpool(sqlite_import.to_csv, spool, table, folder=DATA_DIR)
        except sqlite_import.SqliteError as exc:
            raise HTTPException(422, str(exc)) from None
    # Conversion may outlive the dashboard session; refuse revoked results.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/ocel-sqlite-to-json")
async def convert_ocel_sqlite_event_log(request: Request):
    """Read an OCEL 2.0 SQLite database as an OCEL 2.0 JSON document for the ordinary OCEL import. Not stored."""
    from . import event_log_sqlite as sqlite_import
    _require_dashboard(request)
    with tempfile.SpooledTemporaryFile(max_size=8 << 20, dir=str(DATA_DIR)) as spool:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > SQLITE_MAX_BYTES:
                raise HTTPException(413, "the database is larger than the supported limit")
            spool.write(chunk)
        spool.seek(0)
        try:
            result = await run_in_threadpool(sqlite_import.to_ocel_json, spool, folder=DATA_DIR)
        except sqlite_import.SqliteError as exc:
            raise HTTPException(422, str(exc)) from None
    # Conversion may outlive the dashboard session; refuse revoked results.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/jsonl-to-csv")
async def convert_jsonl_event_log(request: Request):
    """Convert a JSON Lines file (one object per line) to CSV for the ordinary CSV import. Nothing is stored."""
    from . import event_log_jsonl as jsonl
    _require_dashboard(request)
    with tempfile.SpooledTemporaryFile(max_size=8 << 20, dir=str(DATA_DIR)) as spool:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > jsonl.MAX_BYTES:
                raise HTTPException(413, "the file is larger than the supported limit")
            spool.write(chunk)
        spool.seek(0)
        try:
            result = await run_in_threadpool(jsonl.to_csv, spool)
        except jsonl.JsonlError as exc:
            raise HTTPException(422, str(exc)) from None
    # Conversion may outlive the dashboard session; refuse revoked results.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/parquet-to-csv")
async def convert_parquet_event_log(request: Request):
    """Convert a Parquet file to CSV for the ordinary CSV import. Nothing is stored."""
    from . import event_log_parquet as parquet
    _require_dashboard(request)
    with tempfile.SpooledTemporaryFile(max_size=8 << 20, dir=str(DATA_DIR)) as spool:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > parquet.MAX_BYTES:
                raise HTTPException(413, "the file is larger than the supported limit")
            spool.write(chunk)
        spool.seek(0)
        try:
            result = await run_in_threadpool(parquet.to_csv, spool, folder=DATA_DIR)
        except parquet.ParquetError as exc:
            raise HTTPException(422, str(exc)) from None
    # Conversion may outlive the dashboard session; refuse revoked results.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/timestamp-formats")
async def detect_timestamp_formats(request: Request, column: str = Query(min_length=1, max_length=200),
                                   delimiter: str = Query(default=",", max_length=1),
                                   time_column: str = Query(default="", max_length=200)):
    """Which known timestamp formats read every value of one column, from the start of a CSV file (body,
    at most 256 KB). Nothing is stored."""
    from . import event_log_timestamp_formats as formats
    _require_dashboard(request)
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > 256 * 1024 - len(body):
            raise HTTPException(413, "send at most the first 256 KB of the file")
        body.extend(chunk)
    try:
        samples = formats.sample_column(body.decode("utf-8", errors="replace"), "\t" if delimiter == "t" else delimiter, column,
                                        time_column=time_column)
        result = await run_in_threadpool(formats.detect, samples)
    except formats.TimestampFormatError as exc:
        raise HTTPException(422, str(exc)) from None
    # Conversion may outlive the dashboard session; refuse revoked results.
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})
