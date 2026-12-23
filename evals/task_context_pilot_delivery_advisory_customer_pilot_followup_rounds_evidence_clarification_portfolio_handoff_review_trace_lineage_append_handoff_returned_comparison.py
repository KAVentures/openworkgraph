"""Descriptive comparison of multiple retained returned-evidence analyses.

All responses must be independently pinned against the same exact human
question context. Compare categorical assessments, exact canonical claim
identities, and quoted byte coverage. Repeated outputs are not votes,
independent corroboration, semantic agreement or a selected answer.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions as questions
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-returned-analysis-comparison.v1'
PIN = 'advisory_returned_analysis_comparison_sha256'
PAGE = 'openworkgraph.delivery-advisory-returned-analysis-comparison-page.v1'
PAGE_PIN = 'advisory_returned_analysis_comparison_page_sha256'
MAX_RESPONSES = 6
MAX_BYTES = 8 * 1024 * 1024
MAX_PAGE_BYTES = 1024 * 1024
MAX_CLAIMS = MAX_RESPONSES * questions.MAX_QUESTIONS * analysis.MAX_CLAIMS_PER_QUESTION
MAX_ROWS = MAX_CLAIMS
RELATIONS = ('all_not_assessed', 'same_assessment_category', 'mixed_assessment_categories')
FAMILIES = ('responses', 'questions', 'claims', 'exact_claim_groups',
            'exact_response_groups', 'evidence_quote_coverage')
FALSE_FIELDS = (
    'model_independence_verified', 'provider_identity_authenticated',
    'semantic_agreement_verified', 'semantic_conflict_verified',
    'majority_vote_performed', 'preferred_response_selected',
    'duplicate_response_discarded', 'independent_source_corroboration_verified',
    'claim_entailment_verified', 'source_truth_verified',
    'evidence_sufficiency_verified', 'question_answered_by_owg',
    'workflow_action_authorized', 'external_distribution_authorized',
    'execution_authorized', 'model_or_quote_text_in_report',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _counts(values, allowed):
    counts = Counter(values)
    require(set(counts) <= set(allowed), 'Unsupported exact comparison category')
    return {key: counts[key] for key in allowed}


def _union(intervals, length):
    """Union exact half-open ranges within one selected excerpt."""
    matrix.integer(length, 0, 16384)
    ordered = []
    for start, end in intervals:
        matrix.integer(start, 0, length-1)
        matrix.integer(end, start+1, length)
        ordered.append((start, end))
    merged = []
    for start, end in sorted(ordered):
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    count = sum(end-start for start, end in merged)
    require(count <= length, 'Exact union exceeds selected excerpt length')
    return merged, count


def _coverage(evidence, claims):
    """Count quote occurrences separately from distinct quoted bytes."""
    ranges = {ref: [] for ref in evidence}
    quoted_by = {ref: set() for ref in evidence}
    referenced_by = {ref: set() for ref in evidence}
    for claim in claims:
        alias = claim['response_reference']
        for ref in claim['referenced_evidence_aliases']:
            require(ref in evidence, 'Exact selected evidence reference required')
            referenced_by[ref].add(alias)
        for quote in claim['quotes']:
            ref = quote['evidence_reference']
            require(ref in evidence and ref in claim['referenced_evidence_aliases'],
                    'Exact claim-local quote reference required')
            start, end = quote['start_byte'], quote['end_byte_exclusive']
            require(quote['quote_byte_count'] == end-start,
                    'Exact quote byte membership count required')
            ranges[ref].append((start, end))
            quoted_by[ref].add(alias)
    result = []
    for ref, row in evidence.items():
        size = row['selected_excerpt_byte_count']
        merged, count = _union(ranges[ref], size)
        result.append({
            'evidence_reference': ref, 'selected_excerpt_byte_count': size,
            'referencing_response_count': len(referenced_by[ref]),
            'referencing_response_references': sorted(referenced_by[ref]),
            'quoting_response_count': len(quoted_by[ref]),
            'quoting_response_references': sorted(quoted_by[ref]),
            'quote_occurrence_count': len(ranges[ref]),
            'quoted_byte_membership_count': sum(end-start for start, end in ranges[ref]),
            'distinct_quoted_byte_count': count,
            'unquoted_selected_excerpt_byte_count': size-count,
            'distinct_quoted_byte_ranges': merged,
            'source_independence_or_relevance_verified': False,
        })
    return result


def _assessment_relation(states):
    if all(state == analysis.STATES[0] for state in states):
        return RELATIONS[0]
    return RELATIONS[1] if len(set(states)) == 1 else RELATIONS[2]


def project(value, expected, question_package_pin, index_pin, supplied):
    """Compare exact responses; supplied entries are immutable import bindings.

    Each entry is (import package pin, raw response pin, canonical response,
    canonical response pin). The source-bound operator independently
    reproduces the retained import and the original question package.
    """
    by_question, evidence = analysis._context(value, expected)
    require(matrix.pin(question_package_pin) and matrix.pin(index_pin)
            and isinstance(supplied, (tuple, list)) and 2 <= len(supplied) <= MAX_RESPONSES,
            'Two to six exact retained analyses against the same question context required')
    response_rows, claims = [], []
    raw_pins, package_pins = set(), set()
    exact_responses, exact_claims, by_item = {}, {}, {alias: [] for alias in by_question}
    for ordinal, entry in enumerate(supplied, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 4,
                'Exact import package, raw digest, canonical response and independent digest required')
        package_pin, raw_pin, response, response_pin = entry
        require(matrix.pin(package_pin) and matrix.pin(raw_pin)
                and package_pin not in package_pins and raw_pin not in raw_pins,
                'Duplicate retained import package or identical raw response refused')
        package_pins.add(package_pin)
        raw_pins.add(raw_pin)
        validation = analysis.validate(value, expected, response, response_pin)
        alias = 'B%03d' % ordinal
        exact_responses.setdefault(response_pin, []).append(alias)
        response_rows.append({
            'response_reference': alias, 'retained_import_package_sha256': package_pin,
            'raw_response_bytes_sha256': raw_pin, 'canonical_response_sha256': response_pin,
            'validation_sha256': validation[analysis.PIN],
            'question_assessment_counts': validation['question_assessment_counts'],
            'untrusted_claim_count': validation['untrusted_claim_count'],
            'exact_quote_occurrence_count': validation['exact_quote_occurrence_count'],
            'quote_byte_membership_count': validation['exact_quote_byte_membership_count'],
            'provider_identity_authenticated': False,
        })
        for row in validation['questions']:
            by_item[row['question_reference']].append({
                'response_reference': alias, 'assessment': row['assessment'],
                'exact_question_response_sha256': row['exact_question_response_sha256'],
                'untrusted_claim_count': row['untrusted_claim_count'],
                'claim_kind_counts': row['claim_kind_counts'],
            })
        for row in validation['claims']:
            ref = alias + '-' + row['claim_reference']
            claim = {
                **row, 'comparison_claim_reference': ref, 'response_reference': alias,
                'original_claim_reference': row['claim_reference'],
            }
            claims.append(claim)
            key = row['question_reference'], row['exact_untrusted_claim_sha256']
            exact_claims.setdefault(key, []).append(claim)
    require(len(claims) <= MAX_CLAIMS, 'Exact comparison claim population exceeds bound')
    groups = []
    for (question, pin), rows in exact_claims.items():
        refs = [row['comparison_claim_reference'] for row in rows]
        responses = sorted({row['response_reference'] for row in rows})
        require(len(refs) == len(set(refs)) == len(responses),
                'Exact claim identity may occur at most once per question in each response')
        groups.append({
            'question_reference': question, 'exact_untrusted_claim_sha256': pin,
            'claim_kind': rows[0]['claim_kind'], 'comparison_claim_references': refs,
            'response_references': responses, 'claim_occurrence_count': len(refs),
            'response_count': len(responses), 'repeated_across_supplied_responses': len(responses) > 1,
            'semantic_agreement_or_independence_verified': False,
        })
    question_rows = []
    for question, original in by_question.items():
        rows = by_item[question]
        require(len(rows) == len(supplied), 'Every question must account for every supplied response')
        local_claims = [row for row in claims if row['question_reference'] == question]
        local_groups = [row for row in groups if row['question_reference'] == question]
        states = [row['assessment'] for row in rows]
        local_evidence = {ref: evidence[ref] for ref in original['evidence_references']}
        coverage = _coverage(local_evidence, local_claims)
        question_rows.append({
            'question_reference': question, 'collection_reference': original['collection_reference'],
            'supplied_response_count': len(rows), 'assessment_counts': _counts(states, analysis.STATES),
            'assessment_category_relation': _assessment_relation(states),
            'exact_distinct_question_response_count': len({row['exact_question_response_sha256'] for row in rows}),
            'claim_occurrence_count': len(local_claims), 'distinct_exact_claim_count': len(local_groups),
            'repeated_exact_claim_group_count': sum(row['repeated_across_supplied_responses'] for row in local_groups),
            'claim_kind_counts': _counts((row['claim_kind'] for row in local_claims), analysis.KINDS),
            'selected_evidence_reference_count': len(local_evidence),
            'selected_excerpt_byte_count': sum(row['selected_excerpt_byte_count'] for row in coverage),
            'distinct_quoted_byte_count': sum(row['distinct_quoted_byte_count'] for row in coverage),
            'quote_occurrence_count': sum(row['quote_occurrence_count'] for row in coverage),
            'quote_byte_membership_count': sum(row['quoted_byte_membership_count'] for row in coverage),
            'response_assessments': rows, 'evidence_quote_coverage': coverage,
            'categorical_relation_is_not_semantic_agreement': True,
            'question_resolved_verified': False,
        })
    coverage = _coverage(evidence, claims)
    response_groups = [{
        'canonical_response_sha256': pin, 'response_references': refs,
        'response_occurrence_count': len(refs), 'repeated_canonical_content': len(refs) > 1,
        'independent_generation_verified': False,
    } for pin, refs in exact_responses.items()]
    result = {
        'format': FORMAT, 'question_context_sha256': expected,
        'original_question_package_sha256': question_package_pin,
        'private_analysis_index_sha256': index_pin, 'disclosure_mode': value['disclosure_mode'],
        'original_selected_collection_count': value['original_selected_collection_count'],
        'selected_human_question_count': len(by_question),
        'handoff_collection_items_without_question_count': value['handoff_collection_items_without_question_count'],
        'supplied_response_count': len(supplied),
        'distinct_canonical_response_count': len(response_groups),
        'repeated_canonical_response_group_count': sum(row['repeated_canonical_content'] for row in response_groups),
        'question_response_membership_count': len(by_question)*len(supplied),
        'assessment_category_relation_counts': _counts(
            (row['assessment_category_relation'] for row in question_rows), RELATIONS),
        'claim_occurrence_count': len(claims), 'distinct_question_local_exact_claim_count': len(groups),
        'repeated_question_local_exact_claim_group_count': sum(row['repeated_across_supplied_responses'] for row in groups),
        'claim_kind_counts': _counts((row['claim_kind'] for row in claims), analysis.KINDS),
        'selected_evidence_reference_count': len(evidence),
        'referenced_evidence_reference_count': sum(row['referencing_response_count'] > 0 for row in coverage),
        'quoted_evidence_reference_count': sum(row['quoting_response_count'] > 0 for row in coverage),
        'selected_excerpt_byte_count': sum(row['selected_excerpt_byte_count'] for row in coverage),
        'distinct_quoted_byte_count': sum(row['distinct_quoted_byte_count'] for row in coverage),
        'unquoted_selected_excerpt_byte_count': sum(row['unquoted_selected_excerpt_byte_count'] for row in coverage),
        'quote_occurrence_count': sum(row['quote_occurrence_count'] for row in coverage),
        'quote_byte_membership_count': sum(row['quoted_byte_membership_count'] for row in coverage),
        'responses': response_rows, 'questions': question_rows, 'claims': claims,
        'exact_claim_groups': groups, 'exact_response_groups': response_groups,
        'evidence_quote_coverage': coverage,
        'every_selected_question_and_response_membership_accounted_for': True,
        'canonical_duplicates_retained_as_separate_occurrences': True,
        'quote_union_is_within_selected_excerpt_not_original_artifact': True,
        'per_question_quote_coverage_may_overlap_across_questions': True,
        'separate_human_review_and_source_verification_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private returned analysis comparison exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    body = dict(report)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and report['format'] == FORMAT and all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing comparison report required')
    require(family in FAMILIES, 'Explicit comparison page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= MAX_ROWS, 'Bounded comparison page roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, 100)
    end = min(offset+limit, count)
    result = {
        'format': PAGE, 'returned_analysis_comparison_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end-offset, 'remaining_row_count': count-end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'selected_human_question_count': report['selected_human_question_count'],
        'supplied_response_count': report['supplied_response_count'],
        'claim_occurrence_count': report['claim_occurrence_count'],
        'distinct_quoted_byte_count': report['distinct_quoted_byte_count'],
        'quote_byte_membership_count': report['quote_byte_membership_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_PAGE_BYTES, 'Private comparison page exceeds byte budget')
    return result
