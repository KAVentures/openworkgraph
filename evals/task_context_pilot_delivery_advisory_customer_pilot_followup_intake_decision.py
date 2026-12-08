"""Explicit coordinator declaration selecting a source for further local review.

Selection here is a human declaration about which review artifact to inspect
next, not adoption of business outcomes, gate resolution, or deployment.
The original review and every candidate remain separately retained.
"""
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_history as history
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-intake-decision-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-intake-decision.v1'
PIN = 'advisory_customer_pilot_followup_intake_decision_sha256'
ACTIONS = ('select_candidate_for_further_review', 'retain_original_for_further_review', 'defer_selection')
ACKNOWLEDGMENTS = ('selected_packets_missing', 'selected_items_pending', 'candidate_dispute_present',
                   'candidate_information_request_present', 'candidate_overdue_items_present',
                   'historical_submission_withdrawn', 'historical_adverse_not_currently_declared',
                   'declared_date_reversal_present', 'no_intake_history_provided',
                   'original_gate_not_met_present', 'original_gate_unresolved_present',
                   'original_historical_adverse_changed_present')
MAX_BYTES = 2 * 1024 * 1024
MAX_REASON_BYTES = 64 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _validate_history(value, expected, base, plan, report, historical, history_pin):
    require((historical is None) == (history_pin is None), 'Complete optional exact history binding required')
    if historical is None:
        return
    history._pinned(historical, history_pin, history.PIN, history.FORMAT)
    require(historical['followup_sha256'] == expected
            and historical['base_review_sha256'] == base[review.PIN]
            and historical['selection_sha256'] == plan['selection_sha256']
            and historical['frozen_inventory_count'] == value['item_count']
            and historical['selected_item_count'] == plan['selected_item_count']
            and historical['candidate_adopted'] is False,
            'Intake history does not retain exact original review and exchange')
    checkpoints = historical['checkpoints']
    require(isinstance(checkpoints, list) and len(checkpoints) == historical['snapshot_count']
            and 2 <= len(checkpoints) <= history.MAX_SNAPSHOTS
            and checkpoints[-1]['intake_sha256'] == report[intake.PIN]
            and checkpoints[-1]['candidate_review_sha256'] == report['candidate_review_sha256'],
            'Selected intake must be the exact final retained history checkpoint')


def context(value, expected, base, base_pin, selection, selection_pin, report, report_pin,
            candidate, candidate_pin, historical=None, history_pin=None):
    plan = exchange.project(value, expected, base, base_pin, selection, selection_pin)
    history.validate_snapshot(value, expected, base, base_pin, plan, report, report_pin, candidate, candidate_pin)
    _validate_history(value, expected, base, plan, report, historical, history_pin)
    counts = report['state_counts']
    gates = value['current_gate_state_counts']
    facts = {
        'selected_packets_missing': not report['all_selected_packets_returned'],
        'selected_items_pending': counts['selected_pending'] > 0,
        'candidate_dispute_present': candidate['state_counts']['disputed'] > 0,
        'candidate_information_request_present': candidate['state_counts']['further_information_required'] > 0,
        'candidate_overdue_items_present': candidate['past_declared_due_count'] > 0,
        'historical_submission_withdrawn': historical is not None
            and historical['prior_submission_withdrawal_item_count'] > 0,
        'historical_adverse_not_currently_declared': historical is not None
            and historical['historical_adverse_not_currently_declared_count'] > 0,
        'declared_date_reversal_present': historical is not None and historical['declared_date_reversal_present'],
        'no_intake_history_provided': historical is None,
        'original_gate_not_met_present': gates['does_not_meet_declared_criterion'] > 0,
        'original_gate_unresolved_present': gates['unresolved'] > 0,
        'original_historical_adverse_changed_present': value['historical_adverse_no_longer_declared_count'] > 0,
    }
    return {'followup_sha256': expected, 'base_review_sha256': base_pin,
            'selection_sha256': selection_pin, 'intake_sha256': report_pin,
            'candidate_review_sha256': candidate_pin, 'intake_history_sha256': history_pin,
            'applicable_acknowledgments': [key for key in ACKNOWLEDGMENTS if facts[key]],
            'frozen_inventory_count': value['item_count'], 'selected_item_count': report['selected_item_count'],
            'intake_state_counts': deepcopy(counts), 'original_gate_state_counts': deepcopy(gates),
            'original_historical_adverse_changed_count': value['historical_adverse_no_longer_declared_count'],
            'candidate_review_state_counts': deepcopy(candidate['state_counts']),
            'candidate_declared_overdue_count': candidate['past_declared_due_count'],
            'candidate_inspection_date': candidate['declared_inspection_date']}


