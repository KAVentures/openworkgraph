"""Explicit bounded evidence capsule for human-directed advisory review.

This is an evidence-only local artifact. It is not a request to execute,
authenticate a reviewer, send data to a provider, adopt a decision, or
infer an original gate result. No raw note, reason text, or private source
path is included. Exact subject disclosure requires a deliberate choice.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_query as base_query
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_sha256'
MAX_ITEMS = 64
MIN_BYTES = 4096
MAX_BYTES = 512 * 1024
MODES = ('category_only', 'exact_subject')
EVIDENCE_KINDS = ('original_review_concern', 'final_selected_review_state', 'latest_selected_exchange',
                  'retained_candidate_submission', 'retained_selected_submission', 'retained_note_identity_signal')
TASKS = ('summarize_retained_concerns', 'propose_questions_for_human_review', 'identify_missing_evidence')
FALSE_FIELDS = ('raw_note_bytes_included', 'reason_text_included', 'reviewer_identity_authenticated',
                'semantic_correctness_verified', 'original_gate_resolved', 'access_authorized',
                'deployment_approved', 'execution_authorized', 'external_distribution_authorized')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _selection(value, expected, spec, spec_pin):
    queue.validate(value, expected)
    matrix.exact(spec, ('format', 'queue_sha256', 'capsule_id', 'mode', 'selected_item_ids', 'max_packet_bytes'))
    require(spec['format'] == SPEC and spec['queue_sha256'] == expected
            and matrix.pin(spec_pin) and digest(spec) == spec_pin,
            'Independent exact evidence selection required')
    matrix.label(spec['capsule_id'])
    require(spec['mode'] in MODES, 'Explicit evidence disclosure mode required')
    matrix.integer(spec['max_packet_bytes'], MIN_BYTES, MAX_BYTES)
    selected = spec['selected_item_ids']
    require(isinstance(selected, list) and 1 <= len(selected) <= MAX_ITEMS
            and all(matrix.pin(ident) for ident in selected) and len(selected) == len(set(selected)),
            'Bounded distinct explicit evidence item roster required')
    require(selected == [row['item_id'] for row in value['items'] if row['item_id'] in set(selected)],
            'Evidence selection must retain exact queue order')


def specification(value, expected, capsule_id, mode, selected_item_ids, max_packet_bytes):
    result = {'format': SPEC, 'queue_sha256': expected, 'capsule_id': capsule_id,
              'mode': mode, 'selected_item_ids': list(selected_item_ids),
              'max_packet_bytes': max_packet_bytes}
    _selection(value, expected, result, digest(result))
    return result


def _item_ref(spec_pin, ident):
    return digest({'selection_sha256': spec_pin, 'original_item_id': ident})


def _observation(item_ref, kind, ordinal, value):
    body = {'kind': kind, 'ordinal': ordinal, 'value': value}
    return {'evidence_ref': digest({'item_ref': item_ref, **body}), **body}


def _history_rows(ident, history, item_ref):
    rows = []
    if history is None:
        return rows
    for candidate in history['candidate_submissions']:
        rows.append(_observation(item_ref, EVIDENCE_KINDS[3], candidate['round_ordinal'],
                                 {'declared_state': candidate['state'],
                                  'selected_in_round': candidate['selected_in_round']}))
    for selected in history['selected_submissions']:
        rows.append(_observation(item_ref, EVIDENCE_KINDS[4], selected['round_ordinal'],
                                 {'declared_state': selected['state']}))
    return rows


def _project_row(item, original, history, spec, spec_pin):
    ident = item['item_id']
    ref = _item_ref(spec_pin, ident)
    observations = [_observation(ref, EVIDENCE_KINDS[0], None, {
        'original_kind': item['original_kind'], 'original_priority': item['original_priority'],
        'concerns': deepcopy(item['concerns']),
        'exact_subject': deepcopy(original['subject']) if spec['mode'] == MODES[1] else None,
        'exact_original_detail': deepcopy(original['detail']) if spec['mode'] == MODES[1] else None}),
        _observation(ref, EVIDENCE_KINDS[1], None, {
            'declared_state': item['final_review_state'], 'declared_due_state': item['final_due_state']})]
    latest = item['latest_selected_exchange']
    if latest is not None:
        observations.append(_observation(ref, EVIDENCE_KINDS[2], latest['round_ordinal'],
                                         {'intake_state': latest['state']}))
    observations.extend(_history_rows(ident, history, ref))
    if item['historical_reused_note_sha256s'] or item['historical_repeated_note_sha256s']:
        observations.append(_observation(ref, EVIDENCE_KINDS[5], None, {
            'cross_item_note_digest_count': len(item['historical_reused_note_sha256s']),
            'repeated_item_note_digest_count': len(item['historical_repeated_note_sha256s'])}))
    return {'item_ref': ref, 'queue_priority': item['queue_priority'],
            'evidence_count': len(observations), 'observations': observations,
            'original_gate_resolved': False, 'action_authorized': False}


def project(original, original_pin, report, report_pin, value, expected, spec, spec_pin):
    followup.validate(original, original_pin)
    _selection(value, expected, spec, spec_pin)
    require(report.get('format') == rounds.FORMAT and matrix.pin(report_pin) and report.get(rounds.PIN) == report_pin
            and digest({key: row for key, row in report.items() if key != rounds.PIN}) == report_pin
            and value['followup_sha256'] == original_pin == report['followup_sha256']
            and value['rounds_sha256'] == report_pin and value['round_count'] == report['round_count']
            and value['final_selected_review_sha256'] == report['final_selected_review_sha256']
            and value['frozen_inventory_count'] == original['item_count'] == report['frozen_inventory_count']
            and value['original_gate_state_counts'] == original['current_gate_state_counts'],
            'Evidence capsule requires exact related retained queue and round report')
    originals = {row['item_id']: row for row in original['items']}
    histories = {row['item_id']: row for row in report['retained_submission_history']}
    require(set(originals) == {row['item_id'] for row in value['items']}, 'Queue omits original evidence item')
    selected = set(spec['selected_item_ids'])
    rows, mapping = [], []
    for row in value['items']:
        ident = row['item_id']
        if ident not in selected:
            continue
        source = originals[ident]
        require(row['subject'] == source['subject'] and row['original_kind'] == source['kind']
                and row['original_priority'] == source['priority'], 'Original selected evidence item differs')
        result = _project_row(row, source, histories.get(ident), spec, spec_pin)
        rows.append(result)
        mapping.append({'item_ref': result['item_ref'], 'original_item_id': ident,
                        'evidence_refs': [item['evidence_ref'] for item in result['observations']]})
    packet = {'format': FORMAT, 'selection_sha256': spec_pin, 'followup_sha256': original_pin,
              'rounds_sha256': report_pin, 'queue_sha256': expected,
              'mode': spec['mode'], 'max_packet_bytes': spec['max_packet_bytes'],
              'frozen_inventory_count': original['item_count'], 'selected_item_count': len(rows),
              'unselected_item_count': original['item_count'] - len(rows),
              'round_count': report['round_count'], 'final_review_selected': report['final_selected_review_sha256'] is not None,
              'original_gate_state_counts': deepcopy(original['current_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': original['historical_adverse_no_longer_declared_count'],
              'allowed_advisory_tasks': list(TASKS), 'items': rows,
              'evidence_count': sum(row['evidence_count'] for row in rows),
              **dict.fromkeys(FALSE_FIELDS, False)}
    packet[PIN] = digest(packet)
    require(len(canonical(packet)) <= spec['max_packet_bytes'],
            'Explicit evidence selection exceeds byte budget; choose fewer items, no silent truncation')
    validate_packet(packet, packet[PIN])
    return packet, mapping


def _validate_observation(row, item_ref, packet):
    matrix.exact(row, ('evidence_ref', 'kind', 'ordinal', 'value'))
    kind = row['kind']
    require(kind in EVIDENCE_KINDS and row['evidence_ref'] == _observation(
        item_ref, kind, row['ordinal'], row['value'])['evidence_ref'], 'Exact evidence reference differs')
    value = row['value']
    if kind == EVIDENCE_KINDS[0]:
        require(row['ordinal'] is None, 'Original evidence must not fabricate a round ordinal')
        matrix.exact(value, ('original_kind', 'original_priority', 'concerns', 'exact_subject', 'exact_original_detail'))
        require(value['original_kind'] in followup.KINDS and value['original_priority'] in followup.PRIORITIES
                and value['concerns'] == [key for key in queue.CONCERNS if key in value['concerns']],
                'Invalid original evidence categories')
        if packet['mode'] == MODES[0]:
            require(value['exact_subject'] is None and value['exact_original_detail'] is None,
                    'Category-only evidence cannot include private structured detail')
        else:
            require(isinstance(value['exact_subject'], dict) and isinstance(value['exact_original_detail'], dict),
                    'Exact subject disclosure requires original structured detail')
    elif kind == EVIDENCE_KINDS[1]:
        matrix.exact(value, ('declared_state', 'declared_due_state'))
        require(row['ordinal'] is None and
                ((packet['final_review_selected'] and value['declared_state'] in review.STATES
                  and value['declared_due_state'] in base_query.DUE_STATES)
                 or (not packet['final_review_selected'] and value['declared_state'] is None
                     and value['declared_due_state'] is None)), 'Final selected review state differs')
    elif kind == EVIDENCE_KINDS[2]:
        matrix.exact(value, ('intake_state',))
        matrix.integer(row['ordinal'], 1, packet['round_count'])
        require(value['intake_state'] in intake.STATES[1:], 'Invalid latest selected intake state')
    elif kind in EVIDENCE_KINDS[3:5]:
        matrix.integer(row['ordinal'], 1, packet['round_count'])
        matrix.exact(value, ('declared_state', 'selected_in_round') if kind == EVIDENCE_KINDS[3] else ('declared_state',))
        require(value['declared_state'] in review.SUBMITTED and
                (kind != EVIDENCE_KINDS[3] or type(value['selected_in_round']) is bool),
                'Invalid retained submission evidence')
    else:
        matrix.exact(value, ('cross_item_note_digest_count', 'repeated_item_note_digest_count'))
        require(row['ordinal'] is None, 'Historical note signal must not fabricate a round ordinal')
        for count in value.values():
            matrix.integer(count, 0, packet['round_count'])
        require(any(value.values()), 'Empty historical note identity signal')


def validate_packet(value, expected):
    matrix.exact(value, ('format', 'selection_sha256', 'followup_sha256', 'rounds_sha256', 'queue_sha256',
                         'mode', 'max_packet_bytes', 'frozen_inventory_count', 'selected_item_count',
                         'unselected_item_count', 'round_count', 'final_review_selected', 'original_gate_state_counts',
                         'historical_adverse_no_longer_declared_count', 'allowed_advisory_tasks', 'items',
                         'evidence_count', *FALSE_FIELDS, PIN))
    require(value['format'] == FORMAT and matrix.pin(expected) and value[PIN] == expected
            and digest({key: row for key, row in value.items() if key != PIN}) == expected
            and all(value[key] is False for key in FALSE_FIELDS),
            'Exact nonauthorizing evidence capsule required')
    for key in ('selection_sha256', 'followup_sha256', 'rounds_sha256', 'queue_sha256'):
        require(matrix.pin(value[key]), 'Invalid evidence source identity')
    require(value['mode'] in MODES and value['allowed_advisory_tasks'] == list(TASKS)
            and type(value['final_review_selected']) is bool, 'Invalid evidence disclosure or purpose')
    max_bytes = matrix.integer(value['max_packet_bytes'], MIN_BYTES, MAX_BYTES)
    require(len(canonical(value)) <= max_bytes, 'Evidence capsule exceeds explicit byte budget')
    matrix.integer(value['round_count'], 1, rounds.MAX_ROUNDS)
    population = matrix.integer(value['frozen_inventory_count'], 1, followup.MAX_ITEMS)
    selected = matrix.integer(value['selected_item_count'], 1, min(population, MAX_ITEMS))
    require(value['unselected_item_count'] == population - selected, 'Evidence selection denominator differs')
    rows = value['items']
    require(isinstance(rows, list) and len(rows) == selected, 'Invalid selected evidence population')
    identities, refs = [], []
    for row in rows:
        matrix.exact(row, ('item_ref', 'queue_priority', 'evidence_count', 'observations',
                           'original_gate_resolved', 'action_authorized'))
        require(matrix.pin(row['item_ref']) and row['queue_priority'] in queue.PRIORITIES
                and row['original_gate_resolved'] is False and row['action_authorized'] is False,
                'Invalid nonauthorizing evidence item')
        identities.append(row['item_ref'])
        observations = row['observations']
        require(isinstance(observations, list) and len(observations) == row['evidence_count']
                and 2 <= len(observations) <= 4 + 2 * rounds.MAX_ROUNDS,
                'Invalid evidence observation population')
        kinds = [item['kind'] for item in observations]
        require(kinds[:2] == list(EVIDENCE_KINDS[:2]) and kinds == sorted(kinds, key=EVIDENCE_KINDS.index)
                and all(kinds.count(kind) <= 1 for kind in (EVIDENCE_KINDS[0], EVIDENCE_KINDS[1],
                    EVIDENCE_KINDS[2], EVIDENCE_KINDS[5])), 'Evidence observation order or category differs')
        for item in observations:
            _validate_observation(item, row['item_ref'], value)
            refs.append(item['evidence_ref'])
        for kind in EVIDENCE_KINDS[3:5]:
            ordinals = [item['ordinal'] for item in observations if item['kind'] == kind]
            require(ordinals == sorted(set(ordinals)), 'Retained evidence round ordinals differ')
    require(len(identities) == len(set(identities)) and len(refs) == len(set(refs)) == value['evidence_count'],
            'Repeated evidence or selected item identity')
    return value
