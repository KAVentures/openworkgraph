"""Local columnar workspace for large business event logs (CSV, XES, OCEL 2.0).

The bounded CSV preview (``process_mining_csv``) stays the quick path for small
exports. This workspace handles multi-million-event logs with DuckDB on this
computer only: logs are imported explicitly by the user, never uploaded, and can
be deleted. Every query takes a *case notion* (an object type); flat logs use the
single object type ``case``, OCEL logs can be analysed per object type.

Derived results describe the supplied log. They are not verified business
workflows, causes, policies or permission to act.
"""
from __future__ import annotations

import csv
from contextlib import nullcontext
import json
import gzip
import os
import zlib
from pathlib import Path
import re
import secrets
import tempfile
import threading
from datetime import datetime, timezone
from typing import IO, TYPE_CHECKING, Any, Iterator, Callable

if TYPE_CHECKING:
    import duckdb

from shared.event_log_formats import (
    CASE_TYPE, RESOURCE_PRESENCE_WHITESPACE, MAX_ATTRIBUTE_VALUE, MAX_ATTRIBUTES, MAX_OBJECT_ATTRIBUTE_VALUES,
    EventLogFormatError, EventRecord,
    ObjectRecord, ReadStats,
    read_csv, read_csv_header, read_ocel_json, read_ocel_xml, read_xes, write_csv, write_csv_attributes, write_jsonl, write_ocel_json,
    write_ocel_xml, write_xes,
)

from shared.event_log_formats import TRAILING_UNNAMED, TRAILING_VALUES
from .db import DATA_DIR
from . import event_log_source_identity as source_identity
from . import event_log_object_relationships as object_relationships
from . import event_log_timestamp_formats as timestamp_formats
from . import event_log_same_source as same_source
from . import observed_execution_log_sources as observed_sources


def _remember_missing_pandas() -> None:
    """Make a missing pandas fail fast for DuckDB.

    When a query binds a Python list (``unnest(?)``), DuckDB tries ``import pandas`` once per
    value. Without pandas installed, each attempt searches every import path again: on a
    1.2-million-event log, trace clustering spent five of every six seconds in failed imports.
    Recording the module as absent makes those attempts fail immediately. Nothing changes when
    pandas is installed.
    """
    import importlib.util
    import sys
    if "pandas" not in sys.modules and importlib.util.find_spec("pandas") is None:
        sys.modules["pandas"] = None  # type: ignore[assignment]


_remember_missing_pandas()

