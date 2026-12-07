"""Has a reviewed workflow drifted since the person last reviewed it? Pure assessment over already-read rows.

Reviewed knowledge cites evidence by event ID. From the apps of those cited events, ``assess`` reports how much
related activity happened after the review and which apps now appear in the same sessions that the cited evidence
never touched. A new app in those sessions is a prompt to re-review, not proof the procedure changed. Callers read
only rows the requester may see and pass their history floor; nothing earlier than the floor is counted.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any, Iterable

MAX_REFS = 100
MAX_ROWS = 20_000


def parse(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def cited_refs(record: dict[str, Any]) -> list[str]:
    return [str(r) for r in (record.get("evidence_refs") or [])][:MAX_REFS]


def assess(record: dict[str, Any], *, cited: Iterable[tuple[Any, Any, Any]], after: list[tuple[Any, Any, Any]],
           now: datetime | None = None, readable_since: str | None = None) -> dict[str, Any]:
    """``cited``/``after`` are (app, session_id, observed_at) rows; ``after`` should start at the review date and
    may hold one row more than MAX_ROWS to signal truncation."""
    now = now or datetime.now(timezone.utc)
    saved = parse(record.get("saved_at"))
    refs = cited_refs(record)
    floor = parse(readable_since) if readable_since else None
    out: dict[str, Any] = {
        "workflow_id": record.get("workflow_id"),
        "revision": record.get("revision"),
        "reviewed_at": record.get("saved_at"),
        "days_since_review": round((now - saved).total_seconds() / 86400, 1) if saved else None,
        "cited_evidence_refs": len(refs),
        "readable_since": readable_since,
        "freshness_basis": "apps of cited evidence; only evidence the requester may read",
        "drift_is_a_prompt_to_review_not_a_finding": True,
    }
    if not saved or not refs:
        out["status"] = "unknown_no_cited_evidence" if saved else "unknown_no_review_time"
        return out

    def readable(stamp: Any) -> bool:
        at = parse(stamp)
        return at is not None and (floor is None or at >= floor)

    visible_cited = [(a, s) for a, s, t in cited if readable(t)]
    apps = sorted({str(a) for a, _ in visible_cited if a})
    out["cited_evidence_found"] = len(visible_cited)
    out["cited_apps"] = apps
    if not apps:
        out["status"] = "unknown_cited_evidence_unavailable"
        return out
    out["rows_limit_reached"] = len(after) > MAX_ROWS
    rows = [(str(a or ""), str(s or ""), t) for a, s, t in after[:MAX_ROWS]
            if readable(t) and parse(t) > saved]
    cited_set = set(apps)
    sessions = {s for a, s, _ in rows if a in cited_set and s}
    new_apps = Counter(a for a, s, _ in rows if s in sessions and a and a not in cited_set)
    out.update({
        "events_in_cited_apps_since_review": sum(1 for a, _, _ in rows if a in cited_set),
        "sessions_touching_cited_apps_since_review": len(sessions),
        "new_apps_in_those_sessions": [{"app": app, "events": n} for app, n in new_apps.most_common(10)],
        "status": ("review_suggested" if new_apps else "no_related_activity_since_review" if not sessions
                   else "related_activity_without_new_apps"),
    })
    return out


__all__ = ["assess", "cited_refs", "parse", "MAX_ROWS"]
