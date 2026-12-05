"""Map exact untrusted advisory questions back to original private review items.

The mapping is reconstructed from the original selection and evidence packet.
It never imports proposals as reviewer declarations. Human review remains
necessary even for a response declaring no additional questions.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-intake.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_intake_sha256'
MAX_BYTES = 8 * 1024 * 1024
STATES = ('not_selected', *response.STATES)
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def project(original, original_pin, report, report_pin, value, expected, spec, spec_pin,
            packet_pin, returned, returned_pin):
    packet, mapping = evidence.project(original, original_pin, report, report_pin, value, expected, spec, spec_pin)
    require(packet[evidence.PIN] == packet_pin, 'Original exact selected evidence capsule changed')
    response.validate_report(packet, packet_pin, returned, returned_pin)
    by_original = {row['original_item_id']: row for row in mapping}
    by_ref = {row['item_ref']: row for row in returned['items']}
    by_packet = {row['item_ref']: row for row in packet['items']}
    rows = []
    for row in value['items']:
        ident = row['item_id']
        selected = by_original.get(ident)
        proposed = by_ref[selected['item_ref']] if selected is not None else None
        observations = by_packet[selected['item_ref']]['observations'] if selected is not None else []
        observation_map = {item['evidence_ref']: item for item in observations}
        questions = []
        if proposed is not None:
            for question in proposed['questions']:
                refs = [{'evidence_ref': ref, 'kind': observation_map[ref]['kind'],
                         'round_ordinal': observation_map[ref]['ordinal']} for ref in question['evidence_refs']]
                questions.append({'question_sha256': question['question_sha256'], 'kind': question['kind'],
                                  'question': question['question'], 'source_evidence_refs': refs,
                                  'proposal_text_untrusted': True, 'human_review_required': True,
                                  'action_authorized': False})
        rows.append({'item_id': ident, 'item_ref': selected['item_ref'] if selected is not None else None,
                     'response_state': proposed['declared_state'] if proposed is not None else STATES[0],
                     'original_queue_priority': row['queue_priority'],
                     'original_concerns': deepcopy(row['concerns']),
                     'question_count': len(questions), 'questions': questions,
                     'original_item_retained': True, 'reviewer_declaration_modified': False,
                     'original_gate_resolved': False, 'action_authorized': False})
    counts = Counter(row['response_state'] for row in rows)
    require(len(rows) == value['item_count'] and counts[STATES[0]] == packet['unselected_item_count']
            and sum(counts[key] for key in response.STATES) == packet['selected_item_count'],
            'Original advisory intake denominator differs')
    require(sum(row['question_count'] for row in rows) == returned['question_count'],
            'Original advisory question count differs')
    result = {'format': FORMAT, 'followup_sha256': original_pin, 'rounds_sha256': report_pin,
              'queue_sha256': expected, 'selection_sha256': spec_pin, 'packet_sha256': packet_pin,
              'response_sha256': returned_pin, 'frozen_inventory_count': value['item_count'],
              'selected_item_count': packet['selected_item_count'], 'state_counts': {key: counts[key] for key in STATES},
              'question_count': returned['question_count'],
              'original_gate_state_counts': deepcopy(value['original_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              'items': rows, 'all_proposal_text_untrusted': True, 'human_review_required': True,
              'original_declaration_modified': False, 'reviewer_identity_authenticated': False,
              'original_gate_resolved': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private advisory intake exceeds byte budget')
    return result
