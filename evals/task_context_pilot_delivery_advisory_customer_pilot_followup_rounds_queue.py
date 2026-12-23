"""Deterministic private review queue across an exact retained round ledger.

The queue surfaces evidence gaps, adverse declarations, pending and missing
returns and repeated historical note identities. No item is closed by a
review submission, no priority is an action instruction, and the original
follow-up inventory remains the denominator.
"""
from collections import Counter, defaultdict
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_validate as validator
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-rounds-queue.v1'
PIN = 'advisory_customer_pilot_followup_rounds_queue_sha256'
MAX_BYTES = 48 * 1024 * 1024
CONCERNS = ('original_historical_adverse', 'original_current_unknown', 'original_criterion_gate',
            'original_coverage_gap', 'final_review_not_selected', 'final_unassigned', 'final_assigned',
            'final_declared_overdue', 'final_disputed', 'final_information_requested',
            'latest_selected_return_missing', 'latest_selected_return_pending',
            'historical_candidate_adverse_not_selected', 'historical_unselected_submission',
            'historical_note_reused_across_items', 'historical_note_repeated_for_item')
PRIORITIES = ('critical_safety_review', 'retained_adverse_review', 'missing_or_pending_review',
              'other_original_review', 'retained_review_for_inspection')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _note_occurrences(report):
    result = defaultdict(list)
    for row in report['retained_submission_history']:
        ident = row['item_id']
        for item in row['candidate_submissions']:
            result[item['note_bytes_sha256']].append((ident, item['round_ordinal']))
    return result


def _latest_exchange(report):
    selected = {}
    for checkpoint in report['checkpoints']:
        for row in checkpoint['changes']:
            if row['intake_state'] != intake.STATES[0]:
                selected[row['item_id']] = {'round_ordinal': checkpoint['ordinal'],
                                            'state': row['intake_state'],
                                            'return_sha256': row['return_sha256']}
    return selected


def _concerns(item, final, latest, history, reused, repeated, has_final):
    flags = set()
    kind = item['kind']
    if kind == 'historical_adverse':
        flags.add(CONCERNS[0])
    elif kind == 'current_unknown':
        flags.add(CONCERNS[1])
    elif kind == 'criterion_gate':
        flags.add(CONCERNS[2])
    elif kind in ('arm_review_gap', 'study_review_gap'):
        flags.add(CONCERNS[3])
    if not has_final:
        flags.add(CONCERNS[4])
    else:
        state = final['declaration']['state']
        if state == 'unassigned':
            flags.add(CONCERNS[5])
        elif state == 'assigned':
            flags.add(CONCERNS[6])
        elif state == 'disputed':
            flags.add(CONCERNS[8])
        elif state == 'further_information_required':
            flags.add(CONCERNS[9])
        if final['due_state'] == 'past_declared_due':
            flags.add(CONCERNS[7])
    if latest is not None:
        if latest['state'] == intake.STATES[1]:
            flags.add(CONCERNS[10])
        elif latest['state'] == intake.STATES[2]:
            flags.add(CONCERNS[11])
    if history is not None:
        if history['historical_candidate_adverse_not_in_final_selection']:
            flags.add(CONCERNS[12])
        if history['unselected_candidate_submission_present']:
            flags.add(CONCERNS[13])
    if reused:
        flags.add(CONCERNS[14])
    if repeated:
        flags.add(CONCERNS[15])
    return [key for key in CONCERNS if key in flags]


def _priority(item, concerns):
    if item['priority'] == followup.PRIORITIES[0]:
        return PRIORITIES[0]
    if any(key in concerns for key in (CONCERNS[0], CONCERNS[8], CONCERNS[9], CONCERNS[12], CONCERNS[14])):
        return PRIORITIES[1]
    if any(key in concerns for key in (CONCERNS[1], CONCERNS[4], CONCERNS[5], CONCERNS[6],
                                       CONCERNS[7], CONCERNS[10], CONCERNS[11])):
        return PRIORITIES[2]
    if any(key in concerns for key in (CONCERNS[2], CONCERNS[3])):
        return PRIORITIES[3]
    return PRIORITIES[4]


