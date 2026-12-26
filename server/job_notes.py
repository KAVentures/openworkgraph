"""What an AI app delivered, in a few words, so that it can look later whether its work held up.

People rarely tell their AI that they fixed something afterwards. So the app saves a short note when it hands over a
case, and compares it with the file or record the next time the job comes up. A note stays in the local database, is
deleted once the case is settled, and after 30 days at the latest. The person can turn notes off, which deletes them all.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import unquote

WAIT, KEPT, SHOWN = timedelta(hours=12), timedelta(days=30), 3
_FILE = re.compile(r"(.+?)\.(?:[a-z]{2,4}x?|[a-z]|md|7z|mp[34])(?!\w)", re.I)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _open(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA secure_delete=ON")  # what is deleted is also overwritten in the file
    conn.execute("CREATE TABLE IF NOT EXISTS job_notes (workflow_id TEXT NOT NULL, client TEXT NOT NULL, case_id TEXT NOT NULL, "
                 "saved_at TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(workflow_id, client, case_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS job_notes_off (only_row INTEGER PRIMARY KEY CHECK (only_row = 1))")
    conn.execute("DELETE FROM job_notes WHERE saved_at < ?", ((_now() - KEPT).isoformat(),))


def on(conn: sqlite3.Connection) -> bool:
    _open(conn)
    return conn.execute("SELECT 1 FROM job_notes_off").fetchone() is None


def turn(conn: sqlite3.Connection, wanted: bool) -> None:
    _open(conn)
    conn.execute("DELETE FROM job_notes_off")
    if not wanted:
        conn.execute("INSERT INTO job_notes_off VALUES (1)")
        conn.execute("DELETE FROM job_notes")


def save(conn: sqlite3.Connection, key: tuple[str, str, str], case: str, delivered: str, where: str) -> None:
    conn.execute("INSERT OR IGNORE INTO job_notes VALUES (?, ?, ?, ?, ?)", (*key, _now().isoformat(), json.dumps(
        {"case": case, "delivered": delivered, "where": where}, ensure_ascii=False)))


def waiting(conn: sqlite3.Connection, workflow_id: str, client: str) -> list[dict[str, Any]]:
    """The notes that are old enough for the person to have done something with the work, the oldest first."""
    _open(conn)
    found = conn.execute("SELECT saved_at, payload FROM job_notes WHERE workflow_id = ? AND client = ? AND saved_at <= ? "
                         "ORDER BY saved_at", (workflow_id, client, (_now() - WAIT).isoformat())).fetchall()
    return [{**json.loads(row[1]), "handed_over": row[0]} for row in found]


def saved(conn: sqlite3.Connection) -> int:
    _open(conn)
    return conn.execute("SELECT COUNT(*) FROM job_notes").fetchone()[0]


def too_early(note: dict[str, Any]) -> bool:
    return datetime.fromisoformat(note["handed_over"]) > _now() - WAIT


def find(conn: sqlite3.Connection, key: tuple[str, str, str]) -> dict[str, Any] | None:
    _open(conn)
    row = conn.execute("SELECT saved_at, payload FROM job_notes WHERE workflow_id = ? AND client = ? AND case_id = ?", key).fetchone()
    return {**json.loads(row[1]), "handed_over": row[0]} if row else None


def delete(conn: sqlite3.Connection, workflow_id: str, client: str | None = None, case_id: str | None = None) -> None:
    _open(conn)
    conn.execute("DELETE FROM job_notes WHERE workflow_id = ? AND client = coalesce(?, client) AND case_id = coalesce(?, case_id)",
                 (workflow_id, client, case_id))


def _names(where: str) -> set[str]:
    """What a window title would show of ``where``: the last part of a path or link, up to a file type, without that type."""
    last = re.split(r"[?#]", where.strip())[0] if "://" in where else where.strip()
    if "://" in last or re.match(r"(?:[a-z]:)?[\\/~.]", last, re.I):
        last = unquote(re.split(r"[\\/]", last.rstrip("\\/"))[-1])
    file = _FILE.search(last)
    name = (file.group(1) if file else last).strip()
    if len(name) < 4 and file:  # "C.py": too short to recognise without its type
        name = file.group(0).strip()
    return {name} if len(name) >= 4 else set()


def opened_since(note: dict[str, Any]) -> bool:
    """Whether a window with the work's name was in front on this computer after the hand-over.

    This is all the recording can add. It does not show what was changed, and never what happened elsewhere."""
    from shared.core.browser_title_privacy import protect_titles_at_rest

    from .db import rows

    # Names in recorded titles may have been replaced, so look for the work's name as it would have been stored too.
    names = _names(note["where"])
    names |= {str(protect_titles_at_rest({"window_title": name}).get("window_title") or "") for name in names}
    for name in filter(None, names):
        whole = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.I)
        found = rows("SELECT * FROM events WHERE source != 'agent' AND julianday(observed_at) >= julianday(?) "
                     "AND (instr(window_title, ?) OR instr(lower(window_title), lower(?))) LIMIT 500",
                     (note["handed_over"], name, name))
        if any(event.get("app") != "Excluded" and whole.search(str(event.get("window_title") or "")) for event in found):
            return True
    return False


__all__ = ["delete", "find", "on", "opened_since", "save", "saved", "too_early", "turn", "waiting"]
