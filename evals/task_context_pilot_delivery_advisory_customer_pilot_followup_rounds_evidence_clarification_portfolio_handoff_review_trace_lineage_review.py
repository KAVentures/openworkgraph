"""Validated, explicitly scoped private presentation of trace alternatives.

A lineage report is independently source-reproduced by the operator. This
module validates the artifact's exact roster, joins and denominators before
projecting the chosen job scope. Counts-only mode does not disclose stable
source identifiers. Exact-identity mode is necessary for decision authoring.
No trace is selected or prioritized by this presentation.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SCOPE = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-review-scope.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-review-view.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_review_view_sha256'
MODES = ('counts_only', 'exact_identity')
MAX_SCOPE_BYTES = 16 * 1024
MAX_BYTES = 8 * 1024 * 1024
MAX_JOBS = 10
FALSE_FIELDS = (*lineage.FALSE_FIELDS, 'reviewer_identity_authenticated',
                'source_paths_included', 'reason_text_included', 'proposal_text_included',
                'reason_digests_included', 'review_decisions_authored')
TRUE_FIELDS = ('package_order_is_declared_not_chronology',
               'last_observation_is_explicit_not_independently_latest',
               'multiple_matching_occurrences_are_not_automatically_resolved')
REPORT_FIELDS = ('format', lineage.PIN, 'current_portfolio_sha256', 'current_coverage_sha256',
                 'baseline_coverage_sha256', 'source_history_sha256', 'prepared_review_package_sha256',
                 'frozen_population_sha256', 'last_supplied_progress_sha256', 'observation_count',
                 'trace_package_count', 'prepared_job_count', 'trace_occurrence_count',
                 'trace_occurrence_state_counts', 'prepared_job_state_counts',
                 'distinct_matching_pending_job_count', 'matching_pending_occurrence_count',
                 'remaining_session_capacity', 'max_selectable_distinct_job_count', 'packages',
                 'jobs', 'occurrences', *TRUE_FIELDS, *lineage.FALSE_FIELDS)
PACKAGE_FIELDS = ('package_ordinal', 'observation_ordinal', 'observation_progress_sha256',
                  'trace_package_sha256', 'reconcile_status_sha256', 'traced_job_count',
                  'matching_pending_occurrence_count', 'occurrence_row_sha256s')
JOB_FIELDS = ('job_ordinal', 'packet_sha256', 'supplement_sha256', 'plan_ordinal',
              'continuation_ordinal', 'portfolio_pending', 'retained_session_ordinal',
              'retained_review_sha256', 'retained_trace_sha256', 'last_supplied_review_sha256',
              'last_review_binding_supplied', 'state', 'trace_occurrence_count',
              'trace_occurrence_state_counts', 'matching_pending_occurrence_count',
              'distinct_matching_pending_trace_count', 'multiple_matching_occurrences_require_explicit_choice',
              'matching_occurrence_row_sha256s')
OCCURRENCE_FIELDS = ('package_ordinal', 'observation_ordinal', 'trace_package_sha256',
                     'reconcile_status_sha256', 'reconcile_status_row_sha256', 'job_ordinal',
                     *lineage.TRANSITION_FIELDS, 'session_bytes_sha256',
                     'trace_specification_bytes_sha256', 'last_supplied_review_sha256',
                     'last_progress_row_sha256', 'last_review_relation', 'portfolio_state',
                     'state', 'append_candidate', 'question_answered', 'execution_authorized')
PUBLIC_JOB_FIELDS = ('job_ordinal', 'plan_ordinal', 'continuation_ordinal', 'portfolio_pending',
                     'last_review_binding_supplied', 'state', 'trace_occurrence_count',
                     'trace_occurrence_state_counts', 'matching_pending_occurrence_count',
                     'distinct_matching_pending_trace_count',
                     'multiple_matching_occurrences_require_explicit_choice')
EXACT_JOB_FIELDS = ('packet_sha256', 'supplement_sha256', 'retained_session_ordinal',
                    'retained_review_sha256', 'retained_trace_sha256', 'last_supplied_review_sha256',
                    'matching_occurrence_row_sha256s')
PUBLIC_OCCURRENCE_FIELDS = ('package_ordinal', 'observation_ordinal', 'job_ordinal', 'state',
                            'last_review_relation', 'portfolio_state', 'append_candidate',
                            'selected_source_membership_count')
EXACT_OCCURRENCE_FIELDS = ('trace_package_sha256', 'trace_sha256', 'clarification_review_sha256',
                           'trace_specification_bytes_sha256', 'last_supplied_review_sha256',
                           'session_bytes_sha256')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _pins(row, keys):
    require(all(matrix.pin(row[key]) for key in keys), 'Exact private lineage identifier required')


def _nullable(value):
    require(value is None or matrix.pin(value), 'Nullable exact private lineage identity required')


def _count(value, maximum):
    return matrix.integer(value, 0, maximum)


def _counts(value, states, maximum):
    matrix.exact(value, states)
    require(all(type(count) is int and 0 <= count <= maximum for count in value.values()),
            'Bounded exact lineage state counts required')
    return Counter(value)


def _counter(rows, states):
    counts = Counter(row['state'] for row in rows)
    return {state: counts[state] for state in states}


def _bools(row, keys):
    require(all(type(row[key]) is bool for key in keys), 'Explicit private lineage boolean required')


def _package_index(report):
    count = matrix.integer(report['trace_package_count'], 1, lineage.MAX_PACKAGES)
    observations = matrix.integer(report['observation_count'], 2, 12)
    packages = report['packages']
    require(isinstance(packages, list) and len(packages) == count,
            'Exact complete lineage package roster required')
    by_package, pins, observation_pins = {}, set(), {}
    for ordinal, row in enumerate(packages, 1):
        matrix.exact(row, PACKAGE_FIELDS)
        require(matrix.integer(row['package_ordinal'], 1, count) == ordinal,
                'Package order differs from exact retained lineage')
        observation = matrix.integer(row['observation_ordinal'], 1, observations)
        _pins(row, ('observation_progress_sha256', 'trace_package_sha256', 'reconcile_status_sha256'))
        pin = row['trace_package_sha256']
        require(pin not in pins, 'Repeated retained trace package identity')
        pins.add(pin)
        progress_pin = row['observation_progress_sha256']
        require(observation not in observation_pins or observation_pins[observation] == progress_pin,
                'Repeated observation has different progress identity')
        observation_pins[observation] = progress_pin
        if observation == observations:
            require(progress_pin == report['last_supplied_progress_sha256'],
                    'Last observation progress identity differs')
        local = matrix.integer(row['traced_job_count'], 1, MAX_JOBS)
        _count(row['matching_pending_occurrence_count'], local)
        identities = row['occurrence_row_sha256s']
        require(isinstance(identities, list) and len(identities) == local
                and all(matrix.pin(pin) for pin in identities)
                and len(set(identities)) == local, 'Exact package occurrence roster required')
        by_package[ordinal] = row
    return by_package


def _job_index(report):
    count = matrix.integer(report['prepared_job_count'], 1, MAX_JOBS)
    jobs = report['jobs']
    require(isinstance(jobs, list) and len(jobs) == count,
            'Complete prepared job population required')
    by_job, supplements = {}, set()
    for row in jobs:
        matrix.exact(row, JOB_FIELDS)
        ordinal = matrix.integer(row['job_ordinal'], 1, MAX_JOBS)
        require(ordinal not in by_job, 'Repeated prepared job ordinal')
        _pins(row, ('packet_sha256', 'supplement_sha256'))
        require(row['supplement_sha256'] not in supplements, 'Repeated prepared supplement')
        supplements.add(row['supplement_sha256'])
        for key in ('plan_ordinal', 'continuation_ordinal'):
            matrix.integer(row[key], 1, 1000000)
        _bools(row, ('portfolio_pending', 'last_review_binding_supplied',
                     'multiple_matching_occurrences_require_explicit_choice'))
        for key in ('retained_review_sha256', 'retained_trace_sha256', 'last_supplied_review_sha256'):
            _nullable(row[key])
        require(row['last_review_binding_supplied'] is (row['last_supplied_review_sha256'] is not None),
                'Review availability differs from exact last review identity')
        if row['portfolio_pending']:
            require(all(row[key] is None for key in ('retained_session_ordinal',
                                                     'retained_review_sha256', 'retained_trace_sha256')),
                    'Pending prepared job cannot bind retained session')
        else:
            matrix.integer(row['retained_session_ordinal'], 1, 1000000)
            _pins(row, ('retained_review_sha256', 'retained_trace_sha256'))
        local = _count(row['trace_occurrence_count'], lineage.MAX_PACKAGES)
        matching = _count(row['matching_pending_occurrence_count'], local)
        _count(row['distinct_matching_pending_trace_count'], matching)
        counts = _counts(row['trace_occurrence_state_counts'], lineage.STATES, local)
        require(sum(counts.values()) == local and counts[lineage.STATES[0]] == matching
                and row['multiple_matching_occurrences_require_explicit_choice'] is (matching > 1),
                'Exact prepared job occurrence denominator differs')
        identities = row['matching_occurrence_row_sha256s']
        require(isinstance(identities, list) and len(identities) == matching
                and all(matrix.pin(pin) for pin in identities) and len(set(identities)) == matching,
                'Exact eligible occurrence roster required')
        by_job[ordinal] = row
    require(list(by_job) == sorted(by_job), 'Prepared job order differs from exact manifest')
    return by_job


def _occurrence(row, package, job):
    matrix.exact(row, OCCURRENCE_FIELDS)
    _pins(row, ('trace_package_sha256', 'reconcile_status_sha256', 'reconcile_status_row_sha256',
                'packet_sha256', 'supplement_sha256', 'selection_bytes_sha256',
                'clarification_intake_sha256', 'response_sha256', 'clarification_review_sha256',
                'trace_sha256', 'session_bytes_sha256', 'trace_specification_bytes_sha256',
                'last_progress_row_sha256'))
    _nullable(row['last_supplied_review_sha256'])
    require(all(row[key] == package[key] for key in ('package_ordinal', 'observation_ordinal',
                                                    'trace_package_sha256', 'reconcile_status_sha256'))
            and all(row[key] == job[key] for key in ('job_ordinal', 'packet_sha256', 'supplement_sha256',
                                                     'plan_ordinal', 'continuation_ordinal',
                                                     'last_supplied_review_sha256')),
            'Exact occurrence package and prepared job binding differs')
    _count(row['selected_source_membership_count'], 1000000)
    relation = (lineage.RELATIONS[1] if not job['last_review_binding_supplied'] else
                lineage.RELATIONS[0] if row['clarification_review_sha256'] == job['last_supplied_review_sha256']
                else lineage.RELATIONS[2])
    require(row['last_review_relation'] == relation and row['portfolio_state'] in reconcile.STATES
            and job['portfolio_pending'] is (row['portfolio_state'] == reconcile.STATES[0]),
            'Exact occurrence review relation or portfolio state differs')
    if row['portfolio_state'] == reconcile.STATES[1]:
        require(row['trace_sha256'] == job['retained_trace_sha256']
                and row['clarification_review_sha256'] == job['retained_review_sha256'],
                'Exact retained trace identity differs from prepared job')
    expected = lineage._state(row['portfolio_state'], relation)
    require(row['state'] == expected and row['append_candidate'] is (expected == lineage.STATES[0])
            and row['question_answered'] is False and row['execution_authorized'] is False,
            'Exact nonauthorizing occurrence eligibility differs')
    return digest(row)


def validate_report(report, expected):
    lineage._sealed(report, lineage.PIN, expected, lineage.FORMAT)
    matrix.exact(report, REPORT_FIELDS)
    require(len(canonical(report)) <= lineage.MAX_BYTES
            and all(report[key] is False for key in lineage.FALSE_FIELDS)
            and all(report[key] is True for key in TRUE_FIELDS),
            'Exact nonauthorizing bounded lineage report required')
    _pins(report, ('current_portfolio_sha256', 'current_coverage_sha256', 'baseline_coverage_sha256',
                   'source_history_sha256', 'prepared_review_package_sha256', 'frozen_population_sha256',
                   'last_supplied_progress_sha256'))
    packages, jobs = _package_index(report), _job_index(report)
    count = matrix.integer(report['trace_occurrence_count'], 1, lineage.MAX_OCCURRENCES)
    rows = report['occurrences']
    require(isinstance(rows, list) and len(rows) == count, 'Complete exact trace occurrence roster required')
    by_package = {key: [] for key in packages}
    by_job = {key: [] for key in jobs}
    seen, order, repeated_trace = set(), [], {}
    for row in rows:
        package_number = matrix.integer(row['package_ordinal'], 1, len(packages))
        job_number = matrix.integer(row['job_ordinal'], 1, MAX_JOBS)
        pair = package_number, job_number
        require(job_number in jobs and pair not in seen, 'Unknown or repeated package/job occurrence')
        seen.add(pair)
        order.append(pair)
        pin = _occurrence(row, packages[package_number], jobs[job_number])
        by_package[package_number].append((row, pin))
        by_job[job_number].append((row, pin))
        trace_key = job_number, row['trace_sha256']
        evidence = tuple(row[key] for key in (*lineage.TRANSITION_FIELDS, 'session_bytes_sha256',
                                               'trace_specification_bytes_sha256'))
        require(trace_key not in repeated_trace or repeated_trace[trace_key] == evidence,
                'Repeated trace identity binds inconsistent evidence')
        repeated_trace[trace_key] = evidence
    require(order == sorted(order), 'Exact package and occurrence order required')
    for ordinal, local in by_package.items():
        package = packages[ordinal]
        require(len(local) == package['traced_job_count']
                and [pin for _, pin in local] == package['occurrence_row_sha256s']
                and sum(row['append_candidate'] for row, _ in local) == package['matching_pending_occurrence_count'],
                'Exact package occurrence count, order or identity differs')
    for ordinal, local in by_job.items():
        job = jobs[ordinal]
        values = [row for row, _ in local]
        eligible = [(row, pin) for row, pin in local if row['append_candidate']]
        matching = len(eligible)
        state = (lineage.JOB_STATES[0] if not local else lineage.JOB_STATES[4] if not job['portfolio_pending']
                 else lineage.JOB_STATES[1] if not matching else lineage.JOB_STATES[2] if matching == 1
                 else lineage.JOB_STATES[3])
        require(job['state'] == state and job['trace_occurrence_count'] == len(local)
                and job['trace_occurrence_state_counts'] == _counter(values, lineage.STATES)
                and job['matching_pending_occurrence_count'] == matching
                and job['distinct_matching_pending_trace_count'] == len({row['trace_sha256'] for row, _ in eligible})
                and job['matching_occurrence_row_sha256s'] == [pin for _, pin in eligible],
                'Exact job alternative population differs')
    occurrence_counts = _counter(rows, lineage.STATES)
    job_counts = _counter(list(jobs.values()), lineage.JOB_STATES)
    matching_jobs = sum(row['matching_pending_occurrence_count'] > 0 for row in jobs.values())
    capacity = _count(report['remaining_session_capacity'], 1000000)
    require(_counts(report['trace_occurrence_state_counts'], lineage.STATES, count) == Counter(occurrence_counts)
            and _counts(report['prepared_job_state_counts'], lineage.JOB_STATES, len(jobs)) == Counter(job_counts)
            and report['matching_pending_occurrence_count'] == occurrence_counts[lineage.STATES[0]]
            and report['distinct_matching_pending_job_count'] == matching_jobs
            and report['max_selectable_distinct_job_count'] == min(matching_jobs, capacity),
            'Exact aggregate lineage denominator or capacity differs')
    return packages, jobs, by_job


def scope(report, expected, selected_jobs, mode):
    _, jobs, _ = validate_report(report, expected)
    require(mode in MODES and isinstance(selected_jobs, (tuple, list))
            and 1 <= len(selected_jobs) <= len(jobs)
            and all(type(job) is int and job in jobs for job in selected_jobs)
            and list(selected_jobs) == sorted(set(selected_jobs)),
            'Explicit ordered distinct prepared job scope and disclosure mode required')
    result = {'format': SCOPE, 'trace_lineage_sha256': expected, 'disclosure_mode': mode,
              'jobs': [{'job_ordinal': number, 'lineage_job_row_sha256': digest(jobs[number])}
                       for number in selected_jobs]}
    require(len(canonical(result)) <= MAX_SCOPE_BYTES, 'Private review scope exceeds byte budget')
    return result


def validate_scope(report, expected, spec, spec_pin):
    matrix.exact(spec, ('format', 'trace_lineage_sha256', 'disclosure_mode', 'jobs'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SCOPE
            and isinstance(spec['jobs'], list), 'Independent exact private lineage review scope required')
    for row in spec['jobs']:
        matrix.exact(row, ('job_ordinal', 'lineage_job_row_sha256'))
    require(scope(report, expected, [row['job_ordinal'] for row in spec['jobs']], spec['disclosure_mode']) == spec,
            'Exact retained review scope differs from current lineage')
    return spec


def _denominator(jobs, occurrences, capacity):
    matching = sum(row['matching_pending_occurrence_count'] > 0 for row in jobs)
    return {'prepared_job_count': len(jobs), 'trace_occurrence_count': len(occurrences),
            'prepared_job_state_counts': _counter(jobs, lineage.JOB_STATES),
            'trace_occurrence_state_counts': _counter(occurrences, lineage.STATES),
            'distinct_matching_pending_job_count': matching,
            'matching_pending_occurrence_count': sum(row['append_candidate'] for row in occurrences),
            'max_selectable_distinct_job_count_with_shared_capacity': min(matching, capacity)}


def project(report, expected, spec, spec_pin):
    packages, jobs, by_job = validate_report(report, expected)
    validate_scope(report, expected, spec, spec_pin)
    exact = spec['disclosure_mode'] == MODES[1]
    selected = {row['job_ordinal'] for row in spec['jobs']}
    capacity = report['remaining_session_capacity']
    visible_jobs, hidden_jobs = [], []
    visible, hidden = [], []
    projected_jobs = []
    package_counts = Counter()
    package_eligible = Counter()
    for number, row in jobs.items():
        local = by_job[number]
        if number not in selected:
            hidden_jobs.append(row)
            hidden.extend(value for value, _ in local)
            continue
        visible_jobs.append(row)
        projected = {key: deepcopy(row[key]) for key in PUBLIC_JOB_FIELDS}
        if exact:
            projected.update({key: deepcopy(row[key]) for key in EXACT_JOB_FIELDS})
            projected['lineage_job_row_sha256'] = digest(row)
        occurrences = []
        for occurrence, pin in local:
            visible.append(occurrence)
            package_counts[occurrence['package_ordinal']] += 1
            package_eligible[occurrence['package_ordinal']] += int(occurrence['append_candidate'])
            projected_occurrence = {key: occurrence[key] for key in PUBLIC_OCCURRENCE_FIELDS}
            if exact:
                projected_occurrence.update({key: occurrence[key] for key in EXACT_OCCURRENCE_FIELDS})
                projected_occurrence['occurrence_row_sha256'] = pin
            occurrences.append(projected_occurrence)
        projected['occurrences'] = occurrences
        projected_jobs.append(projected)
    projected_packages = []
    for number, row in packages.items():
        value = {'package_ordinal': number, 'observation_ordinal': row['observation_ordinal'],
                 'original_occurrence_count': row['traced_job_count'],
                 'selected_occurrence_count': package_counts[number],
                 'omitted_occurrence_count': row['traced_job_count'] - package_counts[number],
                 'selected_matching_pending_occurrence_count': package_eligible[number]}
        if exact:
            value['trace_package_sha256'] = row['trace_package_sha256']
            value['observation_progress_sha256'] = row['observation_progress_sha256']
        projected_packages.append(value)
    result = {
        'format': FORMAT, 'trace_lineage_sha256': expected, 'scope_bytes_sha256': spec_pin,
        'disclosure_mode': spec['disclosure_mode'], 'observation_count': report['observation_count'],
        'original_trace_package_count': len(packages), 'remaining_session_capacity': capacity,
        'original': _denominator(list(jobs.values()), report['occurrences'], capacity),
        'selected': _denominator(visible_jobs, visible, capacity),
        'omitted': _denominator(hidden_jobs, hidden, capacity),
        'packages': projected_packages, 'jobs': projected_jobs,
        'private_stable_source_identifiers_included': exact,
        'private_artifact_digests_included': True, 'decision_authoring_available': exact,
        'capacity_shared_across_selected_and_omitted_jobs': True,
        'all_alternatives_for_each_selected_job_included': True,
        **dict.fromkeys(TRUE_FIELDS, True), **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private scoped lineage view exceeds byte budget')
    return result
