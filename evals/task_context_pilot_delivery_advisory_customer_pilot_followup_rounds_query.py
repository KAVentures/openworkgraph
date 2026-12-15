"""Source-bound bounded navigation through a private retained round review queue."""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_query as base_query
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-rounds-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-customer-pilot-rounds-query-cursor.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-query-page.v1'
PIN = 'advisory_customer_pilot_rounds_query_page_sha256'
MAX_PAGE = 100
MAX_BYTES = 2 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _roster(rows, allowed):
    require(isinstance(rows, list) and rows == [key for key in allowed if key in rows],
            'Use an exact canonical filter roster')


def _filters(value, expected, spec, spec_pin):
    queue.validate(value, expected)
    matrix.exact(spec, ('format', 'queue_sha256', 'priorities', 'concerns', 'concern_match',
                        'original_kinds', 'final_states', 'final_due_states', 'latest_round',
                        'arm_id', 'criterion', 'limit', 'detail_mode'))
    require(spec['format'] == SPEC and spec['queue_sha256'] == expected
            and matrix.pin(spec_pin) and digest(spec) == spec_pin,
            'Independent exact round queue filter required')
    _roster(spec['priorities'], queue.PRIORITIES)
    _roster(spec['concerns'], queue.CONCERNS)
    _roster(spec['original_kinds'], followup.KINDS)
    _roster(spec['final_states'], (None, *review.STATES))
    _roster(spec['final_due_states'], (None, *base_query.DUE_STATES))
    require(spec['concern_match'] in ('any', 'all') and spec['detail_mode'] in ('category_only', 'exact_subject'),
            'Explicit query concern match and detail mode required')
    if spec['latest_round'] is not None:
        matrix.integer(spec['latest_round'], 1, value['round_count'])
    for key in ('arm_id', 'criterion'):
        if spec[key] is not None:
            matrix.label(spec[key])
            require(any(row['subject'].get(key) == spec[key] for row in value['items']),
                    'Exact original queue subject filter required')
    matrix.integer(spec['limit'], 1, MAX_PAGE)


def specification(value, expected, *, priorities=(), concerns=(), concern_match='all',
                  original_kinds=(), final_states=(), final_due_states=(), latest_round=None,
                  arm_id=None, criterion=None, limit=50, detail_mode='category_only'):
    spec = {'format': SPEC, 'queue_sha256': expected, 'priorities': list(priorities),
            'concerns': list(concerns), 'concern_match': concern_match,
            'original_kinds': list(original_kinds), 'final_states': list(final_states),
            'final_due_states': list(final_due_states), 'latest_round': latest_round,
            'arm_id': arm_id, 'criterion': criterion, 'limit': limit, 'detail_mode': detail_mode}
    _filters(value, expected, spec, digest(spec))
    return spec


def _matches(row, spec):
    for filter_key, row_key in (('priorities', 'queue_priority'), ('original_kinds', 'original_kind'),
                               ('final_states', 'final_review_state'), ('final_due_states', 'final_due_state')):
        if spec[filter_key] and row[row_key] not in spec[filter_key]:
            return False
    if spec['concerns']:
        overlap = set(spec['concerns']) & set(row['concerns'])
        if spec['concern_match'] == 'all' and len(overlap) != len(spec['concerns']):
            return False
        if spec['concern_match'] == 'any' and not overlap:
            return False
    if spec['latest_round'] is not None:
        if row['latest_selected_exchange'] is None or row['latest_selected_exchange']['round_ordinal'] != spec['latest_round']:
            return False
    return all(spec[key] is None or row['subject'].get(key) == spec[key] for key in ('arm_id', 'criterion'))


def _cursor(expected, spec_pin, offset, previous):
    return {'format': CURSOR, 'queue_sha256': expected, 'query_sha256': spec_pin,
            'next_offset': offset, 'previous_item_id': previous}


def _row(row, detail):
    # The category-only mode exposes no original subject or note digest.
    # It is nevertheless private, not an anonymous or shareable export.
    return {'item_id': row['item_id'], 'original_kind': row['original_kind'],
            'original_priority': row['original_priority'], 'queue_priority': row['queue_priority'],
            'concerns': deepcopy(row['concerns']),
            'subject': deepcopy(row['subject']) if detail == 'exact_subject' else None,
            'latest_selected_exchange': deepcopy(row['latest_selected_exchange']),
            'final_review_state': row['final_review_state'], 'final_due_state': row['final_due_state'],
            'candidate_submission_count': row['candidate_submission_count'],
            'selected_submission_observation_count': row['selected_submission_observation_count'],
            'historical_reused_note_count': len(row['historical_reused_note_sha256s']),
            'historical_repeated_note_count': len(row['historical_repeated_note_sha256s']),
            'original_gate_resolved': False, 'action_authorized': False}


def page(value, expected, spec, spec_pin, cursor=None, cursor_pin=None):
    _filters(value, expected, spec, spec_pin)
    selected = [row for row in value['items'] if _matches(row, spec)]
    offset = 0
    if cursor is not None:
        require(matrix.pin(cursor_pin) and digest(cursor) == cursor_pin,
                'Independent exact queue continuation required')
        offset = matrix.integer(cursor['next_offset'], 1, len(selected) - 1)
        require(offset % spec['limit'] == 0 and
                cursor == _cursor(expected, spec_pin, offset, selected[offset - 1]['item_id']),
                'Stale or incompatible round queue continuation')
    else:
        require(cursor_pin is None, 'Complete optional exact queue continuation required')
    rows = [_row(row, spec['detail_mode']) for row in selected[offset:offset + spec['limit']]]
    next_offset = offset + len(rows)
    next_cursor = _cursor(expected, spec_pin, next_offset, rows[-1]['item_id'])         if next_offset < len(selected) else None
    result = {'format': FORMAT, 'queue_sha256': expected, 'rounds_sha256': value['rounds_sha256'],
              'query_sha256': spec_pin, 'frozen_inventory_count': value['frozen_inventory_count'],
              'matching_item_count': len(selected), 'excluded_item_count': len(value['items']) - len(selected),
              'page_offset': offset, 'page_item_count': len(rows), 'detail_mode': spec['detail_mode'],
              'items': rows, 'next_cursor': next_cursor,
              'next_cursor_sha256': digest(next_cursor) if next_cursor is not None else None,
              'original_gate_resolved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private round queue page exceeds byte budget')
    return result
