"""Retain ordered advisory batch response snapshots without erasing withdrawals.

A batch can receive late, revised or withdrawn responses. A newer response
never deletes earlier questions or establishes an authenticated chronology.
Content fingerprints compare exact text, categories and evidence references
only; they are not semantic equivalence, human agreement or review transfer.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as dates
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_validate as validator
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-batch-history.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_batch_history_sha256'
MAX_SNAPSHOTS = 8
MAX_BYTES = 64 * 1024 * 1024
PACKET_TRANSITIONS = ('unchanged_missing', 'newly_returned', 'return_withdrawn',
                      'unchanged_response', 'response_replaced')
FALSE_FIELDS = ('authenticated_chronology', 'complete_response_history_established',
                'semantic_equivalence_established', 'prior_human_review_transferred',
                'proposal_text_verified', 'original_declaration_modified',
                'original_gate_resolved', 'execution_authorized', 'deployment_approved',
                'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def content_identity(item_id, packet_pin, question):
    return digest({'item_id': item_id, 'packet_sha256': packet_pin,
                   'kind': question['kind'], 'question': question['question'],
                   'source_evidence_refs': question['source_evidence_refs']})


def _identity_map(report):
    result = {}
    for item in report['items']:
        for question in item['questions']:
            pin = content_identity(item['item_id'], item['packet_sha256'], question)
            require(pin not in result, 'Repeated exact question content in one retained response snapshot')
            result[pin] = (item, question)
    return result


def _packet_transition(before, after):
    require(before['ordinal'] == after['ordinal'] and before['packet_sha256'] == after['packet_sha256']
            and before['selected_item_count'] == after['selected_item_count'],
            'Original packet population changed across batch history')
    old, new = before['response_sha256'], after['response_sha256']
    state = ('unchanged_missing' if old is None and new is None else
             'newly_returned' if old is None else
             'return_withdrawn' if new is None else
             'unchanged_response' if old == new else 'response_replaced')
    return {'ordinal': before['ordinal'], 'packet_sha256': before['packet_sha256'],
            'previous_response_sha256': old, 'current_response_sha256': new,
            'transition': state, 'original_gate_resolved': False}


def _item_transition(old, new):
    for key in ('item_id', 'original_queue_priority', 'original_concerns',
                'packet_ordinal', 'packet_sha256', 'item_ref'):
        require(old[key] == new[key], 'Original selected or unselected item identity changed')
    old_questions = {content_identity(old['item_id'], old['packet_sha256'], q): q for q in old['questions']}
    new_questions = {content_identity(new['item_id'], new['packet_sha256'], q): q for q in new['questions']}
    previous = set(old_questions)
    current = set(new_questions)
    retained = sorted(previous & current)
    added = sorted(current - previous)
    withdrawn = sorted(previous - current)
    changed_identity = [pin for pin in retained if old_questions[pin]['question_sha256'] !=
                        new_questions[pin]['question_sha256']]
    return {'item_id': old['item_id'], 'previous_response_state': old['response_state'],
            'current_response_state': new['response_state'],
            'previous_response_sha256': old['response_sha256'], 'current_response_sha256': new['response_sha256'],
            'retained_content_sha256s': retained, 'new_content_sha256s': added,
            'withdrawn_content_sha256s': withdrawn, 'retained_content_new_question_identity_sha256s': changed_identity,
            'response_state_changed': old['response_state'] != new['response_state'],
            'prior_human_review_transferred': False, 'original_gate_resolved': False}


def _transition(before, after, ordinal):
    packets = [_packet_transition(a, b) for a, b in zip(before['packets'], after['packets'])]
    items = [_item_transition(a, b) for a, b in zip(before['items'], after['items'])]
    counts = Counter(row['transition'] for row in packets)
    return {'from_ordinal': ordinal - 1, 'to_ordinal': ordinal,
            'previous_intake_sha256': before[intake.PIN], 'current_intake_sha256': after[intake.PIN],
            'packet_transition_counts': {state: counts[state] for state in PACKET_TRANSITIONS},
            'response_state_changed_item_count': sum(row['response_state_changed'] for row in items),
            'new_question_content_count': sum(len(row['new_content_sha256s']) for row in items),
            'withdrawn_question_content_count': sum(len(row['withdrawn_content_sha256s']) for row in items),
            'retained_content_new_question_identity_count': sum(
                len(row['retained_content_new_question_identity_sha256s']) for row in items),
            'packets': packets,
            'changed_items': [row for row in items if row['response_state_changed']
                              or row['previous_response_sha256'] != row['current_response_sha256']
                              or row['new_content_sha256s'] or row['withdrawn_content_sha256s']],
            'original_gate_resolved': False}


def project(plan, plan_pin, spec, spec_pin, value, value_pin, snapshots):
    batch.validate(plan, plan_pin, spec, spec_pin)
    require(value_pin == plan['queue_sha256'], 'Original batch queue differs')
    require(isinstance(snapshots, list) and 2 <= len(snapshots) <= MAX_SNAPSHOTS,
            'Two to eight ordered retained batch intake snapshots required')
    checkpoints, transitions, reports = [], [], []
    seen = set()
    observations = {}
    previous_day = None
    for ordinal, snapshot in enumerate(snapshots, 1):
        matrix.exact(snapshot, ('declared_inspection_date', 'intake', 'intake_sha256'))
        day = dates._date(snapshot['declared_inspection_date'])
        report, pin = snapshot['intake'], snapshot['intake_sha256']
        validator.validate(report, pin, plan=plan, spec=spec, queue_value=value)
        require(pin not in seen, 'Repeated exact batch intake snapshot')
        seen.add(pin)
        reversed_date = previous_day is not None and day < previous_day
        previous_day = day
        if reports:
            transitions.append(_transition(reports[-1], report, ordinal))
        reports.append(report)
        checkpoints.append({'ordinal': ordinal, 'intake_sha256': pin,
                            'declared_inspection_date': snapshot['declared_inspection_date'],
                            'declared_date_reversed': reversed_date,
                            'returned_packet_count': report['returned_packet_count'],
                            'missing_packet_count': report['missing_packet_count'],
                            'state_counts': deepcopy(report['state_counts']), 'question_count': report['question_count'],
                            'original_gate_resolved': False})
        for content, (item, question) in _identity_map(report).items():
            record = observations.setdefault(content, {'content_sha256': content,
                'item_id': item['item_id'], 'packet_sha256': item['packet_sha256'], 'kind': question['kind'],
                'source_evidence_refs': deepcopy(question['source_evidence_refs']), 'observations': []})
            record['observations'].append({'snapshot_ordinal': ordinal,
                'intake_sha256': pin, 'response_sha256': item['response_sha256'],
                'question_sha256': question['question_sha256']})
    final = reports[-1]
    latest = _identity_map(final)
    history = []
    for pin in sorted(observations):
        record = observations[pin]
        ordinals = [row['snapshot_ordinal'] for row in record['observations']]
        first = ordinals[0]
        record['present_snapshot_ordinals'] = ordinals
        record['absent_after_first_snapshot_ordinals'] = [i for i in range(first + 1, len(reports) + 1)
                                                          if i not in ordinals]
        record['current_question_sha256'] = latest[pin][1]['question_sha256'] if pin in latest else None
        record['withdrawn_in_current_snapshot'] = pin not in latest
        record['question_identity_changed'] = len({row['question_sha256'] for row in record['observations']}) > 1
        record['proposal_text_untrusted'] = True
        record['prior_human_review_transferred'] = False
        record['original_gate_resolved'] = False
        history.append(record)
    result = {'format': FORMAT, 'batch_sha256': plan_pin, 'specification_bytes_sha256': spec_pin,
              'queue_sha256': value_pin, 'followup_sha256': plan['followup_sha256'],
              'rounds_sha256': plan['rounds_sha256'], 'frozen_inventory_count': plan['frozen_inventory_count'],
              'selected_item_count': plan['selected_item_count'], 'packet_count': plan['packet_count'],
              'snapshot_count': len(reports), 'checkpoints': checkpoints, 'transitions': transitions,
              'current_intake_sha256': final[intake.PIN], 'current_state_counts': deepcopy(final['state_counts']),
              'current_question_count': final['question_count'],
              'distinct_question_content_count': len(history),
              'historical_question_content_absent_now_count': sum(row['withdrawn_in_current_snapshot'] for row in history),
              'question_content_with_identity_change_count': sum(row['question_identity_changed'] for row in history),
              'declared_date_reversal_present': any(row['declared_date_reversed'] for row in checkpoints),
              'historical_return_withdrawal_present': any(
                  row['packet_transition_counts']['return_withdrawn'] > 0 for row in transitions),
              'retained_question_content_history': history,
              'original_gate_state_counts': deepcopy(plan['original_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': plan['historical_adverse_no_longer_declared_count'],
              'proposal_text_included': False, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private batch response history exceeds byte budget')
    return result


def validate_report(plan, plan_pin, spec, spec_pin, value, value_pin, snapshots, report, report_pin):
    require(matrix.pin(report_pin) and report.get(PIN) == report_pin
            and project(plan, plan_pin, spec, spec_pin, value, value_pin, snapshots) == report,
            'Exact retained batch response history differs from reproduction')
    return report
