"""Bounded untrusted clarification proposals for an exact evidence supplement.

An external assistant can cite original packet observations and additional
retained structured declarations. It cannot change a human disposition,
verify a real-world claim, mark a question answered, clear a gate, or
authorize a tool call. All generated text remains untrusted.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as original_response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-supplement-response-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-supplement-response.v1'
PIN = 'advisory_customer_pilot_supplement_response_sha256'
STATES = ('not_reviewed', 'clarification_proposed', 'additional_evidence_needed')
CLAIM_KINDS = ('describe_retained_declaration', 'describe_declared_change',
               'identify_missing_evidence', 'propose_human_review_question')
REF_KINDS = ('original_packet', 'incremental_supplement')
MAX_CLAIMS = 3
MAX_TEXT_BYTES = 2048
MAX_BYTES = 1024 * 1024
FALSE_FIELDS = ('proposal_text_verified', 'source_truth_verified', 'question_answered',
                'semantic_correctness_verified', 'reviewer_identity_authenticated',
                'human_disposition_modified', 'original_declaration_modified',
                'original_gate_resolved', 'access_authorized', 'execution_authorized',
                'deployment_approved', 'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(packet, packet_pin, extra, extra_pin):
    supplement.validate_packet(packet, packet_pin, extra, extra_pin)
    original = {row['item_ref']: row for row in packet['items']}
    context = {}
    for row in extra['items']:
        ident = row['item_ref']
        context[ident] = {
            REF_KINDS[0]: [obs['evidence_ref'] for obs in original[ident]['observations']],
            REF_KINDS[1]: [obs['supplement_evidence_ref'] for obs in row['observations']],
        }
    return context


def template(packet, packet_pin, extra, extra_pin):
    _context(packet, packet_pin, extra, extra_pin)
    return {'format': SPEC, 'packet_sha256': packet_pin, 'supplement_sha256': extra_pin,
            'items': [{'item_ref': row['item_ref'], 'state': STATES[0], 'claims': []}
                      for row in extra['items']]}


def _text(value):
    require(isinstance(value, str) and 1 <= len(value.encode('utf-8')) <= MAX_TEXT_BYTES
            and value == value.strip()
            and not any(ord(ch) < 32 or ord(ch) == 127 for ch in value),
            'Bounded nonempty single-line clarification text required')
    return value


def _refs(rows, allowed):
    require(isinstance(rows, list) and 1 <= len(rows) <= sum(len(row) for row in allowed.values()),
            'Bounded exact clarification evidence references required')
    selected = []
    for row in rows:
        matrix.exact(row, ('kind', 'evidence_ref'))
        kind, ref = row['kind'], row['evidence_ref']
        require(kind in REF_KINDS and matrix.pin(ref) and ref in allowed[kind],
                'Clarification cites unknown or foreign item evidence')
        selected.append((kind, ref))
    require(len(selected) == len(set(selected)) and
            selected == [(kind, ref) for kind in REF_KINDS for ref in allowed[kind]
                         if (kind, ref) in selected],
            'Clarification evidence references must be distinct and retain original source order')
    require(any(kind == REF_KINDS[1] for kind, _ in selected),
            'Every clarification proposal must cite supplied incremental evidence')
    return selected


def _claim(row, allowed, state):
    matrix.exact(row, ('kind', 'text', 'evidence_refs'))
    require(row['kind'] in CLAIM_KINDS, 'Unsupported clarification proposal category')
    if state == STATES[2]:
        require(row['kind'] in CLAIM_KINDS[2:], 'Additional-evidence state may only propose a gap or review question')
    _text(row['text'])
    refs = _refs(row['evidence_refs'], allowed)
    # A proposed comparison needs at least two supplied evidence references.
    # This is not a semantic check that the text truly describes a change.
    if row['kind'] == CLAIM_KINDS[1]:
        require(len(refs) >= 2, 'Declared-change proposal must cite at least two supplied observations')
    return row


def validate_declaration(packet, packet_pin, extra, extra_pin, value, expected):
    allowed = _context(packet, packet_pin, extra, extra_pin)
    matrix.exact(value, ('format', 'packet_sha256', 'supplement_sha256', 'items'))
    require(value['format'] == SPEC and value['packet_sha256'] == packet_pin
            and value['supplement_sha256'] == extra_pin and matrix.pin(expected)
            and digest(value) == expected and len(canonical(value)) <= MAX_BYTES,
            'Independent exact untrusted clarification declaration required')
    rows = value['items']
    require(isinstance(rows, list) and len(rows) == len(allowed)
            and [row['item_ref'] for row in rows] == list(allowed),
            'Every supplemented original item requires an exact ordered clarification state')
    for row in rows:
        matrix.exact(row, ('item_ref', 'state', 'claims'))
        state, claims = row['state'], row['claims']
        require(state in STATES and isinstance(claims, list), 'Unsupported clarification state')
        require(not claims if state == STATES[0] else 1 <= len(claims) <= MAX_CLAIMS,
                'Clarification claim population differs from explicit item state')
        identities = []
        for claim in claims:
            _claim(claim, allowed[row['item_ref']], state)
            identities.append(digest(claim))
        require(len(identities) == len(set(identities)), 'Repeated exact clarification proposal')
    return value


def project(packet, packet_pin, extra, extra_pin, value, expected):
    validate_declaration(packet, packet_pin, extra, extra_pin, value, expected)
    items = []
    kinds, states, citations = Counter(), Counter(), Counter()
    for row in value['items']:
        claims = []
        states[row['state']] += 1
        for ordinal, claim in enumerate(row['claims'], 1):
            ident = digest({'packet_sha256': packet_pin, 'supplement_sha256': extra_pin,
                            'declaration_bytes_sha256': expected, 'item_ref': row['item_ref'],
                            'ordinal': ordinal, 'claim': claim})
            claims.append({'claim_sha256': ident, **deepcopy(claim),
                           'proposal_text_untrusted': True, 'human_review_required': True,
                           'source_truth_verified': False, 'action_authorized': False})
            kinds[claim['kind']] += 1
            citations.update(ref['kind'] for ref in claim['evidence_refs'])
        items.append({'item_ref': row['item_ref'], 'declared_state': row['state'],
                      'claim_count': len(claims), 'claims': claims,
                      'question_answered': False, 'original_gate_resolved': False,
                      'action_authorized': False})
    result = {'format': FORMAT, 'packet_sha256': packet_pin, 'supplement_sha256': extra_pin,
              'supplement_selection_sha256': extra['selection_sha256'],
              'declaration_bytes_sha256': expected, 'frozen_inventory_count': packet['frozen_inventory_count'],
              'original_packet_item_count': packet['selected_item_count'],
              'supplemented_packet_item_count': len(items),
              'unsupplemented_packet_item_count': packet['selected_item_count'] - len(items),
              'state_counts': {key: states[key] for key in STATES},
              'claim_kind_counts': {key: kinds[key] for key in CLAIM_KINDS},
              'citation_kind_counts': {key: citations[key] for key in REF_KINDS},
              'claim_count': sum(kinds.values()), 'citation_count': sum(citations.values()),
              'items': items, 'all_proposal_text_untrusted': True, 'human_review_required': True,
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private clarification response exceeds byte budget')
    return result


def validate_report(packet, packet_pin, extra, extra_pin, report, expected):
    require(isinstance(report, dict) and matrix.pin(expected) and report.get(PIN) == expected,
            'Independent exact retained clarification response required')
    value = {'format': SPEC, 'packet_sha256': packet_pin, 'supplement_sha256': extra_pin,
             'items': [{'item_ref': row['item_ref'], 'state': row['declared_state'], 'claims': [
                 {key: claim[key] for key in ('kind', 'text', 'evidence_refs')}
                 for claim in row['claims']]} for row in report['items']]}
    rebuilt = project(packet, packet_pin, extra, extra_pin, value, report['declaration_bytes_sha256'])
    require(rebuilt == report, 'Retained clarification response differs from exact reproduction')
    return report


def summary(report):
    return {'response_sha256': report[PIN], 'packet_sha256': report['packet_sha256'],
            'supplement_sha256': report['supplement_sha256'],
            'frozen_inventory_count': report['frozen_inventory_count'],
            'supplemented_packet_item_count': report['supplemented_packet_item_count'],
            'state_counts': deepcopy(report['state_counts']), 'claim_count': report['claim_count'],
            'citation_count': report['citation_count'], 'proposal_text_verified': False,
            'question_answered': False, 'execution_authorized': False}
