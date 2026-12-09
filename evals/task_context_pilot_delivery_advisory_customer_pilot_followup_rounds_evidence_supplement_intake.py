"""Reconcile untrusted incremental clarification proposals to original local sources.

The coordinator must reproduce the exact human-request-bound supplement
with its private selection and original item mapping. The recipient's
proposal may cite only the original packet and supplement. The intake
maps citations to original source references without adopting the text.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-supplement-clarification-intake.v1'
PIN = 'advisory_customer_pilot_supplement_clarification_intake_sha256'
MAX_BYTES = 8 * 1024 * 1024
STATES = ('not_supplemented', *response.STATES)
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def project(packet, packet_pin, source_index, index_pin, mapping, spec, spec_pin,
            extra, extra_pin, returned, returned_pin):
    rebuilt = supplement.project(packet, packet_pin, source_index, index_pin, mapping, spec, spec_pin)
    require(rebuilt == extra and rebuilt[supplement.PIN] == extra_pin,
            'Retained supplement differs from exact private source selection')
    response.validate_report(packet, packet_pin, extra, extra_pin, returned, returned_pin)
    refs, original, pairs = supplement._selection(packet, packet_pin, source_index, index_pin,
                                                  mapping, spec, spec_pin)
    by_item = {row['item_ref']: row for row in returned['items']}
    extra_items = {row['item_ref']: row for row in extra['items']}
    original_items = {row['item_ref']: row for row in packet['items']}
    private_by_ref = {}
    for ident, pin in pairs:
        item_ref = original[ident]
        body = supplement._body(refs[pin]['source'], spec['mode'])
        ref = digest({'supplement_selection_sha256': spec_pin, 'item_ref': item_ref,
                      'private_source_reference_sha256': pin, 'observation': body})
        private_by_ref[ref] = (ident, pin, body)
    rows = []
    citation_counts, kinds, states = Counter(), Counter(), Counter()
    for row in mapping:
        ident, item_ref = row['original_item_id'], row['item_ref']
        reviewed = by_item.get(item_ref)
        state = reviewed['declared_state'] if reviewed is not None else STATES[0]
        states[state] += 1
        claims = []
        original_observations = {obs['evidence_ref']: obs for obs in original_items[item_ref]['observations']}
        allowed_extra = {obs['supplement_evidence_ref'] for obs in extra_items[item_ref]['observations']}             if item_ref in extra_items else set()
        if reviewed is not None:
            for claim in reviewed['claims']:
                citations = []
                for ref in claim['evidence_refs']:
                    kind, pin = ref['kind'], ref['evidence_ref']
                    citation_counts[kind] += 1
                    if kind == response.REF_KINDS[0]:
                        observation = original_observations[pin]
                        citation = {'kind': kind, 'evidence_ref': pin,
                                    'original_observation_kind': observation['kind'],
                                    'original_round_ordinal': observation['ordinal'],
                                    'private_source_reference_sha256': None,
                                    'source_snapshot_ordinal': None, 'source_kind': None}
                    else:
                        require(pin in allowed_extra and pin in private_by_ref
                                and private_by_ref[pin][0] == ident,
                                'Clarification supplement citation differs from original private source item')
                        _, private_pin, body = private_by_ref[pin]
                        citation = {'kind': kind, 'evidence_ref': pin,
                                    'original_observation_kind': None, 'original_round_ordinal': None,
                                    'private_source_reference_sha256': private_pin,
                                    'source_snapshot_ordinal': body['snapshot_ordinal'],
                                    'source_kind': body['source_kind']}
                    citations.append(citation)
                kinds[claim['kind']] += 1
                claims.append({'claim_sha256': claim['claim_sha256'], 'kind': claim['kind'],
                               'text': claim['text'], 'source_citations': citations,
                               'proposal_text_untrusted': True, 'human_review_required': True,
                               'question_answered': False, 'action_authorized': False})
        rows.append({'item_id': ident, 'item_ref': item_ref, 'response_state': state,
                     'claim_count': len(claims), 'claims': claims,
                     'original_item_retained': True, 'human_disposition_modified': False,
                     'original_gate_resolved': False, 'action_authorized': False})
    require(sum(states.values()) == packet['selected_item_count']
            and states[STATES[0]] == extra['unsupplemented_packet_item_count']
            and sum(kinds.values()) == returned['claim_count']
            and sum(citation_counts.values()) == returned['citation_count'],
            'Original packet clarification denominator differs')
    result = {'format': FORMAT, 'packet_sha256': packet_pin, 'supplement_sha256': extra_pin,
              'source_index_sha256': index_pin, 'selection_sha256': spec_pin,
              'response_sha256': returned_pin, 'frozen_inventory_count': packet['frozen_inventory_count'],
              'original_packet_item_count': packet['selected_item_count'],
              'original_packet_unselected_inventory_count': packet['unselected_item_count'],
              'supplemented_packet_item_count': extra['supplemented_packet_item_count'],
              'state_counts': {key: states[key] for key in STATES},
              'claim_kind_counts': {key: kinds[key] for key in response.CLAIM_KINDS},
              'citation_kind_counts': {key: citation_counts[key] for key in response.REF_KINDS},
              'claim_count': sum(kinds.values()), 'citation_count': sum(citation_counts.values()),
              'items': rows, 'all_proposal_text_untrusted': True, 'human_review_required': True,
              **dict.fromkeys(response.FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private incremental clarification intake exceeds byte budget')
    return result
