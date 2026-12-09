"""Strict import of an external AI's explicitly untrusted handoff analysis.

No provider is invoked and no model-authored text is executed, promoted
to approved company knowledge, or treated as factual merely because a
reference is structurally valid. The local operator independently
reproduces the exact scoped handoff before accepting any response.
"""
from collections import Counter
import unicodedata

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-handoff-analysis.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-handoff-analysis-validation.v1'
PIN = 'advisory_customer_pilot_clarification_append_handoff_analysis_validation_sha256'
STATES = ('not_assessed', 'insufficient_evidence', 'analysis_provided')
TYPES = ('retained_artifact_observation', 'hypothesis', 'evidence_question', 'review_proposal')
MAX_CLAIMS_PER_JOB = 6
MAX_CROSS_JOB_CLAIMS = 8
MAX_REFERENCES_PER_CLAIM = 12
MAX_TEXT_CHARS = 1000
MAX_TEXT_BYTES = 4000
MAX_RESPONSE_BYTES = 256 * 1024
MAX_BYTES = 512 * 1024
CLAIM_FIELDS = ('kind', 'text', 'references')
FALSE_FIELDS = (*handoff.FALSE_FIELDS, 'model_identity_authenticated', 'human_review_completed',
                'semantic_claim_correctness_verified', 'claim_reference_relevance_verified',
                'model_output_is_approved_knowledge', 'model_output_executed',
                'automatic_business_recommendation_performed', 'model_response_forwarded',
                'model_output_safe_to_execute', 'model_output_authorizes_action')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(value, expected):
    lineage._sealed(value, handoff.PIN, expected, handoff.FORMAT)
    require(all(value.get(key) is False for key in handoff.FALSE_FIELDS)
            and value['verification_level'] == 'retained_artifact_integrity_only'
            and value['reference_aliases_local_to_this_handoff'] is True
            and value['detail_mode'] in handoff.MODES
            and value['analysis_task'] in handoff.TASKS,
            'Exact nonauthorizing retained external AI handoff required')
    rows = value['jobs']
    require(isinstance(rows, list) and 1 <= len(rows) <= handoff.view.MAX_JOBS
            and len(rows) == value['selected']['prepared_job_count'],
            'Exact scoped job roster required')
    roster, by_job, owners = ['S'], {}, {'S': None}
    for row in rows:
        number = matrix.integer(row['job_ordinal'], 1, handoff.view.MAX_JOBS)
        alias = handoff._job_alias(number)
        require(row['reference'] == alias and alias not in owners,
                'Distinct exact scoped local job reference required')
        local = [alias]
        owners[alias] = alias
        if value['detail_mode'] == handoff.MODES[1]:
            occurrences = row['occurrences']
            require(isinstance(occurrences, list) and len(occurrences) == row['trace_occurrence_count']
                    and len(occurrences) <= lineage.MAX_PACKAGES,
                    'Complete scoped occurrence reference roster required')
            for ordinal, occurrence in enumerate(occurrences, 1):
                ref = handoff._occurrence_alias(number, ordinal)
                require(occurrence['reference'] == ref and occurrence['job_reference'] == alias
                        and ref not in owners, 'Exact scoped local occurrence reference required')
                local.append(ref)
                owners[ref] = alias
        else:
            require('occurrences' not in row and 'selected_occurrence_reference' not in row,
                    'Summary-only scope cannot include occurrence references')
        by_job[alias] = tuple(local)
        roster.extend(local)
    require(list(by_job) == sorted(by_job)
            and value['reference_roster'] == roster
            and len(roster) <= handoff.MAX_REFERENCES
            and len(set(roster)) == len(roster)
            and value['summary_reference'] == 'S',
            'Exact complete local reference roster required')
    return by_job, owners


def _text(value):
    require(type(value) is str and 1 <= len(value) <= MAX_TEXT_CHARS
            and value == value.strip() and len(value.encode('utf-8')) <= MAX_TEXT_BYTES
            and all(char.isprintable() and unicodedata.category(char) not in ('Cf', 'Cs')
                    for char in value),
            'Bounded single-line untrusted model text required')
    return value


def _claim(value, owners, allowed_job=None):
    matrix.exact(value, CLAIM_FIELDS)
    kind = value['kind']
    require(kind in TYPES, 'Explicit external analysis claim classification required')
    _text(value['text'])
    refs = value['references']
    require(isinstance(refs, list) and 1 <= len(refs) <= MAX_REFERENCES_PER_CLAIM
            and all(type(ref) is str and ref in owners for ref in refs)
            and len(refs) == len(set(refs)),
            'Distinct exact in-scope handoff references required')
    jobs = {owners[ref] for ref in refs if owners[ref] is not None}
    if allowed_job is None:
        require(len(jobs) >= 2, 'Cross-job analysis must reference at least two distinct scoped jobs')
    else:
        require(jobs == {allowed_job}, 'Job-local analysis must reference its own scoped job only')
    return kind, refs


