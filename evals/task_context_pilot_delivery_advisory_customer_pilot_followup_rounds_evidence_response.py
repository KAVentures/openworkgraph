"""Validate bounded untrusted advisory questions against exact supplied evidence.

A response may only propose questions for a human. It cannot change an
assignment, set a review state, clear a gate, or claim authority. Free text
remains untrusted and may contain inappropriate advice or private data;
structural validation is not a safety or factual endorsement.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-response-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-response.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_response_sha256'
STATES = ('not_reviewed', 'questions_proposed', 'no_additional_questions_proposed')
QUESTION_KINDS = ('clarify_declared_observation', 'request_missing_evidence', 'review_adverse_history',
                  'clarify_review_assignment', 'clarify_declared_dates', 'check_exact_source_identity')
MAX_QUESTIONS = 3
MAX_TEXT_BYTES = 1024
MAX_BYTES = 512 * 1024
FALSE_FIELDS = ('proposal_text_verified', 'source_truth_verified', 'reviewer_identity_authenticated',
                'original_declaration_modified', 'original_gate_resolved', 'deployment_approved',
                'execution_authorized', 'external_distribution_authorized')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def template(packet, expected):
    evidence.validate_packet(packet, expected)
    return {'format': SPEC, 'packet_sha256': expected, 'items': [
        {'item_ref': row['item_ref'], 'state': 'not_reviewed', 'questions': []} for row in packet['items']]}


def _text(value):
    require(isinstance(value, str) and 1 <= len(value.encode('utf-8')) <= MAX_TEXT_BYTES
            and value == value.strip() and not any(ord(ch) < 32 or ord(ch) == 127 for ch in value),
            'Bounded nonempty single-line advisory question required')
    return value


def _question(row, allowed):
    matrix.exact(row, ('kind', 'question', 'evidence_refs'))
    require(row['kind'] in QUESTION_KINDS, 'Unsupported advisory question category')
    _text(row['question'])
    refs = row['evidence_refs']
    require(isinstance(refs, list) and 1 <= len(refs) <= len(allowed)
            and refs == [key for key in allowed if key in refs], 'Question must cite distinct exact supplied evidence')
    return row


def validate_declaration(packet, expected, declaration, declaration_pin):
    evidence.validate_packet(packet, expected)
    matrix.exact(declaration, ('format', 'packet_sha256', 'items'))
    require(declaration['format'] == SPEC and declaration['packet_sha256'] == expected
            and matrix.pin(declaration_pin) and digest(declaration) == declaration_pin
            and len(canonical(declaration)) <= MAX_BYTES, 'Independent exact advisory response declaration required')
    rows = declaration['items']
    require(isinstance(rows, list) and len(rows) == packet['selected_item_count']
            and [row['item_ref'] for row in rows] == [row['item_ref'] for row in packet['items']],
            'Advisory response must account for every selected item in exact packet order')
    for row, original in zip(rows, packet['items']):
        matrix.exact(row, ('item_ref', 'state', 'questions'))
        require(row['state'] in STATES and isinstance(row['questions'], list), 'Unsupported advisory response state')
        questions = row['questions']
        require(1 <= len(questions) <= MAX_QUESTIONS if row['state'] == STATES[1] else not questions,
                'Question population differs from explicit advisory response state')
        allowed = [item['evidence_ref'] for item in original['observations']]
        for question in questions:
            _question(question, allowed)
        identities = [digest(question) for question in questions]
        require(len(identities) == len(set(identities)), 'Repeated exact advisory question')
    return declaration


def project(packet, expected, declaration, declaration_pin):
    validate_declaration(packet, expected, declaration, declaration_pin)
    items = []
    for row in declaration['items']:
        questions = []
        for ordinal, question in enumerate(row['questions'], 1):
            ident = digest({'packet_sha256': expected, 'declaration_sha256': declaration_pin,
                            'item_ref': row['item_ref'], 'ordinal': ordinal, 'question': question})
            questions.append({'question_sha256': ident, **deepcopy(question), 'proposal_text_untrusted': True,
                              'action_authorized': False})
        items.append({'item_ref': row['item_ref'], 'declared_state': row['state'],
                      'question_count': len(questions), 'questions': questions,
                      'original_gate_resolved': False, 'action_authorized': False})
    states = Counter(row['declared_state'] for row in items)
    kinds = Counter(question['kind'] for row in items for question in row['questions'])
    result = {'format': FORMAT, 'packet_sha256': expected,
              'selection_sha256': packet['selection_sha256'], 'queue_sha256': packet['queue_sha256'],
              'rounds_sha256': packet['rounds_sha256'], 'declaration_bytes_sha256': declaration_pin,
              'frozen_inventory_count': packet['frozen_inventory_count'],
              'selected_item_count': packet['selected_item_count'],
              'unselected_item_count': packet['unselected_item_count'],
              'state_counts': {state: states[state] for state in STATES},
              'question_kind_counts': {kind: kinds[kind] for kind in QUESTION_KINDS},
              'question_count': sum(row['question_count'] for row in items),
              'items': items, 'all_proposal_text_untrusted': True, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private advisory response report exceeds byte budget')
    return result


def validate_report(packet, packet_pin, report, report_pin):
    require(isinstance(report, dict) and matrix.pin(report_pin) and report.get(PIN) == report_pin,
            'Independent exact advisory response report required')
    declaration = {'format': SPEC, 'packet_sha256': packet_pin, 'items': [
        {'item_ref': row['item_ref'], 'state': row['declared_state'], 'questions': [
            {key: question[key] for key in ('kind', 'question', 'evidence_refs')}
            for question in row['questions']]} for row in report['items']]}
    rebuilt = project(packet, packet_pin, declaration, report['declaration_bytes_sha256'])
    require(rebuilt == report, 'Retained advisory response differs from exact reproduction')
    return report


def summary(report):
    return {'response_sha256': report[PIN], 'packet_sha256': report['packet_sha256'],
            'frozen_inventory_count': report['frozen_inventory_count'],
            'selected_item_count': report['selected_item_count'],
            'state_counts': deepcopy(report['state_counts']),
            'question_kind_counts': deepcopy(report['question_kind_counts']),
            'question_count': report['question_count'], 'proposal_text_verified': False,
            'original_gate_resolved': False, 'execution_authorized': False}
