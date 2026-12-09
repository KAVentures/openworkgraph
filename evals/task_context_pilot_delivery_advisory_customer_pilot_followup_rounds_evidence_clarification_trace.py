"""Trace exact retained source coverage and explicitly declared question associations.

A source reference may be shared by multiple original requests. Sending
or citing that reference is not proof that any question has been answered.
No semantic association, review transfer or original gate change is inferred.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_query as query
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace.v1'
PIN = 'advisory_customer_pilot_clarification_trace_sha256'
LINK_STATES = ('inspect_together', 'declared_not_relevant', 'cannot_determine')
COVERAGE = ('outside_original_packet', 'no_selected_source_reference', 'partial_source_selection',
            'all_retained_source_references_selected')
MAX_BYTES = 16 * 1024 * 1024
MAX_SPEC_BYTES = 512 * 1024
MAX_LINKS = 512
FALSE_FIELDS = (*review.FALSE_FIELDS, 'association_relevance_verified',
                'source_selection_establishes_complete_evidence',
                'citation_establishes_question_answered', 'automatic_association_performed')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(value, expected, requested, requested_pin, selection, selection_pin, declared, declared_pin, reasons):
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    reviewed = review.project(value, expected, declared, declared_pin, reasons)
    require(isinstance(requested, dict) and requested.get('format') == questionop.FORMAT
            and matrix.pin(requested_pin) and requested.get(questionop.PIN) == requested_pin
            and digest({key: row for key, row in requested.items() if key != questionop.PIN}) == requested_pin
            and len(canonical(requested)) <= questionop.MAX_BYTES
            and all(requested.get(key) is False for key in ('question_answered', 'source_truth_verified',
                    'original_source_system_bytes_read', 'access_authorized', 'original_gate_resolved',
                    'original_declaration_modified', 'execution_authorized', 'deployment_approved',
                    'external_distribution_authorized')),
            'Exact nonauthorizing retained human question source request required')
    source_index = requested['source_index']
    refs, members = query._index(source_index, requested['source_index_sha256'])
    require(source_index[index.PIN] == value['source_index_sha256']
            and requested['frozen_inventory_count'] == value['frozen_inventory_count'],
            'Human source request and original clarification inventory differ')
    matrix.exact(selection, ('format', 'packet_sha256', 'source_index_sha256', 'mode',
                             'selected_references', 'max_supplement_bytes'))
    require(selection['format'] == supplement.SPEC and matrix.pin(selection_pin)
            and digest(selection) == selection_pin == value['selection_sha256']
            and selection['packet_sha256'] == value['packet_sha256']
            and selection['source_index_sha256'] == value['source_index_sha256']
            and selection['mode'] in supplement.MODES
            and len(canonical(selection)) <= supplement.MAX_SPEC_BYTES,
            'Exact original incremental source selection required')
    matrix.integer(selection['max_supplement_bytes'], supplement.MIN_BYTES, supplement.MAX_BYTES)
    question_rows = requested['question_links']
    require(isinstance(question_rows, list) and 1 <= len(question_rows) <= 64
            and len(question_rows) == requested['selected_question_count'],
            'Exact bounded original human question request roster required')
    questions = {}
    membership = {row['item_id']: row['source_reference_sha256s']
                  for row in source_index['item_memberships']}
    requested_pairs = set()
    for row in question_rows:
        matrix.exact(row, ('question_sha256', 'item_id', 'human_disposition_sha256',
                          'original_question_sha256', 'reason_bytes_sha256', 'original_gate_resolved',
                          'action_authorized', 'source_reference_sha256s', 'question_answered',
                          'source_evidence_granted'))
        ident, item = row['question_sha256'], row['item_id']
        require(matrix.pin(ident) and ident not in questions and item in membership
                and all(matrix.pin(row[key]) for key in ('human_disposition_sha256',
                            'original_question_sha256', 'reason_bytes_sha256'))
                and row['source_reference_sha256s'] == membership[item]
                and all(row[key] is False for key in ('original_gate_resolved', 'action_authorized',
                                                     'question_answered', 'source_evidence_granted')),
                'Exact original human question source membership differs')
        questions[ident] = row
        requested_pairs.update((item, pin) for pin in row['source_reference_sha256s'])
    require(len({row['item_id'] for row in question_rows}) == requested['selected_original_item_count']
            and set(members) == {row['item_id'] for row in question_rows},
            'Original selected question and source item denominators differ')
    items = {row['item_id']: row for row in value['items']}
    selections = selection['selected_references']
    require(isinstance(selections, list) and 1 <= len(selections) <= supplement.MAX_REFERENCES,
            'Bounded exact original supplemental selection required')
    pairs = []
    for row in selections:
        matrix.exact(row, ('original_item_id', 'source_reference_sha256'))
        pair = row['original_item_id'], row['source_reference_sha256']
        require(pair in requested_pairs and pair[0] in items and pair[1] in refs,
                'Incremental source selection exceeds exact original request scope')
        pairs.append(pair)
    order = {ident: i for i, ident in enumerate(items)}
    require(len(set(pairs)) == len(pairs) and pairs == sorted(pairs, key=lambda pair: (order[pair[0]], pair[1])),
            'Repeated or out-of-order exact source selection')
    selected = {}
    for item, pin in pairs:
        selected.setdefault(item, set()).add(pin)
    require(len(selected) == value['supplemented_packet_item_count']
            and set(selected) == {row['item_id'] for row in value['items']
                                  if row['response_state'] != intake.STATES[0]},
            'Original supplemented packet item population differs')
    claims = {}
    for item, human in zip(value['items'], reviewed['items']):
        for claim, disposition in zip(item['claims'], human['claims']):
            cited = [citation['private_source_reference_sha256'] for citation in claim['source_citations']
                     if citation['private_source_reference_sha256'] is not None]
            require(set(cited) <= selected.get(item['item_id'], set()) and len(set(cited)) == len(cited),
                    'Clarification citation exceeds original selected source population')
            claims[claim['claim_sha256']] = (item, claim, disposition, cited)
    return reviewed, questions, items, selected, claims


def _links(context, expected, requested_pin, selection_pin, spec, spec_pin):
    reviewed, questions, _, _, claims = context
    matrix.exact(spec, ('format', 'clarification_intake_sha256', 'question_drilldown_sha256',
                        'selection_sha256', 'clarification_review_sha256', 'associations'))
    require(spec['format'] == SPEC and matrix.pin(spec_pin) and digest(spec) == spec_pin
            and spec['clarification_intake_sha256'] == expected
            and spec['question_drilldown_sha256'] == requested_pin
            and spec['selection_sha256'] == selection_pin
            and spec['clarification_review_sha256'] == reviewed[review.PIN]
            and len(canonical(spec)) <= MAX_SPEC_BYTES,
            'Independent exact human clarification association specification required')
    links = spec['associations']
    require(isinstance(links, list) and len(links) <= MAX_LINKS, 'Bounded explicit association population required')
    q_order = {pin: i for i, pin in enumerate(questions)}
    c_order = {pin: i for i, pin in enumerate(claims)}
    seen = set()
    result = []
    for row in links:
        matrix.exact(row, ('question_sha256', 'question_link_row_sha256', 'claim_sha256',
                           'reviewed_claim_row_sha256', 'declared_association_state'))
        question, claim = row['question_sha256'], row['claim_sha256']
        require(question in questions and claim in claims and (question, claim) not in seen
                and row['declared_association_state'] in LINK_STATES,
                'Unknown or repeated exact human clarification association')
        seen.add((question, claim))
        original = questions[question]
        item, proposal, disposition, cited = claims[claim]
        require(original['item_id'] == item['item_id']
                and row['question_link_row_sha256'] == digest(original)
                and row['reviewed_claim_row_sha256'] == digest(disposition)
                and disposition['declared_state'] != review.STATES[0],
                'Only an exact reviewed same-item claim may be explicitly associated')
        overlap = [pin for pin in original['source_reference_sha256s'] if pin in cited]
        require(overlap, 'Associated clarification must cite a retained requested source')
        result.append({**deepcopy(row), 'item_id': item['item_id'], 'claim_kind': proposal['kind'],
                       'claim_declared_state': disposition['declared_state'],
                       'claim_reason_bytes_sha256': disposition['reason_bytes_sha256'],
                       'shared_cited_source_reference_sha256s': overlap,
                       'association_relevance_verified': False, 'question_answered': False,
                       'original_gate_resolved': False, 'action_authorized': False})
    keys = [(row['question_sha256'], row['claim_sha256']) for row in result]
    require(keys == sorted(keys, key=lambda pair: (q_order[pair[0]], c_order[pair[1]])),
            'Explicit associations must retain original question and claim order')
    return result


def specification(value, expected, requested, requested_pin, selection, selection_pin,
                  declared, declared_pin, reasons, links):
    context = _context(value, expected, requested, requested_pin, selection, selection_pin,
                       declared, declared_pin, reasons)
    spec = {'format': SPEC, 'clarification_intake_sha256': expected,
            'question_drilldown_sha256': requested_pin, 'selection_sha256': selection_pin,
            'clarification_review_sha256': context[0][review.PIN], 'associations': deepcopy(list(links))}
    _links(context, expected, requested_pin, selection_pin, spec, digest(spec))
    return spec


def candidates(value, expected, requested, requested_pin, selection, selection_pin,
               declared, declared_pin, reasons):
    reviewed, questions, _, _, claims = _context(
        value, expected, requested, requested_pin, selection, selection_pin, declared, declared_pin, reasons)
    rows = []
    for question, original in questions.items():
        matches = []
        for claim, (item, proposal, disposition, cited) in claims.items():
            if item['item_id'] != original['item_id'] or disposition['declared_state'] == review.STATES[0]:
                continue
            overlap = [pin for pin in original['source_reference_sha256s'] if pin in cited]
            if overlap:
                matches.append({'claim_sha256': claim, 'reviewed_claim_row_sha256': digest(disposition),
                                'claim_kind': proposal['kind'], 'claim_declared_state': disposition['declared_state'],
                                'shared_cited_source_reference_sha256s': overlap})
        rows.append({'question_sha256': question, 'question_link_row_sha256': digest(original),
                     'item_id': original['item_id'], 'possible_exact_same_item_reviewed_claims': matches})
    return {'clarification_intake_sha256': expected, 'question_drilldown_sha256': requested_pin,
            'selection_sha256': selection_pin, 'clarification_review_sha256': reviewed[review.PIN],
            'questions': rows, 'semantic_relevance_inferred': False,
            'automatic_association_performed': False, 'question_answered': False,
            'original_gate_resolved': False, 'execution_authorized': False}


def project(value, expected, requested, requested_pin, selection, selection_pin,
            declared, declared_pin, reasons, spec, spec_pin):
    context = _context(value, expected, requested, requested_pin, selection, selection_pin,
                       declared, declared_pin, reasons)
    return _project_context(value, expected, requested_pin, selection_pin, context, spec, spec_pin)


def _project_context(value, expected, requested_pin, selection_pin, context, spec, spec_pin):
    """Internal same-operation reuse of a context already validated from sources."""
    reviewed, questions, items, selected, claims = context
    links = _links(context, expected, requested_pin, selection_pin, spec, spec_pin)
    by_question, by_claim = {}, {}
    for row in links:
        by_question.setdefault(row['question_sha256'], []).append(row)
        by_claim.setdefault(row['claim_sha256'], []).append(row)
    rows = []
    coverage, association_counts = Counter(), Counter()
    for question, original in questions.items():
        item = original['item_id']
        expected_refs = original['source_reference_sha256s']
        selected_refs = [pin for pin in expected_refs if pin in selected.get(item, set())]
        selected_set = set(selected_refs)
        local = by_question.get(question, [])
        # Same-item overlap is not an association. Only explicitly declared
        # human association rows contribute linked citation coverage.
        shared_cited = {pin for candidate, _, _, refs in claims.values()
                        if candidate['item_id'] == item for pin in refs}
        linked_cited = {pin for row in local for pin in row['shared_cited_source_reference_sha256s']}
        if item not in items:
            state = COVERAGE[0]
        elif not selected_refs:
            state = COVERAGE[1]
        elif len(selected_refs) < len(expected_refs):
            state = COVERAGE[2]
        else:
            state = COVERAGE[3]
        coverage[state] += 1
        counts = Counter(row['declared_association_state'] for row in local)
        association_counts.update(counts)
        rows.append({'question_sha256': question, 'item_id': item,
                     'question_link_row_sha256': digest(original),
                     'human_disposition_sha256': original['human_disposition_sha256'],
                     'coverage_state': state, 'original_retained_source_reference_count': len(expected_refs),
                     'selected_source_reference_count': len(selected_refs),
                     'selected_source_reference_sha256s': selected_refs,
                     'unselected_source_reference_sha256s': [pin for pin in expected_refs if pin not in selected_set],
                     'same_item_cited_source_reference_sha256s': [pin for pin in expected_refs if pin in shared_cited],
                     'explicitly_associated_cited_source_reference_sha256s': [pin for pin in expected_refs if pin in linked_cited],
                     'explicit_association_count': len(local),
                     'association_state_counts': {key: counts[key] for key in LINK_STATES},
                     'associations': local, 'question_answered': False,
                     'source_truth_verified': False, 'original_gate_resolved': False})
    claim_rows = [{'claim_sha256': pin, 'item_id': item['item_id'], 'claim_kind': claim['kind'],
                   'human_declared_state': disposition['declared_state'],
                   'explicit_association_count': len(by_claim.get(pin, [])),
                   'associated_question_sha256s': [row['question_sha256'] for row in by_claim.get(pin, [])],
                   'proposal_text_untrusted': True, 'question_answered': False}
                  for pin, (item, claim, disposition, _) in claims.items()]
    result = {'format': FORMAT, 'specification_bytes_sha256': spec_pin,
              'clarification_intake_sha256': expected, 'question_drilldown_sha256': requested_pin,
              'selection_sha256': selection_pin, 'clarification_review_sha256': reviewed[review.PIN],
              'frozen_inventory_count': value['frozen_inventory_count'],
              'original_packet_item_count': value['original_packet_item_count'],
              'selected_question_count': len(rows), 'original_claim_count': len(claim_rows),
              'explicit_association_count': len(links),
              'question_coverage_state_counts': {key: coverage[key] for key in COVERAGE},
              'association_state_counts': {key: association_counts[key] for key in LINK_STATES},
              'questions_without_explicit_association_count': sum(not row['explicit_association_count'] for row in rows),
              'claims_without_explicit_association_count': sum(not row['explicit_association_count'] for row in claim_rows),
              'questions': rows, 'claims': claim_rows, 'proposal_text_included': False,
              'reason_text_included': False, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private clarification request trace exceeds byte budget')
    return result


def validate_report(value, expected, requested, requested_pin, selection, selection_pin,
                    declared, declared_pin, reasons, spec, spec_pin, result, result_pin):
    require(matrix.pin(result_pin) and result.get(PIN) == result_pin
            and project(value, expected, requested, requested_pin, selection, selection_pin,
                        declared, declared_pin, reasons, spec, spec_pin) == result,
            'Exact retained clarification request trace differs from reproduction')
    return result
