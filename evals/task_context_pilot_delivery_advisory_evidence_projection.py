"""Bounded deterministic query projection of verified advisory status reports.

This module is deliberately independent of filesystem and provider clients.
Its inputs must come from the original status verification path; it does
not authenticate a caller or verify source artifacts on its own.
"""
import hashlib
import json
from collections import Counter

FORMAT = 'openworkgraph.delivery-advisory-evidence-page.v1'
QUERY = 'openworkgraph.delivery-advisory-evidence-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-evidence-cursor.v1'
PIN = 'advisory_evidence_page_sha256'
KINDS = ('packet', 'transition', 'round')
SELECTIONS = ('all', 'selected', 'outside_selection')
CHANGES = ('all', 'changed', 'unchanged', 'appended', 'truncated', 'replaced')
MAX_PACKETS = 12
MAX_SNAPSHOTS = 12
MAX_ROWS = 100
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
MEMBER_STATES = ('returned', 'not_received', 'declared_failed')
QUERY_KEYS = ('format', 'kind', 'packet_numbers', 'first_snapshot',
              'last_snapshot', 'selection', 'change', 'max_rows', 'max_bytes')
CURSOR_KEYS = ('format', 'timeline_sha256', 'query_sha256', 'offset')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _pin(value):
    return (isinstance(value, str) and len(value) == 64
            and all(c in '0123456789abcdef' for c in value))


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('ascii')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _exact(value, keys, message):
    _require(isinstance(value, dict) and set(value) == set(keys), message)


def query(kind, *, packet_numbers=(), first_snapshot=None, last_snapshot=None,
          selection='all', change='all', max_rows=20, max_bytes=16384):
    _require(isinstance(packet_numbers, (list, tuple)), 'Packet numbers must be a sequence')
    value = {
        'format': QUERY, 'kind': kind, 'packet_numbers': list(packet_numbers),
        'first_snapshot': first_snapshot, 'last_snapshot': last_snapshot,
        'selection': selection, 'change': change,
        'max_rows': max_rows, 'max_bytes': max_bytes,
    }
    _query(value)
    return value


def _query(value):
    _exact(value, QUERY_KEYS, 'Unexpected evidence query fields')
    _require(value['format'] == QUERY and value['kind'] in KINDS,
             'Explicit evidence query kind required')
    numbers = value['packet_numbers']
    _require(isinstance(numbers, list) and len(numbers) <= MAX_PACKETS
             and all(_integer(n, 1, MAX_PACKETS) for n in numbers)
             and len(set(numbers)) == len(numbers), 'Distinct valid packet numbers required')
    for key in ('first_snapshot', 'last_snapshot'):
        _require(value[key] is None or _integer(value[key], 1, MAX_SNAPSHOTS),
                 'Snapshot range must use original one-based ordinals')
    start, end = value['first_snapshot'], value['last_snapshot']
    _require(start is None or end is None or start <= end, 'Reversed snapshot range')
    _require(value['selection'] in SELECTIONS and value['change'] in CHANGES,
             'Unknown evidence filter')
    _require(value['kind'] == 'transition' or value['change'] == 'all',
             'Change filter is only valid for transition queries')
    _require(_integer(value['max_rows'], 1, MAX_ROWS)
             and _integer(value['max_bytes'], MIN_BYTES, MAX_BYTES),
             'Evidence page budget outside supported limits')
    return value


def _scope(value, timeline, reports):
    _query(value)
    count = timeline['snapshot_count']
    _require(_integer(count, 2, MAX_SNAPSHOTS) and len(reports) == count,
             'Timeline snapshot population differs')
    packet_count = timeline['packet_count']
    _require(_integer(packet_count, 1, MAX_PACKETS), 'Timeline packet population differs')
    numbers = [row['packet_number'] for row in timeline['packets']]
    _require(numbers == list(range(1, packet_count + 1)), 'Original packet order differs')
    _require(all(n in numbers for n in value['packet_numbers']),
             'Requested packet not in original timeline')
    first = value['first_snapshot'] or 1
    last = value['last_snapshot'] or count
    _require(1 <= first <= last <= count, 'Requested snapshot outside verified timeline')
    return first, last, set(value['packet_numbers'])


