"""Reconcile source coverage across independently retained clarification sessions.

One original human request drilldown is the frozen denominator. Multiple
supplements may include the same source, and different original items may
share a source reference. Preserve both the exact source identity and
each original item membership. A repeated citation is not new evidence.

This projection records coverage and declared associations only. It never
selects a consensus, transfers a review, infers semantic relevance,
closes an original question or establishes source-system completeness.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_query as query
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-coverage.v1'
PIN = 'advisory_customer_pilot_clarification_coverage_sha256'
MAX_SESSIONS = 12
MAX_BYTES = 32 * 1024 * 1024
FALSE_FIELDS = (*trace.FALSE_FIELDS, 'reviewer_independence_verified',
                'prior_review_transferred', 'consensus_selected',
                'automatic_recommendation_performed', 'new_source_system_evidence_established',
                'repeated_citation_is_new_evidence')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _counts(counter, keys):
    return {key: counter[key] for key in keys}


def _coverage(in_packet, supplied, expected):
    if not in_packet:
        return trace.COVERAGE[0]
    if not supplied:
        return trace.COVERAGE[1]
    if len(supplied) < len(expected):
        return trace.COVERAGE[2]
    require(set(supplied) == set(expected), 'Combined selected source coverage exceeds original request')
    return trace.COVERAGE[3]


@replay.unchanged_sources
def _material(sources):
    require(isinstance(sources, list) and 2 <= len(sources) <= MAX_SESSIONS,
            'Two to twelve exact separately retained clarification sessions required')
    results = []
    first = None
    supplements, responses, intakes, trace_pins = set(), set(), set(), set()
    for entry in sources:
        matrix.exact(entry, ('context', 'trace_specification', 'trace_specification_bytes_sha256', 'trace_sha256'))
        args = entry['context']
        require(isinstance(args, (list, tuple)) and len(args) == 9,
                'Exact source-reproduced clarification context required')
        value, expected, requested, requested_pin, selection, selection_pin, declared, declared_pin, reasons = args
        context = trace._context(*args)
        result = trace._project_context(value, expected, requested_pin, selection_pin, context,
                                        entry['trace_specification'], entry['trace_specification_bytes_sha256'])
        require(matrix.pin(entry['trace_sha256']) and result[trace.PIN] == entry['trace_sha256'],
                'Independent exact original clarification trace digest required')
        if first is None:
            first = (requested, requested_pin)
        else:
            require((requested, requested_pin) == first,
                    'Combined sessions must reproduce the exact same original human request drilldown')
        require(value['supplement_sha256'] not in supplements
                and value['response_sha256'] not in responses
                and expected not in intakes and result[trace.PIN] not in trace_pins,
                'Repeated supplement, response, intake or trace is not a distinct clarification session')
        supplements.add(value['supplement_sha256'])
        responses.add(value['response_sha256'])
        intakes.add(expected)
        trace_pins.add(result[trace.PIN])
        results.append((value, context, result))
    return first, results


def _session_row(ordinal, value, context, report):
    reviewed, questions, items, selected, claims = context
    selected_pairs = {(item, pin) for item, pins in selected.items() for pin in pins}
    cited_pairs = {(item['item_id'], pin) for item, proposal, disposition, cited in claims.values() for pin in cited}
    require(cited_pairs <= selected_pairs, 'Session citation exceeds selected source population')
    return {'session_ordinal': ordinal, 'clarification_intake_sha256': value[intake.PIN],
            'packet_sha256': value['packet_sha256'], 'supplement_sha256': value['supplement_sha256'],
            'response_sha256': value['response_sha256'], 'selection_sha256': value['selection_sha256'],
            'clarification_review_sha256': reviewed[review.PIN], 'trace_sha256': report[trace.PIN],
            'original_packet_item_count': value['original_packet_item_count'],
            'supplemented_packet_item_count': value['supplemented_packet_item_count'],
            'selected_source_membership_count': len(selected_pairs),
            'distinct_selected_source_reference_count': len({pin for _, pin in selected_pairs}),
            'cited_source_membership_count': len(cited_pairs),
            'distinct_cited_source_reference_count': len({pin for _, pin in cited_pairs}),
            'claim_count': value['claim_count'], 'citation_count': value['citation_count'],
            'human_claim_state_counts': deepcopy(reviewed['claim_state_counts']),
            'human_citation_state_counts': deepcopy(reviewed['citation_state_counts']),
            'explicit_association_count': report['explicit_association_count'],
            'question_coverage_state_counts': deepcopy(report['question_coverage_state_counts']),
            'association_state_counts': deepcopy(report['association_state_counts']),
            'question_answered': False, 'original_gate_resolved': False,
            'source_truth_verified': False, 'execution_authorized': False}


def project(sources):
    (requested, requested_pin), material = _material(sources)
    source_index = requested['source_index']
    refs, order = query._index(source_index, requested['source_index_sha256'])
    original_memberships = {row['item_id']: row['source_reference_sha256s']
                            for row in source_index['item_memberships']}
    question_links = requested['question_links']
    original_pairs = {(item, pin) for item, pins in original_memberships.items() for pin in pins}
    require(len(original_pairs) == source_index['original_source_observation_count'],
            'Original retained request source membership denominator differs')
    sessions = []
    packet_ordinals = {}
    item_packet_sessions = {}
    selected_sessions = {}
    cited_sessions = {}
    question_claims = {}
    associations = {}
    claim_rows = []
    all_claim_ids = set()
    for ordinal, (value, context, report) in enumerate(material, 1):
        reviewed, questions, items, selected, claims = context
        sessions.append(_session_row(ordinal, value, context, report))
        packet_ordinals.setdefault(value['packet_sha256'], []).append(ordinal)
        for item in items:
            item_packet_sessions.setdefault(item, []).append(ordinal)
        for item, pins in selected.items():
            for pin in pins:
                pair = item, pin
                require(pair in original_pairs, 'Session source exceeds original frozen request membership')
                selected_sessions.setdefault(pair, []).append(ordinal)
        for ident, (item, proposal, disposition, cited) in claims.items():
            require(ident not in all_claim_ids, 'Repeated exact original clarification claim across distinct sessions')
            all_claim_ids.add(ident)
            for pin in cited:
                pair = item['item_id'], pin
                if ordinal not in cited_sessions.setdefault(pair, []):
                    cited_sessions[pair].append(ordinal)
            claim_rows.append({'session_ordinal': ordinal, 'claim_sha256': ident,
                               'item_id': item['item_id'], 'claim_kind': proposal['kind'],
                               'human_declared_state': disposition['declared_state'],
                               'supplemental_source_reference_sha256s': list(cited),
                               'proposal_text_untrusted': True, 'question_answered': False})
        for row in report['questions']:
            ident = row['question_sha256']
            for association in row['associations']:
                claim = association['claim_sha256']
                question_claims.setdefault(ident, []).append({'session_ordinal': ordinal,
                    'claim_sha256': claim, 'human_claim_declared_state': association['claim_declared_state'],
                    'declared_association_state': association['declared_association_state'],
                    'shared_cited_source_reference_sha256s': deepcopy(association['shared_cited_source_reference_sha256s'])})
                for pin in association['shared_cited_source_reference_sha256s']:
                    key = ident, pin
                    associations.setdefault(key, []).append({'session_ordinal': ordinal, 'claim_sha256': claim,
                        'declared_association_state': association['declared_association_state']})
    require(set(cited_sessions) <= set(selected_sessions) <= original_pairs,
            'Combined source citation population differs')
    membership_rows = []
    by_pin = {}
    item_rows = []
    for item in order:
        original = original_memberships[item]
        rows = []
        for pin in original:
            selected = selected_sessions.get((item, pin), [])
            cited = cited_sessions.get((item, pin), [])
            require(set(cited) <= set(selected), 'Cited source not selected in the same session')
            source = refs[pin]['source']
            row = {'item_id': item, 'source_reference_sha256': pin,
                   'snapshot_ordinal': source['snapshot_ordinal'], 'source_kind': source['source_kind'],
                   'declared_state': query._state(source),
                   'selected_session_ordinals': selected, 'cited_session_ordinals': cited,
                   'selected_session_count': len(selected), 'cited_session_count': len(cited),
                   'repeated_selection_count': max(0, len(selected) - 1),
                   'source_truth_verified': False}
            rows.append(row)
            membership_rows.append(row)
            by_pin.setdefault(pin, []).append(row)
        supplied = [row['source_reference_sha256'] for row in rows if row['selected_session_count']]
        cited = [row['source_reference_sha256'] for row in rows if row['cited_session_count']]
        in_packet = item_packet_sessions.get(item, [])
        item_rows.append({'item_id': item, 'original_retained_source_reference_count': len(original),
                          'packet_session_ordinals': in_packet, 'combined_coverage_state': _coverage(in_packet, supplied, original),
                          'selected_source_reference_sha256s': supplied, 'cited_source_reference_sha256s': cited,
                          'unselected_source_reference_sha256s': [pin for pin in original if pin not in supplied],
                          'source_memberships': rows, 'question_answered': False, 'original_gate_resolved': False})
    item_map = {row['item_id']: row for row in item_rows}
    source_rows = []
    for pin in sorted(by_pin):
        members = by_pin[pin]
        supplied = sorted({ordinal for row in members for ordinal in row['selected_session_ordinals']})
        cited = sorted({ordinal for row in members for ordinal in row['cited_session_ordinals']})
        require(set(cited) <= set(supplied), 'Combined exact source citation exceeds selected sessions')
        source_rows.append({'source_reference_sha256': pin, 'snapshot_ordinal': members[0]['snapshot_ordinal'],
                            'source_kind': members[0]['source_kind'], 'declared_state': members[0]['declared_state'],
                            'original_item_ids': [row['item_id'] for row in members],
                            'selected_original_item_ids': [row['item_id'] for row in members if row['selected_session_count']],
                            'cited_original_item_ids': [row['item_id'] for row in members if row['cited_session_count']],
                            'selected_session_ordinals': supplied, 'cited_session_ordinals': cited,
                            'selected_source_membership_count': sum(bool(row['selected_session_count']) for row in members),
                            'repeated_item_session_selection_count': sum(row['repeated_selection_count'] for row in members),
                            'source_truth_verified': False})
    question_rows = []
    coverage_states = Counter()
    association_counts = Counter()
    for original in question_links:
        ident, item = original['question_sha256'], original['item_id']
        roster = original['source_reference_sha256s']
        item_row = item_map[item]
        require(roster == original_memberships[item], 'Question exact retained source roster differs')
        local_associations = question_claims.get(ident, [])
        counts = Counter(row['declared_association_state'] for row in local_associations)
        association_counts.update(counts)
        linked = []
        inspect_together = []
        for pin in roster:
            observed = associations.get((ident, pin), [])
            if observed:
                linked.append(pin)
            if any(row['declared_association_state'] == trace.LINK_STATES[0] for row in observed):
                inspect_together.append(pin)
        require(set(linked) <= set(item_row['cited_source_reference_sha256s']),
                'Combined explicit association citation exceeds selected source roster')
        state = item_row['combined_coverage_state']
        coverage_states[state] += 1
        question_rows.append({'question_sha256': ident, 'item_id': item,
                              'human_disposition_sha256': original['human_disposition_sha256'],
                              'original_retained_source_reference_count': len(roster),
                              'combined_coverage_state': state,
                              'original_packet_session_ordinals': deepcopy(item_row['packet_session_ordinals']),
                              'selected_source_reference_sha256s': deepcopy(item_row['selected_source_reference_sha256s']),
                              'unselected_source_reference_sha256s': deepcopy(item_row['unselected_source_reference_sha256s']),
                              'same_item_cited_source_reference_sha256s': deepcopy(item_row['cited_source_reference_sha256s']),
                              'explicitly_associated_source_reference_sha256s': linked,
                              'inspect_together_source_reference_sha256s': inspect_together,
                              'explicit_association_count': len(local_associations),
                              'association_state_counts': _counts(counts, trace.LINK_STATES),
                              'explicit_associations': local_associations,
                              'question_answered': False, 'original_gate_resolved': False})
    unique_selected = len(selected_sessions)
    selection_occurrences = sum(len(ordinals) for ordinals in selected_sessions.values())
    unique_cited = len(cited_sessions)
    citation_occurrences = sum(len(ordinals) for ordinals in cited_sessions.values())
    require(selection_occurrences == sum(row['selected_source_membership_count'] for row in sessions)
            and citation_occurrences == sum(row['cited_source_membership_count'] for row in sessions)
            and len(source_rows) == source_index['distinct_source_reference_count']
            and len(question_rows) == requested['selected_question_count']
            and sum(association_counts.values()) == sum(row['explicit_association_count'] for row in sessions)
            and len(claim_rows) == sum(row['claim_count'] for row in sessions),
            'Combined clarification coverage denominator differs')
    result = {'format': FORMAT, 'question_drilldown_sha256': requested_pin,
              'question_review_sha256': requested['question_review_sha256'],
              'batch_intake_sha256': requested['intake_sha256'],
              'source_index_sha256': requested['source_index_sha256'],
              'followup_sha256': requested['followup_sha256'],
              'frozen_inventory_count': requested['frozen_inventory_count'],
              'session_count': len(sessions), 'distinct_original_packet_count': len(packet_ordinals),
              'original_selected_question_count': len(question_rows),
              'original_requested_item_count': len(item_rows),
              'original_distinct_source_reference_count': len(source_rows),
              'original_source_membership_count': len(original_pairs),
              'selected_source_membership_count': unique_selected,
              'unselected_source_membership_count': len(original_pairs) - unique_selected,
              'source_membership_selection_occurrence_count': selection_occurrences,
              'repeated_source_membership_selection_count': selection_occurrences - unique_selected,
              'cited_source_membership_count': unique_cited,
              'source_membership_citation_occurrence_count': citation_occurrences,
              'repeated_source_membership_citation_count': citation_occurrences - unique_cited,
              'distinct_selected_source_reference_count': sum(bool(row['selected_session_ordinals']) for row in source_rows),
              'distinct_cited_source_reference_count': sum(bool(row['cited_session_ordinals']) for row in source_rows),
              'original_claim_count': len(claim_rows), 'original_citation_count': sum(row['citation_count'] for row in sessions),
              'explicit_association_count': sum(association_counts.values()),
              'combined_question_coverage_state_counts': _counts(coverage_states, trace.COVERAGE),
              'association_state_counts': _counts(association_counts, trace.LINK_STATES),
              'questions_without_explicit_association_count': sum(not row['explicit_association_count'] for row in question_rows),
              'sessions': sessions, 'original_packets': [{'packet_sha256': pin, 'session_ordinals': ordinals}
                                                        for pin, ordinals in packet_ordinals.items()],
              'questions': question_rows, 'items': item_rows, 'sources': source_rows, 'claims': claim_rows,
              'proposal_text_included': False, 'reason_text_included': False,
              'private_stable_identifiers_included': True, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Combined private clarification coverage exceeds byte budget')
    return result


def validate_report(sources, report, expected):
    require(matrix.pin(expected) and report.get(PIN) == expected and project(sources) == report,
            'Exact retained combined clarification coverage differs from reproduction')
    return report
