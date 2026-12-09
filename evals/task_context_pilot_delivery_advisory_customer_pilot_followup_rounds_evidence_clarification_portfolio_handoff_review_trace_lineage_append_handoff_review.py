"""Explicit local human disposition of untrusted external AI analysis.

No model claim becomes approved knowledge or authorization. A human
reviewer may explicitly defer, reject, request evidence, or mark a
claim as a candidate for further human follow-up. Every original claim
is preserved by exact digest and local alias; assessment omission and
zero-claim responses remain distinct from review completion.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

TEMPLATE = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-review-template.v1'
DECLARATION = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-human-review.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-review-result.v1'
PIN = 'advisory_customer_pilot_clarification_append_analysis_review_result_sha256'
STATES = ('unreviewed', 'rejected_for_followup', 'needs_more_evidence', 'candidate_for_human_followup')
GROUPS = ('job_local', 'cross_job')
MAX_CLAIMS = handoff.view.MAX_JOBS * analysis.MAX_CLAIMS_PER_JOB + analysis.MAX_CROSS_JOB_CLAIMS
MAX_BYTES = 512 * 1024
MAX_TEMPLATE_BYTES = 128 * 1024
MAX_DECLARATION_BYTES = 512 * 1024
FIELDS = ('claim_reference', 'model_claim_sha256', 'disposition', 'review_reason')
FALSE_FIELDS = (*analysis.FALSE_FIELDS, 'reviewer_identity_authenticated',
                'human_disposition_is_business_approval', 'review_reason_truth_verified',
                'reviewed_model_output_automatically_reused', 'model_claim_promoted_to_knowledge',
                'source_evidence_requested_automatically', 'model_claim_semantics_adjudicated_by_owg')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _roster(context, context_pin, response, response_pin, validated, validated_pin):
    original = analysis.validate(context, context_pin, response, response_pin)
    lineage._sealed(validated, analysis.PIN, validated_pin, analysis.FORMAT)
    require(original == validated and original[analysis.PIN] == validated_pin,
            'Exact original untrusted analysis and validation result required')
    rows = []
    for job in response['jobs']:
        for ordinal, claim in enumerate(job['claims'], 1):
            rows.append({
                'claim_reference': '%s-C%02d' % (job['job_reference'], ordinal),
                'group': GROUPS[0], 'job_reference': job['job_reference'],
                'model_claim_sha256': digest(claim), 'claim_kind': claim['kind'],
                'referenced_evidence_aliases': list(claim['references']), 'untrusted_model_text': claim['text'],
            })
    for ordinal, claim in enumerate(response['cross_job_claims'], 1):
        rows.append({
            'claim_reference': 'X-C%02d' % ordinal, 'group': GROUPS[1], 'job_reference': None,
            'model_claim_sha256': digest(claim), 'claim_kind': claim['kind'],
            'referenced_evidence_aliases': list(claim['references']), 'untrusted_model_text': claim['text'],
        })
    require(len(rows) == original['total_claim_count'] <= MAX_CLAIMS
            and len({row['claim_reference'] for row in rows}) == len(rows)
            and len({row['model_claim_sha256'] for row in rows}) == len(rows),
            'Exact original bounded unique model claim population required')
    return rows


def template(context, context_pin, response, response_pin, validated, validated_pin):
    rows = _roster(context, context_pin, response, response_pin, validated, validated_pin)
    result = {
        'format': TEMPLATE, 'handoff_sha256': context_pin,
        'untrusted_model_response_bytes_sha256': response_pin, 'analysis_validation_sha256': validated_pin,
        'original_claim_count': len(rows),
        'claims': [{'claim_reference': row['claim_reference'], 'model_claim_sha256': row['model_claim_sha256'],
                    'disposition': None, 'review_reason': None} for row in rows],
        'explicit_human_disposition_required_for_every_claim': True,
        'business_approval_granted': False, 'execution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_TEMPLATE_BYTES, 'Private blank model claim review exceeds byte budget')
    return result


def declaration(context, context_pin, response, response_pin, validated, validated_pin,
                template_pin, choices):
    blank = template(context, context_pin, response, response_pin, validated, validated_pin)
    require(matrix.pin(template_pin) and digest(blank) == template_pin,
            'Independent exact original blank model claim review template required')
    require(isinstance(choices, (list, tuple)) and len(choices) == len(blank['claims']),
            'Every original model claim requires one explicit human disposition')
    rows = []
    for original, choice in zip(blank['claims'], choices):
        require(isinstance(choice, (tuple, list)) and len(choice) == len(FIELDS),
                'Exact model claim reference, digest, disposition and nullable reason required')
        row = dict(zip(FIELDS, choice))
        require(row['claim_reference'] == original['claim_reference']
                and row['model_claim_sha256'] == original['model_claim_sha256']
                and row['disposition'] in STATES,
                'Explicit ordered original model claim disposition required')
        if row['disposition'] == STATES[0]:
            require(row['review_reason'] is None, 'Unreviewed claim must not carry a human review reason')
        else:
            analysis._text(row['review_reason'])
        rows.append(row)
    result = {
        'format': DECLARATION, 'handoff_sha256': context_pin,
        'untrusted_model_response_bytes_sha256': response_pin, 'analysis_validation_sha256': validated_pin,
        'review_template_bytes_sha256': template_pin, 'claims': rows,
        'human_disposition_is_not_business_approval': True,
        'execution_authorized': False, 'external_distribution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_DECLARATION_BYTES,
            'Private human model claim review declaration exceeds byte budget')
    return result


def validate_declaration(context, context_pin, response, response_pin, validated, validated_pin,
                         template_pin, value, value_pin):
    matrix.exact(value, ('format', 'handoff_sha256', 'untrusted_model_response_bytes_sha256',
                         'analysis_validation_sha256', 'review_template_bytes_sha256', 'claims',
                         'human_disposition_is_not_business_approval', 'execution_authorized',
                         'external_distribution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin and value['format'] == DECLARATION
            and isinstance(value['claims'], list),
            'Independent exact retained human model claim review required')
    choices = []
    for row in value['claims']:
        matrix.exact(row, FIELDS)
        choices.append(tuple(row[key] for key in FIELDS))
    rebuilt = declaration(context, context_pin, response, response_pin, validated, validated_pin,
                          template_pin, choices)
    require(rebuilt == value, 'Exact retained human model claim review declaration differs')
    return rebuilt


def project(context, context_pin, response, response_pin, validated, validated_pin,
            template_pin, value, value_pin):
    rows = _roster(context, context_pin, response, response_pin, validated, validated_pin)
    declared = validate_declaration(context, context_pin, response, response_pin, validated, validated_pin,
                                    template_pin, value, value_pin)
    counts, by_kind = Counter(), {kind: Counter() for kind in analysis.TYPES}
    by_group = {group: Counter() for group in GROUPS}
    by_job = {row['job_reference']: Counter() for row in response['jobs']}
    result_rows = []
    for original, review in zip(rows, declared['claims']):
        state = review['disposition']
        counts[state] += 1
        by_kind[original['claim_kind']][state] += 1
        by_group[original['group']][state] += 1
        if original['job_reference'] is not None:
            by_job[original['job_reference']][state] += 1
        result_rows.append({
            'claim_reference': original['claim_reference'], 'group': original['group'],
            'job_reference': original['job_reference'], 'model_claim_sha256': original['model_claim_sha256'],
            'claim_kind': original['claim_kind'], 'referenced_evidence_aliases': original['referenced_evidence_aliases'],
            'disposition': state, 'human_review_reason_supplied': review['review_reason'] is not None,
            'candidate_for_further_human_followup': state == STATES[3],
            'additional_evidence_requested_by_human': state == STATES[2],
            'semantic_correctness_verified_by_owg': False, 'execution_authorized': False,
        })
    jobs = []
    for row in response['jobs']:
        counter = by_job[row['job_reference']]
        count = len(row['claims'])
        reviewed = count - counter[STATES[0]]
        require(sum(counter.values()) == count, 'Exact reviewed job claim denominator differs')
        jobs.append({
            'job_reference': row['job_reference'], 'original_model_assessment': row['assessment'],
            'original_job_claim_count': count, 'human_disposition_supplied_claim_count': reviewed,
            'human_disposition_counts': {state: counter[state] for state in STATES},
            'all_original_job_claims_have_nonunreviewed_disposition': bool(count) and reviewed == count,
            'zero_original_claims': count == 0,
            'model_assessment_not_reinterpreted_as_human_review': True,
        })
    reviewed = len(rows) - counts[STATES[0]]
    result = {
        'format': FORMAT, 'handoff_sha256': context_pin,
        'untrusted_model_response_bytes_sha256': response_pin,
        'analysis_validation_sha256': validated_pin, 'review_template_bytes_sha256': template_pin,
        'human_review_declaration_bytes_sha256': value_pin,
        'original_prepared_job_count': validated['original_prepared_job_count'],
        'scoped_prepared_job_count': validated['scoped_prepared_job_count'],
        'omitted_prepared_job_count': validated['omitted_prepared_job_count'],
        'original_model_claim_count': len(rows), 'human_disposition_supplied_claim_count': reviewed,
        'unreviewed_claim_count': counts[STATES[0]], 'zero_original_model_claims': not rows,
        'all_original_claims_have_nonunreviewed_disposition': bool(rows) and reviewed == len(rows),
        'claim_disposition_counts': {state: counts[state] for state in STATES},
        'claim_kind_disposition_counts': {kind: {state: by_kind[kind][state] for state in STATES}
                                         for kind in analysis.TYPES},
        'claim_group_disposition_counts': {group: {state: by_group[group][state] for state in STATES}
                                          for group in GROUPS},
        'jobs': jobs, 'claims': result_rows,
        'all_original_claims_have_explicit_disposition_or_unreviewed_state': True,
        'omitted_jobs_have_no_inferred_human_disposition': True,
        'model_and_reason_text_not_included_in_review_summary': True,
        'original_model_and_review_reason_text_remain_separately_untrusted': True,
        'further_company_controlled_approval_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private human model claim review result exceeds byte budget')
    return result
