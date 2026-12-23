"""Read-only status of one exact prepared continuation plan.

Preparation is not sending, returning, reviewing, or reconciling.
Only independently retained session bindings in the current coverage
index count as completed. Outstanding supplements are never inferred
to have been transmitted or lost. No external actions are authorized.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-status.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_status_sha256'
MAX_BYTES = 16 * 1024 * 1024
STATES = ('prepared_no_retained_session', 'retained_session_reconciled')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _project(base_sources, retained_sources, requested, requested_pin, material,
             spec, spec_pin, plan_pin, *, baseline, current):
    require(isinstance(base_sources, list) and isinstance(retained_sources, list)
            and 2 <= len(base_sources) <= coverage.MAX_SESSIONS
            and len(base_sources) + len(retained_sources) <= coverage.MAX_SESSIONS,
            'Explicit bounded continuation status population required')
    n = len(base_sources)
    require(baseline['session_count'] == n
            and current['session_count'] == n + len(retained_sources)
            and current['sessions'][:n] == baseline['sessions'],
            'Exact continuation baseline session prefix differs')
    context = continuation._context(baseline, baseline[coverage.PIN], requested, requested_pin, material)
    plan, _ = continuation._project(context, spec, spec_pin)
    require(matrix.pin(plan_pin) and plan[continuation.PIN] == plan_pin,
            'Independent exact original continuation plan required')
    completed = []
    reconciliation_pin = None
    if retained_sources:
        cumulative, _ = append._project(
            base_sources, retained_sources, requested, requested_pin, material, spec, spec_pin, plan_pin,
            previous_report=baseline, combined_report=current, require_ordinal_order=False)
        completed = cumulative['completed']
        reconciliation_pin = cumulative[append.PIN]
    else:
        require(current == baseline, 'Current coverage differs without any retained continuation sessions')
    completed_by_ordinal = {row['continuation_ordinal']: row for row in completed}
    require(len(completed_by_ordinal) == len(retained_sources),
            'Retained continuation session population differs')
    original_members = append._pairs(baseline)
    current_members = append._pairs(current)
    rows = []
    for planned in plan['supplements']:
        ordinal = planned['ordinal']
        retained = completed_by_ordinal.get(ordinal)
        memberships = []
        for member in planned['selected_memberships']:
            pair = member['item_id'], member['source_reference_sha256']
            before, after = original_members[pair], current_members[pair]
            require(not before['selected_session_ordinals'], 'Prepared membership was previously selected')
            if retained is None:
                require(before == after, 'Pending prepared membership changed without retained session')
            else:
                require(after['selected_session_ordinals'] == [retained['combined_session_ordinal']]
                        and after['cited_session_ordinals'] in ([], after['selected_session_ordinals']),
                        'Retained supplement membership differs from exact current coverage')
            memberships.append({**deepcopy(member),
                                'retained_session_ordinal': retained['combined_session_ordinal'] if retained else None,
                                'cited_in_retained_session': bool(after['cited_session_ordinals']),
                                'source_truth_verified': False})
        rows.append({'continuation_ordinal': ordinal,
                     'original_packet_ordinal': planned['original_packet_ordinal'],
                     'packet_sha256': planned['packet_sha256'],
                     'selection_bytes_sha256': planned['selection_bytes_sha256'],
                     'supplement_sha256': planned['supplement_sha256'],
                     'supplement_bytes_sha256': planned['supplement_bytes_sha256'],
                     'supplement_byte_count': planned['supplement_byte_count'],
                     'state': STATES[1] if retained else STATES[0],
                     'selected_source_membership_count': len(memberships),
                     'cited_source_membership_count': sum(row['cited_in_retained_session'] for row in memberships),
                     'retained_session': deepcopy(retained),
                     'memberships': memberships, 'transmission_verified': False,
                     'question_answered': False, 'external_distribution_authorized': False})
    pending = [row for row in rows if row['state'] == STATES[0]]
    retained_rows = [row for row in rows if row['state'] == STATES[1]]
    reconciled_count = sum(row['selected_source_membership_count'] for row in retained_rows)
    pending_count = sum(row['selected_source_membership_count'] for row in pending)
    require(reconciled_count + pending_count == plan['explicitly_selected_source_membership_count']
            and current['selected_source_membership_count'] - baseline['selected_source_membership_count'] == reconciled_count,
            'Prepared and reconciled continuation membership totals differ')
    capacity = coverage.MAX_SESSIONS - current['session_count']
    report = {'format': FORMAT, 'baseline_coverage_sha256': baseline[coverage.PIN],
              'current_coverage_sha256': current[coverage.PIN],
              'continuation_sha256': plan_pin, 'continuation_specification_bytes_sha256': spec_pin,
              'question_drilldown_sha256': requested_pin, 'cumulative_append_sha256': reconciliation_pin,
              'frozen_inventory_count': baseline['frozen_inventory_count'],
              'baseline_session_count': n, 'current_session_count': current['session_count'],
              'prepared_supplement_count': len(rows), 'retained_supplement_count': len(retained_rows),
              'pending_supplement_count': len(pending), 'remaining_session_capacity': capacity,
              'pending_supplement_count_exceeding_remaining_session_capacity': max(0, len(pending) - capacity),
              'prepared_source_membership_count': plan['explicitly_selected_source_membership_count'],
              'reconciled_source_membership_count': reconciled_count,
              'pending_source_membership_count': pending_count,
              'current_unselected_source_membership_count': current['unselected_source_membership_count'],
              'unselected_memberships_outside_this_plan_count': current['unselected_source_membership_count'] - pending_count,
              'prepared_supplement_byte_count': plan['total_supplement_byte_count'],
              'pending_supplement_byte_count': sum(row['supplement_byte_count'] for row in pending),
              'retained_supplement_byte_count': sum(row['supplement_byte_count'] for row in retained_rows),
              'retained_arrival_order': [row['continuation_ordinal'] for row in completed],
              'supplements': rows, 'all_prepared_supplements_have_retained_sessions': not pending,
              'transmission_verified': False, 'recipient_authenticated': False,
              'pending_supplements_counted_as_selected': False, 'coverage_modified': False,
              'source_truth_verified': False, 'question_answered': False,
              'original_gate_resolved': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'atomic_source_snapshot_established': False}
    require(report['unselected_memberships_outside_this_plan_count'] >= 0,
            'Pending source memberships exceed current unselected denominator')
    report[PIN] = digest(report)
    require(len(canonical(report)) <= MAX_BYTES, 'Private continuation status exceeds byte budget')
    return report


def project(base_sources, retained_sources, requested, requested_pin, material, spec, spec_pin, plan_pin):
    require(isinstance(base_sources, list) and isinstance(retained_sources, list),
            'Explicit baseline and retained session populations required')
    baseline = coverage.project(base_sources)
    current = coverage.project(base_sources + retained_sources) if retained_sources else baseline
    return _project(base_sources, retained_sources, requested, requested_pin, material, spec, spec_pin, plan_pin,
                    baseline=baseline, current=current)


def validate_report(base_sources, retained_sources, requested, requested_pin, material,
                    spec, spec_pin, plan_pin, report, expected):
    require(matrix.pin(expected) and report.get(PIN) == expected
            and project(base_sources, retained_sources, requested, requested_pin, material,
                        spec, spec_pin, plan_pin) == report,
            'Exact retained continuation status differs from reproduction')
    return report
