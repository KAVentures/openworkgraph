"""Reconcile a chain of explicitly selected, private local review rounds.

Every round has an original base, optional assignment amendment, one frozen
exchange, candidate intake and explicit coordinator decision. The chain is
a declaration of retained artifact order, not an authenticated chronology,
adoption, access grant, business outcome or permission to execute a task.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_assignment as assignment
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_decision as decision
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-rounds.v1'
PIN = 'advisory_customer_pilot_followup_rounds_sha256'
MAX_ROUNDS = 8
MAX_BYTES = 48 * 1024 * 1024
ADVERSE = ('further_information_required', 'disputed')
REVIEW_ACTIONS = ('base_retained', 'candidate_selected', 'selection_deferred')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _pinned(value, field, kind):
    require(isinstance(value, dict) and value.get('format') == kind
            and matrix.pin(value.get(field))
            and digest({key: item for key, item in value.items() if key != field}) == value[field],
            'Exact retained round report required')
    for key in ('original_gate_resolved', 'deployment_approved', 'execution_authorized',
                'external_distribution_authorized'):
        require(value.get(key) is False, 'Round report cannot authorize an original gate or execution')


def _declaration(report):
    return {'format': review.SPEC, 'followup_sha256': report['followup_sha256'],
            'rows': [deepcopy(row['declaration']) for row in report['items']]}


def _assignment(value, expected, base, base_pin, patch, patch_pin, amended, amended_pin, report):
    if patch is None:
        require(patch_pin is None and report is None and base is not None
                and amended == base and amended_pin == base_pin,
                'Absent assignment amendment must retain the exact original base')
        return
    require(report is not None, 'Exact assignment amendment report required')
    _pinned(report, assignment.PIN, assignment.FORMAT)
    calculated, declaration, rebuilt = assignment.project(value, expected, base, base_pin, patch, patch_pin)
    require(report == calculated and rebuilt == amended and amended_pin == rebuilt[review.PIN]
            and digest(declaration) == amended['declaration_sha256'],
            'Round assignment candidate differs from exact reproduction')


def _decision(context, declared, declared_pin, reason, report):
    _pinned(report, decision.PIN, decision.FORMAT)
    require(decision.project(context, declared, declared_pin, reason) == report,
            'Round coordinator decision differs from exact reproduction')
    selected = report['selected_review_sha256']
    action = report['action']
    if action == decision.ACTIONS[0]:
        require(selected == context['candidate_review_sha256'], 'Selected candidate identity differs')
        return 'candidate_selected', selected
    if action == decision.ACTIONS[1]:
        require(selected == context['base_review_sha256'], 'Selected base identity differs')
        return 'base_retained', selected
    require(action == decision.ACTIONS[2] and selected is None, 'Deferred selection must not select a review')
    return 'selection_deferred', None


def _note_map(report):
    if report is None:
        return {}
    return {row['declaration']['note_bytes_sha256']: row['item_id']
            for row in report['items'] if row['declaration']['state'] in review.SUBMITTED}


def _preserve_submitted(before, after):
    """No earlier selected submission can change during an assignment/intake."""
    if before is None:
        return
    require(after is not None and before['item_count'] == after['item_count'],
            'Original selected review population differs')
    for prior, current in zip(before['items'], after['items']):
        if prior['declaration']['state'] in review.SUBMITTED:
            require(prior['declaration'] == current['declaration']
                    and prior['retained_note_byte_count'] == current['retained_note_byte_count'],
                    'Earlier selected submitted review cannot be overwritten')


def _review_changes(value, before, amended, candidate, selected, report):
    old_rows = before['items'] if before is not None else [
        {'declaration': row, 'retained_note_byte_count': None} for row in review.template(
            value, value[followup.PIN])['rows']]
    selected_rows = selected['items'] if selected is not None else [None] * len(old_rows)
    rows = []
    for prior, assigned, proposed, chosen, result in zip(old_rows, amended['items'],
            candidate['items'], selected_rows, report['items']):
        old, middle, new = prior['declaration'], assigned['declaration'], proposed['declaration']
        final = chosen['declaration'] if chosen is not None else None
        changed = old != middle or middle != new or (final is not None and new != final)
        if not changed and result['state'] == intake.STATES[0]:
            continue
        rows.append({'item_id': old['item_id'], 'prior_state': old['state'],
                     'assigned_state': middle['state'], 'candidate_state': new['state'],
                     'selected_state': final['state'] if final is not None else None,
                     'intake_state': result['state'], 'return_sha256': result['return_sha256'],
                     'prior_row_sha256': digest(old), 'assigned_row_sha256': digest(middle),
                     'candidate_row_sha256': digest(new),
                     'selected_row_sha256': digest(final) if final is not None else None,
                     'candidate_note_bytes_sha256': new['note_bytes_sha256'],
                     'selected_note_bytes_sha256': final['note_bytes_sha256'] if final is not None else None,
                     'original_gate_resolved': False})
    return rows


def _round(value, expected, before, before_pin, material):
    matrix.exact(material, ('assignment_patch', 'assignment_patch_sha256', 'assignment_report',
                            'assigned_review', 'assigned_review_sha256', 'selection',
                            'selection_sha256', 'intake_report', 'candidate_review',
                            'candidate_review_sha256', 'intake_history', 'intake_history_sha256',
                            'decision_declaration', 'decision_declaration_sha256', 'reason_bytes',
                            'decision_report'))
    amended, amended_pin = material['assigned_review'], material['assigned_review_sha256']
    review.validate_report(value, expected, amended, amended_pin)
    _assignment(value, expected, before, before_pin, material['assignment_patch'],
                material['assignment_patch_sha256'], amended, amended_pin, material['assignment_report'])
    _preserve_submitted(before, amended)
    selection, selection_pin = material['selection'], material['selection_sha256']
    plan = exchange.project(value, expected, amended, amended_pin, selection, selection_pin)
    report = material['intake_report']
    candidate, candidate_pin = material['candidate_review'], material['candidate_review_sha256']
    history.validate_snapshot(value, expected, amended, amended_pin, plan, report, report[intake.PIN],
                              candidate, candidate_pin)
    _preserve_submitted(amended, candidate)
    context = decision.context(value, expected, amended, amended_pin, selection, selection_pin,
                               report, report[intake.PIN], candidate, candidate_pin,
                               material['intake_history'], material['intake_history_sha256'])
    verdict = material['decision_report']
    action, selected_pin = _decision(context, material['decision_declaration'],
                                     material['decision_declaration_sha256'], material['reason_bytes'], verdict)
    selected = candidate if action == REVIEW_ACTIONS[1] else amended if action == REVIEW_ACTIONS[0] else None
    if selected is not None:
        _preserve_submitted(before, selected)
        require(selected[review.PIN] == selected_pin, 'Selected review source differs')
    changes = _review_changes(value, before, amended, candidate, selected, report)
    result = {'incoming_review_sha256': before_pin, 'assignment_sha256':
              material['assignment_report'][assignment.PIN] if material['assignment_report'] is not None else None,
              'assigned_review_sha256': amended_pin, 'selection_sha256': selection_pin,
              'intake_sha256': report[intake.PIN], 'candidate_review_sha256': candidate_pin,
              'intake_history_sha256': material['intake_history_sha256'],
              'decision_sha256': verdict[decision.PIN], 'decision_action': action,
              'selected_review_sha256': selected_pin,
              'declared_assignment_inspection_date': amended['declared_inspection_date'],
              'declared_candidate_inspection_date': candidate['declared_inspection_date'],
              'declared_decision_date': verdict['declared_decision_date'],
              'acknowledged_concerns': deepcopy(verdict['acknowledged_concerns']),
              'selected_item_count': report['selected_item_count'],
              'intake_state_counts': deepcopy(report['state_counts']),
              'assigned_review_state_counts': deepcopy(amended['state_counts']),
              'candidate_review_state_counts': deepcopy(candidate['state_counts']),
              'selected_review_state_counts': deepcopy(selected['state_counts']) if selected is not None else None,
              'changed_or_selected_item_count': len(changes), 'changes': changes,
              'original_gate_resolved': False}
    return result, selected, candidate


def project(value, expected, initial, initial_pin, rounds):
    followup.validate(value, expected)
    require(isinstance(rounds, list) and 1 <= len(rounds) <= MAX_ROUNDS,
            'One to eight explicitly ordered review rounds required')
    require((initial is None) == (initial_pin is None), 'Complete optional initial review binding required')
    if initial is not None:
        review.validate_report(value, expected, initial, initial_pin)
    prior, prior_pin = initial, initial_pin
    seen = {key: set() for key in ('selection_sha256', 'intake_sha256', 'decision_sha256')}
    checkpoints = []
    candidate_history = {}
    selected_history = {}
    prior_day = None
    for ordinal, material in enumerate(rounds, 1):
        require(ordinal == 1 or prior is not None, 'A deferred selection terminates the retained round chain')
        checkpoint, selected, candidate = _round(value, expected, prior, prior_pin, material)
        for key, pins in seen.items():
            require(checkpoint[key] not in pins, 'Repeated retained round source identity')
            pins.add(checkpoint[key])
        day = review._date(checkpoint['declared_decision_date'])
        checkpoint['ordinal'] = ordinal
        checkpoint['declared_round_date_reversed'] = prior_day is not None and day < prior_day
        prior_day = day
        checkpoints.append(checkpoint)
        # Keep candidate submissions even where the coordinator selected the
        # original base or deferred. A later selection cannot erase a dispute.
        for change in checkpoint['changes']:
            if change['intake_state'] != intake.STATES[3]:
                continue
            ident = change['item_id']
            candidate_history.setdefault(ident, []).append({
                'round_ordinal': ordinal, 'state': change['candidate_state'],
                'note_bytes_sha256': change['candidate_note_bytes_sha256'],
                'return_sha256': change['return_sha256'],
                'selected_in_round': checkpoint['decision_action'] == REVIEW_ACTIONS[1]})
        if selected is not None:
            for row in selected['items']:
                declared = row['declaration']
                if declared['state'] in review.SUBMITTED:
                    selected_history.setdefault(row['item_id'], []).append({
                        'round_ordinal': ordinal, 'state': declared['state'],
                        'note_bytes_sha256': declared['note_bytes_sha256']})
        prior, prior_pin = selected, checkpoint['selected_review_sha256']
    final = {row['item_id']: row['declaration'] for row in prior['items']} if prior is not None else {}
    histories = []
    for item in value['items']:
        ident = item['item_id']
        proposed = candidate_history.get(ident, [])
        chosen = selected_history.get(ident, [])
        if not proposed and not chosen:
            continue
        current = final.get(ident)
        current_state = current['state'] if current is not None else None
        histories.append({'item_id': ident, 'candidate_submissions': proposed, 'selected_submissions': chosen,
                          'final_selected_state': current_state,
                          'historical_candidate_adverse_not_in_final_selection': any(
                              row['state'] in ADVERSE for row in proposed) and current_state not in ADVERSE,
                          'unselected_candidate_submission_present': any(not row['selected_in_round'] for row in proposed),
                          'original_gate_resolved': False})
    counts = Counter(row['decision_action'] for row in checkpoints)
    result = {'format': FORMAT, 'followup_sha256': expected, 'initial_review_sha256': initial_pin,
              'final_selected_review_sha256': prior_pin, 'frozen_inventory_count': value['item_count'],
              'round_count': len(checkpoints), 'decision_action_counts': {key: counts[key] for key in REVIEW_ACTIONS},
              'checkpoints': checkpoints, 'retained_submission_history': histories,
              'historical_candidate_adverse_not_in_final_selection_count': sum(
                  row['historical_candidate_adverse_not_in_final_selection'] for row in histories),
              'unselected_candidate_submission_item_count': sum(
                  row['unselected_candidate_submission_present'] for row in histories),
              'declared_round_date_reversal_present': any(row['declared_round_date_reversed'] for row in checkpoints),
              'final_selection_deferred': prior is None,
              'original_gate_state_counts': deepcopy(value['current_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              'authenticated_chronology': False, 'complete_review_history_established': False,
              'reviewer_identity_authenticated': False, 'note_truth_verified': False,
              'original_gate_resolved': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private review round history exceeds byte budget')
    return result