def blank(context, context_pin):
    """Provide an explicitly unresolved external analysis worksheet.

    This is a structure illustration, not a valid completed response.
    No model assessment, business interpretation, or preferred answer
    is supplied. Every scoped job starts with null assessment.
    """
    by_job, _ = _context(context, context_pin)
    return {
        'format': SPEC, 'handoff_sha256': context_pin, 'analysis_task': context['analysis_task'],
        'jobs': [{'job_reference': alias, 'assessment': None, 'claims': []} for alias in by_job],
        'cross_job_claims': [],
        'output_is_untrusted_model_analysis': True,
        'execution_authorized': False,
    }


def validate(context, context_pin, value, value_pin):
    by_job, owners = _context(context, context_pin)
    matrix.exact(value, ('format', 'handoff_sha256', 'analysis_task', 'jobs', 'cross_job_claims',
                         'output_is_untrusted_model_analysis', 'execution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin
            and value['format'] == SPEC and value['handoff_sha256'] == context_pin
            and value['analysis_task'] == context['analysis_task']
            and len(canonical(value)) <= MAX_RESPONSE_BYTES
            and value['output_is_untrusted_model_analysis'] is True
            and value['execution_authorized'] is False,
            'Independent exact nonauthorizing external AI analysis response required')
    rows, cross = value['jobs'], value['cross_job_claims']
    require(isinstance(rows, list) and len(rows) == len(by_job)
            and isinstance(cross, list) and len(cross) <= MAX_CROSS_JOB_CLAIMS,
            'Every scoped job requires explicit analysis disposition')
    by_alias = {}
    counts, type_counts, reference_counts = Counter(), Counter(), Counter()
    claim_pins = set()
    for alias, row in zip(by_job, rows):
        matrix.exact(row, ('job_reference', 'assessment', 'claims'))
        state, claims = row['assessment'], row['claims']
        require(row['job_reference'] == alias and state in STATES
                and isinstance(claims, list) and len(claims) <= MAX_CLAIMS_PER_JOB,
                'Exact ordered scoped job assessment and bounded claims required')
        if state == STATES[0]:
            require(not claims, 'Unassessed job cannot carry analyzed claims')
        elif state == STATES[1]:
            require(bool(claims) and all(isinstance(claim, dict)
                    and claim.get('kind') == TYPES[2] for claim in claims),
                    'Insufficient evidence must be expressed as specific evidence questions only')
        else:
            require(bool(claims), 'Analysis-provided assessment requires at least one referenced claim')
        local = Counter()
        for claim in claims:
            kind, refs = _claim(claim, owners, alias)
            pin = digest(claim)
            require(pin not in claim_pins, 'Repeated identical external analysis claim refused')
            claim_pins.add(pin)
            local[kind] += 1
            type_counts[kind] += 1
            reference_counts.update(refs)
        counts[state] += 1
        by_alias[alias] = {'job_reference': alias, 'assessment': state, 'claim_count': len(claims),
                           'claim_kind_counts': {kind: local[kind] for kind in TYPES},
                           'untrusted_analysis_job_row_sha256': digest(row)}
    for claim in cross:
        kind, refs = _claim(claim, owners)
        referenced_jobs = {owners[ref] for ref in refs if owners[ref] is not None}
        require(all(by_alias[alias]['assessment'] != STATES[0] for alias in referenced_jobs),
                'Cross-job claim cannot implicitly assess a not-assessed job')
        if any(by_alias[alias]['assessment'] == STATES[1] for alias in referenced_jobs):
            require(kind == TYPES[2], 'Insufficient-evidence cross-job claim must remain an evidence question')
        pin = digest(claim)
        require(pin not in claim_pins, 'Repeated identical external analysis claim refused')
        claim_pins.add(pin)
        type_counts[kind] += 1
        reference_counts.update(refs)
    result = {
        'format': FORMAT, 'handoff_sha256': context_pin, 'analysis_task': context['analysis_task'],
        'untrusted_model_response_bytes_sha256': value_pin,
        'original_prepared_job_count': context['original']['prepared_job_count'],
        'scoped_prepared_job_count': len(by_job),
        'omitted_prepared_job_count': context['omitted']['prepared_job_count'],
        'job_assessment_counts': {state: counts[state] for state in STATES},
        'job_local_claim_count': sum(row['claim_count'] for row in by_alias.values()),
        'cross_job_claim_count': len(cross),
        'total_claim_count': len(claim_pins),
        'claim_kind_counts': {kind: type_counts[kind] for kind in TYPES},
        'available_reference_count': len(owners),
        'referenced_distinct_alias_count': len(reference_counts),
        'unused_reference_count': len(owners) - len(reference_counts),
        'reference_occurrence_count': sum(reference_counts.values()),
        'jobs': list(by_alias.values()),
        'cross_job_claim_sha256s': [digest(claim) for claim in cross],
        'all_scoped_job_assessments_explicit': True,
        'all_claim_references_structurally_in_scope': True,
        'omitted_jobs_have_no_inferred_assessment': True,
        'response_text_not_included_in_validation_summary': True,
        'original_model_text_retained_separately_as_untrusted': True,
        'human_review_required_before_use': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private analysis validation summary exceeds byte budget')
    return result