def _check_sources(timeline, reports, timeline_pin, report_pin):
    _require(_pin(timeline_pin) and _pin(report_pin), 'Verified timeline pins required')
    headers = timeline['snapshots']
    _require(len(headers) == len(reports), 'Snapshot headers differ')
    for ordinal, (header, report) in enumerate(zip(headers, reports), 1):
        _require(header['snapshot_number'] == ordinal
                 and _pin(header['status_bundle_sha256'])
                 and _pin(header['status_report_sha256'])
                 and report['advisory_workbench_status_sha256'] == header['status_report_sha256']
                 and report['workbench_sha256'] == timeline['workbench_sha256']
                 and report['packet_plan_sha256'] == timeline['packet_plan_sha256']
                 and report['packet_count'] == timeline['packet_count']
                 and len(report['packets']) == timeline['packet_count'],
                 'Source report scope differs')
        for original, row in zip(timeline['packets'], report['packets']):
            _require(all(original[key] == row[key] for key in (
                'packet_number', 'item_count', 'workbench_selected')),
                'Source packet correspondence differs')


def _counts(value):
    if value is None:
        return None
    _exact(value, MEMBER_STATES, 'Unexpected member observation categories')
    _require(all(type(v) is int and v >= 0 for v in value.values()),
             'Invalid member observation counts')
    return {key: value[key] for key in MEMBER_STATES}


def _header(timeline, number, packet):
    source = timeline['snapshots'][number - 1]
    return {
        'snapshot_number': number,
        'packet_number': packet['packet_number'],
        'item_count': packet['item_count'],
        'workbench_selected': packet['workbench_selected'],
        'status_bundle_sha256': source['status_bundle_sha256'],
        'status_report_sha256': source['status_report_sha256'],
    }


def _packet(timeline, number, packet):
    return {
        **_header(timeline, number, packet),
        'portfolio_state': packet['portfolio_state'],
        'chain_state': packet['chain_state'],
        'declared_human_review_count': packet['declared_human_review_count'],
        'retained_round_count': packet['retained_intake_round_count'],
        'latest_member_counts': _counts(packet['latest_declared_member_state_counts']),
        'suggested_local_operation': packet['suggested_local_operation'],
    }


def _round(timeline, number, packet, ordinal, retained):
    _require(retained['round_number'] == ordinal
             and _pin(retained['intake_bundle_sha256'])
             and _pin(retained['comparison_bundle_sha256']),
             'Original retained round correspondence differs')
    counts = _counts(retained['member_state_counts'])
    _require(counts is not None, 'Retained round counts required')
    return {
        **_header(timeline, number, packet),
        'round_number': ordinal,
        'intake_bundle_sha256': retained['intake_bundle_sha256'],
        'comparison_bundle_sha256': retained['comparison_bundle_sha256'],
        'declared_member_counts': counts,
        'declared_complete_return_population': retained['declared_complete_return_population'],
    }


def _transition(timeline, number, before, after, series):
    index = number - 2
    previous = timeline['snapshots'][index]
    current = timeline['snapshots'][index + 1]
    transition = timeline['transitions'][index]
    selected = after['workbench_selected']
    def observation(key):
        return series[key][index] if selected else None
    return {
        'packet_number': after['packet_number'],
        'item_count': after['item_count'],
        'workbench_selected': selected,
        'before_snapshot_number': number - 1,
        'after_snapshot_number': number,
        'before_status_bundle_sha256': previous['status_bundle_sha256'],
        'after_status_bundle_sha256': current['status_bundle_sha256'],
        'before_status_report_sha256': previous['status_report_sha256'],
        'after_status_report_sha256': current['status_report_sha256'],
        'before_declared_human_review_count': before['declared_human_review_count'],
        'after_declared_human_review_count': after['declared_human_review_count'],
        'continuity_sha256': transition['continuity_sha256'],
        'round_change': series['adjacent_round_changes'][index],
        'before_retained_round_count': before['retained_intake_round_count'],
        'after_retained_round_count': after['retained_intake_round_count'],
        'removed_round_observations': observation('removed_round_observation_counts'),
        'reappearing_round_observations': observation('reappearing_round_observation_counts'),
        'newly_observed_round_pins': observation('newly_observed_round_pin_counts'),
        'before_portfolio_state': before['portfolio_state'],
        'after_portfolio_state': after['portfolio_state'],
        'before_chain_state': before['chain_state'],
        'after_chain_state': after['chain_state'],
        'before_latest_member_counts': _counts(before['latest_declared_member_state_counts']),
        'after_latest_member_counts': _counts(after['latest_declared_member_state_counts']),
        'before_suggested_local_operation': before['suggested_local_operation'],
        'after_suggested_local_operation': after['suggested_local_operation'],
    }


