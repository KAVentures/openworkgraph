"""Explicit human-selected follow-up evidence worklist for external AI.

A reviewed model claim is not approved knowledge. Only exact occurrences
with human disposition needs_more_evidence or candidate_for_human_followup
are eligible, and only explicitly selected occurrences are included.
Original model text and private review reasons are never transferred.
Optional new human-authored request text requires a separate explicit
scope; no automatic request, source action, or provider invocation occurs.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare as compare
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SCOPE = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-followup-worklist-scope.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-followup-worklist.v1'
PIN = 'advisory_customer_pilot_clarification_append_followup_worklist_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-followup-worklist-page.v1'
PAGE_PIN = 'advisory_customer_pilot_clarification_append_followup_worklist_page_sha256'
MODES = ('references_only', 'explicit_human_requests')
ELIGIBLE = review.STATES[2:]
MAX_SCOPE_BYTES = 512 * 1024
MAX_BYTES = 1024 * 1024
MAX_SELECTED = 100
FALSE_FIELDS = tuple(dict.fromkeys((*review.FALSE_FIELDS,
    'original_model_text_transferred', 'original_review_reason_transferred',
    'followup_requests_automatically_executed', 'source_systems_contacted',
    'new_source_evidence_obtained', 'external_ai_invoked', 'followup_completed',
    'human_disposition_is_business_approval', 'omitted_claims_resolved',
    'followup_priority_inferred', 'selected_claims_semantically_verified')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(context, context_pin, comparison, comparison_pin, summary, summary_pin):
    _, owners = analysis._context(context, context_pin)
    lineage._sealed(comparison, compare.PIN, comparison_pin, compare.FORMAT)
    lineage._sealed(summary, review.PIN, summary_pin, review.FORMAT)
    require(all(comparison.get(key) is False for key in compare.FALSE_FIELDS)
            and all(summary.get(key) is False for key in review.FALSE_FIELDS)
            and comparison['handoff_sha256'] == context_pin
            and summary['comparison_sha256'] == comparison_pin
            and summary['original_response_count'] == comparison['response_count']
            and summary['original_claim_occurrence_count'] == comparison['total_claim_occurrence_count']
            and summary['original_prepared_job_count'] == context['original']['prepared_job_count']
            and summary['scoped_prepared_job_count'] == context['selected']['prepared_job_count']
            and summary['omitted_prepared_job_count'] == context['omitted']['prepared_job_count'],
            'Exact nonauthorizing original handoff, comparison and reviewed population required')
    source = comparison['claims']
    rows = summary['claims']
    require(isinstance(source, list) and isinstance(rows, list)
            and len(source) == len(rows) == summary['original_claim_occurrence_count'] <= compare.MAX_CLAIMS,
            'Exact complete original reviewed occurrence denominator required')
    by_alias = {}
    counts = Counter()
    fields = ('claim_reference', 'response_reference', 'group', 'job_reference', 'claim_kind',
              'exact_claim_sha256', 'reference_aliases')
    for original, row in zip(source, rows):
        require(all(row[key] == original[key] for key in fields)
                and row['claim_reference'] not in by_alias
                and row['disposition'] in review.STATES
                and isinstance(row['reference_aliases'], list)
                and all(alias in owners for alias in row['reference_aliases'])
                and row['human_reason_supplied'] is (row['disposition'] != review.STATES[0])
                and row['execution_authorized'] is False,
                'Exact reviewed occurrence identity, disposition or evidence aliases differ')
        by_alias[row['claim_reference']] = row
        counts[row['disposition']] += 1
    require(summary['disposition_counts'] == {state: counts[state] for state in review.STATES}
            and summary['human_disposition_supplied_occurrence_count'] == len(rows) - counts[review.STATES[0]]
            and summary['unreviewed_occurrence_count'] == counts[review.STATES[0]],
            'Exact retained human disposition denominator differs')
    return by_alias, owners


def scope(context, context_pin, comparison, comparison_pin, summary, summary_pin, review_package_pin,
          mode, choices):
    by_alias, _ = _context(context, context_pin, comparison, comparison_pin, summary, summary_pin)
    require(matrix.pin(review_package_pin) and mode in MODES
            and isinstance(choices, (list, tuple)) and 1 <= len(choices) <= MAX_SELECTED,
            'Explicit bounded selected follow-up occurrence scope required')
    rows, seen = [], set()
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == 2,
                'Exact occurrence alias and nullable new human request required')
        alias, request = choice
        require(type(alias) is str and alias in by_alias and alias not in seen
                and by_alias[alias]['disposition'] in ELIGIBLE,
                'Only explicitly selected evidence-needed or follow-up candidate occurrences are eligible')
        seen.add(alias)
        if mode == MODES[0]:
            require(request is None, 'References-only scope cannot include human request text')
        else:
            analysis._text(request)
        rows.append({
            'claim_reference': alias, 'reviewed_claim_row_sha256': digest(by_alias[alias]),
            'human_followup_request': request,
        })
    require([row['claim_reference'] for row in rows] == [alias for alias in by_alias if alias in seen],
            'Selected follow-up occurrences must retain original comparison order')
    result = {
        'format': SCOPE, 'handoff_sha256': context_pin, 'comparison_sha256': comparison_pin,
        'comparison_review_sha256': summary_pin, 'original_review_package_sha256': review_package_pin,
        'disclosure_mode': mode, 'claims': rows,
        'scope_is_not_distribution_permission': True, 'execution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_SCOPE_BYTES, 'Private follow-up scope exceeds byte budget')
    return result


def validate_scope(context, context_pin, comparison, comparison_pin, summary, summary_pin,
                   review_package_pin, value, value_pin):
    matrix.exact(value, ('format', 'handoff_sha256', 'comparison_sha256', 'comparison_review_sha256',
                         'original_review_package_sha256', 'disclosure_mode', 'claims',
                         'scope_is_not_distribution_permission', 'execution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin and value['format'] == SCOPE
            and isinstance(value['claims'], list), 'Independent exact retained follow-up scope required')
    choices = []
    for row in value['claims']:
        matrix.exact(row, ('claim_reference', 'reviewed_claim_row_sha256', 'human_followup_request'))
        choices.append((row['claim_reference'], row['human_followup_request']))
    require(scope(context, context_pin, comparison, comparison_pin, summary, summary_pin,
                  review_package_pin, value['disclosure_mode'], choices) == value,
            'Exact retained follow-up scope differs from reviewed occurrence population')
    return value


def _denominator(rows):
    states = Counter(row['disposition'] for row in rows)
    return {
        'claim_occurrence_count': len(rows),
        'eligible_followup_occurrence_count': sum(states[state] for state in ELIGIBLE),
        'disposition_counts': {state: states[state] for state in review.STATES},
        'distinct_response_count': len({row['response_reference'] for row in rows}),
        'distinct_exact_claim_count': len({row['exact_claim_sha256'] for row in rows}),
    }


def _reference(context, alias):
    """Project only a cited alias; never expand a job into unselected alternatives."""
    if alias == 'S':
        return {
            'reference': 'S', 'kind': 'aggregate_summary',
            'original': context['original'], 'selected': context['selected'], 'omitted': context['omitted'],
            'verification_level': context['verification_level'],
        }
    for job in context['jobs']:
        if job['reference'] == alias:
            # Even in occurrence-detail mode, job-level drilldown must not
            # reveal occurrence identities not selected through exact refs.
            visible = {key: value for key, value in job.items()
                       if key not in ('occurrences', 'selected_occurrence_reference')}
            return {'reference': alias, 'kind': 'job_summary', 'retained': visible}
        for occurrence in job.get('occurrences', []):
            if occurrence['reference'] == alias:
                return {'reference': alias, 'kind': 'occurrence_detail', 'retained': dict(occurrence)}
    raise ValueError('Selected original evidence alias is absent')


def project(context, context_pin, comparison, comparison_pin, summary, summary_pin,
            review_package_pin, spec, spec_pin):
    by_alias, owners = _context(context, context_pin, comparison, comparison_pin, summary, summary_pin)
    validate_scope(context, context_pin, comparison, comparison_pin, summary, summary_pin,
                   review_package_pin, spec, spec_pin)
    selected_aliases = {row['claim_reference'] for row in spec['claims']}
    selected, omitted = [], []
    for alias, row in by_alias.items():
        (selected if alias in selected_aliases else omitted).append(row)
    require(len(selected) == len(spec['claims']) and len(selected) + len(omitted) == len(by_alias),
            'Exact selected and omitted reviewed occurrence denominator differs')
    records = []
    selected_refs = set()
    for row, chosen in zip(selected, spec['claims']):
        require(row['claim_reference'] == chosen['claim_reference'],
                'Exact selected follow-up occurrence order differs')
        refs = row['reference_aliases']
        selected_refs.update(refs)
        record = {
            'followup_reference': 'F%03d' % (len(records) + 1),
            'original_claim_reference': row['claim_reference'], 'response_reference': row['response_reference'],
            'claim_kind': row['claim_kind'], 'original_group': row['group'],
            'original_job_reference': row['job_reference'],
            'human_disposition': row['disposition'], 'referenced_evidence_aliases': list(refs),
            'further_evidence_needed': row['disposition'] == ELIGIBLE[0],
            'candidate_for_human_followup': row['disposition'] == ELIGIBLE[1],
            'human_followup_request': chosen['human_followup_request'],
            'original_model_text_not_included': True, 'original_private_reason_not_included': True,
            'business_approval_granted': False, 'execution_authorized': False,
        }
        records.append(record)
    reference_roster = [alias for alias in owners if alias in selected_refs]
    require(set(reference_roster) == selected_refs, 'Exact selected evidence reference roster differs')
    evidence = [_reference(context, alias) for alias in reference_roster]
    result = {
        'format': FORMAT, 'handoff_sha256': context_pin, 'comparison_sha256': comparison_pin,
        'comparison_review_sha256': summary_pin, 'original_review_package_sha256': review_package_pin,
        'scope_bytes_sha256': spec_pin, 'disclosure_mode': spec['disclosure_mode'],
        'verification_level': 'retained_artifact_integrity_only',
        'original': _denominator(list(by_alias.values())), 'selected': _denominator(selected),
        'omitted': _denominator(omitted),
        'original_prepared_job_count': summary['original_prepared_job_count'],
        'previously_scoped_prepared_job_count': summary['scoped_prepared_job_count'],
        'previously_omitted_prepared_job_count': summary['omitted_prepared_job_count'],
        'original_evidence_reference_count': len(owners),
        'selected_evidence_reference_count': len(reference_roster),
        'omitted_evidence_reference_count': len(owners) - len(reference_roster),
        'reference_roster': reference_roster, 'evidence': evidence, 'followup_items': records,
        'human_followup_request_text_included': spec['disclosure_mode'] == MODES[1],
        'no_original_model_or_review_reason_text_transferred': True,
        'selected_followup_occurrences_not_prioritized_automatically': True,
        'omitted_occurrence_details_not_included': True,
        'only_cited_evidence_alias_details_included': True,
        'scope_is_not_distribution_permission': True,
        'separate_human_review_and_source_verification_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private compact follow-up worklist exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    lineage._sealed(report, PIN, expected, FORMAT)
    require(all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing follow-up worklist required')
    require(family in ('followup_items', 'evidence'), 'Explicit follow-up page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= max(MAX_SELECTED, handoff.MAX_REFERENCES),
            'Bounded retained follow-up page roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, count)
    value = {
        'format': PAGE_FORMAT, 'followup_worklist_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end - offset, 'remaining_row_count': count - end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'original_claim_occurrence_count': report['original']['claim_occurrence_count'],
        'selected_claim_occurrence_count': report['selected']['claim_occurrence_count'],
        'omitted_claim_occurrence_count': report['omitted']['claim_occurrence_count'],
        'selected_evidence_reference_count': report['selected_evidence_reference_count'],
        'scope_is_not_distribution_permission': True, **dict.fromkeys(FALSE_FIELDS, False),
    }
    value[PAGE_PIN] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private follow-up page exceeds byte budget')
    return value
