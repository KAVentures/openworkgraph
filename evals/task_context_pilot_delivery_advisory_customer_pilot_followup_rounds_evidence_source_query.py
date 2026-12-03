"""Bounded deterministic navigation over exact retained source references.

Every page retains the original item and source-reference denominator.
Filters are exact categorical predicates, not semantic relevance ranking.
An independently pinned cursor cannot be reused with another index/filter.
Category-only mode is a privacy minimization, not anonymity.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-source-reference-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-customer-pilot-source-reference-cursor.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-source-reference-page.v1'
PIN = 'advisory_customer_pilot_source_reference_page_sha256'
MAX_PAGE = 64
MAX_BYTES = 2 * 1024 * 1024
SPEC_BYTES = 64 * 1024
STATES = ('adverse', 'unknown', 'favorable', 'meets_declared_criterion',
          'does_not_meet_declared_criterion', 'unresolved', *drill.GAP_STATES)
MODES = ('category_only', 'exact_source')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _index(value, expected):
    require(isinstance(value, dict) and value.get('format') == index.FORMAT
            and matrix.pin(expected) and value.get(index.PIN) == expected
            and digest({key: row for key, row in value.items() if key != index.PIN}) == expected
            and len(canonical(value)) <= index.MAX_BYTES,
            'Exact retained source reference index required')
    require(value['retained_structured_declarations_only'] is True
            and all(value[key] is False for key in ('original_source_system_bytes_read',
                    'source_truth_verified', 'semantic_correctness_verified', 'original_gate_resolved',
                    'execution_authorized', 'external_distribution_authorized')),
            'Retained source index cannot establish authority or source truth')
    n = matrix.integer(value['snapshot_count'], 2, continuity.MAX_SNAPSHOTS)
    items = value['item_memberships']
    refs = value['references']
    require(isinstance(items, list) and len(items) == value['selected_item_count']
            and 1 <= len(items) <= drill.MAX_SELECTED
            and isinstance(refs, list) and len(refs) == value['distinct_source_reference_count'],
            'Exact source index membership populations differ')
    require(value['frozen_inventory_count'] == len(items) + value['unselected_item_count'],
            'Source index original denominator differs')
    by_pin = {}
    membership_ids = []
    for row in refs:
        matrix.exact(row, ('source', 'original_item_ids'))
        source = row['source']
        index._reference(source, n)
        pin = source['source_reference_sha256']
        require(pin not in by_pin and isinstance(row['original_item_ids'], list)
                and row['original_item_ids'] and len(row['original_item_ids']) == len(set(row['original_item_ids'])),
                'Distinct retained source membership required')
        by_pin[pin] = row
    require(list(by_pin) == sorted(by_pin), 'Original source reference order differs')
    actual_memberships = {pin: [] for pin in by_pin}
    for row in items:
        matrix.exact(row, ('item_id', 'original_item_row_sha256', 'source_reference_sha256s'))
        ident = row['item_id']
        require(matrix.pin(ident) and matrix.pin(row['original_item_row_sha256']),
                'Invalid original source item membership identity')
        membership_ids.append(ident)
        pins = row['source_reference_sha256s']
        require(isinstance(pins, list) and len(pins) == n and len(set(pins)) == n
                and all(pin in by_pin for pin in pins), 'Exact source snapshot membership differs')
        require([by_pin[pin]['source']['snapshot_ordinal'] for pin in pins] == list(range(1, n + 1)),
                'Source membership must retain all original snapshot ordinals')
        for pin in pins:
            actual_memberships[pin].append(ident)
    require(len(membership_ids) == len(set(membership_ids)), 'Repeated original source item')
    require(all(row['original_item_ids'] == actual_memberships[pin] for pin, row in by_pin.items()),
            'Source index reference membership differs from exact original item population')
    require(value['original_source_observation_count'] == n * len(items)
            and value['repeated_reference_membership_count'] == n * len(items) - len(refs),
            'Source index deduplication denominator differs')
    counts = Counter(row['source']['source_kind'] for row in refs)
    require(value['source_kind_counts'] == {key: counts[key] for key in drill.SOURCE_KINDS},
            'Source kind arithmetic differs')
    return by_pin, membership_ids


def _roster(rows, allowed):
    require(isinstance(rows, list) and rows == [key for key in allowed if key in rows],
            'Exact canonical source query roster required')


def _spec(value, expected, spec, spec_pin):
    _, members = _index(value, expected)
    matrix.exact(spec, ('format', 'source_index_sha256', 'source_kinds', 'states',
                        'snapshot_ordinals', 'original_item_ids', 'detail_mode', 'limit'))
    require(spec['format'] == SPEC and spec['source_index_sha256'] == expected
            and matrix.pin(spec_pin) and digest(spec) == spec_pin
            and len(canonical(spec)) <= SPEC_BYTES, 'Independent exact source query required')
    _roster(spec['source_kinds'], drill.SOURCE_KINDS)
    _roster(spec['states'], STATES)
    _roster(spec['snapshot_ordinals'], list(range(1, value['snapshot_count'] + 1)))
    _roster(spec['original_item_ids'], members)
    require(spec['detail_mode'] in MODES, 'Explicit source query detail mode required')
    matrix.integer(spec['limit'], 1, MAX_PAGE)
    return spec


def specification(value, expected, *, source_kinds=(), states=(), snapshot_ordinals=(),
                  original_item_ids=(), detail_mode='category_only', limit=32):
    spec = {'format': SPEC, 'source_index_sha256': expected, 'source_kinds': list(source_kinds),
            'states': list(states), 'snapshot_ordinals': list(snapshot_ordinals),
            'original_item_ids': list(original_item_ids), 'detail_mode': detail_mode, 'limit': limit}
    return _spec(value, expected, spec, digest(spec))


def _state(source):
    projection = source['declared_projection']
    state = projection.get('disposition', projection.get('state'))
    require(state in STATES, 'Unsupported retained source observation state')
    return state


def _matches(row, spec):
    source = row['source']
    return ((not spec['source_kinds'] or source['source_kind'] in spec['source_kinds'])
            and (not spec['states'] or _state(source) in spec['states'])
            and (not spec['snapshot_ordinals'] or source['snapshot_ordinal'] in spec['snapshot_ordinals'])
            and (not spec['original_item_ids'] or
                 any(ident in spec['original_item_ids'] for ident in row['original_item_ids'])))


def _row(row, mode):
    source = row['source']
    return {'source_reference_sha256': source['source_reference_sha256'],
            'snapshot_ordinal': source['snapshot_ordinal'], 'source_kind': source['source_kind'],
            'declared_state': _state(source), 'source_row_present': source['source_row_sha256'] is not None,
            'original_item_membership_count': len(row['original_item_ids']),
            'original_item_ids': deepcopy(row['original_item_ids']) if mode == MODES[1] else None,
            'exact_source': deepcopy(source) if mode == MODES[1] else None,
            'original_gate_resolved': False, 'action_authorized': False}


def _cursor(expected, spec_pin, offset, previous):
    return {'format': CURSOR, 'source_index_sha256': expected, 'query_sha256': spec_pin,
            'next_offset': offset, 'previous_source_reference_sha256': previous}


def page(value, expected, spec, spec_pin, cursor=None, cursor_pin=None):
    _spec(value, expected, spec, spec_pin)
    matching = [row for row in value['references'] if _matches(row, spec)]
    offset = 0
    if cursor is not None:
        require(matrix.pin(cursor_pin) and digest(cursor) == cursor_pin,
                'Independent exact source continuation required')
        offset = matrix.integer(cursor['next_offset'], 1, len(matching) - 1)
        require(offset % spec['limit'] == 0 and
                cursor == _cursor(expected, spec_pin, offset,
                                  matching[offset - 1]['source']['source_reference_sha256']),
                'Stale or incompatible source query continuation')
    else:
        require(cursor_pin is None, 'Complete optional exact source continuation required')
    chosen = matching[offset:offset + spec['limit']]
    rows = [_row(row, spec['detail_mode']) for row in chosen]
    next_offset = offset + len(rows)
    next_cursor = _cursor(expected, spec_pin, next_offset, rows[-1]['source_reference_sha256'])         if next_offset < len(matching) else None
    original_count = value['distinct_source_reference_count']
    result = {'format': FORMAT, 'source_index_sha256': expected, 'drilldown_sha256': value['drilldown_sha256'],
              'query_sha256': spec_pin, 'frozen_inventory_count': value['frozen_inventory_count'],
              'selected_original_item_count': value['selected_item_count'],
              'original_source_observation_count': value['original_source_observation_count'],
              'distinct_source_reference_count': original_count, 'matching_source_reference_count': len(matching),
              'excluded_source_reference_count': original_count - len(matching),
              'matching_original_item_count': len({ident for row in matching for ident in row['original_item_ids']}),
              'page_offset': offset, 'page_item_count': len(rows), 'detail_mode': spec['detail_mode'],
              'items': rows, 'next_cursor': next_cursor,
              'next_cursor_sha256': digest(next_cursor) if next_cursor is not None else None,
              'original_source_system_bytes_read': False, 'source_truth_verified': False,
              'original_gate_resolved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private source query page exceeds byte budget')
    return result