def specification(context, decision_id, coordinator_label, decision_date, action, reason_pin, acknowledgments):
    matrix.label(decision_id)
    matrix.label(coordinator_label)
    review._date(decision_date)
    require(action in ACTIONS and matrix.pin(reason_pin), 'Explicit coordinator action and reason digest required')
    require(list(acknowledgments) == context['applicable_acknowledgments'],
            'Every applicable retained concern must be explicitly acknowledged in canonical order')
    return {'format': SPEC, 'decision_id': decision_id, 'coordinator_label': coordinator_label,
            'declared_decision_date': decision_date, 'action': action,
            'context_sha256': digest(context), 'reason_bytes_sha256': reason_pin,
            'acknowledged_concerns': list(acknowledgments)}


def project(context, declared, declared_pin, reason_bytes):
    matrix.exact(declared, ('format', 'decision_id', 'coordinator_label', 'declared_decision_date', 'action',
                           'context_sha256', 'reason_bytes_sha256', 'acknowledged_concerns'))
    require(matrix.pin(declared_pin) and digest(declared) == declared_pin
            and declared == specification(context, declared['decision_id'], declared['coordinator_label'],
                                           declared['declared_decision_date'], declared['action'],
                                           declared['reason_bytes_sha256'], declared['acknowledged_concerns']),
            'Independent exact coordinator decision declaration required')
    require(review._date(declared['declared_decision_date']) >= review._date(context['candidate_inspection_date']),
            'Declared decision date precedes candidate inspection')
    require(type(reason_bytes) is bytes and 1 <= len(reason_bytes) <= MAX_REASON_BYTES
            and sha256(reason_bytes).hexdigest() == declared['reason_bytes_sha256']
            and bool(reason_bytes.decode('utf-8', errors='strict').strip()),
            'Exact nonempty private decision reason bytes required')
    action = declared['action']
    selected = context['candidate_review_sha256'] if action == ACTIONS[0] else (
        context['base_review_sha256'] if action == ACTIONS[1] else None)
    result = {'format': FORMAT, 'decision_declaration_bytes_sha256': declared_pin,
              'context_sha256': digest(context), 'followup_sha256': context['followup_sha256'],
              'base_review_sha256': context['base_review_sha256'],
              'intake_sha256': context['intake_sha256'], 'candidate_review_sha256': context['candidate_review_sha256'],
              'intake_history_sha256': context['intake_history_sha256'],
              'declared_decision_date': declared['declared_decision_date'], 'action': action,
              'selected_review_sha256': selected, 'acknowledged_concerns': deepcopy(declared['acknowledged_concerns']),
              'reason_bytes_sha256': declared['reason_bytes_sha256'], 'reason_byte_count': len(reason_bytes),
              'original_gate_state_counts': deepcopy(context['original_gate_state_counts']),
              'candidate_review_state_counts': deepcopy(context['candidate_review_state_counts']),
              'intake_state_counts': deepcopy(context['intake_state_counts']),
              'coordinator_identity_authenticated': False, 'reason_truth_verified': False,
              'complete_intake_history_established': False,
              'review_source_selected_for_further_inspection': selected is not None,
              'original_declaration_modified': False, 'original_gate_resolved': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private coordinator decision exceeds byte budget')
    return result
