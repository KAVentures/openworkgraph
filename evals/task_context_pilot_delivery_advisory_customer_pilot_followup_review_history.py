"""Review-declaration history for one immutable follow-up inventory.

This history retains original submissions and disputes even if a subsequent
declaration is favorable, missing or assigned to another reviewer. Declared
dates and order are not authenticated, and no original criterion is resolved.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_query as query
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-review-history.v1'
PIN = 'advisory_customer_pilot_followup_review_history_sha256'
MAX_SNAPSHOTS = 12
MAX_BYTES = 64 * 1024 * 1024
ADVERSE = ('further_information_required', 'disputed')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _validate(value, expected, report, pin):
    filters = query.specification(value, expected, reviewed=report, review_pin=pin)
    rows = query._filters(value, expected, report, pin, filters)
    day = review._date(report['declared_inspection_date'])
    declarations = [row['declaration'] for row in rows.values()]
    notes = {}
    for row in rows.values():
        declared = row['declaration']
        if declared['state'] in review.SUBMITTED:
            key = declared['note_bytes_sha256']
            require(key not in notes, 'Duplicate historical note identity')
            notes[key] = matrix.integer(row['retained_note_byte_count'], 1, review.MAX_NOTE_BYTES)
        else:
            require(row['retained_note_byte_count'] is None, 'Unsubmitted item cannot retain note bytes')
    declaration = {'format': review.SPEC, 'followup_sha256': expected, 'rows': declarations}
    require(review.project(value, expected, declaration, report['declaration_sha256'],
                           notes, day.isoformat()) == report, 'Retained review arithmetic differs')
    return rows, day


def _changes(before, current):
    result = []
    for ident, old in before.items():
        new = current[ident]
        a, b = old['declaration'], new['declaration']
        changed = [key for key in ('state', 'owner_label', 'reviewer_label',
                                   'due_date', 'review_date', 'note_bytes_sha256') if a[key] != b[key]]
        if not changed and old['due_state'] == new['due_state']:
            continue
        result.append({'item_id': ident, 'changed_fields': changed,
                       'previous_state': a['state'], 'current_state': b['state'],
                       'previous_due_state': old['due_state'], 'current_due_state': new['due_state'],
                       'previous_note_sha256': a['note_bytes_sha256'],
                       'current_note_sha256': b['note_bytes_sha256'],
                       'previous_submission_withdrawn': a['state'] in review.SUBMITTED and b['state'] not in review.SUBMITTED,
                       'previous_adverse_declaration_changed': a['state'] in ADVERSE and b['state'] != a['state'],
                       'declared_review_date_reversed': a['review_date'] is not None and b['review_date'] is not None
                           and review._date(b['review_date']) < review._date(a['review_date'])})
    return result


def project(value, expected, reports):
    followup.validate(value, expected)
    require(isinstance(reports, list) and 2 <= len(reports) <= MAX_SNAPSHOTS,
            'Two to twelve explicitly ordered original review reports required')
    seen = set()
    previous = None
    checkpoints, transitions = [], []
    histories = {row['item_id']: {'item_id': row['item_id'], 'kind': row['kind'],
                                 'priority': row['priority'], 'adverse_declarations': [],
                                 'submitted_note_identities': [], 'withdrawal_ordinals': []}
                 for row in value['items']}
    for ordinal, (report, pin) in enumerate(reports, 1):
        require(pin not in seen, 'Repeated retained review identity')
        seen.add(pin)
        rows, day = _validate(value, expected, report, pin)
        checkpoints.append({'ordinal': ordinal, 'review_sha256': pin,
                            'declaration_sha256': report['declaration_sha256'],
                            'declared_inspection_date': day.isoformat(),
                            'state_counts': deepcopy(report['state_counts']),
                            'past_declared_due_count': report['past_declared_due_count']})
        for ident, row in rows.items():
            declared = row['declaration']
            if declared['state'] in ADVERSE:
                histories[ident]['adverse_declarations'].append({
                    'ordinal': ordinal, 'state': declared['state'],
                    'note_bytes_sha256': declared['note_bytes_sha256']})
            if declared['state'] in review.SUBMITTED:
                histories[ident]['submitted_note_identities'].append({
                    'ordinal': ordinal, 'note_bytes_sha256': declared['note_bytes_sha256']})
        if previous is not None:
            old_rows, old_day = previous
            changes = _changes(old_rows, rows)
            for changed in changes:
                if changed['previous_submission_withdrawn']:
                    histories[changed['item_id']]['withdrawal_ordinals'].append(ordinal)
            transitions.append({'from_ordinal': ordinal - 1, 'to_ordinal': ordinal,
                                'declared_inspection_date_reversed': day < old_day,
                                'changed_item_count': len(changes), 'changes': changes})
        previous = (rows, day)
    current, _ = previous
    retained = []
    for ident, item in histories.items():
        if item['adverse_declarations'] or item['submitted_note_identities'] or item['withdrawal_ordinals']:
            state = current[ident]['declaration']['state']
            item['current_state'] = state
            item['prior_adverse_not_currently_declared'] = bool(item['adverse_declarations']) and state not in ADVERSE
            item['original_gate_resolved'] = False
            retained.append(item)
    result = {'format': FORMAT, 'followup_sha256': expected,
              'original_continuity_sha256': value['continuity_sha256'],
              'snapshot_count': len(checkpoints), 'item_count': value['item_count'],
              'checkpoints': checkpoints, 'transitions': transitions,
              'retained_submission_and_adverse_history': retained,
              'prior_adverse_not_currently_declared_count': sum(
                  row['prior_adverse_not_currently_declared'] for row in retained),
              'submission_withdrawal_item_count': sum(bool(row['withdrawal_ordinals']) for row in retained),
              'declared_date_reversal_present': any(row['declared_inspection_date_reversed']
                  or any(change['declared_review_date_reversed'] for change in row['changes']) for row in transitions),
              'original_gate_state_counts': deepcopy(value['current_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              'authenticated_chronology': False, 'reviewer_identity_authenticated': False,
              'note_truth_verified': False, 'original_gate_resolved': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private review history exceeds byte budget')
    return result
