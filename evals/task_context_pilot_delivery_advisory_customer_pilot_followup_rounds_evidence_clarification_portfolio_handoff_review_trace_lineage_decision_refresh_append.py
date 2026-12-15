"""Authoritative append audit for a freshly refreshed human decision.

Unlike an ordinary selection, a refreshed decision binds a prior decision
package, two explicit lineage observations and an independently retained
new human resolution. No stale selection is transferred. Source-bound
callers reproduce the original refresh package before invoking this
projection, then independently reproduce the current portfolio append.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as append
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-refresh-append-audit.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_refresh_append_audit_sha256'
MAX_BYTES = 8 * 1024 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*append.FALSE_FIELDS, *refresh.FALSE_FIELDS)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def project(refresh_status, refresh_pin, refresh_selection, refresh_selection_pin,
            refresh_result, refresh_result_pin, refresh_package_pin, current,
            current_pin, ordinary, ordinary_pin, next_portfolio, transition):
    """Validate refresh outcome by exact recomputation, then audit the transition.

    The caller must independently retain and reproduce source artifacts.
    This pure projection validates the explicit refresh and append
    relationship; it does not treat the supplied digests as proof of
    who authored a decision or of the latest external review state.
    """
    require(matrix.pin(refresh_package_pin), 'Independent retained refresh package digest required')
    lineage._sealed(refresh_status, refresh.PIN, refresh_pin, refresh.FORMAT)
    lineage._sealed(refresh_result, refresh.RESULT_PIN, refresh_result_pin, refresh.RESULT)
    require(all(refresh_status.get(key) is False for key in refresh.FALSE_FIELDS)
            and all(refresh_result.get(key) is False for key in refresh.FALSE_FIELDS)
            and refresh_status['current_trace_lineage_sha256'] == current_pin,
            'Exact nonauthorizing current refresh required')
    _, jobs, _ = view.validate_report(current, current_pin)
    rebuilt, selected = refresh.resolve(refresh_status, refresh_pin, current, current_pin,
                                        refresh_selection, refresh_selection_pin)
    require(rebuilt == refresh_result and rebuilt[refresh.RESULT_PIN] == refresh_result_pin
            and selected is not None and selected == ordinary
            and matrix.pin(ordinary_pin) and digest(ordinary) == ordinary_pin
            and refresh_result['ordinary_lineage_selection_bytes_sha256'] == ordinary_pin,
            'Exact original refresh outcome with nonempty ordinary selection required')
    chosen = lineage.validate_selection(current, current_pin, ordinary, ordinary_pin)
    chosen_by_job = {row['job_ordinal']: row for row in chosen}
    outcome_rows = refresh_result['jobs']
    outcomes = {row['job_ordinal']: row for row in outcome_rows}
    history = {row['job_ordinal']: row for row in refresh_status['jobs']}
    require(list(history) == list(jobs)
            and len(outcomes) == len(outcome_rows) == refresh_result['resolved_job_count']
            and len(chosen) == refresh_result['selected_job_count']
            and len(jobs) == refresh_result['prepared_job_count']
            and set(chosen_by_job) <= set(outcomes) <= set(jobs),
            'Exact refresh and frozen prepared job denominator differs')
    rows, counts = append._transition_rows(current, ordinary, ordinary_pin, next_portfolio,
                                           transition, jobs, outcomes, chosen, chosen_by_job)
    require(counts[append.STATES[1]] == refresh_result['deferred_job_count']
            and counts[append.STATES[2]] == refresh_result['outside_previous_scope_count'],
            'Exact refreshed decision deferral and outside-scope denominator differs')
    relation_counts = Counter()
    for row in rows:
        number = row['job_ordinal']
        old, outcome = history[number], outcomes.get(number)
        require(old['current_lineage_job_row_sha256'] == row['original_lineage_job_row_sha256']
                and old['refresh_decision_required'] is (outcome is not None),
                'Exact prior decision scope or current prepared job identity differs')
        relation = outcome['selection_relation'] if outcome is not None else None
        if outcome is not None:
            relation_counts[relation] += 1
            require(outcome['selected_occurrence_row_sha256'] == row['selected_occurrence_row_sha256']
                    and outcome['selected_trace_sha256'] == row['selected_trace_sha256']
                    and outcome['declared_arrival_ordinal'] == row['declared_arrival_ordinal'],
                    'Refreshed human selection and authoritative append differ')
        row.update(previous_refresh_state=old['state'],
                   previous_human_decision_supplied=old['previous_decision_supplied'],
                   previous_selected_trace_sha256=old['previous_trace_sha256'],
                   previous_selected_occurrence_row_sha256=old['previous_occurrence_row_sha256'],
                   refresh_job_row_sha256=digest(old),
                   refreshed_selection_relation=relation)
    require({state: relation_counts[state] for state in refresh.SELECTION_RELATIONS}
            == refresh_result['selection_relation_counts'],
            'Exact refreshed selection relation denominator differs')
    result = {
        'format': FORMAT, 'original_refresh_package_sha256': refresh_package_pin,
        'original_decision_package_sha256': refresh_status['previous_decision_package_sha256'],
        'original_decision_result_sha256': refresh_status['previous_decision_result_sha256'],
        'previous_trace_lineage_sha256': refresh_status['previous_trace_lineage_sha256'],
        'current_trace_lineage_sha256': current_pin, 'decision_refresh_sha256': refresh_pin,
        'refresh_selection_bytes_sha256': refresh_selection_pin,
        'refresh_result_sha256': refresh_result_pin, 'ordinary_lineage_selection_bytes_sha256': ordinary_pin,
        'previous_portfolio_sha256': current['current_portfolio_sha256'],
        'next_portfolio_sha256': next_portfolio[portfolio.PIN],
        'previous_coverage_sha256': current['current_coverage_sha256'],
        'next_coverage_sha256': next_portfolio['current_coverage_sha256'],
        'portfolio_transition_sha256': transition[portfolio.TRANSITION_PIN],
        'prepared_job_count': len(rows), 'job_state_counts': {state: counts[state] for state in append.STATES},
        'new_session_count': len(chosen), 'explicitly_deferred_job_count': counts[append.STATES[1]],
        'outside_previous_scope_count': counts[append.STATES[2]],
        'previous_session_capacity': current['remaining_session_capacity'],
        'next_session_capacity': next_portfolio['remaining_session_capacity'],
        'selection_relation_counts': {state: relation_counts[state] for state in refresh.SELECTION_RELATIONS},
        'declared_arrival_job_ordinals': [row['job_ordinal'] for row in chosen],
        'jobs': rows, 'all_refreshed_selected_occurrences_matched_transition': True,
        'nonselected_job_retention_preserved': True, 'previous_session_prefix_preserved': True,
        'prior_decisions_not_automatically_reapplied': True,
        'selection_order_is_declared_retained_arrival_order': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private refresh append audit exceeds byte budget')
    return result
