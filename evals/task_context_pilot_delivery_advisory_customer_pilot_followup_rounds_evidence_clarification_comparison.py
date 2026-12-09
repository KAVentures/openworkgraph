"""Compare separately declared human clarification reviews without adjudicating.

A frozen clarification intake is the common denominator. Reviewer labels
are not authentication or proof of independence. Agreement counts do not
establish truth, relevance, quality, resolution, or deployment authority.
No consensus is selected, including when all declarations agree.
"""
from collections import Counter
from copy import deepcopy
from itertools import combinations

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-comparison.v1'
PIN = 'advisory_customer_pilot_clarification_comparison_sha256'
MAX_REVIEWS = 4
MAX_BYTES = 32 * 1024 * 1024
PAIR_STATES = ('neither_reviewed', 'only_first_reviewed', 'only_second_reviewed',
               'same_declared_state', 'different_declared_state')
FALSE_FIELDS = (*review.FALSE_FIELDS, 'reviewer_independence_verified',
                'consensus_selected', 'adjudication_performed', 'prior_review_transferred',
                'statistical_reliability_established', 'agreement_establishes_truth')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _state(a, b, unreviewed):
    if a == unreviewed:
        return PAIR_STATES[0] if b == unreviewed else PAIR_STATES[2]
    if b == unreviewed:
        return PAIR_STATES[1]
    return PAIR_STATES[3] if a == b else PAIR_STATES[4]


def _counts(counter, keys):
    return {key: counter[key] for key in keys}


def _reviews(value, expected, sources):
    review._intake(value, expected)
    require(isinstance(sources, list) and 2 <= len(sources) <= MAX_REVIEWS,
            'Two to four explicitly retained human clarification reviews required')
    results = []
    ids, labels, pins = set(), set(), set()
    for entry in sources:
        matrix.exact(entry, ('declaration', 'declaration_sha256', 'reasons', 'review_sha256'))
        declared, pin, reasons = entry['declaration'], entry['declaration_sha256'], entry['reasons']
        report = review.project(value, expected, declared, pin, reasons)
        require(matrix.pin(entry['review_sha256']) and report[review.PIN] == entry['review_sha256'],
                'Independent exact original clarification review digest required')
        ident = declared['review_id'].casefold()
        label = declared['reviewer_label'].casefold()
        require(ident not in ids and label not in labels and report[review.PIN] not in pins,
                'Distinct declared review IDs, reviewer labels and review artifacts required')
        ids.add(ident)
        labels.add(label)
        pins.add(report[review.PIN])
        results.append((declared, report))
    return results


def _pair(first, second, i, j):
    claims = Counter()
    citations = Counter()
    different_claims = []
    different_citations = []
    for a, b in zip(first['claims'], second['claims']):
        ident = a['claim_sha256']
        require(ident == b['claim_sha256'] and a['original_claim_row_sha256'] == b['original_claim_row_sha256']
                and a['item_id'] == b['item_id'], 'Original comparison claim identity differs')
        state = _state(a['state'], b['state'], review.STATES[0])
        claims[state] += 1
        if state == PAIR_STATES[4]:
            different_claims.append(ident)
        for x, y in zip(a['citations'], b['citations']):
            require(x['citation_row_sha256'] == y['citation_row_sha256'],
                    'Original comparison citation identity differs')
            state = _state(x['state'], y['state'], review.CITATION_STATES[0])
            citations[state] += 1
            if state == PAIR_STATES[4]:
                different_citations.append({'claim_sha256': ident, 'citation_row_sha256': x['citation_row_sha256']})
    return {'first_review_ordinal': i, 'second_review_ordinal': j,
            'claim_pair_state_counts': _counts(claims, PAIR_STATES),
            'citation_pair_state_counts': _counts(citations, PAIR_STATES),
            'both_declared_claim_count': claims[PAIR_STATES[3]] + claims[PAIR_STATES[4]],
            'both_declared_citation_count': citations[PAIR_STATES[3]] + citations[PAIR_STATES[4]],
            'different_declared_claim_sha256s': different_claims,
            'different_declared_citations': different_citations,
            'agreement_establishes_truth': False, 'consensus_selected': False}


