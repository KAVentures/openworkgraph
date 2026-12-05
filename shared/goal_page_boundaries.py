"""Bounded evidence drilldowns around chronological page boundaries."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def uncited_page_rows(rows: list[dict[str, Any]], examples: list[dict[str, Any]]) -> int:
    cited = {str(event.get('event_id')) for example in examples if isinstance(example, dict)
             for event in (example.get('events') or []) if isinstance(event, dict) and event.get('event_id')}
    return sum(1 for row in rows if not row.get('event_id') or str(row['event_id']) not in cited)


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
        'page': None, 'previous': None, 'next': None, 'query_free': True,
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
    # Include the page endpoints even when many events share one timestamp.
    # A new read can overlap adjacent pages, so clients must deduplicate IDs.
    try:
        page_start = dated[0][0] - timedelta(microseconds=1)
    except OverflowError:
        page_start = dated[0][0]
    try:
        page_end = dated[-1][0] + timedelta(microseconds=1)
    except OverflowError:
        page_end = dated[-1][0]
    if lower:
        page_start = max(page_start, lower)
    if upper:
        page_end = min(page_end, upper)
    if page_start < page_end:
        page_window = {'since': page_start.isoformat(), 'until': page_end.isoformat()}
        if scope:
            page_window['scope'] = scope
        result['page'] = {'available': True, 'tool': 'get_workflow_trace', 'trace_window': page_window,
                          'omit_query': True, 'follow_next_cursor': True,
                          'may_include_adjacent_page_events': True}
    else:
        result['page'] = {'available': False, 'reason': 'no_window_within_effective_bounds',
                          'continue_pages_instead': True}
    def window(which: str, anchor: datetime, row: dict[str, Any]) -> dict[str, Any]:
        try:
            other = anchor + timedelta(minutes=-10 if which == 'previous' else 10)
        except OverflowError:
            other = (datetime.min if which == 'previous' else datetime.max).replace(tzinfo=timezone.utc)
        start, end = ((other, anchor) if which == 'previous' else (anchor, other))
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
