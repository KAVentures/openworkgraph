"""Resume a partially reconciled continuation against its exact original plan.

The current coverage index may already contain some of the prepared
supplements, in the order in which the operator retained their returns.
A later return must append to that exact current prefix, not recreate
or reorder it. The original plan continues to bind every supplement.

This operation supports a single outstanding continuation plan. If
unrelated sessions have been interleaved into the current coverage,
the operation refuses rather than attributing them to this plan.
No generated content, human disposition or original gate is adjudicated.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-resume.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_resume_sha256'
MAX_BYTES = 16 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _check_prefix(before, after):
    require(before['session_count'] < after['session_count']
            and after['sessions'][:before['session_count']] == before['sessions']
            and after['question_drilldown_sha256'] == before['question_drilldown_sha256']
            and after['source_index_sha256'] == before['source_index_sha256']
            and after['frozen_inventory_count'] == before['frozen_inventory_count'],
            'Exact existing coverage session prefix must remain unchanged')


def _reconcile(base_sources, retained_sources, new_sources, requested, requested_pin, material,
               spec, spec_pin, plan_pin, *, baseline, current, combined):
    require(isinstance(base_sources, list) and isinstance(retained_sources, list)
            and isinstance(new_sources, list) and len(base_sources) >= 2
            and bool(retained_sources) and bool(new_sources)
            and len(base_sources) + len(retained_sources) + len(new_sources) <= coverage.MAX_SESSIONS,
            'Explicit baseline, retained partial returns and new returns required')
    _check_prefix(baseline, current)
    _check_prefix(current, combined)
    base_n = len(base_sources)
    retained_n = len(retained_sources)
    current_n = base_n + retained_n
    require(baseline['session_count'] == base_n and current['session_count'] == current_n
            and combined['session_count'] == current_n + len(new_sources),
            'Exact baseline/current/new coverage denominators differ')
    # Revalidate the earlier partial reconciliation and the full cumulative
    # reconciliation against the *same* independently retained original plan.
    # An earlier return of packet 2 followed by a late return of packet 1 is
    # valid; neither session is reordered. Within each new append operation
    # we still require explicit canonical continuation-ordinal order.
    previous, _ = append._project(
        base_sources, retained_sources, requested, requested_pin, material, spec, spec_pin, plan_pin,
        previous_report=baseline, combined_report=current, require_ordinal_order=False)
    cumulative, _ = append._project(
        base_sources, retained_sources + new_sources, requested, requested_pin, material, spec, spec_pin, plan_pin,
        previous_report=baseline, combined_report=combined, require_ordinal_order=False)
    require(previous['pending_prepared_supplement_count'] > 0
            and cumulative['completed'][:retained_n] == previous['completed'],
            'Prior partial continuation completion roster differs or has no pending returns')
    earlier = deepcopy(previous['completed'])
    newly = deepcopy(cumulative['completed'][retained_n:])
    pending_before = {row['continuation_ordinal']: row for row in previous['pending']}
    ordinals = [row['continuation_ordinal'] for row in newly]
    require(ordinals == sorted(set(ordinals)) and set(ordinals) <= set(pending_before),
            'New returns must be distinct previously pending continuation ordinals in declared order')
    for row in newly:
        planned = pending_before[row['continuation_ordinal']]
        require(all(row[key] == planned[key] for key in ('packet_sha256', 'supplement_sha256',
                                                         'selected_source_membership_count')),
                'Late return differs from previously pending prepared supplement')
    pending = deepcopy(cumulative['pending'])
    require(pending == [row for row in previous['pending'] if row['continuation_ordinal'] not in ordinals],
            'Previously pending continuation population changed unexpectedly')
    old_members, next_members = append._pairs(current), append._pairs(combined)
    require(list(old_members) == list(next_members), 'Original coverage source membership order differs')
    changes = []
    new_ordinals = set(range(current_n + 1, combined['session_count'] + 1))
    for pair, before in old_members.items():
        after = next_members[pair]
        if before == after:
            continue
        require(not before['selected_session_ordinals'] and not before['cited_session_ordinals']
                and len(after['selected_session_ordinals']) == 1
                and after['selected_session_ordinals'][0] in new_ordinals
                and after['cited_session_ordinals'] in ([], after['selected_session_ordinals']),
                'Late return would modify a previously retained source membership')
        changes.append({'item_id': pair[0], 'source_reference_sha256': pair[1],
                        'combined_session_ordinal': after['selected_session_ordinals'][0],
                        'cited_in_new_session': bool(after['cited_session_ordinals']),
                        'source_truth_verified': False})
    cumulative_new = [row for row in cumulative['new_source_memberships']
                      if row['combined_session_ordinal'] in new_ordinals]
    require(changes == cumulative_new
            and len(changes) == sum(row['selected_source_membership_count'] for row in newly)
            and current['unselected_source_membership_count'] - len(changes) == combined['unselected_source_membership_count']
            and current['selected_source_membership_count'] + len(changes) == combined['selected_source_membership_count']
            and current['repeated_source_membership_selection_count'] == combined['repeated_source_membership_selection_count'],
            'Late continuation source membership arithmetic differs')
    report = {'format': FORMAT, 'baseline_coverage_sha256': baseline[coverage.PIN],
              'previous_coverage_sha256': current[coverage.PIN],
              'combined_coverage_sha256': combined[coverage.PIN],
              'continuation_sha256': plan_pin, 'continuation_specification_bytes_sha256': spec_pin,
              'previous_cumulative_append_sha256': previous[append.PIN],
              'combined_cumulative_append_sha256': cumulative[append.PIN],
              'question_drilldown_sha256': requested_pin,
              'frozen_inventory_count': baseline['frozen_inventory_count'],
              'baseline_session_count': base_n, 'previous_session_count': current_n,
              'previously_completed_supplement_count': retained_n,
              'appended_session_count': len(newly), 'combined_session_count': combined['session_count'],
              'prepared_supplement_count': cumulative['prepared_supplement_count'],
              'previous_pending_supplement_count': len(previous['pending']),
              'pending_prepared_supplement_count': len(pending),
              'all_prepared_supplements_have_retained_sessions': not pending,
              'previous_unselected_source_membership_count': current['unselected_source_membership_count'],
              'newly_selected_source_membership_count': len(changes),
              'newly_cited_source_membership_count': sum(row['cited_in_new_session'] for row in changes),
              'remaining_unselected_source_membership_count': combined['unselected_source_membership_count'],
              'previously_completed': earlier, 'newly_completed': newly, 'pending': pending,
              'new_source_memberships': changes,
              'previous_session_prefix_preserved': True, 'original_plan_reproduced': True,
              'retained_arrival_order_preserved': True, 'previous_index_modified': False,
              'baseline_index_modified': False, 'pending_supplements_counted_as_selected': False,
              'automatic_selection_performed': False, 'new_source_system_evidence_established': False,
              'source_truth_verified': False, 'question_answered': False, 'original_gate_resolved': False,
              'execution_authorized': False, 'external_distribution_authorized': False,
              'atomic_source_snapshot_established': False}
    report[PIN] = digest(report)
    require(len(canonical(report)) <= MAX_BYTES, 'Private continuation resume exceeds byte budget')
    return report, combined


def project(base_sources, retained_sources, new_sources, requested, requested_pin, material,
            spec, spec_pin, plan_pin):
    require(all(isinstance(rows, list) for rows in (base_sources, retained_sources, new_sources))
            and len(base_sources) >= 2 and bool(retained_sources) and bool(new_sources)
            and len(base_sources) + len(retained_sources) + len(new_sources) <= coverage.MAX_SESSIONS,
            'Explicit bounded baseline, earlier returns and new returns required')
    baseline = coverage.project(base_sources)
    current = coverage.project(base_sources + retained_sources)
    combined = coverage.project(base_sources + retained_sources + new_sources)
    return _reconcile(base_sources, retained_sources, new_sources, requested, requested_pin, material,
                      spec, spec_pin, plan_pin, baseline=baseline, current=current, combined=combined)


def validate_report(base_sources, retained_sources, new_sources, requested, requested_pin, material,
                    spec, spec_pin, plan_pin, report, expected):
    rebuilt, combined = project(base_sources, retained_sources, new_sources, requested, requested_pin,
                                material, spec, spec_pin, plan_pin)
    require(matrix.pin(expected) and report.get(PIN) == expected and rebuilt == report,
            'Exact retained continuation resume differs from reproduction')
    return combined
