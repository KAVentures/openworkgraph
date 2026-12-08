"""Reconcile explicit partial batch returns without treating missing as reviewed.

Each packet can have at most one independently retained exact response in a
batch intake. A missing packet, not-reviewed item, and no-additional-question
declaration are distinct. All original inventory items remain visible.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-batch-intake.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_batch_intake_sha256'
MAX_BYTES = 32 * 1024 * 1024
STATES = ('not_selected', 'selected_response_missing', *response.STATES)
FALSE_FIELDS = ('complete_response_population_established', 'proposal_text_verified',
                'reviewer_identity_authenticated', 'original_declaration_modified',
                'original_gate_resolved', 'execution_authorized', 'deployment_approved',
                'external_distribution_authorized')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _returns(plan, packets, returned):
    require(isinstance(packets, list) and len(packets) == plan['packet_count']
            and isinstance(returned, list) and len(returned) <= len(packets),
            'Explicit bounded packet and response population required')
    by_packet = {}
    for entry, packet in zip(plan['packets'], packets):
        evidence.validate_packet(packet, entry['packet_sha256'])
        require(digest(packet) == entry['packet_bytes_sha256']
                and len(canonical(packet)) == entry['packet_byte_count']
                and packet['selection_sha256'] == entry['selection_bytes_sha256']
                and packet['selected_item_count'] == entry['selected_item_count']
                and packet['evidence_count'] == entry['evidence_count']
                and [row['item_ref'] for row in packet['items']] == [row['item_ref'] for row in entry['mapping']],
                'Exact retained packet differs from planned packet')
        for row, mapped in zip(packet['items'], entry['mapping']):
            require([obs['evidence_ref'] for obs in row['observations']] == mapped['evidence_refs'],
                    'Original packet evidence mapping differs')
        by_packet[entry['packet_sha256']] = (entry, packet)
    by_response = {}
    ordinals = []
    for row in returned:
        matrix.exact(row, ('packet_sha256', 'response_sha256', 'response'))
        pin = row['packet_sha256']
        require(pin in by_packet and pin not in by_response, 'Unknown or repeated retained packet return')
        entry, packet = by_packet[pin]
        response.validate_report(packet, pin, row['response'], row['response_sha256'])
        by_response[pin] = row
        ordinals.append(entry['ordinal'])
    require(ordinals == sorted(ordinals), 'Retained responses must follow original packet order')
    return by_response


def project(value, expected, plan, plan_pin, spec, spec_pin, packets, returned):
    queue.validate(value, expected)
    batch.validate(plan, plan_pin, spec, spec_pin)
    require(expected == plan['queue_sha256'] and value['followup_sha256'] == plan['followup_sha256']
            and value['rounds_sha256'] == plan['rounds_sha256']
            and value['item_count'] == plan['frozen_inventory_count'],
            'Batch plan does not bind the exact original queue')
    returned_by_packet = _returns(plan, packets, returned)
    item_bindings = {}
    checkpoints = []
    response_pins = set()
    for entry, packet in zip(plan['packets'], packets):
        pin = entry['packet_sha256']
        returned_row = returned_by_packet.get(pin)
        actual = returned_row['response'] if returned_row is not None else None
        response_pin = returned_row['response_sha256'] if returned_row is not None else None
        if actual is not None:
            require(response_pin not in response_pins, 'Repeated response identity')
            response_pins.add(response_pin)
        response_items = {row['item_ref']: row for row in actual['items']} if actual is not None else {}
        for original, mapping in zip(packet['items'], entry['mapping']):
            ident = mapping['original_item_id']
            require(ident not in item_bindings, 'Repeated original selected item in batch')
            observation_map = {obs['evidence_ref']: obs for obs in original['observations']}
            proposed = response_items.get(original['item_ref'])
            questions = []
            if proposed is not None:
                for question in proposed['questions']:
                    refs = [{'evidence_ref': ref, 'kind': observation_map[ref]['kind'],
                             'round_ordinal': observation_map[ref]['ordinal']} for ref in question['evidence_refs']]
                    questions.append({'question_sha256': question['question_sha256'], 'kind': question['kind'],
                                      'question': question['question'], 'source_evidence_refs': refs,
                                      'proposal_text_untrusted': True, 'human_review_required': True,
                                      'action_authorized': False})
            item_bindings[ident] = {'packet_ordinal': entry['ordinal'], 'packet_sha256': pin,
                                    'item_ref': original['item_ref'], 'response_sha256': response_pin,
                                    'response_state': proposed['declared_state'] if proposed is not None else STATES[1],
                                    'questions': questions}
        checkpoints.append({'ordinal': entry['ordinal'], 'packet_sha256': pin, 'response_sha256': response_pin,
                            'response_present': actual is not None, 'selected_item_count': entry['selected_item_count'],
                            'response_state_counts': deepcopy(actual['state_counts']) if actual is not None else None,
                            'question_count': actual['question_count'] if actual is not None else 0,
                            'original_gate_resolved': False})
    require(set(item_bindings) == set(spec['selected_item_ids']), 'Batch selected population differs')
    items = []
    for row in value['items']:
        binding = item_bindings.get(row['item_id'], {'packet_ordinal': None, 'packet_sha256': None,
                                                   'item_ref': None, 'response_sha256': None,
                                                   'response_state': STATES[0], 'questions': []})
        items.append({'item_id': row['item_id'], 'original_queue_priority': row['queue_priority'],
                      'original_concerns': deepcopy(row['concerns']), **binding,
                      'question_count': len(binding['questions']), 'original_item_retained': True,
                      'reviewer_declaration_modified': False, 'original_gate_resolved': False,
                      'action_authorized': False})
    states = Counter(row['response_state'] for row in items)
    kinds = Counter(q['kind'] for row in items for q in row['questions'])
    question_count = sum(row['question_count'] for row in items)
    require(states[STATES[0]] == plan['unselected_item_count']
            and states[STATES[1]] == sum(row['selected_item_count'] for row in checkpoints if not row['response_present'])
            and question_count == sum(row['question_count'] for row in checkpoints),
            'Batch intake population arithmetic differs')
    result = {'format': FORMAT, 'batch_sha256': plan_pin, 'specification_bytes_sha256': spec_pin,
              'queue_sha256': expected, 'followup_sha256': plan['followup_sha256'],
              'rounds_sha256': plan['rounds_sha256'], 'frozen_inventory_count': plan['frozen_inventory_count'],
              'selected_item_count': plan['selected_item_count'], 'packet_count': len(checkpoints),
              'returned_packet_count': len(returned), 'missing_packet_count': len(checkpoints) - len(returned),
              'all_selected_packets_returned': len(returned) == len(checkpoints),
              'state_counts': {key: states[key] for key in STATES},
              'question_kind_counts': {key: kinds[key] for key in response.QUESTION_KINDS},
              'question_count': question_count, 'packets': checkpoints, 'items': items,
              'original_gate_state_counts': deepcopy(value['original_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              'all_proposal_text_untrusted': True, 'human_review_required': True,
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private batch response intake exceeds byte budget')
    return result


def validate_report(value, expected, plan, plan_pin, spec, spec_pin, packets, returned, report, report_pin):
    require(matrix.pin(report_pin) and report.get(PIN) == report_pin,
            'Independent exact batch response intake required')
    require(project(value, expected, plan, plan_pin, spec, spec_pin, packets, returned) == report,
            'Retained batch response intake differs from exact reproduction')
    return report
