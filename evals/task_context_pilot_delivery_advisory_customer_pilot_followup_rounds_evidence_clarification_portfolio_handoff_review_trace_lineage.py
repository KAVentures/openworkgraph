"""Explicit multi-package trace reconciliation against a frozen review history.

A trace occurrence is a specific job in a specific independently reproduced
trace package, bound to one explicitly declared observation. Multiple
occurrences may refer to an identical trace, or incompatible alternative
traces, for the same prepared job. No occurrence is automatically selected,
deduplicated, ranked or presumed newer. Selection is by exact occurrence
digest and must be unique by original prepared job.

The existing portfolio transition remains the authoritative source-bound
append. This projection does not establish source truth or review chronology.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as progress_history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-lineage.v1'
PIN = 'advisory_customer_pilot_clarification_trace_lineage_sha256'
SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-lineage-selection.v1'
MAX_PACKAGES = 12
MAX_BYTES = 16 * 1024 * 1024
MAX_SPEC_BYTES = 256 * 1024
MAX_OCCURRENCES = 120
RELATIONS = ('matches_last_supplied_review', 'last_review_not_supplied', 'different_last_supplied_review')
STATES = ('pending_matching_review', 'pending_missing_review', 'pending_changed_review',
          'already_retained_exact_trace', 'already_retained_different_trace')
JOB_STATES = ('no_supplied_trace_package', 'pending_no_matching_occurrence',
              'pending_one_matching_occurrence', 'pending_multiple_matching_occurrences',
              'already_retained')
FALSE_FIELDS = ('automatic_selection_performed', 'semantic_relevance_inferred',
                'source_truth_verified', 'latest_review_chronology_verified',
                'unobserved_reviews_ruled_out', 'question_answered',
                'original_gate_resolved', 'coverage_modified',
                'execution_authorized', 'external_distribution_authorized')
IDENTITY_FIELDS = ('packet_sha256', 'supplement_sha256', 'clarification_intake_sha256',
                   'session_bytes_sha256', 'clarification_review_sha256')
TRANSITION_FIELDS = ('plan_ordinal', 'continuation_ordinal', 'packet_sha256',
                     'supplement_sha256', 'selection_bytes_sha256',
                     'clarification_intake_sha256', 'response_sha256',
                     'clarification_review_sha256', 'trace_sha256',
                     'selected_source_membership_count')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _sealed(value, field, expected, format_name):
    require(isinstance(value, dict) and value.get('format') == format_name
            and matrix.pin(expected) and value.get(field) == expected
            and digest({key: row for key, row in value.items() if key != field}) == expected,
            'Independent exact retained trace lineage input required')


def _counts(counter, states):
    return {state: counter[state] for state in states}


def _history(report, expected, snapshots):
    _sealed(report, history.PIN, expected, history.FORMAT)
    require(all(report.get(key) is False for key in history.FALSE_FIELDS)
            and isinstance(snapshots, (list, tuple))
            and 2 <= len(snapshots) <= progress_history.MAX_SNAPSHOTS
            and len(snapshots) == report['snapshot_count'],
            'Complete nonauthorizing explicit source observation history required')
    pairs = [(value, value[progress.PIN]) for value in snapshots]
    aggregate = progress_history.project(pairs)
    require(aggregate[progress_history.PIN] == report['aggregate_progress_history_sha256']
            and [pin for _, pin in pairs] == report['snapshot_progress_sha256']
            and aggregate['frozen_population_sha256'] == report['frozen_population_sha256']
            and aggregate['prepared_review_package_sha256'] == report['prepared_review_package_sha256'],
            'Exact source history and retained progress population differs')
    return [{row['job_ordinal']: row for row in value['jobs']} for value in snapshots]


def _prepared(current, expected, frozen):
    _sealed(current, portfolio.PIN, expected, portfolio.FORMAT)
    require(current['execution_authorized'] is False
            and current['external_distribution_authorized'] is False,
            'Nonauthorizing independently current portfolio required')
    by_pin = {}
    for plan in current['plans']:
        for row in plan['supplements']:
            pin = row['supplement_sha256']
            require(matrix.pin(pin) and pin not in by_pin, 'Repeated current prepared supplement')
            by_pin[pin] = (plan, row)
    result = {}
    for ordinal, original in frozen.items():
        pin = original['supplement_sha256']
        require(pin in by_pin and by_pin[pin][1]['packet_sha256'] == original['packet_sha256'],
                'Frozen prepared review job is absent from current portfolio')
        plan, row = by_pin[pin]
        state, completion = row['state'], row['retained_session']
        require((state == portfolio.STATES[0] and completion is None)
                or (state == portfolio.STATES[1] and isinstance(completion, dict)),
                'Exact current portfolio retention state required')
        result[ordinal] = {
            'job_ordinal': ordinal, 'packet_sha256': original['packet_sha256'],
            'supplement_sha256': pin, 'plan_ordinal': plan['plan_ordinal'],
            'continuation_ordinal': row['continuation_ordinal'],
            'portfolio_pending': state == portfolio.STATES[0],
            'retained_session_ordinal': completion['combined_session_ordinal'] if completion else None,
            'retained_review_sha256': completion['clarification_review_sha256'] if completion else None,
            'retained_trace_sha256': completion['trace_sha256'] if completion else None,
        }
    return result


def _relation(last, review_pin):
    if not last['retained_review_supplied']:
        return RELATIONS[1]
    return RELATIONS[0] if last['clarification_review_sha256'] == review_pin else RELATIONS[2]


def _state(portfolio_state, relation):
    if portfolio_state == reconcile.STATES[1]:
        return STATES[3]
    if portfolio_state == reconcile.STATES[2]:
        return STATES[4]
    require(portfolio_state == reconcile.STATES[0], 'Unknown authoritative reconciliation state')
    return STATES[RELATIONS.index(relation)]


def _occurrence(package_ordinal, observation, status, row, original, last):
    require(original['retained_review_supplied'] is True
            and all(row[key] == original[key] for key in IDENTITY_FIELDS)
            and row['job_ordinal'] == original['job_ordinal']
            and row['append_candidate'] is (row['state'] == reconcile.STATES[0])
            and row['question_answered'] is False and row['execution_authorized'] is False,
            'Trace occurrence differs from exact bound review observation')
    relation = _relation(last, row['clarification_review_sha256'])
    state = _state(row['state'], relation)
    result = {
        'package_ordinal': package_ordinal, 'observation_ordinal': observation,
        'trace_package_sha256': status['trace_package_sha256'],
        'reconcile_status_sha256': status[reconcile.PIN],
        'reconcile_status_row_sha256': digest(row),
        'job_ordinal': row['job_ordinal'],
        **{key: row[key] for key in TRANSITION_FIELDS},
        'session_bytes_sha256': row['session_bytes_sha256'],
        'trace_specification_bytes_sha256': row['trace_specification_bytes_sha256'],
        'last_supplied_review_sha256': last['clarification_review_sha256'],
        'last_progress_row_sha256': digest(last),
        'last_review_relation': relation,
        'portfolio_state': row['state'], 'state': state,
        'append_candidate': state == STATES[0],
        'question_answered': False, 'execution_authorized': False,
    }
    return result


def _job_status(original, last, occurrences):
    eligible = [row for row in occurrences if row['append_candidate']]
    if not occurrences:
        state = JOB_STATES[0]
    elif not original['portfolio_pending']:
        state = JOB_STATES[4]
    elif not eligible:
        state = JOB_STATES[1]
    elif len(eligible) == 1:
        state = JOB_STATES[2]
    else:
        state = JOB_STATES[3]
    counts = Counter(row['state'] for row in occurrences)
    return {
        **original, 'last_supplied_review_sha256': last['clarification_review_sha256'],
        'last_review_binding_supplied': last['retained_review_supplied'],
        'state': state, 'trace_occurrence_count': len(occurrences),
        'trace_occurrence_state_counts': _counts(counts, STATES),
        'matching_pending_occurrence_count': len(eligible),
        'distinct_matching_pending_trace_count': len({row['trace_sha256'] for row in eligible}),
        'multiple_matching_occurrences_require_explicit_choice': len(eligible) > 1,
        'matching_occurrence_row_sha256s': [digest(row) for row in eligible],
    }


def project(current, current_pin, history_report, history_pin, snapshots, packages):
    """Compare explicit package occurrences, not inferred ancestry.

    packages contains ordered (observation_ordinal, package_digest,
    independently reproduced standard trace jobs) tuples. Identical trace
    contents in distinct packages remain distinct explicit occurrences.
    """
    indexed = _history(history_report, history_pin, snapshots)
    frozen = _prepared(current, current_pin, indexed[0])
    require(isinstance(packages, (list, tuple)) and 1 <= len(packages) <= MAX_PACKAGES,
            'Explicit bounded trace package roster required')
    package_rows, occurrences, statuses = [], [], []
    by_job = {ordinal: [] for ordinal in frozen}
    seen_packages = set()
    seen_trace_identities = {}
    states = Counter()
    for package_ordinal, entry in enumerate(packages, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 3,
                'Exact observation, trace package digest and reproduced jobs required')
        observation, package_pin, jobs = entry
        matrix.integer(observation, 1, len(indexed))
        require(matrix.pin(package_pin) and package_pin not in seen_packages,
                'Distinct retained trace package digest required')
        seen_packages.add(package_pin)
        status = reconcile.project(current, current_pin, package_pin, jobs)
        statuses.append(status)
        local = []
        for row in status['jobs']:
            ordinal = row['job_ordinal']
            require(ordinal in frozen, 'Trace package contains a foreign prepared job')
            occurrence = _occurrence(package_ordinal, observation, status, row,
                                     indexed[observation - 1][ordinal], indexed[-1][ordinal])
            trace_key = (ordinal, row['trace_sha256'])
            identity = tuple(row[key] for key in (*TRANSITION_FIELDS, 'session_bytes_sha256',
                                                  'trace_specification_bytes_sha256'))
            require(trace_key not in seen_trace_identities or seen_trace_identities[trace_key] == identity,
                    'Repeated trace identity binds inconsistent session evidence')
            seen_trace_identities[trace_key] = identity
            local.append(occurrence)
            occurrences.append(occurrence)
            by_job[ordinal].append(occurrence)
            states[occurrence['state']] += 1
        require(len(occurrences) <= MAX_OCCURRENCES, 'Combined trace occurrence budget exceeded')
        package_rows.append({
            'package_ordinal': package_ordinal, 'observation_ordinal': observation,
            'observation_progress_sha256': snapshots[observation - 1][progress.PIN],
            'trace_package_sha256': package_pin,
            'reconcile_status_sha256': status[reconcile.PIN],
            'traced_job_count': len(local),
            'matching_pending_occurrence_count': sum(row['append_candidate'] for row in local),
            'occurrence_row_sha256s': [digest(row) for row in local],
        })
    jobs = [_job_status(original, indexed[-1][ordinal], by_job[ordinal])
            for ordinal, original in frozen.items()]
    job_states = Counter(row['state'] for row in jobs)
    matching_jobs = sum(row['matching_pending_occurrence_count'] > 0 for row in jobs)
    capacity = matrix.integer(current['remaining_session_capacity'], 0, 1000000)
    result = {
        'format': FORMAT, 'current_portfolio_sha256': current_pin,
        'current_coverage_sha256': current['current_coverage_sha256'],
        'baseline_coverage_sha256': current['baseline_coverage_sha256'],
        'source_history_sha256': history_pin,
        'prepared_review_package_sha256': history_report['prepared_review_package_sha256'],
        'frozen_population_sha256': history_report['frozen_population_sha256'],
        'last_supplied_progress_sha256': snapshots[-1][progress.PIN],
        'observation_count': len(snapshots), 'trace_package_count': len(package_rows),
        'prepared_job_count': len(jobs), 'trace_occurrence_count': len(occurrences),
        'trace_occurrence_state_counts': _counts(states, STATES),
        'prepared_job_state_counts': _counts(job_states, JOB_STATES),
        'distinct_matching_pending_job_count': matching_jobs,
        'matching_pending_occurrence_count': states[STATES[0]],
        'remaining_session_capacity': capacity,
        'max_selectable_distinct_job_count': min(matching_jobs, capacity),
        'packages': package_rows, 'jobs': jobs, 'occurrences': occurrences,
        'package_order_is_declared_not_chronology': True,
        'last_observation_is_explicit_not_independently_latest': True,
        'multiple_matching_occurrences_are_not_automatically_resolved': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private trace lineage exceeds byte budget')
    return result, statuses


def _lookup(status, expected):
    _sealed(status, PIN, expected, FORMAT)
    require(all(status.get(key) is False for key in FALSE_FIELDS),
            'Nonauthorizing exact trace lineage required')
    rows = status['occurrences']
    require(isinstance(rows, list) and len(rows) == status['trace_occurrence_count'] <= MAX_OCCURRENCES,
            'Exact bounded occurrence population required')
    lookup = {(row['package_ordinal'], row['job_ordinal']): row for row in rows}
    require(len(lookup) == len(rows), 'Repeated exact trace occurrence')
    return lookup


def selection(status, expected, choices):
    lookup = _lookup(status, expected)
    require(isinstance(choices, (list, tuple))
            and 1 <= len(choices) <= status['max_selectable_distinct_job_count'],
            'Explicit bounded matching pending occurrence selection required')
    selected, seen_jobs = [], set()
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == 3,
                'Explicit package ordinal, job ordinal and occurrence digest required')
        package, job, pin = choice
        matrix.integer(package, 1, status['trace_package_count'])
        matrix.integer(job, 1, 10)
        require((package, job) in lookup and job not in seen_jobs
                and matrix.pin(pin), 'Distinct exact prepared job selection required')
        row = lookup[(package, job)]
        require(row['append_candidate'] is True and row['state'] == STATES[0]
                and digest(row) == pin, 'Selected occurrence is stale, blocked or changed')
        seen_jobs.add(job)
        selected.append({'package_ordinal': package, 'job_ordinal': job,
                         'occurrence_row_sha256': pin})
    spec = {'format': SPEC, 'trace_lineage_sha256': expected, 'selected_occurrences': selected,
            'selection_order_is_declared_retained_arrival_order': True}
    require(len(canonical(spec)) <= MAX_SPEC_BYTES, 'Private multi-package trace selection exceeds byte limit')
    return spec


def validate_selection(status, expected, spec, spec_pin):
    matrix.exact(spec, ('format', 'trace_lineage_sha256', 'selected_occurrences',
                        'selection_order_is_declared_retained_arrival_order'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SPEC,
            'Independent exact multi-package trace selection required')
    require(isinstance(spec['selected_occurrences'], list), 'Explicit occurrence roster required')
    choices = []
    for row in spec['selected_occurrences']:
        matrix.exact(row, ('package_ordinal', 'job_ordinal', 'occurrence_row_sha256'))
        choices.append((row['package_ordinal'], row['job_ordinal'], row['occurrence_row_sha256']))
    require(selection(status, expected, choices) == spec,
            'Exact retained multi-package selection differs from current lineage')
    lookup = _lookup(status, expected)
    return [lookup[(package, job)] for package, job, _ in choices]


def validate_transition(status, spec, spec_pin, result, transition):
    chosen = validate_selection(status, status[PIN], spec, spec_pin)
    require(transition['previous_portfolio_sha256'] == status['current_portfolio_sha256']
            and transition['previous_coverage_sha256'] == status['current_coverage_sha256']
            and transition['current_portfolio_sha256'] == result[portfolio.PIN]
            and transition['previous_session_prefix_preserved'] is True
            and transition['previous_index_modified'] is False,
            'Exact authoritative portfolio transition differs from selected lineage')
    actual = transition['newly_retained_sessions']
    require(len(actual) == len(chosen) == transition['new_session_count'],
            'Exact multi-package selected transition population differs')
    for before, after in zip(chosen, actual):
        require(all(before[key] == after[key] for key in TRANSITION_FIELDS),
                'Portfolio transition contains different selected trace evidence or arrival order')
    return chosen
