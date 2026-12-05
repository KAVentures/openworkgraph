"""Bounded evidence drilldowns around chronological page boundaries."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def _instant(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def page_boundary_review(rows: list[dict[str, Any]], *, has_previous: bool, has_next: bool,
                         since: str | None, until: str | None, scope: str | None = None) -> dict[str, Any]:
    """Suggest inspection windows, without asserting a handoff or same task."""
    result: dict[str, Any] = {
        'previous': None, 'next': None, 'query_free': True,
        'same_work_or_handoff_inferred': False,
        'source_permissions_rechecked_on_drilldown': True,
        'drilldown_is_new_read_and_may_differ': True,
    }
    lower, upper = _instant(since) if since else None, _instant(until) if until else None
    if (since and lower is None) or (until and upper is None):
        result['unavailable_reason'] = 'effective_time_bound_unparseable'
        return result
    dated = [(instant, row) for row in rows if isinstance(row, dict)
             and (instant := _instant(row.get('observed_at'))) is not None]
    if not dated:
        result['unavailable_reason'] = 'page_has_no_dated_evidence'
        return result
    dated.sort(key=lambda item: (item[0], str(item[1].get('event_id') or '')))
    def window(which: str, anchor: datetime, row: dict[str, Any]) -> dict[str, Any]:
        start, end = ((anchor - timedelta(minutes=10), anchor) if which == 'previous'
                      else (anchor, anchor + timedelta(minutes=10)))
        if lower:
            start = max(start, lower)
        if upper:
            end = min(end, upper)
        if start >= end:
            return {'available': False, 'reason': 'no_window_within_effective_bounds',
                    'continue_pages_instead': True}
        arguments = {'since': start.isoformat(), 'until': end.isoformat()}
        if scope:
            arguments['scope'] = scope
        return {'available': True, 'tool': 'get_workflow_trace', 'trace_window': arguments,
                'anchor_event_id': row.get('event_id'), 'omit_query': True, 'follow_next_cursor': True}
    if has_previous:
        result['previous'] = window('previous', *dated[0])
    if has_next:
        result['next'] = window('next', *dated[-1])
    return result