def project(value, expected, sources):
    retained = _reviews(value, expected, sources)
    declarations = [declared for declared, _ in retained]
    reports = [report for _, report in retained]
    members = []
    for ordinal, (declared, report) in enumerate(retained, 1):
        members.append({'review_ordinal': ordinal, 'review_sha256': report[review.PIN],
                        'declaration_bytes_sha256': report['declaration_bytes_sha256'],
                        'declared_review_date': declared['declared_review_date'],
                        'claim_state_counts': deepcopy(report['claim_state_counts']),
                        'citation_state_counts': deepcopy(report['citation_state_counts']),
                        'claims_with_dispositions_count': report['claims_with_dispositions_count'],
                        'citations_with_dispositions_count': report['citations_with_dispositions_count'],
                        'reviewer_identity_authenticated': False})
    pairs = [_pair(declarations[i], declarations[j], i + 1, j + 1)
             for i, j in combinations(range(len(declarations)), 2)]
    rows = []
    for claim_rows in zip(*(declared['claims'] for declared in declarations)):
        first = claim_rows[0]
        states = [row['state'] for row in claim_rows]
        reviewed = [state for state in states if state != review.STATES[0]]
        citation_rows = []
        for same_citation in zip(*(row['citations'] for row in claim_rows)):
            decisions = [row['state'] for row in same_citation]
            decided = [state for state in decisions if state != review.CITATION_STATES[0]]
            citation_rows.append({'citation_row_sha256': same_citation[0]['citation_row_sha256'],
                                  'declared_states_by_review': decisions,
                                  'declared_review_count': len(decided),
                                  'different_declared_states_present': len(set(decided)) > 1,
                                  'all_reviews_have_disposition': len(decided) == len(declarations),
                                  'relevance_independently_verified': False})
        rows.append({'claim_sha256': first['claim_sha256'], 'item_id': first['item_id'],
                     'original_claim_row_sha256': first['original_claim_row_sha256'],
                     'declared_states_by_review': states,
                     'declared_review_count': len(reviewed),
                     'different_declared_states_present': len(set(reviewed)) > 1,
                     'all_reviews_have_disposition': len(reviewed) == len(declarations),
                     'citations': citation_rows, 'proposal_text_untrusted': True,
                     'consensus_selected': False, 'question_answered': False,
                     'original_gate_resolved': False, 'action_authorized': False})
    reason_members = {}
    for ordinal, declared in enumerate(declarations, 1):
        for pin in review.reasons_required(declared):
            reason_members.setdefault(pin, []).append(ordinal)
    shared_reasons = [{'reason_bytes_sha256': pin, 'review_ordinals': reason_members[pin]}
                      for pin in sorted(reason_members) if len(reason_members[pin]) > 1]
    claim_counts = Counter(row['declared_review_count'] for row in rows)
    citation_counts = Counter(citation['declared_review_count'] for row in rows for citation in row['citations'])
    require(len(rows) == value['claim_count'] and sum(citation_counts.values()) == value['citation_count'],
            'Original clarification comparison denominator differs')
    result = {'format': FORMAT, 'clarification_intake_sha256': expected,
              'packet_sha256': value['packet_sha256'], 'supplement_sha256': value['supplement_sha256'],
              'response_sha256': value['response_sha256'], 'frozen_inventory_count': value['frozen_inventory_count'],
              'original_packet_item_count': value['original_packet_item_count'],
              'supplemented_packet_item_count': value['supplemented_packet_item_count'],
              'review_count': len(declarations), 'claim_count': value['claim_count'],
              'citation_count': value['citation_count'], 'reviews': members, 'pairs': pairs, 'claims': rows,
              'claim_review_coverage_counts': [{'declared_review_count': n, 'claim_count': claim_counts[n]}
                                               for n in range(len(declarations) + 1)],
              'citation_review_coverage_counts': [{'declared_review_count': n, 'citation_count': citation_counts[n]}
                                                  for n in range(len(declarations) + 1)],
              'claims_with_different_declared_states_count': sum(row['different_declared_states_present'] for row in rows),
              'citations_with_different_declared_states_count': sum(
                  citation['different_declared_states_present'] for row in rows for citation in row['citations']),
              'shared_reason_digest_count': len(shared_reasons), 'shared_reason_digests': shared_reasons,
              'reviewer_labels_included': False, 'proposal_text_included': False, 'reason_text_included': False,
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private clarification comparison exceeds byte budget')
    return result


def validate_report(value, expected, sources, result, result_pin):
    require(matrix.pin(result_pin) and result.get(PIN) == result_pin
            and project(value, expected, sources) == result,
            'Exact retained clarification comparison differs from reproduction')
    return result
