"""Explicit assignment amendments for an immutable customer pilot follow-up.

An amendment can assign, reassign, change a due date or unassign a currently
assigned item. Previously submitted reviews and note identities remain intact.
This is a candidate declaration, not an update to an existing review or a
grant of reviewer access.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-assignment-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-assignment.v1'
PIN = 'advisory_customer_pilot_followup_assignment_sha256'
ACTIONS = ('assign', 'reassign', 'change_due_date', 'unassign')
MAX_CHANGES = 256
MAX_BYTES = 16 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _original(value, expected, base, base_pin):
    if base is None:
        require(base_pin is None, 'Complete optional original review binding required')
        declaration = review.template(value, expected)
        return declaration, {}, None
    review.validate_report(value, expected, base, base_pin)
    declaration = {'format': review.SPEC, 'followup_sha256': expected,
                   'rows': [deepcopy(row['declaration']) for row in base['items']]}
    notes = {row['declaration']['note_bytes_sha256']: row['retained_note_byte_count']
             for row in base['items'] if row['declaration']['state'] in review.SUBMITTED}
    return declaration, notes, base['declared_inspection_date']


def change(item_id, previous_row_sha256, action, owner=None, reviewer=None, due_date=None):
    require(matrix.pin(item_id) and matrix.pin(previous_row_sha256) and action in ACTIONS,
            'Exact item and previous declaration identity required')
    if action in ('assign', 'reassign'):
        owner = matrix.label(owner)
        reviewer = matrix.label(reviewer)
        require(owner.casefold() != reviewer.casefold(), 'Distinct declared owner and reviewer required')
        review._date(due_date)
    elif action == 'change_due_date':
        require(owner is None and reviewer is None, 'Due-date change cannot replace assignment labels')
        review._date(due_date)
    else:
        require(owner is None and reviewer is None and due_date is None,
                'Unassignment cannot carry replacement assignment details')
    return {'item_id': item_id, 'previous_row_sha256': previous_row_sha256,
            'action': action, 'owner_label': owner, 'reviewer_label': reviewer, 'due_date': due_date}


def _apply(row, patch):
    require(row['item_id'] == patch['item_id'] and digest(row) == patch['previous_row_sha256'],
            'Original assignment row changed')
    action = patch['action']
    require(row['state'] not in review.SUBMITTED, 'Previously submitted review cannot be amended')
    if action == 'assign':
        require(row['state'] == 'unassigned', 'Assign requires an originally unassigned item')
    else:
        require(row['state'] == 'assigned', 'Assignment amendment requires an originally assigned item')
    result = deepcopy(row)
    if action in ('assign', 'reassign'):
        result.update(state='assigned', owner_label=patch['owner_label'],
                      reviewer_label=patch['reviewer_label'], due_date=patch['due_date'])
        if action == 'reassign':
            require((result['owner_label'], result['reviewer_label']) !=
                    (row['owner_label'], row['reviewer_label']),
                    'Reassign must change a declared owner or reviewer')
    elif action == 'change_due_date':
        result['due_date'] = patch['due_date']
    else:
        result.update(state='unassigned', owner_label=None, reviewer_label=None, due_date=None)
    require(result != row, 'No-op assignment amendment refused')
    review._row(result)
    return result


def specification(value, expected, base, base_pin, amendment_id, declared_date, changes):
    original, _, original_date = _original(value, expected, base, base_pin)
    matrix.label(amendment_id)
    day = review._date(declared_date)
    require(original_date is None or day >= review._date(original_date),
            'Declared amendment date precedes original review inspection')
    result = {'format': SPEC, 'followup_sha256': expected, 'base_review_sha256': base_pin,
              'base_declaration_bytes_sha256': digest(original), 'amendment_id': amendment_id,
              'declared_amendment_date': declared_date, 'changes': deepcopy(list(changes))}
    validate(value, expected, base, base_pin, result, digest(result))
    return result


def validate(value, expected, base, base_pin, patch, patch_pin):
    original, notes, original_date = _original(value, expected, base, base_pin)
    matrix.exact(patch, ('format', 'followup_sha256', 'base_review_sha256',
                         'base_declaration_bytes_sha256', 'amendment_id',
                         'declared_amendment_date', 'changes'))
    require(patch['format'] == SPEC and patch['followup_sha256'] == expected
            and patch['base_review_sha256'] == base_pin
            and patch['base_declaration_bytes_sha256'] == digest(original)
            and matrix.pin(patch_pin) and digest(patch) == patch_pin
            and len(canonical(patch)) <= MAX_BYTES, 'Independent exact assignment amendment required')
    matrix.label(patch['amendment_id'])
    day = review._date(patch['declared_amendment_date'])
    require(original_date is None or day >= review._date(original_date),
            'Declared amendment date precedes original review inspection')
    rows = patch['changes']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_CHANGES,
            'Bounded explicit assignment changes required')
    by_id = {row['item_id']: row for row in original['rows']}
    ids = []
    for row in rows:
        matrix.exact(row, ('item_id', 'previous_row_sha256', 'action',
                           'owner_label', 'reviewer_label', 'due_date'))
        normalized = change(row['item_id'], row['previous_row_sha256'], row['action'],
                            row['owner_label'], row['reviewer_label'], row['due_date'])
        require(row == normalized and row['item_id'] in by_id, 'Invalid exact assignment change')
        _apply(by_id[row['item_id']], row)
        ids.append(row['item_id'])
    require(len(set(ids)) == len(ids)
            and ids == [row['item_id'] for row in original['rows'] if row['item_id'] in set(ids)],
            'Changes must be distinct and retain original inventory order')
    return original, notes


def row_inventory(value, expected, base=None, base_pin=None):
    original, _, _ = _original(value, expected, base, base_pin)
    return [{'item_id': row['item_id'], 'previous_row_sha256': digest(row), 'state': row['state'],
             'kind': item['kind'], 'priority': item['priority'],
             'assignment_amendment_allowed': row['state'] not in review.SUBMITTED}
            for item, row in zip(value['items'], original['rows'])]


def project(value, expected, base, base_pin, patch, patch_pin):
    original, notes = validate(value, expected, base, base_pin, patch, patch_pin)
    selected = {row['item_id']: row for row in patch['changes']}
    candidate = {'format': review.SPEC, 'followup_sha256': expected, 'rows': []}
    changes = []
    for row in original['rows']:
        ident = row['item_id']
        amended = _apply(row, selected[ident]) if ident in selected else deepcopy(row)
        candidate['rows'].append(amended)
        if ident in selected:
            changes.append({'item_id': ident, 'action': selected[ident]['action'],
                            'previous_row_sha256': digest(row), 'candidate_row_sha256': digest(amended),
                            'original_state': row['state'], 'candidate_state': amended['state'],
                            'owner_changed': row['owner_label'] != amended['owner_label'],
                            'reviewer_changed': row['reviewer_label'] != amended['reviewer_label'],
                            'due_date_changed': row['due_date'] != amended['due_date'],
                            'original_gate_resolved': False})
    candidate_pin = digest(candidate)
    reviewed = review.project(value, expected, candidate, candidate_pin, notes, patch['declared_amendment_date'])
    old_counts = Counter(row['state'] for row in original['rows'])
    action_counts = Counter(row['action'] for row in changes)
    require(reviewed['note_count'] == len(notes), 'Original submitted note population changed')
    result = {'format': FORMAT, 'followup_sha256': expected, 'base_review_sha256': base_pin,
              'base_declaration_bytes_sha256': digest(original), 'amendment_bytes_sha256': patch_pin,
              'candidate_declaration_bytes_sha256': candidate_pin,
              'candidate_review_sha256': reviewed[review.PIN],
              'declared_amendment_date': patch['declared_amendment_date'],
              'frozen_inventory_count': value['item_count'], 'changed_item_count': len(changes),
              'unchanged_item_count': value['item_count'] - len(changes),
              'action_counts': {key: action_counts[key] for key in ACTIONS},
              'original_state_counts': {key: old_counts[key] for key in review.STATES},
              'candidate_state_counts': deepcopy(reviewed['state_counts']),
              'retained_original_note_count': len(notes), 'changes': changes,
              'candidate_adopted': False, 'original_declaration_modified': False,
              'reviewer_identity_authenticated': False, 'access_authorized': False,
              'original_gate_resolved': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private assignment amendment exceeds byte budget')
    return result, candidate, reviewed
