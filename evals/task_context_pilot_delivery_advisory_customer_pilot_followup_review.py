"""Explicit human follow-up declarations, independently pinned and nonauthorizing.

A submitted review is a declaration that certain retained bytes were considered.
It neither establishes the identity of the declarant nor resolves original
pilot criteria. Unknown, disputed and historical adverse observations persist.
"""
from collections import Counter
from copy import deepcopy
from datetime import date

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-review.v1'
PIN = 'advisory_customer_pilot_followup_review_sha256'
STATES = ('unassigned', 'assigned', 'review_submitted', 'further_information_required', 'disputed')
SUBMITTED = STATES[2:]
MAX_BYTES = 16 * 1024 * 1024
MAX_NOTE_BYTES = 64 * 1024
MAX_TOTAL_NOTE_BYTES = 32 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _date(value):
    require(isinstance(value, str) and len(value) == 10, 'Exact ISO date declaration required')
    parsed = date.fromisoformat(value)
    require(parsed.isoformat() == value, 'Invalid declared review date')
    return parsed


def template(value, expected):
    followup.validate(value, expected)
    return {'format': SPEC, 'followup_sha256': expected, 'rows': [
        {'item_id': row['item_id'], 'state': 'unassigned', 'owner_label': None,
         'reviewer_label': None, 'due_date': None, 'review_date': None, 'note_bytes_sha256': None}
        for row in value['items']]}


def _row(row):
    matrix.exact(row, ('item_id', 'state', 'owner_label', 'reviewer_label',
                       'due_date', 'review_date', 'note_bytes_sha256'))
    state = row['state']
    require(matrix.pin(row['item_id']) and state in STATES, 'Invalid follow-up declaration row')
    if state == 'unassigned':
        require(all(row[key] is None for key in ('owner_label', 'reviewer_label', 'due_date',
                                                'review_date', 'note_bytes_sha256')),
                'Unassigned item cannot carry review declarations')
        return
    owner = matrix.label(row['owner_label'])
    reviewer = matrix.label(row['reviewer_label'])
    require(owner.casefold() != reviewer.casefold(), 'Distinct declared owner and reviewer required')
    _date(row['due_date'])
    if state == 'assigned':
        require(row['review_date'] is None and row['note_bytes_sha256'] is None,
                'Assigned item cannot contain submitted review')
    else:
        _date(row['review_date'])
        require(matrix.pin(row['note_bytes_sha256']), 'Retained note bytes required for review declaration')


def validate(value, expected, declaration, declaration_pin):
    followup.validate(value, expected)
    matrix.exact(declaration, ('format', 'followup_sha256', 'rows'))
    require(declaration['format'] == SPEC and declaration['followup_sha256'] == expected
            and matrix.pin(declaration_pin) and digest(declaration) == declaration_pin
            and len(canonical(declaration)) <= MAX_BYTES, 'Exact follow-up declaration required')
    rows = declaration['rows']
    require(isinstance(rows, list) and len(rows) == value['item_count']
            and [row['item_id'] for row in rows] == [row['item_id'] for row in value['items']],
            'Every original follow-up item must be explicitly retained in declaration order')
    for row in rows:
        _row(row)
    notes = [row['note_bytes_sha256'] for row in rows if row['state'] in SUBMITTED]
    require(len(set(notes)) == len(notes), 'Exact note bytes cannot be reused for distinct review items')
    return declaration


def project(value, expected, declaration, declaration_pin, note_inventory, inspection_date):
    validate(value, expected, declaration, declaration_pin)
    day = _date(inspection_date)
    required = {row['note_bytes_sha256'] for row in declaration['rows'] if row['state'] in SUBMITTED}
    require(isinstance(note_inventory, dict) and set(note_inventory) == required,
            'Exact submitted review note inventory required')
    for count in note_inventory.values():
        matrix.integer(count, 1, MAX_NOTE_BYTES)
    require(sum(note_inventory.values()) <= MAX_TOTAL_NOTE_BYTES, 'Combined review note bytes exceed budget')
    rows = []
    for item, declared in zip(value['items'], declaration['rows']):
        due = declared['due_date']
        review_date = declared['review_date']
        if review_date is not None:
            require(_date(review_date) <= day, 'Declared review date follows inspection date')
        due_state = ('not_assigned' if due is None else
                     'declared_review_after_due' if review_date is not None and _date(review_date) > _date(due) else
                     'declared_review_by_due' if review_date is not None else
                     'past_declared_due' if day > _date(due) else
                     'due_today' if day == _date(due) else 'not_yet_due')
        rows.append({'item_id': item['item_id'], 'kind': item['kind'], 'priority': item['priority'],
                     'declaration': deepcopy(declared), 'due_state': due_state,
                     'retained_note_byte_count': note_inventory.get(declared['note_bytes_sha256']),
                     'original_item_remains_in_inventory': True,
                     'original_gate_resolved': False})
    states = Counter(row['declaration']['state'] for row in rows)
    overdue = sum(row['due_state'] == 'past_declared_due' for row in rows)
    result = {'format': FORMAT, 'followup_sha256': expected, 'declaration_sha256': declaration_pin,
              'declared_inspection_date': inspection_date, 'item_count': len(rows),
              'state_counts': {state: states[state] for state in STATES},
              'past_declared_due_count': overdue, 'note_count': len(note_inventory),
              'note_bytes_total': sum(note_inventory.values()), 'items': rows,
              'original_gate_state_counts': deepcopy(value['current_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              'reviewer_identity_authenticated': False, 'reviewer_independence_verified': False,
              'declared_dates_authenticated': False, 'note_truth_verified': False,
              'original_gate_resolved': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private follow-up review exceeds byte budget')
    return result


def validate_report(value, expected, report, report_pin):
    """Reconcile a retained report without asserting original note custody.

    A digest alone does not establish that the due states, note coverage,
    original gate counts or declarations were reproduced. Rebuild them
    from the complete retained declaration roster and exact claimed sizes.
    The local operator separately reads the original note bytes.
    """
    followup.validate(value, expected)
    require(isinstance(report, dict) and report.get('format') == FORMAT
            and matrix.pin(report_pin) and report.get(PIN) == report_pin
            and digest({key: item for key, item in report.items() if key != PIN}) == report_pin
            and report['followup_sha256'] == expected,
            'Exact retained follow-up review required')
    rows = report['items']
    require(isinstance(rows, list) and len(rows) == value['item_count'],
            'Retained review item population differs')
    declarations = []
    notes = {}
    for original, row in zip(value['items'], rows):
        require(row['item_id'] == original['item_id']
                and row['kind'] == original['kind'] and row['priority'] == original['priority']
                and row['original_item_remains_in_inventory'] is True
                and row['original_gate_resolved'] is False,
                'Retained review item identity differs')
        declared = row['declaration']
        _row(declared)
        require(declared['item_id'] == original['item_id'], 'Retained declaration item differs')
        declarations.append(declared)
        if declared['state'] in SUBMITTED:
            pin = declared['note_bytes_sha256']
            require(pin not in notes, 'Duplicate retained review note identity')
            notes[pin] = matrix.integer(row['retained_note_byte_count'], 1, MAX_NOTE_BYTES)
        else:
            require(row['retained_note_byte_count'] is None, 'Unsubmitted item cannot retain note bytes')
    declaration = {'format': SPEC, 'followup_sha256': expected, 'rows': declarations}
    require(project(value, expected, declaration, report['declaration_sha256'], notes,
                    report['declared_inspection_date']) == report,
            'Retained review arithmetic differs')
    return report