MAX_LOGS = 50
MAX_IMPORT_BYTES = 4 * 1024 * 1024 * 1024
_LOG_ID = re.compile(r"^log_[0-9a-f]{16}$")
_NAME = re.compile(r"^[^\x00-\x1f<>]{1,120}$")
_SEP = "\x1f"
_LOCK = threading.RLock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS logs (
  log_id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, source_format VARCHAR NOT NULL,
  imported_at TIMESTAMP NOT NULL, events BIGINT NOT NULL, objects BIGINT NOT NULL,
  rejected_events BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS connector_bundle_import_receipts (
 log_id VARCHAR NOT NULL, revision INTEGER NOT NULL,
 bundle_sha256 VARCHAR NOT NULL, request_id VARCHAR NOT NULL UNIQUE, definition VARCHAR NOT NULL,
 PRIMARY KEY(log_id,revision), UNIQUE(log_id,bundle_sha256)
);
CREATE TABLE IF NOT EXISTS events (
  log_id VARCHAR NOT NULL, event_id VARCHAR NOT NULL, activity VARCHAR NOT NULL,
  ts TIMESTAMP NOT NULL, resource VARCHAR NOT NULL, attributes VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS objects (
  log_id VARCHAR NOT NULL, object_id VARCHAR NOT NULL, object_type VARCHAR NOT NULL,
  attributes VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS object_attribute_values (
  log_id VARCHAR NOT NULL, object_id VARCHAR NOT NULL, name VARCHAR NOT NULL, valid_from TIMESTAMP NOT NULL,
  value VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS event_objects (
  log_id VARCHAR NOT NULL, event_id VARCHAR NOT NULL, object_id VARCHAR NOT NULL,
  qualifier VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS log_appends (
  log_id VARCHAR NOT NULL, batch INTEGER NOT NULL, appended_at TIMESTAMP NOT NULL, source_format VARCHAR NOT NULL,
  added_events BIGINT NOT NULL, duplicate_events BIGINT NOT NULL, rejected_events BIGINT NOT NULL,
  added_objects BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS saved_analyses (
  log_id VARCHAR NOT NULL, analysis_id VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL,
  definition VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS metric_definitions (
  log_id VARCHAR NOT NULL, metric_id VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL, definition VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS cohort_metric_definitions (
  log_id VARCHAR NOT NULL, metric_id VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL,
  name VARCHAR NOT NULL, definition VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS quarantine (
  log_id VARCHAR NOT NULL, batch INTEGER NOT NULL, row_n BIGINT NOT NULL, reasons VARCHAR NOT NULL, row VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS quarantine_decisions (
  log_id VARCHAR NOT NULL, decided_at TIMESTAMP NOT NULL, decision VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS filter_sets (
  log_id VARCHAR NOT NULL, set_id VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL, definition VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS object_rule_sets (
  log_id VARCHAR NOT NULL, set_id VARCHAR NOT NULL, name VARCHAR NOT NULL, revision INTEGER NOT NULL,
  created_at TIMESTAMP NOT NULL, updated_at TIMESTAMP NOT NULL, definition VARCHAR NOT NULL,
  PRIMARY KEY (log_id, set_id)
);
CREATE TABLE IF NOT EXISTS object_state_saved_checks (
  log_id VARCHAR NOT NULL, check_id VARCHAR NOT NULL, name VARCHAR NOT NULL, revision INTEGER NOT NULL,
  created_at TIMESTAMP NOT NULL, updated_at TIMESTAMP NOT NULL, definition VARCHAR NOT NULL,
  PRIMARY KEY (log_id, check_id), UNIQUE (log_id, name)
);
CREATE TABLE IF NOT EXISTS event_log_feeds (
  log_id VARCHAR NOT NULL, feed_id VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL, definition VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS event_log_feed_files (
  log_id VARCHAR NOT NULL, feed_id VARCHAR NOT NULL, name VARCHAR NOT NULL, sha256 VARCHAR NOT NULL, bytes BIGINT NOT NULL,
  processed_at TIMESTAMP NOT NULL, outcome VARCHAR NOT NULL, detail VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS case_attribute_uploads (
  log_id VARCHAR NOT NULL, upload_id VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL, record VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS case_attribute_upload_changes (
  log_id VARCHAR NOT NULL, upload_id VARCHAR NOT NULL, upload_order BIGINT NOT NULL,
  object_id VARCHAR NOT NULL, column_name VARCHAR NOT NULL,
  previous_present BOOLEAN NOT NULL, previous_value JSON, applied_value JSON NOT NULL
);
CREATE TABLE IF NOT EXISTS event_log_agent_run_sources (
    log_id VARCHAR PRIMARY KEY, include_model_calls BOOLEAN NOT NULL, created_at TIMESTAMP NOT NULL,
    last_refreshed_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS event_log_agent_tag_grants (
  log_id VARCHAR NOT NULL, granted_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS event_log_agent_shares (
  log_id VARCHAR NOT NULL, level VARCHAR NOT NULL, granted_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS log_quality (
  log_id VARCHAR NOT NULL, batch INTEGER NOT NULL, created_at TIMESTAMP NOT NULL, report VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery_snapshots (
  log_id VARCHAR NOT NULL, reference VARCHAR PRIMARY KEY, created_at TIMESTAMP NOT NULL, payload VARCHAR NOT NULL
);
CREATE INDEX IF NOT EXISTS discovery_snapshots_by_log ON discovery_snapshots(log_id);
CREATE TABLE IF NOT EXISTS signal_rules (
  log_id VARCHAR NOT NULL, rule_id VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL,
  definition VARCHAR NOT NULL, last_evaluated_at TIMESTAMP, last_state VARCHAR
);
CREATE TABLE IF NOT EXISTS reference_nets (
  log_id VARCHAR NOT NULL, net_id VARCHAR NOT NULL, name VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL,
  pnml VARCHAR NOT NULL, places INTEGER NOT NULL, transitions INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS domain_pack_installs (
  log_id VARCHAR NOT NULL, pack_id VARCHAR NOT NULL, installed_at TIMESTAMP NOT NULL, definition VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS signal_snoozes (
  log_id VARCHAR NOT NULL, rule_id VARCHAR NOT NULL,
  state_fingerprint VARCHAR NOT NULL, until_at TIMESTAMP NOT NULL,
  PRIMARY KEY(log_id, rule_id)
);
CREATE TABLE IF NOT EXISTS signal_reviews (
  log_id VARCHAR NOT NULL, rule_id VARCHAR NOT NULL,
  state_fingerprint VARCHAR NOT NULL, acknowledged_at TIMESTAMP NOT NULL,
  PRIMARY KEY(log_id, rule_id)
);
CREATE TABLE IF NOT EXISTS signal_transitions (
  log_id VARCHAR NOT NULL, rule_id VARCHAR NOT NULL,
  transition_id VARCHAR PRIMARY KEY, occurred_at TIMESTAMP NOT NULL,
  event_type VARCHAR NOT NULL, state_fingerprint VARCHAR NOT NULL
);
CREATE INDEX IF NOT EXISTS signal_transitions_by_log_time ON signal_transitions(log_id,occurred_at);
"""
# The date after which the owner wants a log deleted (event_log_expiry).
_SCHEMA += """
CREATE TABLE IF NOT EXISTS log_expiry (
  log_id VARCHAR NOT NULL, delete_after TIMESTAMP NOT NULL, set_at TIMESTAMP NOT NULL
);
"""

_SCHEMA += source_identity.SCHEMA + object_relationships.SCHEMA
# Stored structural snapshots keep independent source provenance.
_SCHEMA += observed_sources.SCHEMA

# Dated notes on a log's timeline (event_log_change_markers), such as "Automation went live".
_SCHEMA += """
CREATE TABLE IF NOT EXISTS change_markers (
  log_id VARCHAR NOT NULL, marker_id VARCHAR NOT NULL, marked_at TIMESTAMP NOT NULL, label VARCHAR NOT NULL,
  note VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL
);
"""
# Analyst case tags (event_log_case_tags); declared here so case filters can always refer to them.
_SCHEMA += """
CREATE TABLE IF NOT EXISTS case_tags (
  log_id VARCHAR NOT NULL, case_id VARCHAR NOT NULL, tag VARCHAR NOT NULL, note VARCHAR NOT NULL,
  tagged_at TIMESTAMP NOT NULL
);
"""
# Which agent tools read a shared log and when (event_log_agent_access); no parameters or answers.
_SCHEMA += """
CREATE TABLE IF NOT EXISTS agent_access_log (
  log_id VARCHAR NOT NULL, called_at TIMESTAMP NOT NULL, operation VARCHAR NOT NULL, outcome VARCHAR NOT NULL
);
"""
# The saved cost model of a log (event_log_costs): at most one per log, the analyst's own prices.
_SCHEMA += """
CREATE TABLE IF NOT EXISTS cost_models (
  log_id VARCHAR NOT NULL, model VARCHAR NOT NULL, saved_at TIMESTAMP NOT NULL
);
"""
# The owner's activity glossary (event_log_activity_glossary): what each activity means, who owns it, where it runs.
_SCHEMA += """
CREATE TABLE IF NOT EXISTS activity_notes (
  log_id VARCHAR NOT NULL, activity VARCHAR NOT NULL, description VARCHAR NOT NULL, owner_team VARCHAR NOT NULL,
  system VARCHAR NOT NULL, automation VARCHAR, updated_at TIMESTAMP NOT NULL
);
"""

DESCRIPTIVE_ONLY = {
    "derived_from_supplied_log": True,
    "verified_business_workflow": False,
    "causal_claims": False,
    "execution_authorized": False,
}


class EventLogWorkspaceError(ValueError):
    """Safe user-facing error; never echoes log content."""


def database_path() -> Path:
    return DATA_DIR / "event_logs.duckdb"


def _connect() -> duckdb.DuckDBPyConnection:
    try:
        import duckdb
    except ImportError:  # the local app keeps starting; only event-log features are unavailable
        raise EventLogWorkspaceError("event-log workspace requires the duckdb package; reinstall OpenWorkGraph") from None
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(path))
    conn.execute("SET enable_progress_bar = false")
    conn.execute(_SCHEMA)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return conn


def _check_log(conn: duckdb.DuckDBPyConnection, log_id: str) -> dict[str, Any]:
    if not _LOG_ID.fullmatch(str(log_id or "")):
        raise EventLogWorkspaceError("unknown event log")
    row = conn.execute("SELECT log_id, name, source_format, imported_at, events, objects, rejected_events "
                       "FROM logs WHERE log_id = ?", [log_id]).fetchone()
    if not row:
        raise EventLogWorkspaceError("unknown event log")
    result = {"log_id": row[0], "name": row[1], "source_format": row[2],
            "imported_at": row[3].isoformat() + "Z", "events": row[4],
            "objects": row[5], "rejected_events": row[6]}
    identity=source_identity.description(conn,log_id)
    if identity:result['source_identity']=identity
    result.update(object_relationships.metadata(conn,log_id))
    result.update(observed_sources.metadata(conn, log_id))
    from .enterprise_connector_bundle_import import metadata as bundle_metadata
    provenance=bundle_metadata(conn,log_id,result["events"])
    if provenance:result["connector_bundle_import"]=provenance
    return result


# ---------------------------------------------------------------- import

def _utc(stamp: datetime) -> str:
    return stamp.astimezone(timezone.utc).replace(tzinfo=None).isoformat(sep=" ")


def _stage(records: Iterator[EventRecord | ObjectRecord], folder: Path) -> tuple[Path, Path, Path, Path, Path]:
    paths = folder / "events.csv", folder / "objects.csv", folder / "links.csv", folder / "history.csv", folder / "object-relationships.csv"
    with paths[0].open("w", newline="", encoding="utf-8") as ev, \
            paths[1].open("w", newline="", encoding="utf-8") as ob, \
            paths[2].open("w", newline="", encoding="utf-8") as ln, \
            paths[3].open("w", newline="", encoding="utf-8") as hi, \
            paths[4].open("w", newline="", encoding="utf-8") as rel:
        ew, ow, lw, hw = csv.writer(ev), csv.writer(ob), csv.writer(ln), csv.writer(hi)
        rw=csv.writer(rel);relationship_rows=0
        for record in records:
            if isinstance(record, ObjectRecord):
                relationship_rows+=len(record.relationships)
                if relationship_rows>object_relationships.MAX_RELATIONSHIPS:
                    raise EventLogFormatError('The supplied object relationship count exceeds the supported limit')
                for target,qualifier in record.relationships:rw.writerow([record.object_id,target,qualifier])
                ow.writerow([record.object_id, record.object_type, json.dumps(record.attributes, ensure_ascii=False)])
                for name, stamp, value in record.history:
                    hw.writerow([record.object_id, name, _utc(stamp), value])
                continue
            ew.writerow([record.event_id, record.activity,
                         _utc(record.timestamp),
                         record.resource, json.dumps(record.attributes, ensure_ascii=False)])
            for object_id, qualifier in record.objects:
                lw.writerow([record.event_id, object_id, qualifier])
    return paths


def _load(conn: duckdb.DuckDBPyConnection, log_id: str, paths: tuple[Path, Path, Path, Path, Path]) -> None:
    opts = "header=false, quote='\"', escape='\"', delim=','"
    if paths[0].stat().st_size:
        conn.execute(f"""INSERT INTO events SELECT ?, c0, c1, c2::TIMESTAMP, coalesce(c3, ''), coalesce(c4, '{{}}') FROM read_csv(?, {opts},
            columns={{'c0':'VARCHAR','c1':'VARCHAR','c2':'VARCHAR','c3':'VARCHAR','c4':'VARCHAR'}})""",
                     [log_id, str(paths[0])])
    if paths[1].stat().st_size:
        conn.execute(f"""INSERT INTO objects SELECT ?, c0, c1, coalesce(c2, '{{}}') FROM read_csv(?, {opts},
            columns={{'c0':'VARCHAR','c1':'VARCHAR','c2':'VARCHAR'}})""", [log_id, str(paths[1])])
    # Validate globally in the columnar engine, preserving streaming XES memory
    # instead of retaining every event ID in a Python set. The caller rolls the
    # whole import back before any ambiguous identifier can reach a case query.
    for table,column in (("events","event_id"),("objects","object_id")):
        if conn.execute(f"SELECT 1 FROM {table} WHERE log_id=? GROUP BY {column} HAVING count(*)>1 LIMIT 1",[log_id]).fetchone():
            raise EventLogFormatError("event and object identifiers must be unique within a log; generated and supplied identifiers cannot collide")
    if paths[2].stat().st_size:
        conn.execute(f"""INSERT INTO event_objects SELECT DISTINCT ?, c0, c1, coalesce(c2, '') FROM read_csv(?, {opts},
            columns={{'c0':'VARCHAR','c1':'VARCHAR','c2':'VARCHAR'}})""", [log_id, str(paths[2])])
    if paths[3].stat().st_size:
        conn.execute(f"""INSERT INTO object_attribute_values SELECT DISTINCT ?, c0, c1, c2::TIMESTAMP, coalesce(c3, '')
            FROM read_csv(?, {opts}, columns={{'c0':'VARCHAR','c1':'VARCHAR','c2':'VARCHAR','c3':'VARCHAR'}})""",
                     [log_id, str(paths[3])])

    object_relationships.load_csv(conn,log_id,paths[4],opts)


MAX_QUARANTINED_ROWS = 10_000          # rejected rows kept per batch when the user asks to keep them
_OFFSET_RE = r"([Zz]|[+-][0-9]{2}:?[0-9]{2})$"
_DECISION = re.compile(r"^(Z|[+-](0[0-9]|1[0-4]):[0-5][0-9])$")


def naive_offset(mapping: dict[str, Any] | None) -> str:
    """The explicit UTC offset to assume for times written without one, or "" (reject such rows)."""
    value = (mapping or {}).get("naive_timestamp_offset") or ""
    if value and not (isinstance(value, str) and _DECISION.match(value)):
        raise EventLogFormatError("the offset for times without one must look like +01:00, -05:30 or Z")
    return value


def timestamp_format(mapping: dict[str, Any] | None) -> str:
    """The declared strptime pattern of the CSV timestamp column, or "" (ISO 8601)."""
    value = (mapping or {}).get("timestamp_format") or ""
    if not value:
        return ""
    try:
        return timestamp_formats.validate(value)
    except timestamp_formats.TimestampFormatError as exc:
        raise EventLogFormatError(str(exc)) from None


def timestamp_sql(raw: str, offset: str, pattern: str = "") -> str:
    """SQL for a TIMESTAMPTZ from text ``raw``: times with an explicit offset as written, times without
    one only under an explicit offset decision (otherwise NULL, which rejects the row). With a declared
    ``pattern`` every value must match it exactly."""
    if pattern:
        return timestamp_formats.timestamp_sql(raw, offset, pattern)
    # RFC 3339 also allows a lowercase "t" and "z"; DuckDB reads only the uppercase forms.
    iso = f"regexp_replace(regexp_replace(trim({raw}), '[zZ]$', '+00:00'), '^([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})t', '\\1T')"
    parsed = f"CASE WHEN regexp_matches(trim({raw}), '{_OFFSET_RE}') THEN try_cast({iso} AS TIMESTAMPTZ)"
    if offset:
        suffix = "+00:00" if offset == "Z" else offset
        parsed += (f" WHEN trim(coalesce({raw}, '')) <> '' THEN try_cast(strftime(try_cast(trim({raw}) AS TIMESTAMP),"
                   f" '%Y-%m-%d %H:%M:%S.%f') || '{suffix}' AS TIMESTAMPTZ)")
    return parsed + " END"


def _load_csv_fast(conn: duckdb.DuckDBPyConnection, log_id: str, path: Path, mapping: dict[str, Any],
                   reasons: dict[str, int] | None = None, keep_rejected: dict[str, int] | None = None) -> ReadStats:
    """Bulk CSV import in SQL, with the same rules as the streaming reader.

    With ``keep_rejected`` the mapped fields of up to MAX_QUARANTINED_ROWS rejected rows are left in the
    temporary table ``rejected_rows`` for the caller to store, and the dict receives the counts."""
    from . import event_log_encodings as encodings
    declared = encodings.encoding(mapping)
    if declared != "utf-8":
        # Read a UTF-8 copy; the caller's file (and its digest) stays the original bytes.
        converted = encodings.to_utf8(path, declared, DATA_DIR)
        try:
            return _load_csv_fast(conn, log_id, converted, {**mapping, "encoding": "utf-8"}, reasons, keep_rejected)
        finally:
            converted.unlink(missing_ok=True)
    offset = naive_offset(mapping)
    pattern = timestamp_format(mapping)
    has_offset = timestamp_formats.offset_present_sql("raw_ts", pattern)
    if pattern and not offset and not timestamp_formats.has_offset(pattern):
        raise EventLogFormatError("the timestamp format has no offset (%z), so also choose the offset these times use")
    identity_mode=source_identity.settings(mapping)
    delimiter = mapping.get("delimiter") or ","
    if delimiter not in {",", ";", "\t", "|"}:
        raise EventLogFormatError("unsupported delimiter")
    trimmed = _without_preamble(path, mapping)
    if trimmed is not None:
        copy, hinted = trimmed
        try:
            return _load_csv_fast(conn, log_id, copy, {**mapping, "header_row": 1, "delimiter": hinted or delimiter},
                                  reasons, keep_rejected)
        finally:
            copy.unlink(missing_ok=True)
    columns = [mapping.get(k) or "" for k in ("case_column", "activity_column", "timestamp_column")]
    resource = mapping.get("resource_column") or ""
    # An optional time-of-day column is joined to the timestamp (date) column, for exports that split them.
    clock = mapping.get("time_column") or ""
    if not all(columns):
        raise EventLogFormatError("case, activity and timestamp columns are required")
    if clock and clock == columns[2]:
        raise EventLogFormatError("the time-of-day column must differ from the timestamp (date) column")
    source = f"read_csv(?, header=true, names=?, delim='{delimiter}', all_varchar=true, sample_size=-1)"
    with path.open("r",encoding="utf-8-sig",newline="") as handle:
        original_header=read_csv_header(handle,delimiter)
    header = [row[0] for row in conn.execute(f"DESCRIBE SELECT * FROM {source}", [str(path),original_header]).fetchall()]
    if header!=original_header:
        raise EventLogFormatError("CSV column names must be preserved literally without automatic renaming")
    missing = [name for name in columns + ([resource] if resource else []) + ([clock] if clock else []) if name not in header]
    if missing:
        raise EventLogFormatError("missing required columns: " + ", ".join(sorted(missing))[:300])
    if identity_mode:source_identity.validate_columns(identity_mode,header)
    q = lambda name: 'source_rows."' + name.replace('"', '""') + '"'
    if TRAILING_UNNAMED in header and conn.execute(
            f"SELECT 1 FROM {source} AS source_rows WHERE trim(coalesce({q(TRAILING_UNNAMED)}, '')) <> '' LIMIT 1",
            [str(path), original_header]).fetchone():
        raise EventLogFormatError(TRAILING_VALUES)
    case, activity, stamp = (q(c) for c in columns)
    if clock:
        # "date time"; a missing time leaves the date alone, a missing date leaves the timestamp missing.
        stamp = (f"CASE WHEN trim(coalesce({stamp}, '')) = '' THEN NULL "
                 f"ELSE concat_ws(' ', trim({stamp}), nullif(trim(coalesce({q(clock)}, '')), '')) END")
    res = q(resource) if resource else "''"
    # Optional extra columns kept as event attributes, with the streaming reader's bounds.
    extra = list(dict.fromkeys(mapping.get("attribute_columns") or []))
    if len(extra) > MAX_ATTRIBUTES:
        raise EventLogFormatError(f"keep at most {MAX_ATTRIBUTES} attribute columns")
    unknown = [name for name in extra if name not in header]
    if unknown:
        raise EventLogFormatError("missing attribute columns: " + ", ".join(sorted(unknown))[:300])
    names: dict[str, str] = {}
    for column in extra:
        key = column.replace("\x00", "").strip()[:80]
        if key and key not in names.values() and column not in columns + [resource]:
            names[column] = key
    sql_literal = lambda text: "'" + text.replace("'", "''") + "'"
    attrs = ("json_object(" + ", ".join(
        f"{sql_literal(key)}, left(trim(replace(coalesce({q(column)}, ''), chr(0), '')), {MAX_ATTRIBUTE_VALUE})"
        for column, key in names.items()) + ")::VARCHAR") if names else "'{}'"
    if identity_mode and identity_mode.attributes_json_column:
        attrs=f'try_cast({q(identity_mode.attributes_json_column)} AS JSON)::VARCHAR'
    identity_columns=', '+identity_mode.expressions(q) if identity_mode else ''
    import duckdb
    try:
        conn.execute(f"""CREATE TEMP TABLE staged AS SELECT
              {case} AS case_id, {activity} AS activity,
              {timestamp_sql(stamp, offset, pattern)} AS ts,
              coalesce({res}, '') AS resource, {attrs} AS attributes, {stamp} AS raw_ts,
              row_number() OVER () AS n {identity_columns}
            FROM {source} AS source_rows""", [str(path),original_header])
    except duckdb.InvalidInputException as exc:
        if "invalid unicode" not in str(exc).lower():
            raise
        line = re.search(r"Line: ([0-9]+)", str(exc))
        raise EventLogFormatError("the file is not UTF-8 text" + (f" (line {line.group(1)})" if line else "") +
                                  "; choose its encoding (for example windows-1252)") from None
    if conn.execute("""SELECT count(*) FROM staged WHERE length(case_id)>200 OR length(activity)>200
        OR length(resource)>200 OR regexp_matches(concat_ws('',case_id,activity,resource),?)""",
        [r'[\x00-\x1f\x7f-\x9f\x{fffe}\x{ffff}]']).fetchone()[0]:
        raise EventLogFormatError("event-log identifiers and activity labels exceed their bounds or contain control characters")
    total = conn.execute("SELECT count(*) FROM staged").fetchone()[0]
    if reasons is not None:
        counts = conn.execute(f"""SELECT count(*) FILTER (WHERE case_id IS NULL OR trim(case_id) = ''),
              count(*) FILTER (WHERE activity IS NULL OR trim(activity) = ''),
              count(*) FILTER (WHERE raw_ts IS NULL OR trim(raw_ts) = ''),
              count(*) FILTER (WHERE trim(coalesce(raw_ts, '')) <> '' AND NOT {has_offset}),
              count(*) FILTER (WHERE trim(coalesce(raw_ts, '')) <> '' AND ts IS NULL AND {has_offset})
            FROM staged""").fetchone()
        reasons.update(zip(("missing_case", "missing_activity", "missing_timestamp",
                            "timestamp_without_utc_offset", "unparseable_timestamp"), counts))
        if offset:
            # Under an explicit decision, times without an offset are accepted; only unreadable ones are rejected.
            assumed, unreadable = conn.execute(f"""SELECT count(*) FILTER (WHERE ts IS NOT NULL),
                  count(*) FILTER (WHERE ts IS NULL) FROM staged WHERE trim(coalesce(raw_ts, '')) <> ''
                  AND NOT {has_offset}""").fetchone()
            reasons["timestamp_without_utc_offset"] = 0
            reasons["unparseable_timestamp"] += unreadable
            reasons["timestamps_with_assumed_offset"] = assumed
    invalid = "case_id IS NULL OR trim(case_id) = '' OR activity IS NULL OR trim(activity) = '' OR ts IS NULL"
    source_duplicates=source_identity.prepare_csv(conn,identity_mode,invalid) if identity_mode else 0
    if keep_rejected is not None:
        conn.execute(f"""CREATE OR REPLACE TEMP TABLE rejected_rows AS SELECT n,
              to_json(list_filter([
                CASE WHEN case_id IS NULL OR trim(case_id) = '' THEN 'missing_case' END,
                CASE WHEN activity IS NULL OR trim(activity) = '' THEN 'missing_activity' END,
                CASE WHEN raw_ts IS NULL OR trim(raw_ts) = '' THEN 'missing_timestamp'
                     WHEN ts IS NULL AND NOT {has_offset} AND '{offset}' = ''
                       THEN 'timestamp_without_utc_offset'
                     WHEN ts IS NULL THEN 'unparseable_timestamp' END], x -> x IS NOT NULL))::VARCHAR AS reasons,
              json_object('case', coalesce(case_id, ''), 'activity', coalesce(activity, ''),
                          'time', left(coalesce(raw_ts, ''), 200), 'resource', resource,
                          'attributes', attributes::JSON)::VARCHAR AS row
            FROM staged WHERE {invalid} ORDER BY n LIMIT {MAX_QUARANTINED_ROWS}""")
        kept_rows = conn.execute("SELECT count(*) FROM rejected_rows").fetchone()[0]
        total_bad = conn.execute(f"SELECT count(*) FROM staged WHERE {invalid}").fetchone()[0]
        keep_rejected.update(retained=kept_rows, not_retained=total_bad - kept_rows)
    conn.execute(f"DELETE FROM staged WHERE {invalid}")
    kept = conn.execute("SELECT count(*) FROM staged").fetchone()[0]
    # Raw control/length validation above must run before presence normalization.
    # DuckDB's one-argument trim handles ASCII spaces only; use the exact allowed
    # Unicode whitespace set from the shared streaming reader instead.
    conn.execute("""INSERT INTO events SELECT ?, 'e' || n, activity, timezone('UTC', ts),
                 CASE WHEN trim(resource, ?) = '' THEN '' ELSE resource END, attributes FROM staged""",
                 [log_id, RESOURCE_PRESENCE_WHITESPACE])
    case_type=source_identity.CASE_TYPE if identity_mode else CASE_TYPE
    conn.execute("INSERT INTO objects SELECT DISTINCT ?, case_id, ?, '{}' FROM staged", [log_id, case_type])
    conn.execute("INSERT INTO event_objects SELECT ?, 'e' || n, case_id, ? FROM staged", [log_id, case_type])
    objects = conn.execute("SELECT count(*) FROM objects WHERE log_id = ?", [log_id]).fetchone()[0]
    if identity_mode:source_identity.capture_csv_keys(conn,log_id)
    conn.execute("DROP TABLE staged")
    if identity_mode:return source_identity.SourceReadStats(events=kept,rejected_events=0,objects=objects,
        source_identity={'input_events':total,'duplicate_source_ids_skipped':source_duplicates})
    return ReadStats(events=kept, rejected_events=total - kept, objects=objects)


MAX_HEADER_ROW = 50
_SEP_HINT = re.compile(r"^\ufeff?sep=([,;|\t])\r?\n?$")


def _without_preamble(path: Path, mapping: dict[str, Any]) -> tuple[Path, str] | None:
    """A copy of the CSV without the lines above its header, and the delimiter a ``sep=`` line names.

    ``header_row`` (1-based, default 1) says which line holds the column names, for exports that put a
    title or export date above them. Excel's delimiter hint (a first line ``sep=;``) is skipped
    automatically and its delimiter used. Returns None when nothing is to be skipped."""
    header_row = mapping.get("header_row")
    header_row = 1 if header_row in (None, "") else header_row
    if isinstance(header_row, bool) or not isinstance(header_row, int) or not 1 <= header_row <= MAX_HEADER_ROW:
        raise EventLogFormatError(f"the header row must be a line number from 1 to {MAX_HEADER_ROW}")
    with path.open("rb") as raw:
        first = raw.readline(64)
    hint = _SEP_HINT.match(first.decode("utf-8", "replace"))
    skip = header_row - 1 if header_row > 1 else (1 if hint else 0)
    if not skip:
        return None
    handle, target = tempfile.mkstemp(prefix="owg-csv-header-", suffix=".csv", dir=str(DATA_DIR))
    try:
        with open(handle, "wb") as out, path.open("rb") as raw:
            for _ in range(skip):
                if not raw.readline(1 << 20):
                    raise EventLogFormatError("the file has fewer lines than the header row")
            while chunk := raw.read(1 << 20):
                out.write(chunk)
    except BaseException:
        os.unlink(target)
        raise
    return Path(target), (hint.group(1) if hint and header_row in (1, 2) else "")


def _ingest(conn: duckdb.DuckDBPyConnection, log_id: str, upload: Path, folder: Path, source_format: str,
            mapping: dict[str, Any] | None, reasons: dict[str, int] | None = None,
            keep_rejected: dict[str, int] | None = None) -> ReadStats:
    if source_format == "csv":
        return _load_csv_fast(conn, log_id, upload, mapping or {}, reasons, keep_rejected)
    if source_identity.settings(mapping):raise EventLogFormatError('Supplied source event identity mode is supported only for CSV')
    if (mapping or {}).get("keep_rejected") or (mapping or {}).get("timestamp_format"):
        raise EventLogWorkspaceError("keeping rejected rows and declaring a timestamp format are available for CSV only")
    # An explicit offset decision also reads XES/OCEL times written without one (as PM4Py writes naive times).
    stats = ReadStats(assumed_offset=naive_offset(mapping))
    with upload.open("rb") as raw:
        reader = {"xes": read_xes, "ocel": read_ocel_json, "ocelxml": read_ocel_xml}[source_format](raw, stats=stats)
        paths = _stage(reader, folder)
    _load(conn, log_id, paths)
    return stats


def _receive(source: IO[bytes], folder: Path) -> Path:
    os.chmod(folder, 0o700)
    upload = folder / "upload"
    size = 0
    with upload.open("wb") as handle:
        while chunk := source.read(1 << 20):
            size += len(chunk)
            if size > MAX_IMPORT_BYTES:
                raise EventLogWorkspaceError("event log is larger than the supported limit")
            handle.write(chunk)
    return _gunzip(upload)


def _gunzip(upload: Path) -> Path:
    """A gzip-compressed upload (``log.xes.gz``, ``events.csv.gz``) is decompressed before it is read.

    The decompressed size is bounded by the same limit as an uncompressed upload, so a small file
    cannot expand without limit. Digests in the quality report then describe the decompressed bytes,
    so the same log compressed or not is recognised as the same file.
    """
    with upload.open("rb") as handle:
        if handle.read(2) != b"\x1f\x8b":
            return upload
    plain = upload.with_name("upload.plain")
    size = 0
    try:
        with gzip.open(upload, "rb") as packed, plain.open("wb") as out:
            while chunk := packed.read(1 << 20):
                size += len(chunk)
                if size > MAX_IMPORT_BYTES:
                    raise EventLogWorkspaceError("the decompressed event log is larger than the supported limit")
                out.write(chunk)
    except (OSError, EOFError, zlib.error):
        raise EventLogWorkspaceError("the file looks gzip-compressed but could not be decompressed") from None
    upload.unlink()
    return plain.rename(upload)


def import_log(source: IO[bytes], *, name: str, source_format: str, mapping: dict[str, Any] | None = None,
               _transaction_hook: Callable | None = None,
               _staging_parent: Path | None = None) -> dict[str, Any]:
    """Import an explicitly chosen local file. The source stream is read once."""
    if source_format not in {"csv", "xes", "ocel", "ocelxml"}:
        raise EventLogWorkspaceError("format must be csv, xes, ocel or ocelxml")
    if not isinstance(name, str) or not _NAME.fullmatch(name.strip()):
        raise EventLogWorkspaceError("a short log name is required")
    log_id = "log_" + secrets.token_hex(8)
    with _LOCK, tempfile.TemporaryDirectory(prefix="owg-eventlog-", dir=str(_staging_parent if _staging_parent is not None else DATA_DIR)) as tmp:
        folder = Path(tmp)
        upload = _receive(source, folder)
        conn = _connect()
        try:
            if conn.execute("SELECT count(*) FROM logs").fetchone()[0] >= MAX_LOGS:
                raise EventLogWorkspaceError("delete an event log before importing another")
            conn.execute("BEGIN")
            try:
                reasons: dict[str, int] = {}
                kept = {} if (mapping or {}).get("keep_rejected") else None
                stats = _ingest(conn, log_id, upload, folder, source_format, mapping, reasons, kept)
                if stats.events == 0:
                    if getattr(stats, "timestamps_without_offset", 0):
                        raise EventLogWorkspaceError(
                            "the file's times have no UTC offset; choose the offset they use (naive_timestamp_offset)")
                    raise EventLogWorkspaceError("no events with a case, activity and timezone-qualified time")
                _store_rejected(conn, log_id, 0, kept)
                conn.execute("INSERT INTO logs VALUES (?, ?, ?, ?, ?, ?, ?)",
                             [log_id, name.strip(), source_format, datetime.now(timezone.utc).replace(tzinfo=None),
                              stats.events, stats.objects, stats.rejected_events])
                if _transaction_hook is not None:
                    _transaction_hook(conn, log_id)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            report = _record_quality(conn, log_id, batch=0, kind="import", source_format=source_format,
                                     mapping=mapping, upload=upload, rows_accepted=stats.events,
                                     rows_rejected=stats.rejected_events,
                                     rejection_reasons=reasons if source_format == "csv" else None, kept=kept,
                                     **source_identity.metadata(conn,log_id,stats))
            return {**_check_log(conn, log_id), "quality": report, **_history_counts(source_format, stats),
                    **source_identity.metadata(conn,log_id,stats),
                    **same_source.matches(conn, log_id, 0)}
        except EventLogFormatError as exc:
            raise EventLogWorkspaceError(str(exc)) from None
        finally:
            conn.close()


_FINGERPRINT = """SELECT e.event_id, e.activity, e.ts, e.resource,
      list(eo.object_id ORDER BY eo.object_id) FILTER (WHERE eo.object_id IS NOT NULL) AS objs
    FROM events e LEFT JOIN event_objects eo ON eo.log_id = e.log_id AND eo.event_id = e.event_id
    WHERE e.log_id = ? {window} GROUP BY e.event_id, e.activity, e.ts, e.resource"""


def append_log(log_id: str, source: IO[bytes], *, source_format: str,
               mapping: dict[str, Any] | None = None, kind: str = "append",
               _transaction_hook: Callable | None = None,
               _staging_parent: Path | None = None) -> dict[str, Any]:
    """Add a newer export to a saved log, skipping events it already holds.

    An event already in the log (same activity, time, resource and linked
    objects) is counted as a duplicate, so overlapping exports can be appended
    repeatedly. Appended events get a batch prefix on their identifier. Objects
    already in the log keep their attributes. Everything happens in one
    transaction: a conflict leaves the log unchanged.
    """
    if source_format not in {"csv", "xes", "ocel", "ocelxml"}:
        raise EventLogWorkspaceError("format must be csv, xes, ocel or ocelxml")
    staging = "stg_" + secrets.token_hex(8)
    with _LOCK, tempfile.TemporaryDirectory(prefix="owg-eventlog-", dir=str(_staging_parent if _staging_parent is not None else DATA_DIR)) as tmp:
        folder = Path(tmp)
        conn = _connect()
        try:
            info = _check_log(conn, log_id)
            if info.get("observed_execution_snapshot"):
                raise EventLogWorkspaceError(
                    "Observed execution snapshots preserve their original rows. Create a new event log for additional observations."
                )
            object_relationships.validate_index(conn,log_id)
            upload = _receive(source, folder)
            conn.execute("BEGIN")
            try:
                reasons: dict[str, int] = {}
                kept = {} if (mapping or {}).get("keep_rejected") else None
                stats = _ingest(conn, staging, upload, folder, source_format, mapping, reasons, kept)
                if stats.events == 0:
                    raise EventLogWorkspaceError("no events with a case, activity and timezone-qualified time")
                batch = conn.execute("SELECT coalesce(max(batch), 0) + 1 FROM log_appends WHERE log_id = ?",
                                     [log_id]).fetchone()[0]
                prefix = f"a{batch}:"
                if isinstance(stats,source_identity.SourceReadStats):
                    source_identity.choose_append(conn,log_id,staging)
                else:
                    low, high = conn.execute("SELECT min(ts), max(ts) FROM events WHERE log_id = ?", [staging]).fetchone()
                    conn.execute(f"CREATE OR REPLACE TEMP TABLE new_fp AS {_FINGERPRINT.format(window='')}", [staging])
                    conn.execute(f"CREATE OR REPLACE TEMP TABLE old_fp AS {_FINGERPRINT.format(window='AND e.ts BETWEEN ? AND ?')}",
                                 [log_id, low, high])
                    conn.execute("""CREATE OR REPLACE TEMP TABLE keep AS SELECT n.event_id FROM new_fp n
                        WHERE NOT EXISTS (SELECT 1 FROM old_fp o WHERE o.activity = n.activity AND o.ts = n.ts
                          AND o.resource = n.resource AND o.objs IS NOT DISTINCT FROM n.objs)""")
                added = conn.execute("SELECT count(*) FROM keep").fetchone()[0]
                conn.execute("""INSERT INTO events SELECT ?, ? || e.event_id, e.activity, e.ts, e.resource, e.attributes
                    FROM events e JOIN keep k ON k.event_id = e.event_id WHERE e.log_id = ?""", [log_id, prefix, staging])
                conn.execute("""INSERT INTO event_objects SELECT ?, ? || l.event_id, l.object_id, l.qualifier
                    FROM event_objects l JOIN keep k ON k.event_id = l.event_id WHERE l.log_id = ?""",
                             [log_id, prefix, staging])
                new_objects = conn.execute("""INSERT INTO objects SELECT ?, s.object_id, s.object_type, s.attributes
                    FROM objects s WHERE s.log_id = ? AND NOT EXISTS (SELECT 1 FROM objects t WHERE t.log_id = ?
                      AND t.object_id = s.object_id AND t.object_type = s.object_type)""",
                                           [log_id, staging, log_id]).fetchone()[0]
                for table, column in (("events", "event_id"), ("objects", "object_id")):
                    if conn.execute(f"SELECT 1 FROM {table} WHERE log_id = ? GROUP BY {column} HAVING count(*) > 1 LIMIT 1",
                                    [log_id]).fetchone():
                        raise EventLogWorkspaceError(
                            "appended identifiers conflict with the saved log (for example an object with another type)")
                # Timed attribute values are added for new and existing objects: a newer export can carry
                # later changes. Values the log already holds (same name, time and value) are skipped.
                new_values, values_over_limit, values_over_names = _append_values(conn, log_id, staging)
                added_relationships=object_relationships.copy_append(conn,log_id,staging)
                if isinstance(stats,source_identity.SourceReadStats):
                    source_identity.copy_append_keys(conn,log_id,staging,prefix)
                elif conn.execute('SELECT 1 FROM event_source_namespaces WHERE log_id=? LIMIT 1',[log_id]).fetchone():
                    # An ID-less/OCEL append may add another case notion, but must
                    # never add unkeyed events to the managed source_case notion.
                    source_identity.validate_index(conn,log_id)
                for table in ("object_relationships", "event_source_keys", "event_source_namespaces", "event_objects", "events", "objects", "object_attribute_values"):
                    conn.execute(f"DELETE FROM {table} WHERE log_id = ?", [staging])
                duplicates = stats.events - added
                if isinstance(stats,source_identity.SourceReadStats):
                    duplicates+=stats.source_identity['duplicate_source_ids_skipped']
                    stats.source_identity['duplicate_source_ids_skipped']=duplicates
                _store_rejected(conn, log_id, batch, kept)
                conn.execute("INSERT INTO log_appends VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             [log_id, batch, datetime.now(timezone.utc).replace(tzinfo=None), source_format,
                              added, duplicates, stats.rejected_events, new_objects])
                conn.execute("""UPDATE logs SET events = (SELECT count(*) FROM events WHERE log_id = ?),
                    objects = (SELECT count(*) FROM objects WHERE log_id = ?), rejected_events = rejected_events + ?
                    WHERE log_id = ?""", [log_id, log_id, stats.rejected_events, log_id])
                if _transaction_hook is not None:
                    _transaction_hook(conn, log_id)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            report = _record_quality(conn, log_id, batch=batch, kind=kind, source_format=source_format,
                                     mapping=mapping, upload=upload, rows_accepted=added,
                                     rows_rejected=stats.rejected_events,
                                     rejection_reasons=reasons if source_format == "csv" else None,
                                     duplicates_skipped=duplicates, prefix=prefix, kept=kept,
                                     **source_identity.metadata(conn,log_id,stats))
            return {"log": _check_log(conn, log_id), "batch": batch, "added_events": added,
                    "duplicate_events_skipped": duplicates, "rejected_events": stats.rejected_events,
                    "added_objects": new_objects, "existing_object_attributes_kept": True,
                    **({'added_object_relationships':added_relationships} if object_relationships.count(conn,log_id) else {}),
                    **_history_counts(source_format, stats, added=new_values, over_limit=values_over_limit,
                                      over_names=values_over_names),
                    "appended_event_id_prefix": prefix, "quality": report,
                    **source_identity.metadata(conn,log_id,stats),
                    **same_source.matches(conn, log_id, batch)}
        except EventLogFormatError as exc:
            raise EventLogWorkspaceError(str(exc)) from None
        finally:
            conn.close()


def _append_values(conn: duckdb.DuckDBPyConnection, log_id: str, staging: str) -> tuple[int, int]:
    """Add the staged timed attribute values the log does not hold yet, keeping the per-object limit.

    As on import, each attribute's stored-value entry (the earliest value equal to the stored value) is
    exempt and the limit applies to the other values, counting those the object already has. An existing
    object also keeps at most MAX_ATTRIBUTES attribute names (stored or timed), so an OCEL export can carry
    every name and a re-import never drops a stored attribute. Returns (added, left out over the value
    limit, left out over the name limit)."""
    conn.execute("""CREATE OR REPLACE TEMP TABLE nv AS SELECT DISTINCT s.object_id, s.name, s.valid_from, s.value
        FROM object_attribute_values s WHERE s.log_id = ? AND NOT EXISTS (SELECT 1 FROM object_attribute_values t
          WHERE t.log_id = ? AND t.object_id = s.object_id AND t.name = s.name AND t.valid_from = s.valid_from
            AND t.value = s.value)""", [staging, log_id])
    conn.execute("""CREATE OR REPLACE TEMP TABLE nvs AS SELECT o.object_id, j.key AS name,
          json_extract_string(j.value, '$') AS stored
        FROM objects o, json_each(o.attributes) j WHERE o.log_id = ? AND o.object_id IN (SELECT object_id FROM nv)""",
                 [log_id])
    conn.execute("""CREATE OR REPLACE TEMP TABLE nvn AS SELECT object_id, name FROM nvs UNION
        SELECT object_id, name FROM object_attribute_values WHERE log_id = ? AND object_id IN (SELECT object_id FROM nv)""",
                 [log_id])
    conn.execute(f"""CREATE OR REPLACE TEMP TABLE nvx AS SELECT n.object_id, n.name FROM (
          SELECT object_id, name, row_number() OVER (PARTITION BY object_id ORDER BY name) AS k
          FROM (SELECT DISTINCT object_id, name FROM nv) WHERE (object_id, name) NOT IN (SELECT object_id, name FROM nvn)) n
        LEFT JOIN (SELECT object_id, count(*) AS names FROM nvn GROUP BY 1) e ON e.object_id = n.object_id
        WHERE n.k > {MAX_ATTRIBUTES} - coalesce(e.names, 0)""")
    names_left_out = conn.execute("""DELETE FROM nv WHERE (object_id, name) IN (SELECT object_id, name FROM nvx)""").fetchone()[0]
    conn.execute("""CREATE OR REPLACE TEMP TABLE nvo AS SELECT v.object_id,
          count(*) - count(DISTINCT v.name) FILTER (WHERE v.value = s.stored) AS others
        FROM object_attribute_values v LEFT JOIN nvs s ON s.object_id = v.object_id AND s.name = v.name
        WHERE v.log_id = ? AND v.object_id IN (SELECT object_id FROM nv) GROUP BY 1""", [log_id])
    conn.execute("""CREATE OR REPLACE TEMP TABLE nvr AS SELECT n.*, coalesce(n.value = s.stored, false)
          AND NOT EXISTS (SELECT 1 FROM object_attribute_values t WHERE t.log_id = ? AND t.object_id = n.object_id
            AND t.name = n.name AND t.value = s.stored)
          AND row_number() OVER (PARTITION BY n.object_id, n.name, n.value ORDER BY n.valid_from) = 1 AS head
        FROM nv n LEFT JOIN nvs s ON s.object_id = n.object_id AND s.name = n.name""", [log_id])
    conn.execute(f"""CREATE OR REPLACE TEMP TABLE nvk AS SELECT r.*, head OR row_number() OVER (
          PARTITION BY r.object_id, head ORDER BY r.valid_from, r.name, r.value)
          <= {MAX_OBJECT_ATTRIBUTE_VALUES} - coalesce(o.others, 0) AS keep
        FROM nvr r LEFT JOIN nvo o ON o.object_id = r.object_id""")
    added = conn.execute("""INSERT INTO object_attribute_values SELECT ?, object_id, name, valid_from, value
        FROM nvk WHERE keep""", [log_id]).fetchone()[0]
    left_out = conn.execute("SELECT count(*) FROM nvk WHERE NOT keep").fetchone()[0]
    return added, left_out, names_left_out


def _history_counts(source_format: str, stats: ReadStats, added: int | None = None,
                    over_limit: int = 0, over_names: int = 0) -> dict[str, Any]:
    """Counts of timed object attribute values read from an OCEL file (other formats have none), and how many
    XES/OCEL times were read with an explicitly assumed offset."""
    assumed = ({"timestamps_with_assumed_offset": stats.timestamps_with_assumed_offset}
               if source_format != "csv" and getattr(stats, "assumed_offset", "") else
               {"timestamps_without_offset": stats.timestamps_without_offset}
               if source_format != "csv" and getattr(stats, "timestamps_without_offset", 0) else {})
    if source_format not in ("ocel", "ocelxml"):
        return assumed
    counts = {"read": stats.object_attribute_values,
              "without_timezone_qualified_time": stats.object_attribute_values_without_time,
              "over_per_object_limit": stats.object_attribute_values_over_limit + over_limit,
              "per_object_limit": MAX_OBJECT_ATTRIBUTE_VALUES,
              "per_object_limit_excludes_stored_values": True}
    if added is not None:
        counts["added"] = added
        counts["over_attribute_name_limit"] = over_names
        counts["attribute_name_limit"] = MAX_ATTRIBUTES
    return {"object_attribute_values": counts, **assumed}


def _store_rejected(conn: duckdb.DuckDBPyConnection, log_id: str, batch: int, kept: dict[str, int] | None) -> None:
    """Keep the rejected rows of this batch for review, inside the caller's transaction (opt-in only)."""
    if kept is None:
        return
    if kept.get("retained"):
        conn.execute("INSERT INTO quarantine SELECT ?, ?, n, reasons, row FROM rejected_rows", [log_id, batch])
    conn.execute("DROP TABLE IF EXISTS rejected_rows")


def _record_quality(conn: duckdb.DuckDBPyConnection, log_id: str, **details: Any) -> dict[str, Any] | None:
    """Store the batch's quality report after the events commit (it is twice as slow inside the import
    transaction). A failure here never undoes the import; the log then simply has no report."""
    from . import event_log_quality as quality
    try:
        conn.execute("BEGIN")
        report = quality.record(conn, log_id, **details)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        return None
    return _quality_summary(report)


def _quality_summary(report: dict[str, Any]) -> dict[str, Any]:
    d = report["diagnostics"]
    return {"batch": report["batch"], "content_sha256": report["content_sha256"],
            "transform_sha256": report["transform"]["transform_sha256"],
            "rejected_by_reason": report["rows"]["rejected_by_reason"],
            "duplicate_events": d["duplicate_events"],
            "events_sharing_a_timestamp_in_a_case": d["events_sharing_a_timestamp_in_a_case"],
            "events_without_resource": d["events_without_resource"],
            "timestamps_with_assumed_offset": report["rows"].get("timestamps_with_assumed_offset", 0),
            "rejected_rows_kept_for_review": report["rows"].get("rejected_rows_kept_for_review", 0),
            **({'source_identity':report['source_identity']} if 'source_identity' in report else {})}


def append_history(log_id: str) -> dict[str, Any]:
    with _LOCK:
        conn = _connect()
        try:
            _check_log(conn, log_id)
            rows = conn.execute("""SELECT batch, appended_at, source_format, added_events, duplicate_events,
                rejected_events, added_objects FROM log_appends WHERE log_id = ? ORDER BY batch""", [log_id]).fetchall()
        finally:
            conn.close()
    return {"appends": [{"batch": b, "appended_at": t.isoformat() + "Z", "source_format": f, "added_events": a,
                         "duplicate_events_skipped": d, "rejected_events": r, "added_objects": o}
                        for b, t, f, a, d, r, o in rows]}


def rename_log(log_id: str, name: Any) -> dict[str, Any]:
    """Give a saved log a new name; the same rule as at import. Events and analyses are unchanged."""
    if not isinstance(name, str) or not _NAME.fullmatch(name.strip()):
        raise EventLogWorkspaceError("a short log name is required")
    with _LOCK:
        conn = _connect()
        try:
            _check_log(conn, log_id)
            conn.execute("UPDATE logs SET name = ? WHERE log_id = ?", [name.strip(), log_id])
            return {"renamed": True, **_check_log(conn, log_id)}
        finally:
            conn.close()


def list_logs() -> dict[str, Any]:
    with _LOCK:
        conn = _connect()
        try:
            ids = [r[0] for r in conn.execute("SELECT log_id FROM logs ORDER BY imported_at DESC").fetchall()]
            return {"logs": [_check_log(conn, i) for i in ids], "limit": MAX_LOGS,
                    "stored_on_this_computer_only": True}
        finally:
            conn.close()


def delete_log(log_id: str, *, only_if_expired_at: datetime | None = None) -> dict[str, Any]:
    """Delete a log and everything that belongs to it.

    With ``only_if_expired_at`` (automatic deletion, event_log_expiry) the log is deleted only if its deletion
    date is still at or before that time when checked under the workspace lock, in the same transaction as the
    deletion: an owner who clears or extends the date first always wins.
    """
    from .event_log_jobs import jobs
    if only_if_expired_at is None:
        # Cancel before waiting for the workspace lock held by a running query.
        jobs.erase_log(log_id)
    with _LOCK:
        conn = _connect()
        try:
            _check_log(conn, log_id)
            if only_if_expired_at is not None:
                row = conn.execute("SELECT delete_after FROM log_expiry WHERE log_id = ?", [log_id]).fetchone()
                if row is None or row[0] > only_if_expired_at:
                    return {"deleted": False, "log_id": log_id, "reason": "no longer due for deletion"}
            conn.execute("BEGIN")
            try:
                from .event_log_description import erase as erase_description
                erase_description(conn, log_id)          # in the deletion's transaction: no orphan note
                from .event_log_activity_mappings import erase as erase_mappings
                erase_mappings(conn, log_id)
                from .event_log_expiry import erase as erase_expiry
                erase_expiry(conn, log_id)
                from .event_log_folder_feeds import erase_log as erase_feeds
                from .event_log_case_notes import erase as erase_case_notes
                erase_case_notes(conn, log_id)
                feed_ids = erase_feeds(conn, log_id)
                from .event_log_change_markers import erase as erase_change_markers
                erase_change_markers(conn, log_id)       # in the deletion's transaction: no orphan markers
                from .jira_retained_profiles import forget_dataset
                forget_dataset(conn, log_id)
                from .enterprise_rest_feed import forget_dataset as forget_rest_dataset
                forget_rest_dataset(conn, log_id)
                from .sap_o2c_sync import forget_dataset as forget_sap_dataset
                forget_sap_dataset(conn, log_id)
                from .event_log_agent_access import erase as erase_agent_access
                erase_agent_access(conn, log_id)
                for table in ("connector_bundle_import_receipts", "object_relationships", "event_source_keys", "event_source_namespaces", "discovery_snapshots", "log_appends", "log_quality", "quarantine", "quarantine_decisions", "filter_sets", "object_rule_sets", "object_state_saved_checks",
                              "domain_pack_installs", "cohort_metric_definitions", "metric_definitions", "saved_analyses", "signal_snoozes", "signal_reviews", "signal_transitions", "signal_rules", "reference_nets", "case_tags", "case_attribute_upload_changes", "case_attribute_uploads", "event_log_agent_shares", "event_log_agent_tag_grants", "event_log_agent_run_sources", "observed_execution_log_sources", "cost_models", "activity_notes", "event_objects", "events", "objects",
                              "object_attribute_values",
                              "logs"):
                    conn.execute(f"DELETE FROM {table} WHERE log_id = ?", [log_id])
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            conn.execute("CHECKPOINT")
            from .event_log_prediction_snapshots import erase_log as erase_snapshots
            erase_snapshots(log_id)
            from .event_log_saved_reports import erase as erase_saved_reports
            erase_saved_reports(log_id)
            from .local_scheduler import forget_target
            for kind in ("event_log_signals", "event_log_report", "event_log_agent_runs"):
                forget_target(kind, log_id)
            for feed_id in feed_ids:
                forget_target("event_log_folder_feed", feed_id)
            # Revocation follows the source log itself. Remove stored webhook
            # credentials, pending notifications and delivered-state hashes.
            from .signal_notification_delivery import remove as remove_signal_delivery
            remove_signal_delivery(log_id)
            # Cover a submission racing with the first erasure while deletion waited for this lock.
            jobs.erase_log(log_id)
            return {"deleted": True, "log_id": log_id}
        finally:
            conn.close()


# ---------------------------------------------------------------- queries

def _case_type(conn: duckdb.DuckDBPyConnection, log_id: str, case_type: str | None) -> str:
    types = [r[0] for r in conn.execute("SELECT object_type FROM objects WHERE log_id = ? GROUP BY 1 ORDER BY count(*) DESC, 1",
                                        [log_id]).fetchall()]
    if not types:
        raise EventLogWorkspaceError("log has no case objects to select")
    if case_type:
        if case_type not in types:
            raise EventLogWorkspaceError("unknown object type for this log")
        return case_type
    return CASE_TYPE if CASE_TYPE in types else types[0]


_CASE_EVENTS = """
  SELECT eo.object_id AS case_id, e.activity, e.ts, e.resource, e.event_id, e.attributes
  FROM events e
  JOIN (SELECT DISTINCT log_id,event_id,object_id FROM event_objects) eo
    ON eo.log_id = e.log_id AND eo.event_id = e.event_id
  JOIN objects o ON o.log_id = eo.log_id AND o.object_id = eo.object_id
  WHERE e.log_id = ? AND o.object_type = ?
"""


def _query(log_id: str, case_type: str | None, fn, *, control=None) -> dict[str, Any]:
    with control.workspace_lock(_LOCK) if control is not None else _LOCK:
        conn = _connect()
        try:
            with control.connection(conn) if control is not None else nullcontext(conn) as query_conn:
                info = _check_log(query_conn, log_id)
                notion = _case_type(query_conn, log_id, case_type)
                # Materialize the case-notion projection once per request (temp, per connection).
                query_conn.execute(f"CREATE OR REPLACE TEMP TABLE ce AS {_CASE_EVENTS}", [log_id, notion])
                # Hidden activities match stored names, so they are removed before any mapping relabels them.
                from .event_log_hidden_activities import apply_to_case_events as hide_activities
                hidden = hide_activities(query_conn, log_id)
                from .event_log_activity_mappings import apply_to_case_events
                mapping = apply_to_case_events(query_conn, log_id)
                result = fn(query_conn)
                return {"log": info, "case_notion": notion, **result, **DESCRIPTIVE_ONLY,
                        **({"activity_mapping": mapping} if mapping else {}),
                        **({"hidden_activities": hidden} if hidden else {})}
        finally:
            conn.close()


def _query_filtered(log_id: str, case_type: str | None, cohort: dict[str, Any] | None, fn) -> dict[str, Any]:
    """``_query`` restricted to a case filter; a filtered result says how many cases there were before it."""
    from . import event_log_cohorts as cohorts
    chosen = cohorts.parse_cohort(cohort)

    def run(conn):
        before = conn.execute("SELECT count(DISTINCT case_id) FROM ce").fetchone()[0] if chosen else None
        cohorts.restrict(conn, chosen, log_id)
        result = fn(conn)
        return {**result, "cohort": cohorts.describe(chosen), "cases_before_filter": before} if chosen else result
    return _query(log_id, case_type, run)


def summary(log_id: str, case_type: str | None = None, cohort: dict[str, Any] | None = None) -> dict[str, Any]:
    def run(conn):
        events, cases, activities, first, last = conn.execute(
            "SELECT count(*), count(DISTINCT case_id), count(DISTINCT activity), min(ts), max(ts) FROM ce").fetchone()
        durations = conn.execute("""SELECT quantile_cont(d, 0.5), quantile_cont(d, 0.9), avg(d) FROM (
            SELECT epoch(max(ts) - min(ts)) AS d FROM ce GROUP BY case_id)""").fetchone()
        return {"events": events, "cases": cases, "activities": activities,
                "first_event_at": first.isoformat() + "Z" if first else None,
                "last_event_at": last.isoformat() + "Z" if last else None,
                "case_duration_seconds": {"median": durations[0], "p90": durations[1], "mean": durations[2]}}
    return _query_filtered(log_id, case_type, cohort, run)


def object_types(log_id: str) -> dict[str, Any]:
    """Object-centric overview: types, counts, lifecycle activities and co-occurring types."""
    with _LOCK:
        conn = _connect()
        try:
            info = _check_log(conn, log_id)
            types = conn.execute("""SELECT o.object_type, count(DISTINCT o.object_id), count(eo.event_id)
                FROM objects o LEFT JOIN event_objects eo ON eo.log_id = o.log_id AND eo.object_id = o.object_id
                WHERE o.log_id = ? GROUP BY 1 ORDER BY 2 DESC, 1""", [log_id]).fetchall()
            relations = conn.execute("""WITH event_types AS (
                SELECT DISTINCT eo.event_id, o.object_type FROM event_objects eo JOIN objects o
                  ON o.log_id=eo.log_id AND o.object_id=eo.object_id WHERE eo.log_id=?)
                SELECT a.object_type, b.object_type, count(*)
                FROM event_types a JOIN event_types b
                  ON a.event_id = b.event_id AND a.object_type < b.object_type
                GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 50""", [log_id]).fetchall()
            return {"log": info, "object_types": [{"object_type": t, "objects": n, "event_links": e} for t, n, e in types],
                    "shared_events_between_types": [{"types": [a, b], "events": n} for a, b, n in relations],
                    **DESCRIPTIVE_ONLY}
        finally:
            conn.close()


def variants(log_id: str, case_type: str | None = None, limit: int = 20,
             cohort: dict[str, Any] | None = None) -> dict[str, Any]:
    limit = max(1, min(int(limit), 200))
    def run(conn):
        rows = conn.execute(f"""WITH v AS (
              SELECT case_id, list(activity ORDER BY ts, event_id) AS path,
                     epoch(max(ts) - min(ts)) AS duration
              FROM ce GROUP BY case_id)
            SELECT path, count(*) AS cases, quantile_cont(duration, 0.5) AS median_duration
            FROM v GROUP BY path ORDER BY cases DESC, path LIMIT {limit}""").fetchall()
        total, distinct = conn.execute(f"""SELECT count(*), count(DISTINCT path) FROM (
            SELECT list(activity ORDER BY ts, event_id) AS path FROM ce GROUP BY case_id)""").fetchone()
        return {"cases": total, "distinct_variants": distinct, "variants": [
            {"path": path, "cases": n, "share": round(n / total, 6) if total else 0,
             "median_duration_seconds": d} for path, n, d in rows]}
    return _query_filtered(log_id, case_type, cohort, run)


def directly_follows(log_id: str, case_type: str | None = None, limit: int = 200) -> dict[str, Any]:
    limit = max(1, min(int(limit), 2000))
    def run(conn):
        edges = conn.execute(f"""SELECT activity, nxt, count(*) AS n, count(DISTINCT case_id) AS cases,
              quantile_cont(gap, 0.5) AS median_gap FROM (
                SELECT case_id, activity,
                  lead(activity) OVER w AS nxt,
                  epoch((lead(ts) OVER w) - ts) AS gap
                FROM ce WINDOW w AS (PARTITION BY case_id ORDER BY ts, event_id))
            WHERE nxt IS NOT NULL GROUP BY 1, 2 ORDER BY n DESC, 1, 2 LIMIT {limit}""").fetchall()
        bounds = conn.execute("""SELECT kind, activity, count(*) FROM (
              SELECT 'start' AS kind, arg_min(activity, (ts, event_id)) AS activity FROM ce GROUP BY case_id
              UNION ALL SELECT 'end', arg_max(activity, (ts, event_id)) FROM ce GROUP BY case_id)
            GROUP BY 1, 2 ORDER BY 3 DESC""").fetchall()
        return {"edges": [{"from": a, "to": b, "transitions": n, "cases": c, "median_gap_seconds": g}
                          for a, b, n, c, g in edges],
                "start_activities": {a: n for k, a, n in bounds if k == "start"},
                "end_activities": {a: n for k, a, n in bounds if k == "end"},
                "gaps_are_observed_not_verified_waiting": True}
    return _query(log_id, case_type, run)


def activities(log_id: str, case_type: str | None = None, cohort: dict[str, Any] | None = None) -> dict[str, Any]:
    def run(conn):
        rows = conn.execute("""SELECT activity, count(*) AS events, count(DISTINCT case_id) AS cases,
              count(DISTINCT CASE WHEN per_case > 1 THEN case_id END) AS repeated_in_cases,
              count(DISTINCT nullif(resource, '')) AS resources
            FROM (SELECT *, count(*) OVER (PARTITION BY case_id, activity) AS per_case FROM ce)
            GROUP BY 1 ORDER BY events DESC, 1 LIMIT 500""").fetchall()
        return {"activities": [{"activity": a, "events": e, "cases": c, "repeated_in_cases": r, "resources": res,
                                "repetition_is_not_verified_rework": True} for a, e, c, r, res in rows]}
    return _query_filtered(log_id, case_type, cohort, run)


def case_events(log_id: str, case_type: str | None = None) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """All events grouped by case, ordered; used by exports and analytics."""
    for case_id, events, _ in _case_export_rows(log_id, case_type):
        yield case_id, events


def _case_export_rows(log_id, case_type, *, include_trace_attributes=False):
    with _LOCK:
        conn = _connect()
        try:
            _check_log(conn, log_id)
            notion = _case_type(conn, log_id, case_type)
            if include_trace_attributes:
                query = f"""SELECT o.object_id, c.activity, c.ts, c.resource, c.event_id, c.attributes, o.attributes
                    FROM objects o LEFT JOIN ({_CASE_EVENTS}) c ON c.case_id = o.object_id
                    WHERE o.log_id = ? AND o.object_type = ?
                    ORDER BY o.object_id, c.ts, c.event_id"""
                cursor = conn.execute(query, [log_id, notion, log_id, notion])
            else:
                cursor = conn.execute(_CASE_EVENTS + " ORDER BY case_id, ts, event_id", [log_id, notion])
            yield from _group_export_cursor(cursor)
        finally:
            conn.close()


def _event_attribute_names(conn, source: str, params: list[Any]) -> list[str]:
    """Sorted distinct event attribute names of the events in ``source`` (a parenthesised query)."""
    return [row[0] for row in conn.execute(f"""SELECT DISTINCT unnest(json_keys(attributes)) AS name
        FROM {source} source WHERE attributes IS NOT NULL ORDER BY name""", params).fetchall()]


def _group_export_cursor(cursor):
    """Read an ordered event projection one case at a time."""
    current, bucket, trace_attributes = None, [], {}
    while batch := cursor.fetchmany(10_000):
        for case_id, activity, ts, resource, event_id, attributes, *trace in batch:
            if case_id != current:
                if current is not None:
                    yield current, bucket, trace_attributes
                    bucket = []
                current = case_id
                trace_attributes = json.loads(trace[0] or "{}") if trace else {}
            if event_id is None:
                continue  # retain an empty trace in the attribute export
            bucket.append({"case_id": case_id, "activity": activity,
                           "timestamp": ts.replace(tzinfo=timezone.utc), "resource": resource,
                           "event_id": event_id, "attributes": json.loads(attributes or "{}")})
    if current is not None:
        yield current, bucket, trace_attributes


def _ocel_export_projection(conn, log_id, *, matching=False):
    """Read the whole log or the original events selected in dv_events."""
    object_filter = event_filter = attribute_filter = ""
    if matching:
        # Expand once to the objects linked to the selected events. Do not
        # bring in other events or objects through those objects' edges.
        conn.execute("""CREATE TEMP TABLE ocel_export_objects AS
            SELECT DISTINCT links.object_id FROM event_objects links
            SEMI JOIN dv_events selected USING (event_id)
            WHERE links.log_id = ?""", [log_id])
        object_filter = "AND object_id IN (SELECT object_id FROM ocel_export_objects)"
        attribute_filter = "AND o.object_id IN (SELECT object_id FROM ocel_export_objects)"
        event_filter = "AND event_id IN (SELECT event_id FROM dv_events)"
    # Refuse before writing anything: a re-import keeps MAX_ATTRIBUTES names per object.
    if conn.execute(f"""SELECT 1 FROM (SELECT object_id, name FROM object_attribute_values WHERE log_id = ? {object_filter}
            UNION SELECT o.object_id, j.key FROM objects o, json_each(o.attributes) j WHERE o.log_id = ? {attribute_filter})
            GROUP BY object_id HAVING count(*) > {MAX_ATTRIBUTES} LIMIT 1""", [log_id, log_id]).fetchone():
        raise EventLogWorkspaceError(
            f"an object has more than {MAX_ATTRIBUTES} attribute names, more than an OCEL re-import keeps; "
            "no OCEL file was written")
    try:
        relationships = object_relationships.export_map(conn, log_id, matching=matching)
    except EventLogFormatError as exc:
        raise EventLogWorkspaceError(str(exc)) from None
    history: dict[str, list[tuple[str, datetime, str]]] = {}
    for object_id, name, at, value in conn.execute(
            f"SELECT object_id, name, valid_from, value FROM object_attribute_values WHERE log_id = ? {object_filter} ORDER BY 1, 2, 3, 4",
            [log_id]).fetchall():
        history.setdefault(object_id, []).append((name, at.replace(tzinfo=timezone.utc), value))
    objects = [{"object_id": i, "object_type": t, "attributes": json.loads(a or "{}"),
                "history": history.get(i, []), "relationships": relationships.get(i, [])}
               for i, t, a in conn.execute("SELECT object_id, object_type, attributes FROM objects "
                                           f"WHERE log_id = ? {object_filter} ORDER BY 1", [log_id]).fetchall()]
    links: dict[str, list[tuple[str, str]]] = {}
    for event_id, object_id, qualifier in conn.execute(
            f"SELECT event_id, object_id, qualifier FROM event_objects WHERE log_id = ? {event_filter} ORDER BY 1, 2",
            [log_id]).fetchall():
        links.setdefault(event_id, []).append((object_id, qualifier))
    events = [{"event_id": i, "activity": a, "timestamp": ts.replace(tzinfo=timezone.utc), "resource": r or "",
               "attributes": json.loads(attr or "{}"), "objects": links.get(i, [])}
              for i, a, ts, r, attr in conn.execute(
                  "SELECT event_id, activity, ts, resource, attributes FROM events WHERE log_id = ? "
                  f"{event_filter} ORDER BY ts, event_id", [log_id]).fetchall()]
    return objects, events


def export_log(log_id: str, export_format: str, out: IO[str], case_type: str | None = None) -> None:
    if export_format in ('sourcecsv', 'sourcecsv-review'):
        with _LOCK:
            conn=_connect()
            try:
                _check_log(conn,log_id);notion=_case_type(conn,log_id,case_type)
                source_identity.export_csv(conn,log_id,notion,out,spreadsheet_review=export_format == 'sourcecsv-review')
            except EventLogFormatError as exc:raise EventLogWorkspaceError(str(exc)) from None
            finally:conn.close()
    elif export_format == "xes":
        write_xes(case_events(log_id, case_type), out)
    elif export_format == "xes-attributes":
        rows = _case_export_rows(log_id, case_type, include_trace_attributes=True)
        try:
            write_xes(rows, out, include_attributes=True)
        except EventLogFormatError as exc:
            raise EventLogWorkspaceError(str(exc)) from None
        finally:
            rows.close()
    elif export_format in ("csv", "csv-review"):
        write_csv((event for _, events in case_events(log_id, case_type) for event in events), out,
                  spreadsheet_review=export_format == "csv-review")
    elif export_format == "csv-attributes":
        with _LOCK:
            conn = _connect()
            try:
                _check_log(conn, log_id)
                names = _event_attribute_names(conn, f"({_CASE_EVENTS})", [log_id, _case_type(conn, log_id, case_type)])
            finally:
                conn.close()
        rows = _case_export_rows(log_id, case_type)
        try:
            write_csv_attributes((event for _, events, _ in rows for event in events), names, out)
        except EventLogFormatError as exc:
            raise EventLogWorkspaceError(str(exc)) from None
        finally:
            rows.close()
    elif export_format == "jsonl":
        write_jsonl((event for _, events in case_events(log_id, case_type) for event in events), out)
    elif export_format in ("ocel", "ocelxml"):
        with _LOCK:
            conn = _connect()
            try:
                _check_log(conn, log_id)
                objects, events = _ocel_export_projection(conn, log_id)
            finally:
                conn.close()
        (write_ocel_json if export_format == "ocel" else write_ocel_xml)(objects, events, out)
    else:
        raise EventLogWorkspaceError("export format must be csv, csv-attributes, jsonl, xes, ocel or ocelxml")


__all__ = [
    "EventLogWorkspaceError", "activities", "case_events", "delete_log", "directly_follows", "export_log",
    "import_log", "list_logs", "object_types", "summary", "variants", "database_path",
]
