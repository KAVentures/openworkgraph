"""Explicit human dispositions of an entire same-handoff comparison.

An exact claim repeated in multiple responses is still a separate
occurrence in each response. This local review retains the full
comparison denominator and explicit human dispositions of each
occurrence, not a majority vote, automatic grouping decision or
promotion into approved knowledge.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare as compare
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

TEMPLATE = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-template.v1'
SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review.v1'
PIN = 'advisory_customer_pilot_clarification_append_comparison_review_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-page.v1'
PAGE_PIN = 'advisory_customer_pilot_clarification_append_comparison_review_page_sha256'
MAX_TEMPLATE_BYTES = 512 * 1024
MAX_SPEC_BYTES = 4 * 1024 * 1024
MAX_BYTES = 4 * 1024 * 1024
STATES = review.STATES
FIELDS = ('claim_reference', 'exact_claim_sha256', 'disposition', 'review_reason')
FALSE_FIELDS = tuple(dict.fromkeys((*compare.FALSE_FIELDS, *review.FALSE_FIELDS,
    'identical_claims_automatically_share_disposition', 'human_review_implies_semantic_agreement',
    'majority_disposition_treated_as_approval', 'response_identity_authenticated',
    'claim_text_included', 'review_reason_text_included')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(report, expected):
    lineage._sealed(report, compare.PIN, expected, compare.FORMAT)
    require(all(report.get(key) is False for key in compare.FALSE_FIELDS),
            'Exact nonauthorizing comparison report required')
    count = matrix.integer(report['response_count'], 2, compare.MAX_RESPONSES)
    responses = report['responses']
    require(isinstance(responses, list) and len(responses) == count
            and [row['response_reference'] for row in responses]
                == [compare._response_alias(i) for i in range(1, count + 1)],
            'Exact ordered retained response roster required')
    by_response = {row['response_reference']: row for row in responses}
    claims = report['claims']
    require(isinstance(claims, list) and len(claims) == report['total_claim_occurrence_count'] <= compare.MAX_CLAIMS,
            'Exact bounded full comparison claim roster required')
    aliases = set()
    for row in claims:
        require(row['response_reference'] in by_response and matrix.pin(row['exact_claim_sha256'])
                and row['claim_reference'] not in aliases and row['claim_kind'] in analysis.TYPES,
                'Exact distinct response-local claim occurrence required')
        aliases.add(row['claim_reference'])
    for alias, response in by_response.items():
        local = [row for row in claims if row['response_reference'] == alias]
        require(len(local) == response['total_claim_count'],
                'Exact complete response-local claim denominator required')
    return responses, claims


def template(report, expected, comparison_package_pin):
    _, claims = _context(report, expected)
    require(matrix.pin(comparison_package_pin), 'Independent exact original comparison package digest required')
    value = {
        'format': TEMPLATE, 'comparison_sha256': expected,
        'original_comparison_package_sha256': comparison_package_pin,
        'original_response_count': report['response_count'],
        'original_claim_occurrence_count': len(claims),
        'claims': [{'claim_reference': row['claim_reference'],
                    'exact_claim_sha256': row['exact_claim_sha256'],
                    'disposition': None, 'review_reason': None} for row in claims],
        'explicit_occurrence_disposition_required': True,
        'execution_authorized': False,
    }
    require(len(canonical(value)) <= MAX_TEMPLATE_BYTES, 'Private comparison review template exceeds byte budget')
    return value


def declaration(report, expected, comparison_package_pin, template_pin, choices):
    blank = template(report, expected, comparison_package_pin)
    require(matrix.pin(template_pin) and digest(blank) == template_pin,
            'Independent exact blank comparison review template required')
    require(isinstance(choices, (tuple, list)) and len(choices) == len(blank['claims']),
            'Every model claim occurrence requires explicit human disposition')
    rows = []
    for original, choice in zip(blank['claims'], choices):
        require(isinstance(choice, (tuple, list)) and len(choice) == len(FIELDS),
                'Exact claim occurrence alias, digest, disposition and nullable reason required')
        row = dict(zip(FIELDS, choice))
        require(row['claim_reference'] == original['claim_reference']
                and row['exact_claim_sha256'] == original['exact_claim_sha256']
                and row['disposition'] in STATES,
                'Explicit ordered exact model claim occurrence disposition required')
        if row['disposition'] == STATES[0]:
            require(row['review_reason'] is None, 'Unreviewed occurrence must not carry a reason')
        else:
            analysis._text(row['review_reason'])
        rows.append(row)
    result = {
        'format': SPEC, 'comparison_sha256': expected,
        'original_comparison_package_sha256': comparison_package_pin,
        'review_template_bytes_sha256': template_pin, 'claims': rows,
        'human_disposition_is_not_business_approval': True,
        'execution_authorized': False, 'external_distribution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_SPEC_BYTES, 'Private comparison review declaration exceeds byte budget')
    return result


def validate_declaration(report, expected, comparison_package_pin, template_pin, value, value_pin):
    matrix.exact(value, ('format', 'comparison_sha256', 'original_comparison_package_sha256',
                         'review_template_bytes_sha256', 'claims', 'human_disposition_is_not_business_approval',
                         'execution_authorized', 'external_distribution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin
            and value['format'] == SPEC and isinstance(value['claims'], list),
            'Independent exact retained comparison review declaration required')
    choices = []
    for row in value['claims']:
        matrix.exact(row, FIELDS)
        choices.append(tuple(row[key] for key in FIELDS))
    require(declaration(report, expected, comparison_package_pin, template_pin, choices) == value,
            'Retained comparison review differs from exact explicit declaration')
    return value


def _summary(rows):
    counts = Counter(row['disposition'] for row in rows)
    return {
        'original_claim_occurrence_count': len(rows),
        'human_disposition_supplied_occurrence_count': len(rows) - counts[STATES[0]],
        'unreviewed_occurrence_count': counts[STATES[0]],
        'disposition_counts': {state: counts[state] for state in STATES},
        'zero_original_claim_occurrences': not rows,
        'all_occurrences_have_nonunreviewed_disposition': bool(rows) and not counts[STATES[0]],
    }


def _groups(groups, by_alias):
    results = []
    for group in groups:
        aliases = group['claim_references']
        require(isinstance(aliases, list) and len(aliases) == len(set(aliases))
                and len(aliases) == group['claim_occurrence_count']
                and all(alias in by_alias for alias in aliases),
                'Exact comparison claim group roster required')
        rows = [by_alias[alias] for alias in aliases]
        counts = _summary(rows)
        dispositions = {row['disposition'] for row in rows}
        if len(dispositions) == 1:
            relation = 'all_occurrences_same_disposition'
        else:
            relation = 'different_explicit_occurrence_dispositions'
        results.append({
            'original_group_sha256': digest(group),
            'claim_references': aliases,
            'distinct_response_count': len({row['response_reference'] for row in rows}),
            **counts, 'disposition_relation': relation,
            'semantic_agreement_or_contradiction_determined': False,
            'group_does_not_transfer_dispositions': True,
        })
    return results


def project(report, expected, comparison_package_pin, template_pin, value, value_pin):
    responses, claims = _context(report, expected)
    declared = validate_declaration(report, expected, comparison_package_pin, template_pin, value, value_pin)
    rows = []
    for claim, human in zip(claims, declared['claims']):
        rows.append({
            'claim_reference': claim['claim_reference'],
            'response_reference': claim['response_reference'],
            'group': claim['group'], 'job_reference': claim['job_reference'],
            'claim_kind': claim['claim_kind'], 'exact_claim_sha256': claim['exact_claim_sha256'],
            'reference_aliases': list(claim['reference_aliases']),
            'disposition': human['disposition'],
            'human_reason_supplied': human['review_reason'] is not None,
            'semantic_correctness_verified_by_owg': False, 'execution_authorized': False,
        })
    by_alias = {row['claim_reference']: row for row in rows}
    response_rows = []
    for response in responses:
        alias = response['response_reference']
        local = [row for row in rows if row['response_reference'] == alias]
        response_rows.append({
            'response_reference': alias,
            'original_analysis_import_package_sha256': response['original_analysis_import_package_sha256'],
            'original_job_assessment_counts': response['job_assessment_counts'],
            **_summary(local),
        })
    job_rows = []
    for job in report['jobs']:
        alias = job['job_reference']
        local = [row for row in rows if row['job_reference'] == alias]
        require(len(local) == job['claim_occurrence_count'], 'Exact comparison job claim denominator required')
        job_rows.append({'job_reference': alias, 'original_assessment_relation': job['assessment_relation'],
                         **_summary(local)})
    result = {
        'format': FORMAT, 'comparison_sha256': expected,
        'original_comparison_package_sha256': comparison_package_pin,
        'review_template_bytes_sha256': template_pin,
        'human_review_declaration_bytes_sha256': value_pin,
        'original_response_count': len(responses),
        'original_prepared_job_count': report['original_prepared_job_count'],
        'scoped_prepared_job_count': report['scoped_prepared_job_count'],
        'omitted_prepared_job_count': report['omitted_prepared_job_count'],
        **_summary(rows),
        'claim_kind_disposition_counts': {
            kind: _summary([row for row in rows if row['claim_kind'] == kind])['disposition_counts']
            for kind in analysis.TYPES},
        'cross_job': _summary([row for row in rows if row['group'] == 'cross_job']),
        'responses': response_rows, 'jobs': job_rows, 'claims': rows,
        'exact_claim_group_dispositions': _groups(report['exact_claim_groups'], by_alias),
        'reference_pattern_group_dispositions': _groups(report['reference_pattern_groups'], by_alias),
        'every_occurrence_explicitly_accounted_for': True,
        'zero_claim_responses_not_counted_as_review_completed': True,
        'unreviewed_occurrences_not_inferred_as_reviewed': True,
        'original_model_text_and_review_reasons_remain_separately_private': True,
        'human_review_does_not_establish_business_approval': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private comparison review report exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    lineage._sealed(report, PIN, expected, FORMAT)
    require(all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing comparison review required')
    require(family in ('responses', 'jobs', 'claims', 'exact_claim_group_dispositions',
                       'reference_pattern_group_dispositions'), 'Explicit comparison review page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= compare.MAX_CLAIMS,
            'Bounded comparison review page roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, count)
    result = {
        'format': PAGE_FORMAT, 'comparison_review_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end - offset, 'remaining_row_count': count - end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'original_response_count': report['original_response_count'],
        'original_claim_occurrence_count': report['original_claim_occurrence_count'],
        'human_disposition_supplied_occurrence_count': report['human_disposition_supplied_occurrence_count'],
        'unreviewed_occurrence_count': report['unreviewed_occurrence_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private comparison review page exceeds byte budget')
    return result
