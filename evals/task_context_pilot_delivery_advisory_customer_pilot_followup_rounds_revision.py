"""Bridge retained review rounds to an exact append-only pilot inventory revision.

The bridge carries historical references, not reviewer assignments, approvals,
notes as new submissions, or semantic correspondence. Earlier-only concerns
are explicitly preserved outside the new inventory. New review declarations
start unassigned and every new criterion remains governed by its source.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_revision as revision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-rounds-revision.v1'
PIN = 'advisory_customer_pilot_followup_rounds_revision_sha256'
MAX_BYTES = 64 * 1024 * 1024
BRIDGE_STATES = ('earlier_only_retained_concern', 'later_only_unassigned',
                 'matched_unchanged_unassigned', 'matched_changed_unassigned')
FLAGS = ('earlier_only_original_concern', 'earlier_review_not_selected',
         'earlier_review_unassigned', 'earlier_review_assigned',
         'earlier_review_disputed', 'earlier_review_information_requested',
         'earlier_review_submitted', 'earlier_candidate_adverse_not_selected',
         'earlier_unselected_candidate_submission', 'earlier_historical_note_identity_reuse',
         'later_historical_adverse', 'later_current_unknown', 'later_criterion_gate',
         'later_coverage_gap')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _bind_revision(before, before_pin, after, after_pin, changed, changed_pin):
    followup.validate(before, before_pin)
    followup.validate(after, after_pin)
    revision.validate(changed, changed_pin)
    require(before_pin != after_pin and changed['earlier_followup_sha256'] == before_pin
            and changed['later_followup_sha256'] == after_pin
            and changed['earlier_continuity_sha256'] == before['continuity_sha256']
            and changed['later_continuity_sha256'] == after['continuity_sha256']
            and changed['earlier_snapshot_count'] == before['snapshot_count']
            and changed['later_snapshot_count'] == after['snapshot_count']
            and changed['earlier_item_count'] == before['item_count']
            and changed['later_item_count'] == after['item_count'],
            'Revision does not bind exact earlier and later follow-up inventories')
    revision._history_check(before, after)
    earlier, later = revision._by_identity(before), revision._by_identity(after)
    expected_rows = [revision._transition(key, earlier.get(key), later.get(key))
                     for key in sorted(set(earlier) | set(later))]
    require(expected_rows == changed['rows'], 'Exact revision subject correspondence differs')
    for key in ('frozen_population_sha256', 'frozen_specification_sha256', 'criteria_specification_bytes_sha256'):
        require(changed[key] == before[key] == after[key], 'Original frozen revision identity differs')
    return earlier, later


def _flags(row, old_queue, history, latest):
    present = set()
    if row['state'] == revision.STATES[2]:
        present.add(FLAGS[0])
    if old_queue is not None:
        state = old_queue['final_review_state']
        mapping = {None: FLAGS[1], 'unassigned': FLAGS[2], 'assigned': FLAGS[3], 'disputed': FLAGS[4],
                   'further_information_required': FLAGS[5], 'review_submitted': FLAGS[6]}
        require(state in mapping, 'Unsupported earlier final review state')
        present.add(mapping[state])
        if 'historical_candidate_adverse_not_selected' in old_queue['concerns']:
            present.add(FLAGS[7])
        if 'historical_unselected_submission' in old_queue['concerns']:
            present.add(FLAGS[8])
        if 'historical_note_reused_across_items' in old_queue['concerns'] or                 'historical_note_repeated_for_item' in old_queue['concerns']:
            present.add(FLAGS[9])
    if latest is not None:
        mapping = {'historical_adverse': FLAGS[10], 'current_unknown': FLAGS[11],
                   'criterion_gate': FLAGS[12], 'arm_review_gap': FLAGS[13], 'study_review_gap': FLAGS[13]}
        if latest['kind'] in mapping:
            present.add(mapping[latest['kind']])
    return [flag for flag in FLAGS if flag in present]


def _prior_context(old_queue, history):
    if old_queue is None:
        require(history is None, 'Later-only subject cannot inherit earlier review')
        return None
    return {'final_review_state': old_queue['final_review_state'],
            'final_due_state': old_queue['final_due_state'],
            'latest_selected_exchange': deepcopy(old_queue['latest_selected_exchange']),
            'earlier_queue_priority': old_queue['queue_priority'],
            'earlier_queue_concerns': deepcopy(old_queue['concerns']),
            'candidate_submissions': deepcopy(history['candidate_submissions']) if history is not None else [],
            'selected_submission_observations': deepcopy(history['selected_submissions']) if history is not None else [],
            'historical_reused_note_sha256s': deepcopy(old_queue['historical_reused_note_sha256s']),
            'historical_repeated_note_sha256s': deepcopy(old_queue['historical_repeated_note_sha256s']),
            'historical_context_only': True, 'review_transferred': False}


def project(before, before_pin, after, after_pin, changed, changed_pin,
            initial, initial_pin, prior_rounds, rounds_pin, final=None, final_pin=None):
    earlier, later = _bind_revision(before, before_pin, after, after_pin, changed, changed_pin)
    old_queue = queue.project(before, before_pin, initial, initial_pin, prior_rounds, rounds_pin, final, final_pin)
    queues = {row['item_id']: row for row in old_queue['items']}
    histories = {row['item_id']: row for row in prior_rounds['retained_submission_history']}
    template = review.template(after, after_pin)
    template_pin = digest(template)
    template_rows = {row['item_id']: row for row in template['rows']}
    rows = []
    for row in changed['rows']:
        key = row['subject_sha256']
        old, new = earlier.get(key), later.get(key)
        old_id = old['item_id'] if old is not None else None
        new_id = new['item_id'] if new is not None else None
        old_status = queues.get(old_id)
        historical = histories.get(old_id)
        if old is not None:
            require(old_status is not None and old_status['original_kind'] == old['kind']
                    and old_status['subject'] == old['subject'], 'Earlier queue does not retain exact original item')
        if new_id is not None:
            require(new_id in template_rows and template_rows[new_id]['state'] == 'unassigned',
                    'Later declaration must start unassigned')
        state = (BRIDGE_STATES[0] if new is None else BRIDGE_STATES[1] if old is None else
                 BRIDGE_STATES[2] if row['state'] == revision.STATES[0] else BRIDGE_STATES[3])
        rows.append({'subject_sha256': key, 'kind': row['kind'], 'subject': deepcopy(row['subject']),
                     'bridge_state': state, 'revision_state': row['state'],
                     'earlier_item_id': old_id, 'later_item_id': new_id,
                     'earlier_original_detail': deepcopy(row['earlier_detail']),
                     'later_original_detail': deepcopy(row['later_detail']),
                     'earlier_review_context': _prior_context(old_status, historical),
                     'later_template_row_sha256': digest(template_rows[new_id]) if new_id is not None else None,
                     'later_declared_review_state': 'unassigned' if new_id is not None else None,
                     'flags': _flags(row, old_status, historical, new),
                     'earlier_only_requires_review': new is None,
                     'prior_assignment_transferred': False, 'prior_review_transferred': False,
                     'original_gate_resolved': False, 'action_authorized': False})
    states = Counter(row['bridge_state'] for row in rows)
    flags = Counter(flag for row in rows for flag in row['flags'])
    result = {'format': FORMAT, 'earlier_followup_sha256': before_pin, 'later_followup_sha256': after_pin,
              'revision_sha256': changed_pin, 'earlier_rounds_sha256': rounds_pin,
              'earlier_queue_sha256': old_queue[queue.PIN], 'earlier_final_selected_review_sha256': final_pin,
              'later_template_bytes_sha256': template_pin,
              'earlier_frozen_inventory_count': before['item_count'],
              'later_frozen_inventory_count': after['item_count'],
              'earlier_snapshot_count': before['snapshot_count'], 'later_snapshot_count': after['snapshot_count'],
              'earlier_round_count': prior_rounds['round_count'], 'subject_count': len(rows),
              'bridge_state_counts': {state: states[state] for state in BRIDGE_STATES},
              'flag_counts': {flag: flags[flag] for flag in FLAGS},
              'flag_counts_can_overlap': True,
              'earlier_original_gate_state_counts': deepcopy(before['current_gate_state_counts']),
              'later_original_gate_state_counts': deepcopy(after['current_gate_state_counts']),
              'earlier_historical_adverse_no_longer_declared_count': before['historical_adverse_no_longer_declared_count'],
              'later_historical_adverse_no_longer_declared_count': after['historical_adverse_no_longer_declared_count'],
              'rows': rows, 'exact_categorical_subject_correspondence_only': True,
              'earlier_only_concerns_retained_outside_later_inventory': True,
              'prior_assignment_transferred': False, 'prior_review_transferred': False,
              'original_gate_resolved': False, 'semantic_subject_match_established': False,
              'authenticated_chronology': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private round revision bridge exceeds byte budget')
    validate(result, result[PIN], template, template_pin)
    return result, template


def validate(value, expected, template, template_pin):
    require(isinstance(value, dict) and value.get('format') == FORMAT and matrix.pin(expected)
            and value.get(PIN) == expected
            and digest({key: row for key, row in value.items() if key != PIN}) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Exact retained round revision bridge required')
    matrix.exact(template, ('format', 'followup_sha256', 'rows'))
    require(matrix.pin(template_pin) and digest(template) == template_pin
            and template_pin == value['later_template_bytes_sha256']
            and template['format'] == review.SPEC
            and template['followup_sha256'] == value['later_followup_sha256'],
            'Exact later unassigned declaration template required')
    original = template['rows']
    require(isinstance(original, list) and len(original) == value['later_frozen_inventory_count'],
            'Later declaration template population differs')
    by_id = {}
    for row in original:
        review._row(row)
        require(row['state'] == 'unassigned' and row['item_id'] not in by_id,
                'Later template must retain a distinct unassigned population')
        by_id[row['item_id']] = row
    rows = value['rows']
    require(isinstance(rows, list) and len(rows) == value['subject_count'] <= 2 * followup.MAX_ITEMS,
            'Invalid exact round revision subject population')
    identities = [row['subject_sha256'] for row in rows]
    require(identities == sorted(set(identities)), 'Bridge subject order or uniqueness differs')
    earlier_ids, later_ids = [], []
    for row in rows:
        matrix.exact(row, ('subject_sha256', 'kind', 'subject', 'bridge_state', 'revision_state',
                          'earlier_item_id', 'later_item_id', 'earlier_original_detail', 'later_original_detail',
                          'earlier_review_context', 'later_template_row_sha256', 'later_declared_review_state',
                          'flags', 'earlier_only_requires_review', 'prior_assignment_transferred',
                          'prior_review_transferred', 'original_gate_resolved', 'action_authorized'))
        require(row['kind'] in followup.KINDS and row['subject_sha256'] == digest(
            {'kind': row['kind'], 'subject': row['subject']}) and row['revision_state'] in revision.STATES,
            'Exact categorical subject identity differs')
        a, b = row['earlier_item_id'], row['later_item_id']
        state = (BRIDGE_STATES[0] if b is None else BRIDGE_STATES[1] if a is None else
                 BRIDGE_STATES[2] if row['revision_state'] == revision.STATES[0] else BRIDGE_STATES[3])
        require((a is not None or b is not None) and row['bridge_state'] == state
                and row['earlier_only_requires_review'] is (b is None)
                and row['flags'] == [flag for flag in FLAGS if flag in row['flags']],
                'Bridge row state or flag roster differs')
        require(all(row[key] is False for key in ('prior_assignment_transferred', 'prior_review_transferred',
                                                  'original_gate_resolved', 'action_authorized')),
                'Bridge cannot transfer original authority')
        if a is None:
            require(row['earlier_review_context'] is None and row['earlier_original_detail'] is None
                    and row['revision_state'] == revision.STATES[3], 'Later-only item inherited earlier context')
        else:
            require(matrix.pin(a) and isinstance(row['earlier_original_detail'], dict)
                    and isinstance(row['earlier_review_context'], dict), 'Missing exact earlier context')
            earlier_ids.append(a)
            context = row['earlier_review_context']
            require(context['historical_context_only'] is True and context['review_transferred'] is False,
                    'Earlier review context must remain historical')
        if b is None:
            require(row['later_template_row_sha256'] is None and row['later_declared_review_state'] is None
                    and row['later_original_detail'] is None and row['revision_state'] == revision.STATES[2],
                    'Earlier-only concern cannot fabricate a later declaration')
        else:
            require(b in by_id and row['later_template_row_sha256'] == digest(by_id[b])
                    and row['later_declared_review_state'] == 'unassigned'
                    and isinstance(row['later_original_detail'], dict),
                    'Later review template differs from unassigned original item')
            later_ids.append(b)
        if a is not None and b is not None:
            require(row['revision_state'] in revision.STATES[:2], 'Invalid matched revision state')
    require(len(earlier_ids) == len(set(earlier_ids)) == value['earlier_frozen_inventory_count']
            and len(later_ids) == len(set(later_ids)) == value['later_frozen_inventory_count']
            and set(later_ids) == set(by_id), 'Bridge original inventory populations differ')
    states = Counter(row['bridge_state'] for row in rows)
    flags = Counter(flag for row in rows for flag in row['flags'])
    require(value['bridge_state_counts'] == {state: states[state] for state in BRIDGE_STATES}
            and value['flag_counts'] == {flag: flags[flag] for flag in FLAGS}
            and value['flag_counts_can_overlap'] is True, 'Bridge count arithmetic differs')
    require(value['earlier_only_concerns_retained_outside_later_inventory'] is True
            and value['exact_categorical_subject_correspondence_only'] is True
            and all(value[key] is False for key in ('prior_assignment_transferred', 'prior_review_transferred',
                'original_gate_resolved', 'semantic_subject_match_established', 'authenticated_chronology',
                'deployment_approved', 'execution_authorized', 'external_distribution_authorized')),
            'Bridge cannot authorize original review transfer or execution')
    return value
