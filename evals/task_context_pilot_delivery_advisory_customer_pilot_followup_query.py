"""Bounded deterministic navigation over an exact private follow-up inventory."""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-query.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-page.v1'
CURSOR = 'openworkgraph.delivery-advisory-customer-pilot-followup-cursor.v1'
PIN = 'advisory_customer_pilot_followup_page_sha256'
MAX_PAGE = 100
MAX_BYTES = 2 * 1024 * 1024
DUE_STATES = ('not_assigned', 'declared_review_after_due', 'declared_review_by_due',
              'past_declared_due', 'due_today', 'not_yet_due')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _filters(value, expected, reviewed, review_pin, filters):
    followup.validate(value, expected)
    matrix.exact(filters, ('format', 'followup_sha256', 'review_sha256', 'kinds',
                           'priorities', 'arm_id', 'criterion', 'review_states', 'due_states', 'limit'))
    require(filters['format'] == SPEC and filters['followup_sha256'] == expected
            and filters['review_sha256'] == review_pin, 'Exact query source identity differs')
    for key, allowed in (('kinds', followup.KINDS), ('priorities', followup.PRIORITIES),
                         ('review_states', review.STATES), ('due_states', DUE_STATES)):
        rows = filters[key]
        require(isinstance(rows, list) and all(row in allowed for row in rows)
                and rows == [row for row in allowed if row in rows],
                'Use a distinct canonical filter roster')
    for key in ('arm_id', 'criterion'):
        if filters[key] is not None:
            matrix.label(filters[key])
            require(any(item['subject'].get(key) == filters[key] for item in value['items']),
                    'Filter does not name an original inventory subject')
    matrix.integer(filters['limit'], 1, MAX_PAGE)
    require((reviewed is None) == (review_pin is None), 'Complete optional review identity required')
    if reviewed is None:
        require(not filters['review_states'] and not filters['due_states'],
                'Review-state filtering requires an exact retained review')
        return {}
    continuity._pinned(reviewed, review_pin, review.PIN, review.FORMAT)
    require(reviewed['followup_sha256'] == expected
            and reviewed['item_count'] == value['item_count']
            and reviewed['original_gate_state_counts'] == value['current_gate_state_counts']
            and reviewed['historical_adverse_no_longer_declared_count'] ==
            value['historical_adverse_no_longer_declared_count']
            and reviewed['original_gate_resolved'] is False,
            'Review does not retain exact original inventory')
    rows = reviewed['items']
    require(isinstance(rows, list) and len(rows) == len(value['items']),
            'Retained review item population differs')
    result = {}
    for original, row in zip(value['items'], rows):
        require(row['item_id'] == original['item_id']
                and row['kind'] == original['kind'] and row['priority'] == original['priority']
                and row['original_item_remains_in_inventory'] is True
                and row['original_gate_resolved'] is False,
                'Retained review item identity differs')
        declaration = row['declaration']
        review._row(declaration)
        require(declaration['item_id'] == original['item_id'] and row['due_state'] in DUE_STATES,
                'Invalid retained review declaration')
        result[row['item_id']] = row
    return result


def specification(value, expected, *, reviewed=None, review_pin=None, kinds=(), priorities=(),
                  arm_id=None, criterion=None, review_states=(), due_states=(), limit=50):
    result = {'format': SPEC, 'followup_sha256': expected, 'review_sha256': review_pin,
              'kinds': list(kinds), 'priorities': list(priorities), 'arm_id': arm_id,
              'criterion': criterion, 'review_states': list(review_states), 'due_states': list(due_states),
              'limit': limit}
    _filters(value, expected, reviewed, review_pin, result)
    return result


def _matches(row, status, filters):
    if filters['kinds'] and row['kind'] not in filters['kinds']:
        return False
    if filters['priorities'] and row['priority'] not in filters['priorities']:
        return False
    for key in ('arm_id', 'criterion'):
        if filters[key] is not None and row['subject'].get(key) != filters[key]:
            return False
    if filters['review_states'] and status['declaration']['state'] not in filters['review_states']:
        return False
    if filters['due_states'] and status['due_state'] not in filters['due_states']:
        return False
    return True


def _cursor(source, filters_pin, offset, previous_id):
    return {'format': CURSOR, 'followup_sha256': source['followup_sha256'],
            'review_sha256': source['review_sha256'], 'query_sha256': filters_pin,
            'next_offset': offset, 'previous_item_id': previous_id}


def page(value, expected, filters, filters_pin, *, reviewed=None, review_pin=None,
         cursor=None, cursor_pin=None):
    require(matrix.pin(filters_pin) and digest(filters) == filters_pin,
            'Independent exact query digest required')
    statuses = _filters(value, expected, reviewed, review_pin, filters)
    selected = [row for row in value['items'] if _matches(row, statuses.get(row['item_id']), filters)]
    source = {'followup_sha256': expected, 'review_sha256': review_pin}
    offset = 0
    if cursor is not None:
        require(matrix.pin(cursor_pin) and digest(cursor) == cursor_pin,
                'Independent exact cursor digest required')
        offset = matrix.integer(cursor['next_offset'], 1, len(selected) - 1)
        require(offset % filters['limit'] == 0 and
                cursor == _cursor(source, filters_pin, offset, selected[offset - 1]['item_id']),
                'Cursor is not an exact continuation of this query')
    else:
        require(cursor_pin is None, 'Complete optional cursor identity required')
    rows = []
    for row in selected[offset:offset + filters['limit']]:
        status = statuses.get(row['item_id'])
        # Notes, reviewer labels and owner labels are not included in query
        # pages. Those remain in the explicitly retained private declaration.
        rows.append({'item': deepcopy(row), 'review_state': status['declaration']['state']
                     if status is not None else None,
                     'due_state': status['due_state'] if status is not None else None})
    next_offset = offset + len(rows)
    next_cursor = _cursor(source, filters_pin, next_offset, rows[-1]['item']['item_id'])         if next_offset < len(selected) else None
    result = {'format': FORMAT, **source, 'query_sha256': filters_pin,
              'original_inventory_count': value['item_count'],
              'matching_item_count': len(selected), 'excluded_item_count': value['item_count'] - len(selected),
              'page_offset': offset, 'page_item_count': len(rows), 'rows': rows,
              'next_cursor': next_cursor, 'next_cursor_sha256': digest(next_cursor) if next_cursor else None,
              'original_inventory_reduced_by_filter': len(selected) != value['item_count'],
              'original_gate_resolved': False, 'original_sources_reproduced': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private query page exceeds byte budget')
    return result
