"""Compare exact, independently retained responses to one scoped AI handoff.

Only observable structural differences are counted. Equal claim bytes do
not establish independent corroboration, and unequal claim bytes are not
automatically a contradiction. No model or reviewer identity is inferred.
Original response texts remain private and are never copied to the report.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-comparison.v1'
PIN = 'advisory_customer_pilot_clarification_append_analysis_comparison_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-comparison-page.v1'
PAGE_PIN = 'advisory_customer_pilot_clarification_append_analysis_comparison_page_sha256'
MAX_RESPONSES = 8
MAX_BYTES = 2 * 1024 * 1024
MAX_CLAIMS = MAX_RESPONSES * (handoff.view.MAX_JOBS * analysis.MAX_CLAIMS_PER_JOB + analysis.MAX_CROSS_JOB_CLAIMS)
ASSESSMENT_RELATIONS = ('all_not_assessed', 'all_insufficient_evidence', 'all_analysis_provided',
                        'different_explicit_assessments')
FALSE_FIELDS = (*analysis.FALSE_FIELDS, 'response_authors_authenticated',
                'responses_independently_generated_verified', 'exact_claim_match_is_corroboration',
                'different_claim_text_is_contradiction', 'semantic_agreement_verified',
                'semantic_disagreement_verified', 'automated_consensus_performed',
                'provider_quality_ranked', 'majority_vote_performed', 'model_text_included',
                'cross_response_claims_automatically_merged')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _counts(counter, keys):
    return {key: counter[key] for key in keys}


def _response_alias(ordinal):
    return 'R%02d' % matrix.integer(ordinal, 1, MAX_RESPONSES)


def _relation(states):
    unique = set(states)
    if len(unique) == 1:
        return ASSESSMENT_RELATIONS[analysis.STATES.index(states[0])]
    return ASSESSMENT_RELATIONS[3]


def _claim_rows(response, response_alias):
    for job in response['jobs']:
        for ordinal, claim in enumerate(job['claims'], 1):
            yield {
                'response_reference': response_alias,
                'claim_reference': '%s-%s-C%02d' % (response_alias, job['job_reference'], ordinal),
                'group': 'job_local', 'job_reference': job['job_reference'],
                'claim_kind': claim['kind'], 'exact_claim_sha256': digest(claim),
                'exact_text_sha256': digest(claim['text']),
                'reference_aliases': list(claim['references']),
                'reference_aliases_sorted': sorted(claim['references']),
            }
    for ordinal, claim in enumerate(response['cross_job_claims'], 1):
        yield {
            'response_reference': response_alias,
            'claim_reference': '%s-X-C%02d' % (response_alias, ordinal),
            'group': 'cross_job', 'job_reference': None,
            'claim_kind': claim['kind'], 'exact_claim_sha256': digest(claim),
            'exact_text_sha256': digest(claim['text']),
            'reference_aliases': list(claim['references']),
            'reference_aliases_sorted': sorted(claim['references']),
        }


def _bucket(rows, key, *, multiple_responses_only=False):
    grouped = {}
    for row in rows:
        identity = key(row)
        grouped.setdefault(identity, []).append(row)
    result = []
    for identity, local in grouped.items():
        responses = sorted({row['response_reference'] for row in local})
        if multiple_responses_only and len(responses) < 2:
            continue
        result.append((identity, local, responses))
    return result


def _exact_groups(claims):
    # The whole canonical claim includes ordered references. The digest
    # is exact byte identity, not a normalization of natural language.
    return [{
        'exact_claim_sha256': key,
        'claim_occurrence_count': len(rows),
        'distinct_response_count': len(responses),
        'response_references': responses,
        'claim_references': [row['claim_reference'] for row in rows],
        'semantic_corroboration_verified': False,
    } for key, rows, responses in _bucket(
        claims, lambda row: row['exact_claim_sha256'], multiple_responses_only=True)]


def _reference_groups(claims):
    # Group only by claim category and unordered reference roster.
    # This permits comparison of evidence usage without deciding whether
    # the propositions expressed in the model text are compatible.
    groups = []
    for key, rows, responses in _bucket(
            claims, lambda row: (row['group'], row['job_reference'], row['claim_kind'],
                                 tuple(row['reference_aliases_sorted'])),
            multiple_responses_only=True):
        group, job, kind, refs = key
        groups.append({
            'group': group, 'job_reference': job, 'claim_kind': kind,
            'reference_aliases': list(refs), 'response_references': responses,
            'distinct_response_count': len(responses), 'claim_occurrence_count': len(rows),
            'distinct_exact_claim_count': len({row['exact_claim_sha256'] for row in rows}),
            'distinct_exact_text_count': len({row['exact_text_sha256'] for row in rows}),
            'claim_references': [row['claim_reference'] for row in rows],
            'semantic_agreement_or_contradiction_determined': False,
        })
    return groups


def _per_job(context, responses, claims):
    rows = []
    for ordinal, job in enumerate(context['jobs']):
        alias = job['reference']
        states = [response['jobs'][ordinal]['assessment'] for _, response in responses]
        local = [row for row in claims if row['job_reference'] == alias]
        exact = Counter(row['exact_claim_sha256'] for row in local)
        kinds = Counter(row['claim_kind'] for row in local)
        refs = {ref for row in local for ref in row['reference_aliases']}
        rows.append({
            'job_reference': alias,
            'assessment_relation': _relation(states),
            'assessment_counts': _counts(Counter(states), analysis.STATES),
            'response_assessments': [{
                'response_reference': ref,
                'assessment': response['jobs'][ordinal]['assessment'],
                'claim_count': len(response['jobs'][ordinal]['claims']),
            } for ref, response in responses],
            'claim_occurrence_count': len(local),
            'distinct_exact_claim_count': len(exact),
            'repeated_exact_claim_count': sum(count > 1 for count in exact.values()),
            'claim_kind_counts': _counts(kinds, analysis.TYPES),
            'referenced_distinct_alias_count': len(refs),
            'all_responses_explicitly_account_for_job': True,
            'assessment_relation_is_structural_only': True,
        })
    return rows


def project(context, context_pin, handoff_package_pin, entries):
    """Compare explicit tuples of (response, response pin, validation, validation pin, import receipt pin).

    Each response must be independently retained and reproduced by the
    caller. This pure projection also revalidates the full response
    against the exact handoff. Duplicate exact responses are refused;
    distinct bytes do not establish independently authored responses.
    """
    _, owners = analysis._context(context, context_pin)
    require(matrix.pin(handoff_package_pin)
            and isinstance(entries, (list, tuple)) and 2 <= len(entries) <= MAX_RESPONSES,
            'Exact handoff package and bounded explicit response roster required')
    seen_responses, seen_receipts = set(), set()
    responses, metadata, claims = [], [], []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 5,
                'Exact independently retained response and validation binding required')
        response, response_pin, validated, validated_pin, receipt_pin = entry
        require(matrix.pin(response_pin) and response_pin not in seen_responses
                and matrix.pin(receipt_pin) and receipt_pin not in seen_receipts,
                'Repeated exact response or import receipt cannot count twice')
        seen_responses.add(response_pin)
        seen_receipts.add(receipt_pin)
        original = analysis.validate(context, context_pin, response, response_pin)
        lineage._sealed(validated, analysis.PIN, validated_pin, analysis.FORMAT)
        require(original == validated, 'Exact independently retained analysis validation differs')
        alias = _response_alias(ordinal)
        local = list(_claim_rows(response, alias))
        require(len(local) == validated['total_claim_count'], 'Exact model claim denominator differs')
        responses.append((alias, response))
        claims.extend(local)
        metadata.append({
            'response_reference': alias, 'untrusted_model_response_bytes_sha256': response_pin,
            'analysis_validation_sha256': validated_pin, 'original_analysis_import_package_sha256': receipt_pin,
            'scoped_prepared_job_count': validated['scoped_prepared_job_count'],
            'job_assessment_counts': validated['job_assessment_counts'],
            'job_local_claim_count': validated['job_local_claim_count'],
            'cross_job_claim_count': validated['cross_job_claim_count'],
            'total_claim_count': validated['total_claim_count'],
            'claim_kind_counts': validated['claim_kind_counts'],
            'referenced_distinct_alias_count': validated['referenced_distinct_alias_count'],
        })
    require(len(claims) <= MAX_CLAIMS
            and len({row['claim_reference'] for row in claims}) == len(claims),
            'Exact bounded local response claim roster required')
    jobs = _per_job(context, responses, claims)
    relation_counts = Counter(row['assessment_relation'] for row in jobs)
    exact_groups = _exact_groups(claims)
    reference_groups = _reference_groups(claims)
    per_reference = []
    for ref in owners:
        used = [row for row in claims if ref in row['reference_aliases']]
        per_reference.append({
            'evidence_reference': ref, 'owning_job_reference': owners[ref],
            'claim_reference_occurrence_count': len(used),
            'distinct_response_count': len({row['response_reference'] for row in used}),
            'response_references': sorted({row['response_reference'] for row in used}),
        })
    kinds = Counter(row['claim_kind'] for row in claims)
    result = {
        'format': FORMAT, 'handoff_sha256': context_pin, 'original_handoff_package_sha256': handoff_package_pin,
        'analysis_task': context['analysis_task'], 'detail_mode': context['detail_mode'],
        'original_prepared_job_count': context['original']['prepared_job_count'],
        'scoped_prepared_job_count': len(jobs),
        'omitted_prepared_job_count': context['omitted']['prepared_job_count'],
        'response_count': len(responses), 'response_job_assessment_count': len(jobs) * len(responses),
        'job_assessment_relation_counts': _counts(relation_counts, ASSESSMENT_RELATIONS),
        'total_claim_occurrence_count': len(claims),
        'distinct_exact_claim_count': len({row['exact_claim_sha256'] for row in claims}),
        'job_local_claim_occurrence_count': sum(row['group'] == 'job_local' for row in claims),
        'cross_job_claim_occurrence_count': sum(row['group'] == 'cross_job' for row in claims),
        'claim_kind_counts': _counts(kinds, analysis.TYPES),
        'exact_claim_multi_response_group_count': len(exact_groups),
        'reference_pattern_multi_response_group_count': len(reference_groups),
        'available_reference_count': len(owners),
        'used_reference_count': sum(row['distinct_response_count'] > 0 for row in per_reference),
        'responses': metadata, 'jobs': jobs,
        # Keep exact text digests private even in this local report: they
        # are needed only to count differences within reference patterns.
        'claims': [{key: value for key, value in row.items()
                    if key not in ('exact_text_sha256', 'reference_aliases_sorted')} for row in claims],
        'exact_claim_groups': exact_groups, 'reference_pattern_groups': reference_groups,
        'evidence_reference_usage': per_reference,
        'response_order_is_declared_not_chronology': True,
        'distinct_response_bytes_do_not_establish_independence': True,
        'all_scoped_job_assessments_explicitly_compared': True,
        'omitted_jobs_have_no_inferred_assessment': True,
        'exact_claim_grouping_is_byte_identity_only': True,
        'reference_pattern_grouping_is_structural_only': True,
        'human_review_required_before_use': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private response comparison exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    lineage._sealed(report, PIN, expected, FORMAT)
    require(all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing comparison required')
    families = ('responses', 'jobs', 'claims', 'exact_claim_groups', 'reference_pattern_groups',
                'evidence_reference_usage')
    require(family in families, 'Explicit comparison page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= MAX_CLAIMS + handoff.MAX_REFERENCES,
            'Bounded retained comparison page roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, count)
    value = {
        'format': PAGE_FORMAT, 'comparison_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end - offset, 'remaining_row_count': count - end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'response_count': report['response_count'],
        'scoped_prepared_job_count': report['scoped_prepared_job_count'],
        'omitted_prepared_job_count': report['omitted_prepared_job_count'],
        'total_claim_occurrence_count': report['total_claim_occurrence_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    value[PAGE_PIN] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private response comparison page exceeds byte budget')
    return value
