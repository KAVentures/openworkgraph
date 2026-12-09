"""Compare exact retained private progress artifacts without inferring review meaning.

The existing source-bound progress operator remains authoritative for reproducing
the original package, declarations, reason bytes, and source evidence. This
projection compares independently pinned progress reports; it does not reproduce
those underlying sources, authenticate reviewers, or establish that a change
was authorized. Input order is the supplied observation order, not a timestamp.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-progress-history.v1'
PIN = 'advisory_customer_pilot_clarification_progress_history_sha256'
QUERY_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-progress-history-page.v1'
QUERY_PIN = 'advisory_customer_pilot_clarification_progress_history_page_sha256'
MAX_SNAPSHOTS = 12
MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_BYTES = 16 * 1024 * 1024
MAX_PAGE_BYTES = 512 * 1024
MAX_COUNT = 1000000
FROZEN_FIELDS = ('prepared_review_package_sha256', 'review_queue_sha256',
                 'portfolio_sha256_at_preparation', 'handoff_sha256', 'return_archive_sha256',
                 'original_job_count', 'prepared_job_count', 'claim_count', 'citation_count')
JOB_IDENTITY = ('job_ordinal', 'packet_sha256', 'supplement_sha256',
                'clarification_intake_sha256', 'session_bytes_sha256',
                'blank_review_bytes_sha256', 'claim_count', 'citation_count')
CLAIM_IDENTITY = ('item_id', 'claim_sha256', 'original_claim_row_sha256', 'citation_count')
TRANSITIONS = ('unchanged', 'binding_added', 'binding_no_longer_supplied',
               'retained_review_identity_changed')
CLAIM_TRANSITIONS = ('unchanged', 'binding_added', 'binding_no_longer_supplied',
                     'declared_state_changed', 'citation_count_changed',
                     'state_and_citation_count_changed')
REPORT_FIELDS = (*FROZEN_FIELDS, 'format', progress.PIN, 'retained_review_job_count',
                 'jobs_without_retained_review_binding_count', 'job_state_counts',
                 'claim_state_counts', 'citation_state_counts', 'unreviewed_claim_count',
                 'unreviewed_citation_count', 'claims_with_dispositions_count',
                 'citations_with_dispositions_count', 'trace_authoring_inputs_available_count',
                 'nonempty_jobs_with_all_dispositions_declared_count',
                 'retained_zero_claim_review_count', 'jobs',
                 'private_stable_identifiers_included', 'proposal_text_included',
                 'reason_text_included', 'source_paths_included', *progress.FALSE_FIELDS)
JOB_FIELDS = (*JOB_IDENTITY, 'state', 'retained_review_supplied',
              'human_declaration_bytes_sha256', 'clarification_review_sha256',
              'unreviewed_claim_count', 'unreviewed_citation_count', 'claim_state_counts',
              'citation_state_counts', 'claims_with_dispositions_count',
              'citations_with_dispositions_count', 'unique_reason_count', 'reason_bytes_total',
              'all_nonempty_claim_and_citation_dispositions_declared',
              'trace_authoring_inputs_available', 'claim_rows',
              'question_answered', 'original_gate_resolved', 'execution_authorized')
FALSE_FIELDS = ('source_artifacts_reproduced', 'chronology_independently_verified',
                'reviewer_identity_authenticated', 'change_authorized',
                'individual_citation_changes_identified', 'semantic_correctness_verified',
                'source_truth_verified', 'question_answered', 'original_gate_resolved',
                'coverage_modified', 'execution_authorized', 'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _count(value):
    return matrix.integer(value, 0, MAX_COUNT)


def _counts(value, states, expected):
    matrix.exact(value, states)
    require(sum(_count(item) for item in value.values()) == expected,
            'Exact retained state denominator differs')
    return Counter(value)


def _flag(value, expected):
    require(value is expected, 'Unexpected retained progress safety or state flag')


def _pins(row, keys):
    require(all(matrix.pin(row[key]) for key in keys), 'Exact retained source digests required')


def _claim_key(row):
    return (row['item_id'], row['claim_sha256'])


def _job(row):
    matrix.exact(row, JOB_FIELDS)
    ordinal = matrix.integer(row['job_ordinal'], 1, 10)
    _pins(row, JOB_IDENTITY[1:6])
    n, m = _count(row['claim_count']), _count(row['citation_count'])
    claims = _counts(row['claim_state_counts'], review.STATES, n)
    citations = _counts(row['citation_state_counts'], review.CITATION_STATES, m)
    uc, ut = claims[review.STATES[0]], citations[review.CITATION_STATES[0]]
    for key, expected in (('unreviewed_claim_count', uc), ('unreviewed_citation_count', ut),
                          ('claims_with_dispositions_count', n - uc),
                          ('citations_with_dispositions_count', m - ut)):
        require(_count(row[key]) == expected, 'Exact retained disposition arithmetic differs')
    supplied = row['retained_review_supplied']
    require(type(supplied) is bool, 'Explicit review binding availability required')
    _flag(row['trace_authoring_inputs_available'], supplied)
    reason_count = _count(row['unique_reason_count'])
    reason_bytes = matrix.integer(row['reason_bytes_total'], 0, review.MAX_TOTAL_REASON_BYTES)
    require(reason_count <= reason_bytes <= reason_count * review.MAX_REASON_BYTES,
            'Retained reason byte denominator differs')
    if supplied:
        _pins(row, ('human_declaration_bytes_sha256', 'clarification_review_sha256'))
        state = (progress.STATES[1] if not n else progress.STATES[2] if uc == n and ut == m
                 else progress.STATES[3] if uc or ut else progress.STATES[4])
    else:
        require(row['human_declaration_bytes_sha256'] is None
                and row['clarification_review_sha256'] is None and not reason_count
                and uc == n and ut == m,
                'Missing review cannot carry a retained disposition')
        state = progress.STATES[0]
    require(row['state'] == state, 'Exact retained review job state differs')
    _flag(row['all_nonempty_claim_and_citation_dispositions_declared'], state == progress.STATES[4])
    for key in ('question_answered', 'original_gate_resolved', 'execution_authorized'):
        _flag(row[key], False)
    roster = row['claim_rows']
    require(isinstance(roster, list) and len(roster) == n,
            'Exact retained claim population required')
    seen = {}
    actual_states = Counter()
    citation_count = unreviewed_citations = 0
    for claim in roster:
        matrix.exact(claim, (*CLAIM_IDENTITY, 'declared_state', 'unreviewed_citation_count',
                             'human_declaration_row_supplied'))
        require(isinstance(claim['item_id'], str) and 1 <= len(claim['item_id']) <= 128,
                'Bounded opaque original item identifier required')
        _pins(claim, ('claim_sha256', 'original_claim_row_sha256'))
        key = _claim_key(claim)
        require(key not in seen and claim['declared_state'] in review.STATES,
                'Repeated claim identity or unknown declared state')
        seen[key] = claim
        actual_states[claim['declared_state']] += 1
        count = matrix.integer(claim['citation_count'], 1, review.MAX_CITATIONS)
        pending = matrix.integer(claim['unreviewed_citation_count'], 0, count)
        _flag(claim['human_declaration_row_supplied'], supplied)
        if not supplied:
            require(claim['declared_state'] == review.STATES[0] and pending == count,
                    'Absent declaration cannot supply a claim or citation disposition')
        citation_count += count
        unreviewed_citations += pending
    require(all(actual_states[key] == claims[key] for key in review.STATES)
            and citation_count == m and unreviewed_citations == ut,
            'Claim-level retained disposition denominators differ')
    return ordinal, seen


def validate_snapshot(value, expected):
    matrix.exact(value, REPORT_FIELDS)
    require(value['format'] == progress.FORMAT and matrix.pin(expected)
            and value[progress.PIN] == expected
            and digest({key: row for key, row in value.items() if key != progress.PIN}) == expected
            and len(canonical(value)) <= progress.MAX_BYTES,
            'Independent exact retained progress artifact required')
    _pins(value, FROZEN_FIELDS[:5])
    total = matrix.integer(value['original_job_count'], 1, 10)
    n = matrix.integer(value['prepared_job_count'], 1, total)
    for key in (*progress.FALSE_FIELDS, 'proposal_text_included', 'reason_text_included',
                'source_paths_included'):
        _flag(value[key], False)
    _flag(value['private_stable_identifiers_included'], True)
    jobs = value['jobs']
    require(isinstance(jobs, list) and len(jobs) == n, 'Exact prepared job denominator required')
    indexed, claims_by_job = {}, {}
    states, claims, citations = Counter(), Counter(), Counter()
    supplements = set()
    for row in jobs:
        ordinal, roster = _job(row)
        require(ordinal <= total and ordinal not in indexed
                and row['supplement_sha256'] not in supplements,
                'Repeated or out-of-range prepared job identity')
        indexed[ordinal], claims_by_job[ordinal] = row, roster
        supplements.add(row['supplement_sha256'])
        states[row['state']] += 1
        claims.update(row['claim_state_counts'])
        citations.update(row['citation_state_counts'])
    require(list(indexed) == sorted(indexed), 'Exact manifest order required')
    supplied = n - states[progress.STATES[0]]
    c, t = sum(claims.values()), sum(citations.values())
    for key, expected_count in (
            ('retained_review_job_count', supplied),
            ('jobs_without_retained_review_binding_count', n - supplied),
            ('trace_authoring_inputs_available_count', supplied),
            ('nonempty_jobs_with_all_dispositions_declared_count', states[progress.STATES[4]]),
            ('retained_zero_claim_review_count', states[progress.STATES[1]]),
            ('claim_count', c), ('citation_count', t),
            ('unreviewed_claim_count', claims[review.STATES[0]]),
            ('unreviewed_citation_count', citations[review.CITATION_STATES[0]]),
            ('claims_with_dispositions_count', c - claims[review.STATES[0]]),
            ('citations_with_dispositions_count', t - citations[review.CITATION_STATES[0]])):
        require(_count(value[key]) == expected_count, 'Exact aggregate retained progress differs')
    for key, choices, count, actual in (
            ('job_state_counts', progress.STATES, n, states),
            ('claim_state_counts', review.STATES, c, claims),
            ('citation_state_counts', review.CITATION_STATES, t, citations)):
        require(_counts(value[key], choices, count) == actual,
                'Exact aggregate retained progress distribution differs')
    return indexed, claims_by_job


def _frozen(value, jobs, claims):
    return {
        'report': {key: value[key] for key in FROZEN_FIELDS},
        'jobs': [
            {'identity': {key: row[key] for key in JOB_IDENTITY},
             'claims': [{key: claim[key] for key in CLAIM_IDENTITY}
                        for _, claim in sorted(claims[ordinal].items())]}
            for ordinal, row in jobs.items()
        ],
    }


def _job_transition(before, after):
    left, right = before['retained_review_supplied'], after['retained_review_supplied']
    if not left and right:
        return TRANSITIONS[1]
    if left and not right:
        return TRANSITIONS[2]
    if before['clarification_review_sha256'] != after['clarification_review_sha256']:
        return TRANSITIONS[3]
    # The same exact retained review identity must not be used to bind
    # inconsistent dispositions or reason summaries.
    require(before == after, 'Same review identity binds different retained progress rows')
    return TRANSITIONS[0]


def _claim_transition(before, after):
    left, right = before['human_declaration_row_supplied'], after['human_declaration_row_supplied']
    if not left and right:
        return CLAIM_TRANSITIONS[1]
    if left and not right:
        return CLAIM_TRANSITIONS[2]
    state_changed = before['declared_state'] != after['declared_state']
    count_changed = before['unreviewed_citation_count'] != after['unreviewed_citation_count']
    return (CLAIM_TRANSITIONS[5] if state_changed and count_changed else
            CLAIM_TRANSITIONS[3] if state_changed else CLAIM_TRANSITIONS[4] if count_changed
            else CLAIM_TRANSITIONS[0])


def _transition(before, after, before_jobs, after_jobs, before_claims, after_claims, ordinal):
    rows = []
    job_counts, claim_counts = Counter(), Counter()
    for job_ordinal, left in before_jobs.items():
        right = after_jobs[job_ordinal]
        kind = _job_transition(left, right)
        job_counts[kind] += 1
        changed = []
        local = Counter()
        for key, a in sorted(before_claims[job_ordinal].items()):
            b = after_claims[job_ordinal][key]
            change = _claim_transition(a, b)
            local[change] += 1
            if change != CLAIM_TRANSITIONS[0]:
                changed.append({
                    **{field: a[field] for field in CLAIM_IDENTITY},
                    'transition': change,
                    'before_state': a['declared_state'], 'after_state': b['declared_state'],
                    'before_unreviewed_citation_count': a['unreviewed_citation_count'],
                    'after_unreviewed_citation_count': b['unreviewed_citation_count'],
                    'before_binding_supplied': a['human_declaration_row_supplied'],
                    'after_binding_supplied': b['human_declaration_row_supplied'],
                })
        claim_counts.update(local)
        rows.append({
            'job_ordinal': job_ordinal, 'supplement_sha256': left['supplement_sha256'],
            'transition': kind, 'before_state': left['state'], 'after_state': right['state'],
            'before_review_sha256': left['clarification_review_sha256'],
            'after_review_sha256': right['clarification_review_sha256'],
            'before_declaration_sha256': left['human_declaration_bytes_sha256'],
            'after_declaration_sha256': right['human_declaration_bytes_sha256'],
            'claim_count': left['claim_count'], 'citation_count': left['citation_count'],
            'claim_transition_counts': {state: local[state] for state in CLAIM_TRANSITIONS},
            'citation_state_count_deltas': {
                state: right['citation_state_counts'][state] - left['citation_state_counts'][state]
                for state in review.CITATION_STATES},
            'changed_claim_rows': changed,
            'unreviewed_claim_count_delta': right['unreviewed_claim_count'] - left['unreviewed_claim_count'],
            'unreviewed_citation_count_delta': right['unreviewed_citation_count'] - left['unreviewed_citation_count'],
        })
    return {
        'transition_ordinal': ordinal, 'before_snapshot_ordinal': ordinal,
        'after_snapshot_ordinal': ordinal + 1,
        'before_progress_sha256': before[progress.PIN], 'after_progress_sha256': after[progress.PIN],
        'identical_retained_artifact': before[progress.PIN] == after[progress.PIN],
        'job_transition_counts': {state: job_counts[state] for state in TRANSITIONS},
        'claim_transition_counts': {state: claim_counts[state] for state in CLAIM_TRANSITIONS},
        'retained_review_job_count_delta': after['retained_review_job_count'] - before['retained_review_job_count'],
        'jobs': rows,
    }


def project(snapshots):
    """Compare an explicit sequence of (report, independent logical digest)."""
    require(isinstance(snapshots, (list, tuple)) and 2 <= len(snapshots) <= MAX_SNAPSHOTS,
            'Two to twelve exact retained progress observations required')
    baseline = previous = None
    observations, transitions = [], []
    total_input_bytes = 0
    identity_rows = {}
    for ordinal, entry in enumerate(snapshots, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 2,
                'Exact progress report and independent digest required')
        value, expected = entry
        jobs, claims = validate_snapshot(value, expected)
        total_input_bytes += len(canonical(value))
        require(total_input_bytes <= MAX_INPUT_BYTES, 'Combined retained progress byte budget exceeded')
        frozen = _frozen(value, jobs, claims)
        if baseline is None:
            baseline = frozen
        require(frozen == baseline, 'Frozen prepared package, job or claim population changed')
        # Detect a conflicting review identity even across missing or
        # intervening observations, not just adjacent observations.
        for job_ordinal, row in jobs.items():
            pin = row['clarification_review_sha256']
            if pin is not None:
                key = (job_ordinal, pin)
                row_pin = digest(row)
                require(key not in identity_rows or identity_rows[key] == row_pin,
                        'Repeated exact review identity has conflicting retained rows')
                identity_rows[key] = row_pin
        observations.append({
            'snapshot_ordinal': ordinal, 'progress_sha256': expected,
            'retained_review_job_count': value['retained_review_job_count'],
            'job_state_counts': deepcopy(value['job_state_counts']),
            'claim_state_counts': deepcopy(value['claim_state_counts']),
            'citation_state_counts': deepcopy(value['citation_state_counts']),
            'unreviewed_claim_count': value['unreviewed_claim_count'],
            'unreviewed_citation_count': value['unreviewed_citation_count'],
        })
        if previous is not None:
            prior, prior_jobs, prior_claims = previous
            transitions.append(_transition(prior, value, prior_jobs, jobs, prior_claims, claims, ordinal - 1))
        previous = value, jobs, claims
    result = {
        'format': FORMAT, 'frozen_population_sha256': digest(baseline),
        'prepared_review_package_sha256': baseline['report']['prepared_review_package_sha256'],
        'snapshot_count': len(observations),
        'distinct_progress_artifact_count': len({row['progress_sha256'] for row in observations}),
        'transition_count': len(transitions), 'prepared_job_count': baseline['report']['prepared_job_count'],
        'claim_count': baseline['report']['claim_count'], 'citation_count': baseline['report']['citation_count'],
        'observations': observations, 'transitions': transitions,
        'comparison_basis': 'retained_progress_artifacts_only',
        'order_basis': 'explicit_supplied_observation_order',
        'missing_binding_does_not_establish_revocation': True,
        'citation_state_deltas_are_aggregate_only': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private retained progress history exceeds byte budget')
    return result


def page(snapshots, expected, *, transition_ordinal, offset=0, limit=20, changed_only=False):
    """Page changed claim summaries within one explicitly pinned transition.

    Offsets apply only to the exact filtered population, never to an
    independently changed history. Job transitions remain in the history
    even if they have no individually changed claim summary.
    """
    report = project(snapshots)
    require(matrix.pin(expected) and report[PIN] == expected,
            'Independent exact progress history required for paging')
    ordinal = matrix.integer(transition_ordinal, 1, report['transition_count'])
    require(type(changed_only) is bool, 'Explicit page filter required')
    transition = report['transitions'][ordinal - 1]
    jobs = [row for row in transition['jobs']
            if not changed_only or row['transition'] != TRANSITIONS[0] or row['changed_claim_rows']]
    rows = [{'job_ordinal': row['job_ordinal'], **claim}
            for row in jobs for claim in row['changed_claim_rows']]
    start = matrix.integer(offset, 0, len(rows))
    count = matrix.integer(limit, 1, 100)
    end = min(start + count, len(rows))
    result = {
        'format': QUERY_FORMAT, 'history_sha256': expected, 'transition_ordinal': ordinal,
        'changed_job_filter': changed_only, 'offset': start, 'limit': count,
        'matching_job_count': len(jobs), 'matching_changed_claim_count': len(rows),
        'returned_count': end - start, 'next_offset': end if end < len(rows) else None,
        'rows': deepcopy(rows[start:end]),
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[QUERY_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_PAGE_BYTES, 'Private history page exceeds byte budget')
    return result
