"""Hosted freshness for one person's reviewed workflow; reads only that person's synced evidence."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from shared.knowledge_freshness import MAX_ROWS, assess, cited_refs, parse


def review_freshness(db: Any, *, organization_id: str, actor_id: str, record: dict[str, Any],
                     now: datetime | None = None, readable_since: str | None = None) -> dict[str, Any]:
    refs, saved = cited_refs(record), parse(record.get("saved_at"))
    cited: list[tuple[Any, Any, Any]] = []
    after: list[tuple[Any, Any, Any]] = []
    if refs and saved:
        marks = ",".join("?" * len(refs))
        with db.connect() as conn:
            cited = db._execute(conn, f"SELECT app, session_id, observed_at FROM evidence_events WHERE "
                                      f"organization_id = ? AND actor_id = ? AND event_id IN ({marks})",
                                (organization_id, actor_id, *refs)).fetchall()
            after = db._execute(conn, "SELECT app, session_id, observed_at FROM evidence_events WHERE "
                                      "organization_id = ? AND actor_id = ? AND observed_at >= ? "
                                      "ORDER BY observed_at LIMIT ?",
                                (organization_id, actor_id, saved.date().isoformat(), MAX_ROWS + 1)).fetchall()
    return assess(record, cited=cited, after=list(after), now=now, readable_since=readable_since)


__all__ = ["review_freshness"]
