"""A bounded private inspection dossier for exact human clarification review.

This is a convenience projection over independently reproduced local
sources, not a new inference layer. Reviewers can see the exact retained
structured declarations behind citations, the original question roster,
and the declared human states without opening multiple report files.

No original source-system bytes, human reason text, or automatic semantic
assessment are added. The dossier cannot resolve a question or authorize
an action. Even category-only mode contains private stable identifiers.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_query as query
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-dossier-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-dossier.v1'
PIN = 'advisory_customer_pilot_clarification_dossier_sha256'
SOURCE_MODES = ('category_only', 'exact_retained_source')
TEXT_MODES = ('omit_proposal_text', 'include_untrusted_proposal_text')
MIN_BYTES = 16 * 1024
MAX_BYTES = 16 * 1024 * 1024
MAX_SPEC_BYTES = 64 * 1024
MAX_ITEMS = 64
FALSE_FIELDS = (*trace.FALSE_FIELDS, 'original_source_system_bytes_read',
                'reason_text_included', 'original_question_text_included',
                'original_source_access_granted', 'prior_human_review_transferred',
                'automatic_recommendation_performed')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(args, trace_spec, trace_pin):
    """Reproduce the exact report before selecting presentation rows."""
    value, expected, requested, requested_pin, selection, selection_pin, declared, declared_pin, reasons = args
    context = trace._context(*args)
    result = trace._project_context(value, expected, requested_pin, selection_pin, context, trace_spec, trace_pin)
    reviewed, questions, packet_items, selected, claims = context
    source_index = requested['source_index']
    refs, member_order = query._index(source_index, source_index[index.PIN])
    by_item = {row['item_id']: row for row in source_index['item_memberships']}
    # Keep packet order for all original packet items, followed by any
    # selected request item outside the packet in retained membership order.
    item_order = list(packet_items) + [ident for ident in member_order if ident not in packet_items]
    require(len(item_order) == len(set(item_order)) <= value['frozen_inventory_count'],
            'Original dossier item population differs')
    return {'value': value, 'trace': result, 'review': reviewed, 'questions': questions,
            'packet_items': packet_items, 'selected': selected, 'claims': claims,
            'source_index': source_index, 'refs': refs, 'memberships': by_item,
            'item_order': item_order}


def _validate_spec(context, spec, spec_pin):
    matrix.exact(spec, ('format', 'trace_sha256', 'selected_original_item_ids',
                        'source_detail_mode', 'proposal_text_mode', 'max_dossier_bytes'))
    require(spec['format'] == SPEC and matrix.pin(spec_pin) and digest(spec) == spec_pin
            and spec['trace_sha256'] == context['trace'][trace.PIN]
            and len(canonical(spec)) <= MAX_SPEC_BYTES,
            'Independent exact dossier selection required')
    selected = spec['selected_original_item_ids']
    require(isinstance(selected, list) and 1 <= len(selected) <= MAX_ITEMS
            and all(matrix.pin(ident) for ident in selected)
            and len(selected) == len(set(selected)),
            'Bounded distinct explicit original dossier item selection required')
    selected_set = set(selected)
    require(selected == [ident for ident in context['item_order'] if ident in selected_set],
            'Original dossier item selection must retain canonical item order')
    require(spec['source_detail_mode'] in SOURCE_MODES and spec['proposal_text_mode'] in TEXT_MODES,
            'Explicit private dossier disclosure modes required')
    matrix.integer(spec['max_dossier_bytes'], MIN_BYTES, MAX_BYTES)
    return spec


def specification(args, trace_spec, trace_pin, item_ids, source_mode, text_mode, maximum):
    context = _context(args, trace_spec, trace_pin)
    return _specification_context(context, item_ids, source_mode, text_mode, maximum)


def _specification_context(context, item_ids, source_mode, text_mode, maximum):
    spec = {'format': SPEC, 'trace_sha256': context['trace'][trace.PIN],
            'selected_original_item_ids': list(item_ids), 'source_detail_mode': source_mode,
            'proposal_text_mode': text_mode, 'max_dossier_bytes': maximum}
    return _validate_spec(context, spec, digest(spec))


def inventory(args, trace_spec, trace_pin):
    """Private exact roster for explicit selection, not ranked recommendations."""
    context = _context(args, trace_spec, trace_pin)
    return _inventory_context(context)


def _inventory_context(context):
    question_counts = Counter(row['item_id'] for row in context['trace']['questions'])
    claim_counts = Counter(row['item_id'] for row in context['trace']['claims'])
    items = context['packet_items']
    rows = []
    for ident in context['item_order']:
        refs = context['memberships'].get(ident)
        rows.append({'item_id': ident, 'in_original_packet': ident in items,
                     'response_state': items[ident]['response_state'] if ident in items else None,
                     'selected_original_question_count': question_counts[ident],
                     'original_claim_count': claim_counts[ident],
                     'retained_source_reference_count': len(refs['source_reference_sha256s']) if refs else 0,
                     'selected_source_reference_count': len(context['selected'].get(ident, set()))})
    return {'trace_sha256': context['trace'][trace.PIN],
            'frozen_inventory_count': context['value']['frozen_inventory_count'],
            'eligible_original_item_count': len(rows), 'items': rows,
            'semantic_relevance_inferred': False, 'execution_authorized': False}


def _source_row(source, mode):
    result = {'source_reference_sha256': source['source_reference_sha256'],
              'snapshot_ordinal': source['snapshot_ordinal'], 'source_kind': source['source_kind'],
              'declared_state': query._state(source),
              'source_row_present': source['source_row_sha256'] is not None,
              'exact_retained_source': deepcopy(source) if mode == SOURCE_MODES[1] else None,
              'original_source_system_bytes_read': False, 'source_truth_verified': False}
    return result


def _citation(source, decision):
    require(digest(source) == decision['citation_row_sha256']
            and source['evidence_ref'] == decision['evidence_ref']
            and source['kind'] == decision['kind'],
            'Original dossier citation and human declaration differ')
    return {'citation_row_sha256': decision['citation_row_sha256'],
            'kind': source['kind'], 'evidence_ref': source['evidence_ref'],
            'original_observation_kind': source['original_observation_kind'],
            'original_round_ordinal': source['original_round_ordinal'],
            'private_source_reference_sha256': source['private_source_reference_sha256'],
            'source_snapshot_ordinal': source['source_snapshot_ordinal'],
            'source_kind': source['source_kind'], 'human_declared_state': decision['declared_state'],
            'relevance_independently_verified': False}


def _claim_row(claim, disposition, association_row, text_mode):
    require(claim['claim_sha256'] == disposition['claim_sha256'] == association_row['claim_sha256']
            and len(claim['source_citations']) == len(disposition['citations']),
            'Original dossier claim identities differ')
    citations = [_citation(source, decision) for source, decision in
                 zip(claim['source_citations'], disposition['citations'])]
    return {'claim_sha256': claim['claim_sha256'], 'kind': claim['kind'],
            'proposal_text': claim['text'] if text_mode == TEXT_MODES[1] else None,
            'proposal_text_untrusted': True, 'human_declared_state': disposition['declared_state'],
            'human_reason_bytes_sha256': disposition['reason_bytes_sha256'],
            'human_reason_byte_count': disposition['reason_byte_count'],
            'human_reason_digest_reused': disposition['reason_digest_reused'],
            'citation_count': len(citations), 'citations': citations,
            'associated_question_sha256s': deepcopy(association_row['associated_question_sha256s']),
            'explicit_association_count': association_row['explicit_association_count'],
            'question_answered': False, 'original_gate_resolved': False, 'action_authorized': False}


def project(args, trace_spec, trace_pin, spec, spec_pin):
    context = _context(args, trace_spec, trace_pin)
    return _project_context(context, spec, spec_pin)


def _project_context(context, spec, spec_pin):
    _validate_spec(context, spec, spec_pin)
    value = context['value']
    result = context['trace']
    selected = spec['selected_original_item_ids']
    selected_set = set(selected)
    packet = context['packet_items']
    question_rows, claim_rows = {}, {}
    for question in result['questions']:
        question_rows.setdefault(question['item_id'], []).append(question)
    for claim in result['claims']:
        claim_rows.setdefault(claim['item_id'], []).append(claim)
    all_refs = context['refs']
    selected_ref_ids = {pin for ident in selected for pin in
                        context['memberships'].get(ident, {}).get('source_reference_sha256s', [])}
    # Each source reference is emitted once, with explicit membership for
    # all selected dossier items. No selection count is deduplicated.
    source_rows = []
    for ordinal, pin in enumerate(sorted(selected_ref_ids), 1):
        entry = all_refs[pin]
        membership = [ident for ident in entry['original_item_ids'] if ident in selected_set]
        require(membership, 'Selected source reference lacks original dossier membership')
        source_rows.append({'source_ordinal': ordinal,
                            **_source_row(entry['source'], spec['source_detail_mode']),
                            'selected_original_item_ids': membership,
                            'original_source_item_membership_count': len(entry['original_item_ids'])})
    source_ordinal = {row['source_reference_sha256']: row['source_ordinal'] for row in source_rows}
    rows = []
    question_count = claim_count = citation_count = reference_memberships = 0
    q_counts, c_counts, citation_counts, response_counts = Counter(), Counter(), Counter(), Counter()
    for ordinal, ident in enumerate(selected, 1):
        original = packet.get(ident)
        response_state = original['response_state'] if original is not None else 'outside_original_packet'
        response_counts[response_state] += 1
        requests = deepcopy(question_rows.get(ident, []))
        claims = []
        for claim in claim_rows.get(ident, []):
            source_item, source_claim, disposition, cited = context['claims'][claim['claim_sha256']]
            require(source_item['item_id'] == ident, 'Original dossier claim item differs')
            row = _claim_row(source_claim, disposition, claim, spec['proposal_text_mode'])
            claims.append(row)
            c_counts[row['human_declared_state']] += 1
            citation_counts.update(citation['human_declared_state'] for citation in row['citations'])
        same_item_cited = {citation['private_source_reference_sha256'] for claim in claims
                           for citation in claim['citations'] if citation['private_source_reference_sha256'] is not None}
        membership = context['memberships'].get(ident)
        roster = membership['source_reference_sha256s'] if membership else []
        supplied = context['selected'].get(ident, set())
        require(same_item_cited <= supplied <= set(roster), 'Dossier citation or selected source membership differs')
        local_sources = [{'source_ordinal': source_ordinal[pin], 'source_reference_sha256': pin,
                          'selected_for_supplement': pin in supplied,
                          'cited_by_same_item_proposal': pin in same_item_cited}
                         for pin in roster]
        q_counts.update(row['coverage_state'] for row in requests)
        question_count += len(requests)
        claim_count += len(claims)
        citation_count += sum(row['citation_count'] for row in claims)
        reference_memberships += len(roster)
        rows.append({'item_ordinal': ordinal, 'item_id': ident, 'in_original_packet': original is not None,
                     'response_state': response_state, 'original_question_count': len(requests),
                     'original_claim_count': len(claims),
                     'retained_source_reference_count': len(roster),
                     'selected_source_reference_count': len(supplied),
                     'same_item_cited_source_reference_count': len(same_item_cited),
                     'source_memberships': local_sources, 'questions': requests, 'claims': claims,
                     'question_answered': False, 'original_gate_resolved': False})
    original_refs = context['source_index']['distinct_source_reference_count']
    original_memberships = context['source_index']['original_source_observation_count']
    require(question_count <= result['selected_question_count'] and claim_count <= value['claim_count']
            and citation_count <= value['citation_count'] and len(source_rows) <= original_refs
            and reference_memberships <= original_memberships
            and reference_memberships >= len(source_rows),
            'Original dossier denominator differs')
    report = {'format': FORMAT, 'specification_bytes_sha256': spec_pin,
              'trace_sha256': result[trace.PIN], 'clarification_intake_sha256': value[intake.PIN],
              'clarification_review_sha256': result['clarification_review_sha256'],
              'question_drilldown_sha256': result['question_drilldown_sha256'],
              'source_index_sha256': value['source_index_sha256'],
              'frozen_inventory_count': value['frozen_inventory_count'],
              'original_packet_item_count': value['original_packet_item_count'],
              'eligible_original_item_count': len(context['item_order']),
              'selected_dossier_item_count': len(rows),
              'excluded_eligible_item_count': len(context['item_order']) - len(rows),
              'original_selected_question_count': result['selected_question_count'],
              'included_question_count': question_count,
              'excluded_question_count': result['selected_question_count'] - question_count,
              'original_claim_count': value['claim_count'], 'included_claim_count': claim_count,
              'excluded_claim_count': value['claim_count'] - claim_count,
              'original_citation_count': value['citation_count'], 'included_citation_count': citation_count,
              'excluded_citation_count': value['citation_count'] - citation_count,
              'original_distinct_source_reference_count': original_refs,
              'included_distinct_source_reference_count': len(source_rows),
              'excluded_distinct_source_reference_count': original_refs - len(source_rows),
              'original_source_membership_count': original_memberships,
              'included_source_membership_count': reference_memberships,
              'repeated_included_source_membership_count': reference_memberships - len(source_rows),
              'source_detail_mode': spec['source_detail_mode'], 'proposal_text_mode': spec['proposal_text_mode'],
              'max_dossier_bytes': spec['max_dossier_bytes'],
              'included_response_state_counts': {key: response_counts[key]
                                                for key in ('outside_original_packet', *intake.STATES)},
              'included_question_coverage_counts': {key: q_counts[key] for key in trace.COVERAGE},
              'included_claim_state_counts': {key: c_counts[key] for key in review.STATES},
              'included_citation_state_counts': {key: citation_counts[key] for key in review.CITATION_STATES},
              'items': rows, 'sources': source_rows,
              'private_stable_identifiers_included': True, 'all_proposal_text_untrusted': True,
              'proposal_text_included': spec['proposal_text_mode'] == TEXT_MODES[1] and bool(claim_count),
              'exact_retained_source_detail_included': spec['source_detail_mode'] == SOURCE_MODES[1] and bool(source_rows),
              **dict.fromkeys(FALSE_FIELDS, False)}
    report[PIN] = digest(report)
    require(len(canonical(report)) <= spec['max_dossier_bytes'],
            'Private dossier exceeds explicit byte budget; no evidence silently truncated')
    return report


def validate_report(args, trace_spec, trace_pin, spec, spec_pin, result, result_pin):
    require(matrix.pin(result_pin) and result.get(PIN) == result_pin
            and project(args, trace_spec, trace_pin, spec, spec_pin) == result,
            'Exact retained private dossier differs from reproduction')
    return result