def project(value, expected, initial, initial_pin, report, report_pin, final=None, final_pin=None):
    validator.validate(value, expected, initial, initial_pin, report, report_pin, final, final_pin)
    require(report['final_selected_review_sha256'] == final_pin,
            'Queue requires exact final selected review or explicit deferred selection')
    final_rows = {row['item_id']: row for row in final['items']} if final is not None else {}
    histories = {row['item_id']: row for row in report['retained_submission_history']}
    latest = _latest_exchange(report)
    note_occurrences = _note_occurrences(report)
    reused = defaultdict(set)
    repeated = defaultdict(set)
    for pin, occurrences in note_occurrences.items():
        population = Counter(ident for ident, _ in occurrences)
        for ident, count in population.items():
            if len(population) > 1:
                reused[ident].add(pin)
            if count > 1:
                repeated[ident].add(pin)
    rows = []
    for item in value['items']:
        ident = item['item_id']
        current = final_rows.get(ident)
        history = histories.get(ident)
        last = latest.get(ident)
        flags = _concerns(item, current, last, history, reused[ident], repeated[ident], final is not None)
        row = {'item_id': ident, 'original_kind': item['kind'], 'original_priority': item['priority'],
               'queue_priority': _priority(item, flags), 'concerns': flags,
               'subject': deepcopy(item['subject']), 'latest_selected_exchange': deepcopy(last),
               'final_review_state': current['declaration']['state'] if current is not None else None,
               'final_due_state': current['due_state'] if current is not None else None,
               'candidate_submission_count': len(history['candidate_submissions']) if history is not None else 0,
               'selected_submission_observation_count': len(history['selected_submissions']) if history is not None else 0,
               'historical_reused_note_sha256s': sorted(reused[ident]),
               'historical_repeated_note_sha256s': sorted(repeated[ident]),
               'original_item_retained': True, 'original_gate_resolved': False,
               'action_authorized': False}
        rows.append(row)
    rows.sort(key=lambda row: (PRIORITIES.index(row['queue_priority']), row['item_id']))
    by_priority = Counter(row['queue_priority'] for row in rows)
    by_concern = Counter(key for row in rows for key in row['concerns'])
    result = {'format': FORMAT, 'followup_sha256': expected, 'rounds_sha256': report_pin,
              'final_selected_review_sha256': final_pin, 'frozen_inventory_count': value['item_count'],
              'round_count': report['round_count'], 'item_count': len(rows),
              'queue_priority_counts': {key: by_priority[key] for key in PRIORITIES},
              'concern_counts': {key: by_concern[key] for key in CONCERNS},
              'concern_counts_can_overlap': True,
              'historical_note_reuse_is_identity_only': True,
              'original_gate_state_counts': deepcopy(value['current_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              'items': rows, 'original_sources_reproduced': False, 'original_gate_resolved': False,
              'reviewer_identity_authenticated': False, 'note_truth_verified': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private round review queue exceeds byte budget')
    return result


def validate(value, expected):
    require(isinstance(value, dict) and value.get('format') == FORMAT and matrix.pin(expected)
            and value.get(PIN) == expected
            and digest({key: item for key, item in value.items() if key != PIN}) == expected
            and len(canonical(value)) <= MAX_BYTES,
            'Exact retained review queue required')
    rows = value['items']
    require(isinstance(rows, list) and len(rows) == value['item_count'] == value['frozen_inventory_count']
            and len(rows) <= followup.MAX_ITEMS, 'Original queue inventory differs')
    identities = [row['item_id'] for row in rows]
    require(all(matrix.pin(ident) for ident in identities) and len(set(identities)) == len(identities),
            'Invalid original queue item identity')
    require(all(row['queue_priority'] in PRIORITIES for row in rows)
            and rows == sorted(rows, key=lambda row: (PRIORITIES.index(row['queue_priority']), row['item_id'])),
            'Queue order or priority differs')
    for row in rows:
        matrix.exact(row, ('item_id', 'original_kind', 'original_priority', 'queue_priority', 'concerns',
                           'subject', 'latest_selected_exchange', 'final_review_state', 'final_due_state',
                           'candidate_submission_count', 'selected_submission_observation_count',
                           'historical_reused_note_sha256s', 'historical_repeated_note_sha256s',
                           'original_item_retained', 'original_gate_resolved', 'action_authorized'))
        require(row['original_kind'] in followup.KINDS and row['original_priority'] in followup.PRIORITIES
                and row['concerns'] == [key for key in CONCERNS if key in row['concerns']]
                and row['queue_priority'] == _priority({'priority': row['original_priority']}, row['concerns'])
                and row['original_item_retained'] is True and row['original_gate_resolved'] is False
                and row['action_authorized'] is False, 'Invalid nonauthorizing queue item')
        for field in ('historical_reused_note_sha256s', 'historical_repeated_note_sha256s'):
            pins = row[field]
            require(isinstance(pins, list) and pins == sorted(set(pins))
                    and all(matrix.pin(pin) for pin in pins), 'Invalid historical note identity roster')
        matrix.integer(row['candidate_submission_count'], 0, rounds.MAX_ROUNDS)
        matrix.integer(row['selected_submission_observation_count'], 0, rounds.MAX_ROUNDS)
    priorities = Counter(row['queue_priority'] for row in rows)
    concerns = Counter(key for row in rows for key in row['concerns'])
    require(value['queue_priority_counts'] == {key: priorities[key] for key in PRIORITIES}
            and value['concern_counts'] == {key: concerns[key] for key in CONCERNS}
            and value['concern_counts_can_overlap'] is True and value['historical_note_reuse_is_identity_only'] is True,
            'Queue count arithmetic differs')
    require(all(value[key] is False for key in ('original_sources_reproduced', 'original_gate_resolved',
                'reviewer_identity_authenticated', 'note_truth_verified', 'deployment_approved',
                'execution_authorized', 'external_distribution_authorized')),
            'Retained queue cannot claim authority or original source reproduction')
    return value
