"""Has a reviewed workflow drifted since the person last reviewed it?

Reviewed knowledge cites evidence by event ID. From the apps of those cited events this reads the same person's
synced evidence after the review and reports how much related activity happened since, and which apps now appear
in the same sessions that the cited evidence never touched. A new app in those sessions is a prompt to re-review,
not proof the procedure changed. Only the signed-in person's own synced evidence is read.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

MAX_REFS = 100
MAX_ROWS = 20_000


def _parse(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def review_freshness(db: Any, *, organization_id: str, actor_id: str, record: dict[str, Any],
                     now: datetime | None = None, readable_since: str | None = None) -> dict[str, Any]:
    """``readable_since`` is the caller's history floor; nothing earlier is read."""
    now = now or datetime.now(timezone.utc)
    saved = _parse(record.get("saved_at"))
    refs = [str(r) for r in (record.get("evidence_refs") or [])][:MAX_REFS]
    out: dict[str, Any] = {
        "workflow_id": record.get("workflow_id"),
        "revision": record.get("revision"),
        "reviewed_at": record.get("saved_at"),
        "days_since_review": round((now - saved).total_seconds() / 86400, 1) if saved else None,
        "cited_evidence_refs": len(refs),
        "freshness_basis": "apps of cited evidence; same person's synced evidence only",
        "drift_is_a_prompt_to_review_not_a_finding": True,
    }
    if not saved or not refs:
        out["status"] = "unknown_no_cited_evidence" if saved else "unknown_no_review_time"
        return out
    marks = ",".join("?" * len(refs))
    with db.connect() as conn:
        cited = db._execute(conn, f"SELECT app, session_id FROM evidence_events WHERE organization_id = ? "
                                  f"AND actor_id = ? AND event_id IN ({marks})",
                            (organization_id, actor_id, *refs)).fetchall()
        apps = sorted({str(a) for a, _ in cited if a})
        out["cited_evidence_found"] = len(cited)
        out["cited_apps"] = apps
        if not apps:
            out["status"] = "unknown_cited_evidence_unavailable"
            return out
        rows = db._execute(conn, "SELECT app, session_id, observed_at FROM evidence_events WHERE organization_id = ? "
                                 "AND actor_id = ? AND observed_at >= ? ORDER BY observed_at LIMIT ?",
                           (organization_id, actor_id, saved.date().isoformat(), MAX_ROWS + 1)).fetchall()
    out["rows_limit_reached"] = len(rows) > MAX_ROWS
    floor = _parse(readable_since) if readable_since else None
    after = [(str(a or ""), str(s or ""), t) for a, s, t in rows[:MAX_ROWS]
             if (_parse(t) or saved) > saved and (floor is None or (_parse(t) or saved) >= floor)]
    related_sessions = {s for a, s, _ in after if a in apps and s}
    cited_set = set(apps)
    new_apps = Counter(a for a, s, _ in after if s in related_sessions and a and a not in cited_set)
    out.update({
        "events_in_cited_apps_since_review": sum(1 for a, _, _ in after if a in cited_set),
        "sessions_touching_cited_apps_since_review": len(related_sessions),
        "new_apps_in_those_sessions": [{"app": app, "events": n} for app, n in new_apps.most_common(10)],
        "status": ("review_suggested" if new_apps else "no_related_activity_since_review"
                   if not related_sessions else "related_activity_without_new_apps"),
    })
    return out


__all__ = ["review_freshness"]
