"""Compare independently retained releases of the same frozen cohort.

A release transition is a custody comparison, not a time-ordered experiment.
No missing outcome is imputed and no change is treated as causal impact.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_matched_control as control
from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair

FORMAT = 'openworkgraph.delivery-advisory-investigation-cohort-revision.v1'
PIN = 'advisory_investigation_cohort_revision_sha256'
POLICIES = ('report_all_changes', 'require_exact_retention')
CHANGES = ('report_absent_both', 'report_first_retained', 'report_no_longer_retained',
           'same_exact_report', 'source_changed_same_endpoint', 'endpoint_changed')
SUCCESS = 'declared_change_criterion_met'
ENDPOINT_KEYS = ('baseline_snapshot_sha256', 'followup_snapshot_sha256',
                 'baseline_task_evidence_sha256', 'followup_task_evidence_sha256',
                 'baseline', 'followup', 'matched_comparison_sha256')
require = cohort.require


def _change(before, after):
    left, right = before['outcome_report_sha256'], after['outcome_report_sha256']
    if left is None:
        return CHANGES[0] if right is None else CHANGES[1]
    if right is None:
        return CHANGES[2]
    if left == right:
        require(before == after, 'Same report digest has inconsistent case contents')
        return CHANGES[3]
    if all(before[key] == after[key] for key in ENDPOINT_KEYS):
        return CHANGES[4]
    return CHANGES[5]


def _row(original, before, after):
    change = _change(before, after)
    left, right = before['pair_comparable'], after['pair_comparable']
    success_before = before['disposition'] == SUCCESS
    success_after = after['disposition'] == SUCCESS
    return {
        'case_id': original['case_id'], 'group_id': original['group_id'],
        'change': change,
        'previous_outcome_report_sha256': before['outcome_report_sha256'],
        'current_outcome_report_sha256': after['outcome_report_sha256'],
        'previous_case_sha256': cohort.digest(before),
        'current_case_sha256': cohort.digest(after),
        'previous_disposition': before['disposition'],
        'current_disposition': after['disposition'],
        'previous_pair_comparable': left, 'current_pair_comparable': right,
        'newly_comparable': not left and right,
        'no_longer_comparable': left and not right,
        'newly_declared_success': not success_before and success_after,
        'no_longer_declared_success': success_before and not success_after,
    }


def _summary(rows):
    n = len(rows)
    counts = dict.fromkeys(CHANGES, 0)
    counts.update(Counter(row['change'] for row in rows))
    previous_success = sum(row['previous_disposition'] == SUCCESS for row in rows)
    current_success = sum(row['current_disposition'] == SUCCESS for row in rows)
    return {
        'frozen_case_count': n, 'change_counts': counts,
        'previous_comparable_count': sum(row['previous_pair_comparable'] for row in rows),
        'current_comparable_count': sum(row['current_pair_comparable'] for row in rows),
        'newly_comparable_count': sum(row['newly_comparable'] for row in rows),
        'no_longer_comparable_count': sum(row['no_longer_comparable'] for row in rows),
        'newly_declared_success_count': sum(row['newly_declared_success'] for row in rows),
        'no_longer_declared_success_count': sum(row['no_longer_declared_success'] for row in rows),
        'previous_declared_success_fraction_all_frozen_cases': cohort._ratio(previous_success, n),
        'current_declared_success_fraction_all_frozen_cases': cohort._ratio(current_success, n),
        'declared_success_fraction_change_all_frozen_cases': cohort._ratio(current_success - previous_success, n),
    }


def compare(spec, spec_pin, previous, previous_pin, current, current_pin, *,
            policy='report_all_changes'):
    """Report losses, replacements and newly retained cases without changing the roster.

    Callers must independently reproduce both source cohort reports. The pure
    projection checks their internal digest, roster, arithmetic and summaries.
    Strict retention permits only unchanged cases and additions of missing reports.
    """
    cohort.validate(spec)
    require(pair.pin(spec_pin) and cohort.digest(spec) == spec_pin,
            'Independent exact frozen cohort specification required')
    require(policy in POLICIES, 'Unknown cohort revision policy')
    old = control._source(spec, spec_pin, previous, previous_pin)
    new = control._source(spec, spec_pin, current, current_pin)
    rows = [_row(original, old[original['case_id']], new[original['case_id']])
            for original in spec['cases']]
    preserved = all(row['change'] in CHANGES[:2] or row['change'] == CHANGES[3] for row in rows)
    require(policy != 'require_exact_retention' or preserved,
            'Previously retained cohort report lost or replaced')
    result = {
        'format': FORMAT, 'cohort_specification_sha256': spec_pin,
        'previous_cohort_sha256': previous_pin, 'current_cohort_sha256': current_pin,
        'policy': policy, 'previous_retained_reports_preserved': preserved,
        'summary': _summary(rows),
        'groups': [{'group_id': group['group_id'],
                    **_summary([row for row in rows if row['group_id'] == group['group_id']])}
                   for group in spec['groups']],
        'cases': rows,
        **dict.fromkeys(cohort.FALSE_FIELDS, False),
        'chronological_order_verified': False, 'causal_effect_established': False,
        'case_independence_verified': False, 'resolved_original_action_count': 0,
    }
    result[PIN] = cohort.digest(result)
    require(len(cohort.canonical(result)) <= cohort.MAX_REPORT_BYTES,
            'Cohort revision exceeds byte budget')
    return result
