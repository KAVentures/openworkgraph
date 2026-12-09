"""Explicit human disposition of untrusted batch advisory questions.

The human may retain a question for clarification, request evidence, flag
untrusted text, dismiss it as unhelpful, or refer to another question for
inspection. No disposition is a finding, an original review, an assignment,
an evidence grant or an approval. Original question text stays untrusted.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_validate as validator
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-question-review-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-question-review.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_question_review_sha256'
STATES = ('unreviewed', 'retain_for_clarification', 'request_source_evidence',
          'dismiss_as_not_useful', 'refer_to_existing_question', 'flag_untrusted_content')
MAX_REASON_BYTES = 16 * 1024
MAX_TOTAL_REASON_BYTES = 4 * 1024 * 1024
MAX_BYTES = 16 * 1024 * 1024
FALSE_FIELDS = ('reviewer_identity_authenticated', 'reason_truth_verified', 'proposal_text_verified',
                'original_declaration_modified', 'original_gate_resolved', 'access_authorized',
                'execution_authorized', 'deployment_approved', 'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _questions(value):
    return [(row, question) for row in value['items'] for question in row['questions']]


def template(value, expected, review_id, reviewer_label, declared_date):
    validator.validate(value, expected)
    matrix.label(review_id)
    matrix.label(reviewer_label)
    review._date(declared_date)
    return {'format': SPEC, 'intake_sha256': expected, 'review_id': review_id,
            'reviewer_label': reviewer_label, 'declared_review_date': declared_date,
            'questions': [{'question_sha256': question['question_sha256'],
                           'previous_question_sha256': digest(question),
                           'state': STATES[0], 'reason_bytes_sha256': None,
                           'related_question_sha256': None}
                          for _, question in _questions(value)]}


def _validate_declaration(value, expected, declared, declared_pin):
    validator.validate(value, expected)
    matrix.exact(declared, ('format', 'intake_sha256', 'review_id', 'reviewer_label',
                           'declared_review_date', 'questions'))
    require(matrix.pin(declared_pin) and digest(declared) == declared_pin
            and declared['format'] == SPEC and declared['intake_sha256'] == expected
            and len(canonical(declared)) <= MAX_BYTES, 'Independent exact question review declaration required')
    blank = template(value, expected, declared['review_id'], declared['reviewer_label'],
                     declared['declared_review_date'])
    original = _questions(value)
    rows = declared['questions']
    require(isinstance(rows, list) and len(rows) == len(blank['questions']),
            'Every original untrusted question requires an explicit review state')
    by_pin = {question['question_sha256']: (item, question) for item, question in original}
    declared_by_pin = {}
    for row, start in zip(rows, blank['questions']):
        matrix.exact(row, ('question_sha256', 'previous_question_sha256', 'state',
                          'reason_bytes_sha256', 'related_question_sha256'))
        ident, state = row['question_sha256'], row['state']
        require(ident == start['question_sha256']
                and row['previous_question_sha256'] == start['previous_question_sha256']
                and state in STATES, 'Original question identity, order or declared state differs')
        declared_by_pin[ident] = row
        if state == STATES[0]:
            require(row['reason_bytes_sha256'] is None and row['related_question_sha256'] is None,
                    'Unreviewed question cannot carry a human decision reason')
        else:
            require(matrix.pin(row['reason_bytes_sha256']), 'Explicit exact human reason bytes required')
            if state == STATES[4]:
                linked = row['related_question_sha256']
                require(matrix.pin(linked) and linked != ident and linked in declared_by_pin
                        and by_pin[linked][0]['item_id'] == by_pin[ident][0]['item_id']
                        and declared_by_pin[linked]['state'] in (STATES[1], STATES[2]),
                        'Related question must be an earlier retained clarification or evidence request for the same item')
            else:
                require(row['related_question_sha256'] is None, 'Unexpected related question identity')
    return original


def _reasons(declared, reasons):
    require(isinstance(reasons, dict), 'Exact private reason-byte population required')
    needed = {row['reason_bytes_sha256'] for row in declared['questions'] if row['state'] != STATES[0]}
    require(set(reasons) == needed, 'Exact private human reason population differs')
    total = 0
    sizes = {}
    for pin, raw in reasons.items():
        require(type(raw) is bytes and 1 <= len(raw) <= MAX_REASON_BYTES
                and sha256(raw).hexdigest() == pin and bool(raw.decode('utf-8', errors='strict').strip()),
                'Exact nonempty private UTF-8 human reason bytes required')
        sizes[pin] = len(raw)
        total += len(raw)
    require(total <= MAX_TOTAL_REASON_BYTES, 'Private review reasons exceed total byte budget')
    return sizes


def apply_decisions(value, expected, base, base_pin, changes):
    """Author an amended declaration against exact original question and row hashes."""
    _validate_declaration(value, expected, base, base_pin)
    require(isinstance(changes, list) and 1 <= len(changes) <= len(base['questions']),
            'Explicit bounded question decision amendments required')
    ids = [row['question_sha256'] for row in changes]
    by_pin = {row['question_sha256']: row for row in changes}
    require(len(ids) == len(by_pin)
            and ids == [row['question_sha256'] for row in base['questions'] if row['question_sha256'] in by_pin],
            'Decision amendments must be distinct and retain original question order')
    result = deepcopy(base)
    for row in result['questions']:
        if row['question_sha256'] not in by_pin:
            continue
        change = by_pin[row['question_sha256']]
        matrix.exact(change, ('question_sha256', 'previous_declaration_row_sha256', 'state',
                             'reason_bytes_sha256', 'related_question_sha256'))
        require(digest(row) == change['previous_declaration_row_sha256']
                and row['state'] == STATES[0] and change['state'] != STATES[0],
                'Only an exact unreviewed declaration row may be amended')
        for key in ('state', 'reason_bytes_sha256', 'related_question_sha256'):
            row[key] = change[key]
    _validate_declaration(value, expected, result, digest(result))
    return result


def project(value, expected, declared, declared_pin, reasons):
    original = _validate_declaration(value, expected, declared, declared_pin)
    sizes = _reasons(declared, reasons)
    used = Counter(row['reason_bytes_sha256'] for row in declared['questions'] if row['reason_bytes_sha256'] is not None)
    projected = {}
    for (item, question), row in zip(original, declared['questions']):
        ident = question['question_sha256']
        pin = row['reason_bytes_sha256']
        projected[ident] = {'question_sha256': ident, 'original_question_sha256': digest(question),
                            'kind': question['kind'], 'source_evidence_refs': deepcopy(question['source_evidence_refs']),
                            'declared_state': row['state'], 'reason_bytes_sha256': pin,
                            'reason_byte_count': sizes[pin] if pin is not None else None,
                            'reason_digest_reused': used[pin] > 1 if pin is not None else False,
                            'related_question_sha256': row['related_question_sha256'],
                            'proposal_text_untrusted': True, 'human_reason_truth_verified': False,
                            'original_gate_resolved': False, 'action_authorized': False}
    items = []
    for row in value['items']:
        questions = [projected[question['question_sha256']] for question in row['questions']]
        counts = Counter(question['declared_state'] for question in questions)
        items.append({'item_id': row['item_id'], 'packet_ordinal': row['packet_ordinal'],
                      'packet_sha256': row['packet_sha256'], 'response_sha256': row['response_sha256'],
                      'response_state': row['response_state'], 'original_queue_priority': row['original_queue_priority'],
                      'original_concerns': deepcopy(row['original_concerns']),
                      'question_count': len(questions), 'question_state_counts': {state: counts[state] for state in STATES},
                      'questions': questions,
                      'all_proposed_questions_have_dispositions': bool(questions) and counts[STATES[0]] == 0,
                      'original_item_retained': True, 'reviewer_declaration_modified': False,
                      'original_gate_resolved': False, 'action_authorized': False})
    states = Counter(row['declared_state'] for row in projected.values())
    result = {'format': FORMAT, 'intake_sha256': expected, 'batch_sha256': value['batch_sha256'],
              'queue_sha256': value['queue_sha256'], 'rounds_sha256': value['rounds_sha256'],
              'followup_sha256': value['followup_sha256'], 'declaration_bytes_sha256': declared_pin,
              'declared_review_date': declared['declared_review_date'],
              'frozen_inventory_count': value['frozen_inventory_count'],
              'selected_item_count': value['selected_item_count'],
              'packet_count': value['packet_count'], 'returned_packet_count': value['returned_packet_count'],
              'missing_packet_count': value['missing_packet_count'],
              'response_state_counts': deepcopy(value['state_counts']),
              'question_count': value['question_count'],
              'question_state_counts': {state: states[state] for state in STATES},
              'questions_with_dispositions_count': value['question_count'] - states[STATES[0]],
              'all_proposed_questions_have_dispositions': bool(projected) and states[STATES[0]] == 0,
              'unique_reason_count': len(sizes), 'reason_bytes_total': sum(sizes.values()),
              'reused_reason_digest_count': sum(n > 1 for n in used.values()),
              'original_gate_state_counts': deepcopy(value['original_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              'items': items, 'proposal_text_included': False, 'reason_text_included': False,
              'all_proposal_text_untrusted': True, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private question review report exceeds byte budget')
    return result


def validate_report(value, expected, declared, declared_pin, reasons, report, report_pin):
    require(matrix.pin(report_pin) and report.get(PIN) == report_pin
            and project(value, expected, declared, declared_pin, reasons) == report,
            'Exact retained human question review differs from source reproduction')
    return report


def worklist(value, expected, declared, declared_pin):
    original = _validate_declaration(value, expected, declared, declared_pin)
    return {'intake_sha256': expected, 'declaration_bytes_sha256': declared_pin,
            'frozen_inventory_count': value['frozen_inventory_count'],
            'question_count': value['question_count'],
            'rows': [{'item_id': item['item_id'], 'question_sha256': question['question_sha256'],
                      'question': question['question'], 'kind': question['kind'],
                      'source_evidence_refs': deepcopy(question['source_evidence_refs']),
                      'previous_declaration_row_sha256': digest(row), 'declared_state': row['state'],
                      'proposal_text_untrusted': True, 'action_authorized': False}
                     for (item, question), row in zip(original, declared['questions'])],
            'original_gate_resolved': False, 'execution_authorized': False}
