"""Explicit private inspection of original human evidence-request context.

Question and reason bytes have deliberately been excluded from portable
supplements and downstream reports. A coordinator may need to inspect
the actual original question and the declared human reason locally.
This projection reveals only explicitly selected, independently
reproduced original human evidence requests. Question text is untrusted;
reason text is a human declaration, not verified evidence.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_query as query
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-private-question-context-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-private-question-context.v1'
PIN = 'advisory_customer_pilot_private_question_context_sha256'
QUESTION_MODES = ('omit_question_text', 'include_untrusted_question_text')
REASON_MODES = ('omit_reason_text', 'include_declared_reason_text')
MAX_SELECTED = 64
MIN_BYTES = 16 * 1024
MAX_BYTES = 8 * 1024 * 1024
MAX_SPEC_BYTES = 64 * 1024
FALSE_FIELDS = (*review.FALSE_FIELDS, 'question_answered', 'source_truth_verified',
                'semantic_correctness_verified', 'original_source_system_bytes_read',
                'source_evidence_granted', 'reason_independence_verified',
                'automatic_recommendation_performed')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(requested, expected, material):
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    require(isinstance(material, (list, tuple)) and len(material) == 4,
            'Exact reproduced original question review material required')
    reviewed, intake, declared, reasons = material
    review.validate_report(intake, requested['intake_sha256'], declared,
                           digest(declared), reasons, reviewed, requested['question_review_sha256'])
    require(requested.get('format') == questionop.FORMAT and matrix.pin(expected)
            and requested.get(questionop.PIN) == expected
            and digest({key: value for key, value in requested.items() if key != questionop.PIN}) == expected
            and len(canonical(requested)) <= questionop.MAX_BYTES
            and all(requested.get(key) is False for key in ('question_answered',
                    'source_truth_verified', 'access_authorized', 'original_declaration_modified',
                    'original_gate_resolved', 'execution_authorized', 'deployment_approved',
                    'external_distribution_authorized')),
            'Exact retained nonauthorizing original human evidence-request drilldown required')
    source_index = requested['source_index']
    refs, members = query._index(source_index, requested['source_index_sha256'])
    require(source_index[index.PIN] == requested['source_index_sha256']
            and requested['followup_sha256'] == intake['followup_sha256']
            and source_index['followup_sha256'] == intake['followup_sha256']
            and requested['frozen_inventory_count'] == intake['frozen_inventory_count']
            and source_index['frozen_inventory_count'] == intake['frozen_inventory_count'],
            'Original evidence-request context differs from frozen intake')
    original = {}
    original_order = []
    for item in intake['items']:
        for question in item['questions']:
            ident = question['question_sha256']
            require(ident not in original, 'Repeated original untrusted question identity')
            original[ident] = (item, question)
            original_order.append(ident)
    dispositions = {}
    for item in reviewed['items']:
        for question in item['questions']:
            ident = question['question_sha256']
            require(ident not in dispositions and ident in original
                    and original[ident][0]['item_id'] == item['item_id'],
                    'Original human question disposition membership differs')
            dispositions[ident] = question
    membership = {row['item_id']: row['source_reference_sha256s']
                  for row in source_index['item_memberships']}
    rows = requested['question_links']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_SELECTED
            and len(rows) == requested['selected_question_count'],
            'Bounded exact original question-link roster required')
    selected = {}
    for link in rows:
        matrix.exact(link, ('question_sha256', 'item_id', 'human_disposition_sha256',
                           'original_question_sha256', 'reason_bytes_sha256',
                           'original_gate_resolved', 'action_authorized', 'source_reference_sha256s',
                           'question_answered', 'source_evidence_granted'))
        ident, item_id = link['question_sha256'], link['item_id']
        require(ident in original and ident in dispositions and ident not in selected
                and item_id in membership, 'Unknown or repeated original human evidence request')
        item, question = original[ident]
        disposition = dispositions[ident]
        require(item['item_id'] == item_id
                and disposition['declared_state'] == 'request_source_evidence'
                and digest(question) == link['original_question_sha256'] == disposition['original_question_sha256']
                and digest(disposition) == link['human_disposition_sha256']
                and disposition['reason_bytes_sha256'] == link['reason_bytes_sha256']
                and link['source_reference_sha256s'] == membership[item_id]
                and all(link[key] is False for key in ('original_gate_resolved', 'action_authorized',
                                                     'question_answered', 'source_evidence_granted')),
                'Exact original question, human evidence-request disposition or source membership differs')
        reason_pin = link['reason_bytes_sha256']
        raw = reasons[reason_pin]
        require(type(raw) is bytes and sha256(raw).hexdigest() == reason_pin
                and len(raw) == disposition['reason_byte_count'],
                'Exact original human evidence-request reason bytes differ')
        selected[ident] = (item, question, disposition, raw, link)
    require(list(selected) == [ident for ident in original_order if ident in selected]
            and set(members) == {row[0]['item_id'] for row in selected.values()}
            and requested['selected_original_item_count'] == len(members),
            'Original human question order or selected source denominator differs')
    return selected, refs


def _spec(selected, requested_pin, spec, spec_pin):
    matrix.exact(spec, ('format', 'question_drilldown_sha256', 'selected_question_sha256s',
                        'question_text_mode', 'reason_text_mode', 'max_context_bytes'))
    require(spec['format'] == SPEC and spec['question_drilldown_sha256'] == requested_pin
            and matrix.pin(spec_pin) and digest(spec) == spec_pin
            and len(canonical(spec)) <= MAX_SPEC_BYTES,
            'Independent exact private question context selection required')
    ids = spec['selected_question_sha256s']
    require(isinstance(ids, list) and 1 <= len(ids) <= MAX_SELECTED
            and all(matrix.pin(pin) for pin in ids) and len(ids) == len(set(ids))
            and ids == [pin for pin in selected if pin in ids],
            'Select exact distinct original evidence requests in retained order')
    require(spec['question_text_mode'] in QUESTION_MODES and spec['reason_text_mode'] in REASON_MODES,
            'Explicit local question and reason disclosure modes required')
    matrix.integer(spec['max_context_bytes'], MIN_BYTES, MAX_BYTES)
    return spec


def specification(requested, expected, material, ids, question_mode, reason_mode, maximum):
    selected, _ = _context(requested, expected, material)
    spec = {'format': SPEC, 'question_drilldown_sha256': expected,
            'selected_question_sha256s': list(ids), 'question_text_mode': question_mode,
            'reason_text_mode': reason_mode, 'max_context_bytes': maximum}
    return _spec(selected, expected, spec, digest(spec))


def inventory(requested, expected, material):
    selected, _ = _context(requested, expected, material)
    rows = [{'question_sha256': ident, 'item_id': item['item_id'],
             'question_kind': question['kind'], 'packet_ordinal': item['packet_ordinal'],
             'reason_byte_count': len(raw), 'original_source_reference_count': len(link['source_reference_sha256s'])}
            for ident, (item, question, disposition, raw, link) in selected.items()]
    return {'question_drilldown_sha256': expected, 'frozen_inventory_count': requested['frozen_inventory_count'],
            'original_selected_question_count': len(rows), 'questions': rows,
            'question_text_included': False, 'reason_text_included': False,
            'source_truth_verified': False, 'execution_authorized': False}


def project(requested, expected, material, spec, spec_pin):
    selected, refs = _context(requested, expected, material)
    _spec(selected, expected, spec, spec_pin)
    question_mode, reason_mode = spec['question_text_mode'], spec['reason_text_mode']
    included = spec['selected_question_sha256s']
    reason_rows = {}
    rows = []
    counts = Counter()
    for ident in included:
        item, question, disposition, raw, link = selected[ident]
        reason_pin = link['reason_bytes_sha256']
        text = raw.decode('utf-8', errors='strict')
        reason_rows.setdefault(reason_pin, {'reason_bytes_sha256': reason_pin, 'reason_byte_count': len(raw),
                                           'declared_reason_text': text if reason_mode == REASON_MODES[1] else None,
                                           'reason_truth_verified': False, 'question_sha256s': []})
        reason_rows[reason_pin]['question_sha256s'].append(ident)
        counts[question['kind']] += 1
        rows.append({'question_sha256': ident, 'original_question_row_sha256': digest(question),
                     'item_id': item['item_id'], 'packet_ordinal': item['packet_ordinal'],
                     'packet_sha256': item['packet_sha256'], 'response_sha256': item['response_sha256'],
                     'question_kind': question['kind'],
                     'question_text': question['question'] if question_mode == QUESTION_MODES[1] else None,
                     'question_text_untrusted': True,
                     'original_packet_evidence_references': deepcopy(question['source_evidence_refs']),
                     'human_disposition_sha256': link['human_disposition_sha256'],
                     'human_declared_state': disposition['declared_state'],
                     'reason_bytes_sha256': reason_pin,
                     'reason_byte_count': len(raw), 'reason_digest_reused': disposition['reason_digest_reused'],
                     'retained_source_references': [
                         {'source_reference_sha256': pin, 'snapshot_ordinal': refs[pin]['source']['snapshot_ordinal'],
                          'source_kind': refs[pin]['source']['source_kind'],
                          'declared_state': query._state(refs[pin]['source'])}
                         for pin in link['source_reference_sha256s']],
                     'question_answered': False, 'source_truth_verified': False,
                     'original_gate_resolved': False, 'action_authorized': False})
    original_ref_ids = {pin for _, _, _, _, link in selected.values() for pin in link['source_reference_sha256s']}
    selected_ref_ids = {row['source_reference_sha256'] for question in rows for row in question['retained_source_references']}
    original_reason_pins = {link['reason_bytes_sha256'] for _, _, _, _, link in selected.values()}
    reason_byte_count = sum(row['reason_byte_count'] for row in reason_rows.values())
    result = {'format': FORMAT, 'specification_bytes_sha256': spec_pin, 'question_drilldown_sha256': expected,
              'question_review_sha256': requested['question_review_sha256'], 'batch_intake_sha256': requested['intake_sha256'],
              'source_index_sha256': requested['source_index_sha256'],
              'frozen_inventory_count': requested['frozen_inventory_count'],
              'original_selected_question_count': len(selected), 'included_question_count': len(rows),
              'excluded_question_count': len(selected) - len(rows),
              'original_distinct_requested_source_reference_count': len(original_ref_ids),
              'included_distinct_requested_source_reference_count': len(selected_ref_ids),
              'excluded_distinct_requested_source_reference_count': len(original_ref_ids - selected_ref_ids),
              'original_distinct_reason_count': len(original_reason_pins),
              'included_distinct_reason_count': len(reason_rows),
              'included_reason_byte_count': reason_byte_count,
              'question_kind_counts': dict(sorted(counts.items())),
              'question_text_mode': question_mode, 'reason_text_mode': reason_mode,
              'max_context_bytes': spec['max_context_bytes'],
              'questions': rows, 'reasons': [reason_rows[pin] for pin in sorted(reason_rows)],
              'question_text_included': question_mode == QUESTION_MODES[1],
              'reason_text_included': reason_mode == REASON_MODES[1],
              'private_stable_identifiers_included': True, 'all_question_text_untrusted': True,
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= spec['max_context_bytes'],
            'Private question context exceeds explicit byte budget; no content silently truncated')
    return result


def validate_report(requested, expected, material, spec, spec_pin, result, result_pin):
    require(matrix.pin(result_pin) and result.get(PIN) == result_pin
            and project(requested, expected, material, spec, spec_pin) == result,
            'Retained exact private question context differs from source reproduction')
    return result
