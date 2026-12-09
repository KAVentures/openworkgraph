"""Guard a retained trace package against explicit later review observations.

The existing reconciliation status is authoritative for portfolio state.
The supplied review observation history is authoritative only for the exact
retained review identities supplied to that history, not for whether a more
recent review exists somewhere else. This guard never modifies a review or
infers whether a changed human disposition was legitimate.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as progress_history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-review-guard.v1'
PIN = 'advisory_customer_pilot_clarification_trace_review_guard_sha256'
SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-review-guard-selection.v1'
MAX_BYTES = 2 * 1024 * 1024
MAX_SPEC_BYTES = 256 * 1024
REVIEW_STATES = ('matches_last_supplied_review', 'last_review_binding_not_supplied',
                 'different_last_supplied_review')
STATES = ('pending_matching_review', 'pending_missing_review', 'pending_changed_review',
          'already_retained_exact_trace', 'already_retained_different_trace')
FALSE_FIELDS = ('latest_review_chronology_verified', 'unobserved_reviews_ruled_out',
                'semantic_correctness_verified', 'source_truth_verified', 'question_answered',
                'original_gate_resolved', 'coverage_modified', 'execution_authorized',
                'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _pin(value, field, expected, format_name):
    require(isinstance(value, dict) and value.get('format') == format_name
            and matrix.pin(expected) and value.get(field) == expected
            and digest({key: row for key, row in value.items() if key != field}) == expected,
            'Independent exact retained guard input required')


def _review_state(row, expected):
    if not row['retained_review_supplied']:
        return REVIEW_STATES[1]
    return REVIEW_STATES[0] if row['clarification_review_sha256'] == expected else REVIEW_STATES[2]


def _job_state(status, review_state):
    if status == reconcile.STATES[1]:
        return STATES[3]
    if status == reconcile.STATES[2]:
        return STATES[4]
    require(status == reconcile.STATES[0], 'Unknown existing portfolio reconciliation state')
    return STATES[REVIEW_STATES.index(review_state)]


def project(status, status_pin, history_report, history_pin, snapshots):
    """Derive eligibility from independently reproduced status and review snapshots.

    Caller must independently reproduce both source populations. The last
    supplied observation is explicit, not automatically the latest real review.
    """
    _pin(status, reconcile.PIN, status_pin, reconcile.FORMAT)
    _pin(history_report, history.PIN, history_pin, history.FORMAT)
    require(status['coverage_modified'] is False
            and status['execution_authorized'] is False
            and status['external_distribution_authorized'] is False
            and all(history_report[key] is False for key in history.FALSE_FIELDS),
            'Nonauthorizing source history and reconciliation required')
    require(isinstance(snapshots, (list, tuple))
            and 2 <= len(snapshots) <= progress_history.MAX_SNAPSHOTS
            and len(snapshots) == history_report['snapshot_count'],
            'Complete explicit ordered review snapshot population required')
    pairs = [(value, value[progress.PIN]) for value in snapshots]
    aggregate = progress_history.project(pairs)
    require(aggregate[progress_history.PIN] == history_report['aggregate_progress_history_sha256']
            and [pin for _, pin in pairs] == history_report['snapshot_progress_sha256']
            and aggregate['frozen_population_sha256'] == history_report['frozen_population_sha256']
            and aggregate['prepared_review_package_sha256'] == history_report['prepared_review_package_sha256'],
            'Exact reproduced progress and detailed source history differ')
    indexed = [{row['job_ordinal']: row for row in value['jobs']} for value in snapshots]
    jobs = status['jobs']
    require(isinstance(jobs, list) and 1 <= len(jobs) <= 10
            and status['traced_job_count'] == len(jobs),
            'Exact bounded traced job population required')
    seen, seen_supplements, rows = set(), set(), []
    counts, review_counts, portfolio_counts = Counter(), Counter(), Counter()
    for row in jobs:
        ordinal = matrix.integer(row['job_ordinal'], 1, 10)
        require(ordinal not in seen and ordinal in indexed[0]
                and matrix.pin(row['supplement_sha256'])
                and row['supplement_sha256'] not in seen_supplements,
                'Distinct traced job in frozen review population required')
        seen.add(ordinal)
        seen_supplements.add(row['supplement_sha256'])
        original = indexed[0][ordinal]
        pin = row['clarification_review_sha256']
        require(matrix.pin(pin) and original['retained_review_supplied'] is True
                and all(row[key] == original[key] for key in (
                    'packet_sha256', 'supplement_sha256', 'clarification_intake_sha256',
                    'session_bytes_sha256', 'clarification_review_sha256')),
                'Retained trace must bind exact first supplied review observation')
        require(matrix.pin(row['trace_sha256'])
                and row['state'] in reconcile.STATES
                and row['append_candidate'] is (row['state'] == reconcile.STATES[0])
                and row['execution_authorized'] is False
                and row['question_answered'] is False,
                'Exact nonauthorizing existing reconciliation row required')
        observed = [_review_state(snapshot[ordinal], pin) for snapshot in indexed]
        require(observed[0] == REVIEW_STATES[0], 'Trace preparation review differs')
        latest = indexed[-1][ordinal]
        state = _job_state(row['state'], observed[-1])
        counts[state] += 1
        review_counts[observed[-1]] += 1
        portfolio_counts[row['state']] += 1
        rows.append({
            'job_ordinal': ordinal, 'supplement_sha256': row['supplement_sha256'],
            'trace_sha256': row['trace_sha256'], 'trace_review_sha256': pin,
            'last_supplied_review_sha256': latest['clarification_review_sha256'],
            'last_supplied_declaration_sha256': latest['human_declaration_bytes_sha256'],
            'original_reconciliation_row_sha256': digest(row),
            'last_progress_row_sha256': digest(latest),
            'portfolio_state': row['state'], 'last_review_relation': observed[-1],
            'state': state, 'append_candidate': state == STATES[0],
            'observation_review_relations': observed,
            'different_review_observation_count': observed.count(REVIEW_STATES[2]),
            'missing_review_observation_count': observed.count(REVIEW_STATES[1]),
            'matching_review_observation_count': observed.count(REVIEW_STATES[0]),
            'matching_review_restored_after_different_or_missing_observation':
                observed[-1] == REVIEW_STATES[0] and any(item != REVIEW_STATES[0] for item in observed[:-1]),
            'question_answered': False, 'execution_authorized': False,
        })
    require([row['job_ordinal'] for row in rows] == sorted(seen)
            and all(status['state_counts'][key] == portfolio_counts[key] for key in reconcile.STATES)
            and status['pending_traced_job_count'] == portfolio_counts[reconcile.STATES[0]],
            'Exact original reconciliation state population differs')
    remaining = matrix.integer(status['remaining_session_capacity'], 0, 1000000)
    result = {
        'format': FORMAT, 'reconcile_status_sha256': status_pin, 'source_history_sha256': history_pin,
        'trace_package_sha256': status['trace_package_sha256'],
        'prepared_review_package_sha256': history_report['prepared_review_package_sha256'],
        'first_progress_sha256': pairs[0][1], 'last_supplied_progress_sha256': pairs[-1][1],
        'observation_count': len(snapshots), 'traced_job_count': len(rows),
        'state_counts': {key: counts[key] for key in STATES},
        'last_review_relation_counts': {key: review_counts[key] for key in REVIEW_STATES},
        'pending_traced_job_count': status['pending_traced_job_count'],
        'matching_pending_job_count': counts[STATES[0]],
        'blocked_pending_missing_or_changed_review_count': counts[STATES[1]] + counts[STATES[2]],
        'remaining_session_capacity': remaining,
        'max_selectable_matching_job_count': min(remaining, counts[STATES[0]]),
        'jobs': rows,
        'last_observation_is_explicit_not_independently_latest': True,
        'missing_binding_does_not_establish_revocation': True,
        'guard_is_additional_not_business_approval': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private trace review guard exceeds byte budget')
    return result


def selection(guard, expected, status, choices):
    _pin(guard, PIN, expected, FORMAT)
    status_pin = guard['reconcile_status_sha256']
    _pin(status, reconcile.PIN, status_pin, reconcile.FORMAT)
    require(isinstance(choices, (list, tuple))
            and 1 <= len(choices) <= guard['max_selectable_matching_job_count'],
            'Explicit matching pending trace job selection required within capacity')
    by_job = {row['job_ordinal']: row for row in guard['jobs']}
    original = {row['job_ordinal']: row for row in status['jobs']}
    selected, existing, seen = [], [], set()
    for choice in choices:
        require(isinstance(choice, (tuple, list)) and len(choice) == 2,
                'Exact guarded job ordinal and row digest required')
        ordinal, pin = choice
        matrix.integer(ordinal, 1, 10)
        require(ordinal in by_job and ordinal not in seen
                and by_job[ordinal]['append_candidate'] is True
                and by_job[ordinal]['state'] == STATES[0]
                and matrix.pin(pin) and digest(by_job[ordinal]) == pin,
                'Selected traced job missing, changed, repeated or no longer pending')
        row = by_job[ordinal]
        original_pin = row['original_reconciliation_row_sha256']
        require(ordinal in original and digest(original[ordinal]) == original_pin,
                'Original reconciler job identity changed')
        seen.add(ordinal)
        selected.append({'job_ordinal': ordinal, 'guard_row_sha256': pin})
        existing.append((ordinal, original_pin))
    original_spec = reconcile.selection(status, status_pin, existing)
    result = {'format': SPEC, 'guard_sha256': expected, 'selected_jobs': selected,
              'existing_reconciliation_selection': original_spec,
              'existing_reconciliation_selection_sha256': digest(original_spec),
              'selection_order_is_declared_retained_arrival_order': True}
    require(len(canonical(result)) <= MAX_SPEC_BYTES, 'Guarded trace selection exceeds byte limit')
    return result


def validate_selection(guard, expected, status, spec, spec_pin):
    matrix.exact(spec, ('format', 'guard_sha256', 'selected_jobs', 'existing_reconciliation_selection',
                        'existing_reconciliation_selection_sha256',
                        'selection_order_is_declared_retained_arrival_order'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SPEC,
            'Independent exact guarded trace selection required')
    require(isinstance(spec['selected_jobs'], list), 'Explicit guarded trace selection roster required')
    choices = []
    for row in spec['selected_jobs']:
        matrix.exact(row, ('job_ordinal', 'guard_row_sha256'))
        choices.append((row['job_ordinal'], row['guard_row_sha256']))
    require(selection(guard, expected, status, choices) == spec,
            'Guarded trace selection differs from independently current review and portfolio')
    return spec['existing_reconciliation_selection'], spec['existing_reconciliation_selection_sha256']
