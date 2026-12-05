"""Independently reconcile a retained round ledger against its original population.

This verifier checks the declared row-hash/state transitions and all derived
counts. It does not claim that self-consistent reports establish source truth,
identity, chronological completeness, or authorization. The round operator
separately reproduces the original retained inputs and note bytes.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_decision as decision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
digest = matrix.digest
canonical = matrix.canonical
CHECKPOINT_KEYS = ('ordinal', 'incoming_review_sha256', 'assignment_sha256', 'assigned_review_sha256',
                   'selection_sha256', 'intake_sha256', 'candidate_review_sha256', 'intake_history_sha256',
                   'decision_sha256', 'decision_action', 'selected_review_sha256',
                   'declared_assignment_inspection_date', 'declared_candidate_inspection_date',
                   'declared_decision_date', 'declared_round_date_reversed', 'acknowledged_concerns',
                   'selected_item_count', 'intake_state_counts', 'assigned_review_state_counts',
                   'candidate_review_state_counts', 'selected_review_state_counts',
                   'changed_or_selected_item_count', 'changes', 'original_gate_resolved')
CHANGE_KEYS = ('item_id', 'prior_state', 'assigned_state', 'candidate_state', 'selected_state',
               'intake_state', 'return_sha256', 'prior_row_sha256', 'assigned_row_sha256',
               'candidate_row_sha256', 'selected_row_sha256', 'candidate_note_bytes_sha256',
               'selected_note_bytes_sha256', 'original_gate_resolved')
REPORT_KEYS = ('format', 'followup_sha256', 'initial_review_sha256', 'final_selected_review_sha256',
               'frozen_inventory_count', 'round_count', 'decision_action_counts', 'checkpoints',
               'retained_submission_history', 'historical_candidate_adverse_not_in_final_selection_count',
               'unselected_candidate_submission_item_count', 'declared_round_date_reversal_present',
               'final_selection_deferred', 'original_gate_state_counts',
               'historical_adverse_no_longer_declared_count', 'authenticated_chronology',
               'complete_review_history_established', 'reviewer_identity_authenticated',
               'note_truth_verified', 'original_gate_resolved', 'deployment_approved',
               'execution_authorized', 'external_distribution_authorized', rounds.PIN)
FALSE_FIELDS = ('authenticated_chronology', 'complete_review_history_established',
                'reviewer_identity_authenticated', 'note_truth_verified', 'original_gate_resolved',
                'deployment_approved', 'execution_authorized', 'external_distribution_authorized')


def _row(state, pin, note):
    require(state in review.STATES and matrix.pin(pin), 'Invalid original declaration row identity')
    require((matrix.pin(note) if state in review.SUBMITTED else note is None),
            'Submitted declaration note presence differs')
    return (state, pin, note)


def _rows(value, expected, report, pin):
    if report is None:
        require(pin is None, 'Complete optional exact review identity required')
        declarations = review.template(value, expected)['rows']
    else:
        review.validate_report(value, expected, report, pin)
        declarations = [row['declaration'] for row in report['items']]
    return {row['item_id']: _row(row['state'], digest(row), row['note_bytes_sha256']) for row in declarations}


def _counts(rows):
    counts = Counter(state for state, _, _ in rows.values())
    return {key: counts[key] for key in review.STATES}


def _acknowledgments(row, candidate_counts, intake_counts):
    roster = row['acknowledged_concerns']
    require(isinstance(roster, list) and roster == [key for key in decision.ACKNOWLEDGMENTS if key in roster],
            'Noncanonical coordinator concern acknowledgment roster')
    # Only facts available from the round ledger are reconstructed here.
    expected = {'selected_items_pending': intake_counts['selected_pending'] > 0,
                'selected_packets_missing': intake_counts['selected_missing_return'] > 0,
                'candidate_dispute_present': candidate_counts['disputed'] > 0,
                'candidate_information_request_present': candidate_counts['further_information_required'] > 0,
                'no_intake_history_provided': row['intake_history_sha256'] is None}
    for key, present in expected.items():
        require((key in roster) is present, 'Coordinator acknowledgment differs from retained round facts')


def _changes(row, previous, assigned, candidate, selected, candidate_history):
    changed = row['changes']
    require(isinstance(changed, list) and len(changed) == row['changed_or_selected_item_count']
            and len(changed) <= len(previous), 'Invalid round changed item population')
    identities = [change['item_id'] for change in changed]
    require(len(set(identities)) == len(identities)
            and identities == [ident for ident in previous if ident in set(identities)],
            'Round changed item order or identity differs')
    intake_counts = Counter({intake.STATES[0]: len(previous) - len(changed)})
    for change in changed:
        matrix.exact(change, CHANGE_KEYS)
        ident = change['item_id']
        old = previous[ident]
        require(change['original_gate_resolved'] is False
                and (change['prior_state'], change['prior_row_sha256']) == old[:2],
                'Previous selected declaration row differs')
        assignment_state, assignment_pin = change['assigned_state'], change['assigned_row_sha256']
        require(assignment_state in review.STATES and matrix.pin(assignment_pin), 'Invalid assigned row identity')
        if (assignment_state, assignment_pin) != old[:2]:
            require(row['assignment_sha256'] is not None and old[0] not in review.SUBMITTED
                    and assignment_state not in review.SUBMITTED,
                    'An assignment amendment cannot replace a submitted declaration')
        middle = _row(assignment_state, assignment_pin, old[2] if assignment_state in review.SUBMITTED else None)
        assigned[ident] = middle
        status = change['intake_state']
        require(status in intake.STATES, 'Unsupported retained intake state')
        intake_counts[status] += 1
        note = change['candidate_note_bytes_sha256']
        proposed = _row(change['candidate_state'], change['candidate_row_sha256'], note)
        candidate[ident] = proposed
        return_pin = change['return_sha256']
        if status == intake.STATES[0]:
            require(return_pin is None and proposed == middle, 'Unselected item cannot change candidate declaration')
        elif status == intake.STATES[1]:
            require(return_pin is None and middle[0] == 'assigned' and proposed == middle,
                    'Absent return must retain exact original assignment')
        elif status == intake.STATES[2]:
            require(matrix.pin(return_pin) and middle[0] == 'assigned' and proposed == middle,
                    'Pending return must retain exact original assignment')
        else:
            require(matrix.pin(return_pin) and middle[0] == 'assigned'
                    and proposed[0] in review.SUBMITTED and proposed != middle,
                    'Submitted return must retain an eligible original assignment')
            candidate_history.setdefault(ident, []).append({
                'round_ordinal': row['ordinal'], 'state': proposed[0], 'note_bytes_sha256': note,
                'return_sha256': return_pin, 'selected_in_round': row['decision_action'] == rounds.REVIEW_ACTIONS[1]})
        if row['decision_action'] == rounds.REVIEW_ACTIONS[2]:
            require(all(change[key] is None for key in ('selected_state', 'selected_row_sha256',
                                                        'selected_note_bytes_sha256')),
                    'Deferred selection cannot select a declaration row')
        else:
            chosen = _row(change['selected_state'], change['selected_row_sha256'],
                          change['selected_note_bytes_sha256'])
            require(chosen == (proposed if row['decision_action'] == rounds.REVIEW_ACTIONS[1] else middle),
                    'Selected declaration row differs from coordinator decision')
            selected[ident] = chosen
        # The producer omits only unchanged unselected rows. A redundant
        # row can conceal an incorrect changed/selected denominator.
        require(status != intake.STATES[0] or old != middle or middle != proposed,
                'Redundant unchanged unselected round row')
    return {key: intake_counts[key] for key in intake.STATES}


def _checkpoint(row, ordinal, previous, previous_pin, previous_day, candidate_history, selected_history, seen):
    matrix.exact(row, CHECKPOINT_KEYS)
    require(row['ordinal'] == ordinal and row['incoming_review_sha256'] == previous_pin
            and row['original_gate_resolved'] is False,
            'Round does not bind the exact preceding selected review')
    for key in ('assigned_review_sha256', 'selection_sha256', 'intake_sha256',
                'candidate_review_sha256', 'decision_sha256'):
        require(matrix.pin(row[key]), 'Invalid retained round source identity')
    for key in ('assignment_sha256', 'intake_history_sha256'):
        require(row[key] is None or matrix.pin(row[key]), 'Invalid optional round source identity')
    if row['assignment_sha256'] is None:
        require(row['assigned_review_sha256'] == previous_pin and previous_pin is not None,
                'Round without assignment amendment must retain original review')
    for key, identities in seen.items():
        require(row[key] not in identities, 'Repeated round source identity')
        identities.add(row[key])
    action = row['decision_action']
    require(action in rounds.REVIEW_ACTIONS, 'Unsupported explicit coordinator selection')
    expected_pin = (row['assigned_review_sha256'] if action == rounds.REVIEW_ACTIONS[0] else
                    row['candidate_review_sha256'] if action == rounds.REVIEW_ACTIONS[1] else None)
    require(row['selected_review_sha256'] == expected_pin, 'Round selection digest differs from decision')
    assigned_day = review._date(row['declared_assignment_inspection_date'])
    candidate_day = review._date(row['declared_candidate_inspection_date'])
    decision_day = review._date(row['declared_decision_date'])
    require(assigned_day <= candidate_day <= decision_day
            and row['declared_round_date_reversed'] is (previous_day is not None and decision_day < previous_day),
            'Declared round chronology flags differ')
    assigned, candidate = dict(previous), dict(previous)
    selected = dict(previous) if expected_pin is not None else {}
    intake_counts = _changes(row, previous, assigned, candidate, selected, candidate_history)
    require(row['intake_state_counts'] == intake_counts
            and matrix.integer(row['selected_item_count'], 1, len(previous)) ==
            sum(intake_counts[key] for key in intake.STATES[1:]),
            'Round intake denominator differs')
    require(row['assigned_review_state_counts'] == _counts(assigned)
            and row['candidate_review_state_counts'] == _counts(candidate)
            and row['selected_review_state_counts'] == (_counts(selected) if expected_pin is not None else None),
            'Round review state arithmetic differs')
    _acknowledgments(row, row['candidate_review_state_counts'], intake_counts)
    for population in (assigned, candidate, selected):
        notes = [note for _, _, note in population.values() if note is not None]
        require(len(notes) == len(set(notes)), 'Repeated submitted note identity within a review')
    for ident, (state, _, note) in selected.items():
        if state in review.SUBMITTED:
            selected_history.setdefault(ident, []).append({'round_ordinal': ordinal, 'state': state,
                                                          'note_bytes_sha256': note})
    return selected, expected_pin, decision_day


def validate(value, expected, initial, initial_pin, report, report_pin, final=None, final_pin=None):
    """Validate report arithmetic, and optionally bind the exact final review."""
    followup.validate(value, expected)
    matrix.exact(report, REPORT_KEYS)
    require(report['format'] == rounds.FORMAT and matrix.pin(report_pin) and report[rounds.PIN] == report_pin
            and digest({key: item for key, item in report.items() if key != rounds.PIN}) == report_pin
            and len(canonical(report)) <= rounds.MAX_BYTES
            and report['followup_sha256'] == expected and report['initial_review_sha256'] == initial_pin
            and report['frozen_inventory_count'] == value['item_count']
            and report['original_gate_state_counts'] == value['current_gate_state_counts']
            and report['historical_adverse_no_longer_declared_count'] == value['historical_adverse_no_longer_declared_count']
            and all(report[key] is False for key in FALSE_FIELDS),
            'Exact nonauthorizing round ledger required')
    rows = report['checkpoints']
    require(isinstance(rows, list) and len(rows) == matrix.integer(report['round_count'], 1, rounds.MAX_ROUNDS),
            'Invalid retained round population')
    prior, prior_pin = _rows(value, expected, initial, initial_pin), initial_pin
    candidate_history, selected_history = {}, {}
    seen = {key: set() for key in ('selection_sha256', 'intake_sha256', 'decision_sha256')}
    day = None
    for ordinal, row in enumerate(rows, 1):
        require(ordinal == 1 or prior_pin is not None, 'A deferred selection cannot be followed by another round')
        prior, prior_pin, day = _checkpoint(row, ordinal, prior, prior_pin, day,
                                           candidate_history, selected_history, seen)
    expected_history = []
    for item in value['items']:
        ident = item['item_id']
        proposed, chosen = candidate_history.get(ident, []), selected_history.get(ident, [])
        if not proposed and not chosen:
            continue
        state = prior[ident][0] if ident in prior else None
        expected_history.append({'item_id': ident, 'candidate_submissions': proposed, 'selected_submissions': chosen,
                                 'final_selected_state': state,
                                 'historical_candidate_adverse_not_in_final_selection': any(
                                     row['state'] in rounds.ADVERSE for row in proposed) and state not in rounds.ADVERSE,
                                 'unselected_candidate_submission_present': any(not row['selected_in_round'] for row in proposed),
                                 'original_gate_resolved': False})
    actions = Counter(row['decision_action'] for row in rows)
    require(report['retained_submission_history'] == expected_history
            and report['decision_action_counts'] == {key: actions[key] for key in rounds.REVIEW_ACTIONS}
            and report['final_selected_review_sha256'] == prior_pin
            and report['final_selection_deferred'] is (prior_pin is None)
            and report['historical_candidate_adverse_not_in_final_selection_count'] ==
                sum(row['historical_candidate_adverse_not_in_final_selection'] for row in expected_history)
            and report['unselected_candidate_submission_item_count'] ==
                sum(row['unselected_candidate_submission_present'] for row in expected_history)
            and report['declared_round_date_reversal_present'] is any(row['declared_round_date_reversed'] for row in rows),
            'Retained round history arithmetic differs')
    require((final is None) == (final_pin is None), 'Complete optional final review binding required')
    if final is not None:
        require(final_pin == prior_pin and _rows(value, expected, final, final_pin) == prior,
                'Exact final selected declaration differs from reconstructed round lineage')
    return report
