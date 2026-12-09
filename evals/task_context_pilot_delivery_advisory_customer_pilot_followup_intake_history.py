"""Compare exact candidate intakes for one frozen reviewer exchange.

Later returns may be missing, pending, revised or disputed. No previous
declaration is erased or silently adopted. Original source custody is
reproduced by the local operator; this model reconciles the retained reports.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-intake-history.v1'
PIN = 'advisory_customer_pilot_followup_intake_history_sha256'
MAX_SNAPSHOTS = 8
MAX_BYTES = 32 * 1024 * 1024
ADVERSE = ('further_information_required', 'disputed')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _pinned(value, expected, field, kind):
    require(isinstance(value, dict) and value.get('format') == kind
            and matrix.pin(expected) and value.get(field) == expected
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and all(value.get(key) is False for key in ('original_gate_resolved', 'deployment_approved',
                                                        'execution_authorized', 'external_distribution_authorized')),
            'Exact nonauthorizing retained intake required')


def _packet_population(plan, report):
    by_pin = {}
    require(isinstance(report['packets'], list) and len(report['packets']) == len(plan['packets']),
            'Original selected packet population differs')
    for original, row in zip(plan['packets'], report['packets']):
        matrix.exact(row, ('packet_sha256', 'return_sha256', 'packet_item_count',
                           'declared_return_item_count', 'return_present'))
        pin = original[exchange.PIN]
        require(row['packet_sha256'] == pin and row['packet_item_count'] == original['item_count']
                and type(row['return_present']) is bool, 'Retained intake packet identity differs')
        if row['return_present']:
            require(matrix.pin(row['return_sha256']) and row['declared_return_item_count'] == original['item_count'],
                    'Present return must account for its entire selected packet')
        else:
            require(row['return_sha256'] is None and row['declared_return_item_count'] == 0,
                    'Absent return must remain absent')
        for item in original['items']:
            require(item['review_item_id'] not in by_pin, 'Repeated opaque reviewer item identity')
            by_pin[item['review_item_id']] = row
    pins = [row['return_sha256'] for row in report['packets'] if row['return_present']]
    require(len(pins) == len(set(pins)), 'Repeated retained return digest')
    return by_pin


def validate_snapshot(value, expected, base, base_pin, plan, report, report_pin, candidate, candidate_pin):
    review.validate_report(value, expected, base, base_pin)
    review.validate_report(value, expected, candidate, candidate_pin)
    _pinned(report, report_pin, intake.PIN, intake.FORMAT)
    require(report['followup_sha256'] == expected and report['base_review_sha256'] == base_pin
            and report['selection_sha256'] == plan['selection_sha256']
            and report['candidate_review_sha256'] == candidate_pin
            and report['candidate_declaration_sha256'] == candidate['declaration_sha256']
            and report['declared_inspection_date'] == candidate['declared_inspection_date']
            and report['frozen_inventory_count'] == value['item_count']
            and report['selected_item_count'] == plan['selected_item_count']
            and report['candidate_adopted'] is False
            and report['original_declaration_modified'] is False,
            'Intake does not bind exact original and candidate reviews')
    require(review._date(candidate['declared_inspection_date']) >= review._date(base['declared_inspection_date']),
            'Candidate declared inspection date precedes original review')
    packet_by_item = _packet_population(plan, report)
    selected = {row['item_id']: row for row in plan['mapping']}
    rows = report['items']
    require(isinstance(rows, list) and len(rows) == value['item_count'], 'Intake inventory differs')
    result = {}
    new_notes, old_notes = set(), set()
    for before, after, row in zip(base['items'], candidate['items'], rows):
        original = before['declaration']
        proposed = after['declaration']
        ident = original['item_id']
        matrix.exact(row, ('item_id', 'state', 'original_state', 'candidate_state', 'return_sha256',
                           'original_gate_resolved'))
        require(row['item_id'] == ident == proposed['item_id']
                and row['original_state'] == original['state'] and row['candidate_state'] == proposed['state']
                and row['state'] in intake.STATES and row['original_gate_resolved'] is False,
                'Original intake item identity differs')
        if original['note_bytes_sha256'] is not None:
            old_notes.add(original['note_bytes_sha256'])
        selected_row = selected.get(ident)
        if selected_row is None:
            require(row['state'] == intake.STATES[0] and row['return_sha256'] is None
                    and proposed == original, 'Unselected original declaration changed')
        else:
            packet = packet_by_item[selected_row['review_item_id']]
            require(original['state'] == 'assigned' and row['return_sha256'] == packet['return_sha256'],
                    'Candidate does not retain original assignment and return binding')
            if not packet['return_present']:
                require(row['state'] == intake.STATES[1] and proposed == original,
                        'Missing return cannot manufacture a declaration')
            elif row['state'] == intake.STATES[2]:
                require(proposed == original, 'Pending return cannot modify original assignment')
            else:
                require(row['state'] == intake.STATES[3] and proposed['state'] in review.SUBMITTED
                        and all(proposed[key] == original[key] for key in (
                            'item_id', 'owner_label', 'reviewer_label', 'due_date')),
                        'Submitted return cannot change original assignment')
                new_notes.add(proposed['note_bytes_sha256'])
        result[ident] = {'item_id': ident, 'intake_state': row['state'], 'candidate_state': proposed['state'],
                         'return_sha256': row['return_sha256'], 'note_bytes_sha256': proposed['note_bytes_sha256'],
                         'review_date': proposed['review_date'], 'due_state': after['due_state']}
    counts = Counter(row['state'] for row in rows)
    require(report['state_counts'] == {state: counts[state] for state in intake.STATES}
            and sum(counts[state] for state in intake.STATES[1:]) == plan['selected_item_count']
            and report['new_note_count'] == len(new_notes) == counts[intake.STATES[3]]
            and report['retained_original_note_count'] == len(old_notes)
            and not new_notes & old_notes
            and report['candidate_note_bytes_total'] == candidate['note_bytes_total']
            and report['all_selected_packets_returned'] is all(row['return_present'] for row in report['packets'])
            and report['all_selected_items_submitted'] is (counts[intake.STATES[3]] == plan['selected_item_count']),
            'Retained intake count or note arithmetic differs')
    return result


def _transition(previous, current):
    rows = []
    for ident, old in previous.items():
        new = current[ident]
        changed = [key for key in ('intake_state', 'candidate_state', 'return_sha256', 'note_bytes_sha256',
                                   'review_date', 'due_state') if old[key] != new[key]]
        if not changed:
            continue
        withdrawn = old['intake_state'] == intake.STATES[3] and new['intake_state'] != intake.STATES[3]
        rows.append({'item_id': ident, 'changed_fields': changed, 'previous': deepcopy(old),
                     'current': deepcopy(new), 'prior_submission_withdrawn': withdrawn,
                     'prior_adverse_not_currently_declared': old['candidate_state'] in ADVERSE
                         and new['candidate_state'] not in ADVERSE,
                     'declared_review_date_reversed': old['review_date'] is not None and new['review_date'] is not None
                         and review._date(new['review_date']) < review._date(old['review_date']),
                     'original_gate_resolved': False})
    return rows


def project(value, expected, base, base_pin, selection, selection_pin, snapshots):
    plan = exchange.project(value, expected, base, base_pin, selection, selection_pin)
    require(isinstance(snapshots, list) and 2 <= len(snapshots) <= MAX_SNAPSHOTS,
            'Two to eight explicitly ordered intake snapshots required')
    seen = set()
    checkpoints, transitions = [], []
    histories = {}
    previous = None
    for ordinal, (report, report_pin, candidate, candidate_pin) in enumerate(snapshots, 1):
        require(report_pin not in seen, 'Repeated exact intake snapshot')
        seen.add(report_pin)
        rows = validate_snapshot(value, expected, base, base_pin, plan, report, report_pin, candidate, candidate_pin)
        day = review._date(report['declared_inspection_date'])
        checkpoints.append({'ordinal': ordinal, 'intake_sha256': report_pin,
                            'candidate_review_sha256': candidate_pin,
                            'candidate_declaration_sha256': candidate['declaration_sha256'],
                            'declared_inspection_date': day.isoformat(),
                            'state_counts': deepcopy(report['state_counts']),
                            'packet_return_count': sum(row['return_present'] for row in report['packets']),
                            'all_selected_packets_returned': report['all_selected_packets_returned']})
        for ident, row in rows.items():
            if row['intake_state'] != intake.STATES[3]:
                continue
            entry = histories.setdefault(ident, {'item_id': ident, 'submitted_declarations': [],
                                                 'withdrawal_ordinals': []})
            entry['submitted_declarations'].append({'ordinal': ordinal, 'state': row['candidate_state'],
                                                   'note_bytes_sha256': row['note_bytes_sha256'],
                                                   'return_sha256': row['return_sha256']})
        if previous is not None:
            prior, prior_day, prior_report = previous
            changes = _transition(prior, rows)
            for changed in changes:
                if changed['prior_submission_withdrawn']:
                    histories[changed['item_id']]['withdrawal_ordinals'].append(ordinal)
            packet_changes = []
            for old, new in zip(prior_report['packets'], report['packets']):
                if old['return_sha256'] != new['return_sha256']:
                    packet_changes.append({'packet_sha256': old['packet_sha256'],
                                           'previous_return_sha256': old['return_sha256'],
                                           'current_return_sha256': new['return_sha256'],
                                           'previous_return_withdrawn': old['return_present'] and not new['return_present']})
            transitions.append({'from_ordinal': ordinal - 1, 'to_ordinal': ordinal,
                                'declared_inspection_date_reversed': day < prior_day,
                                'changed_item_count': len(changes), 'changes': changes,
                                'changed_packet_count': len(packet_changes), 'packet_changes': packet_changes})
        previous = (rows, day, report)
    final = previous[0]
    history = []
    for ident, row in histories.items():
        current = final[ident]
        adverse = any(item['state'] in ADVERSE for item in row['submitted_declarations'])
        history.append({**row, 'current_intake_state': current['intake_state'],
                        'current_candidate_state': current['candidate_state'],
                        'historical_adverse_not_currently_declared': adverse and current['candidate_state'] not in ADVERSE,
                        'original_gate_resolved': False})
    result = {'format': FORMAT, 'followup_sha256': expected, 'base_review_sha256': base_pin,
              'selection_sha256': selection_pin, 'frozen_inventory_count': value['item_count'],
              'selected_item_count': plan['selected_item_count'], 'snapshot_count': len(checkpoints),
              'checkpoints': checkpoints, 'transitions': transitions, 'retained_submission_history': history,
              'prior_submission_withdrawal_item_count': sum(bool(row['withdrawal_ordinals']) for row in history),
              'historical_adverse_not_currently_declared_count': sum(
                  row['historical_adverse_not_currently_declared'] for row in history),
              'declared_date_reversal_present': any(row['declared_inspection_date_reversed']
                  or any(change['declared_review_date_reversed'] for change in row['changes']) for row in transitions),
              'candidate_adopted': False, 'authenticated_chronology': False, 'reviewer_identity_authenticated': False,
              'note_truth_verified': False, 'original_gate_resolved': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private intake history exceeds byte budget')
    return result