def _rows(kind, timeline, reports):
    if kind == 'transition':
        for number in range(2, len(reports) + 1):
            before, after = reports[number - 2:number]
            for old, new, series in zip(before['packets'], after['packets'], timeline['packets']):
                yield _transition(timeline, number, old, new, series)
        return
    for number, report in enumerate(reports, 1):
        for packet in report['packets']:
            if kind == 'packet':
                yield _packet(timeline, number, packet)
            else:
                for ordinal, retained in enumerate(packet['retained_rounds'], 1):
                    yield _round(timeline, number, packet, ordinal, retained)


def _matches(row, value, first, last, numbers):
    if numbers and row['packet_number'] not in numbers:
        return False
    if value['kind'] == 'transition':
        if row['before_snapshot_number'] < first or row['after_snapshot_number'] > last:
            return False
    elif not first <= row['snapshot_number'] <= last:
        return False
    selected = row['workbench_selected']
    if value['selection'] == 'selected' and not selected:
        return False
    if value['selection'] == 'outside_selection' and selected:
        return False
    mode = value['change']
    if mode == 'all':
        return True
    change = row['round_change']
    if mode in ('changed', 'unchanged'):
        fields = ('portfolio_state', 'chain_state', 'suggested_local_operation',
                  'declared_human_review_count', 'latest_member_counts')
        changed = (change in ('appended', 'truncated', 'replaced')
                   or any(row['before_' + field] != row['after_' + field] for field in fields))
        return changed if mode == 'changed' else not changed
    return change == mode


def _cursor(timeline_pin, query_pin, offset):
    return {'format': CURSOR, 'timeline_sha256': timeline_pin,
            'query_sha256': query_pin, 'offset': offset}


def _offset(cursor, timeline_pin, query_pin, total):
    if cursor is None:
        return 0
    _exact(cursor, CURSOR_KEYS, 'Unexpected evidence cursor fields')
    _require(cursor['format'] == CURSOR and cursor['timeline_sha256'] == timeline_pin
             and cursor['query_sha256'] == query_pin
             and _integer(cursor['offset'], 1, total - 1),
             'Cursor does not refer to an available row in this exact query')
    return cursor['offset']


def _body(timeline, timeline_pin, report_pin, value, query_pin, first, last,
          total, matches, offset, rows):
    end = offset + len(rows)
    next_cursor = _cursor(timeline_pin, query_pin, end) if end < matches else None
    result = {
        'format': FORMAT,
        'timeline_bundle_sha256': timeline_pin,
        'timeline_report_sha256': report_pin,
        'query_sha256': query_pin,
        'query': value,
        'effective_snapshot_range': [first, last],
        'coverage': {
            'verified_snapshot_count': timeline['snapshot_count'],
            'original_packet_count': timeline['packet_count'],
            'selected_packet_count': timeline['selected_packet_count'],
            'total_rows_before_filters': total,
            'matching_rows': matches,
            'excluded_by_filters': total - matches,
            'rows_before_page': offset,
            'returned_rows': len(rows),
            'remaining_matching_rows': matches - end,
            'all_matching_rows_on_this_page': offset == 0 and end == matches,
        },
        'rows': rows,
        'next_cursor': next_cursor,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False,
        'semantic_advice_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Categorical retained local evidence only. Pagination completeness '
                           'is not historical completeness. Round observations across '
                           'snapshots are not distinct provider attempts.'),
    }
    result[PIN] = digest(result)
    return result


def page(timeline, reports, timeline_pin, report_pin, value, cursor=None):
    """Produce a byte-bounded, stable page from already verified sources."""
    first, last, numbers = _scope(value, timeline, reports)
    _check_sources(timeline, reports, timeline_pin, report_pin)
    query_pin = digest(value)
    population = list(_rows(value['kind'], timeline, reports))
    matches = [row for row in population if _matches(row, value, first, last, numbers)]
    offset = _offset(cursor, timeline_pin, query_pin, len(matches))
    def build(rows):
        return _body(timeline, timeline_pin, report_pin, value, query_pin,
                     first, last, len(population), len(matches), offset, rows)
    result = build([])
    _require(len(canonical(result)) <= value['max_bytes'], 'Evidence page metadata exceeds byte budget')
    # A row must fit as a whole; never truncate a categorical observation or pin.
    for row in matches[offset:offset + value['max_rows']]:
        candidate = build([*result['rows'], row])
        if len(canonical(candidate)) > value['max_bytes']:
            break
        result = candidate
    _require(result['rows'] or not matches[offset:],
             'Next complete evidence row exceeds page byte budget')
    return result
