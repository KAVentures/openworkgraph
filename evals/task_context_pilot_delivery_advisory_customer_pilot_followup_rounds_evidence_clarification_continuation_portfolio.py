"""Reconcile several explicit continuation plans against a common frozen baseline.

Plans are independent, disjoint preparations of previously unselected
source memberships. The portfolio rejects overlapping reservations,
even if no response has returned. This prevents double counting without
assuming that preparation is equivalent to transmission.

Returned sessions may interleave across plans in explicitly retained
arrival order. No original source, plan, index or declaration is edited.
The portfolio records exact membership identities, not semantic
similarity, priority, source truth or authority to act.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-portfolio.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_portfolio_sha256'
TRANSITION_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-portfolio-transition.v1'
TRANSITION_PIN = 'advisory_customer_pilot_clarification_continuation_portfolio_transition_sha256'
MAX_PLANS = 8
MAX_BYTES = 32 * 1024 * 1024
STATES = ('prepared_no_retained_session', 'retained_session_reconciled')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _plans(baseline, requested, requested_pin, material, specifications):
    require(isinstance(specifications, list) and 2 <= len(specifications) <= MAX_PLANS,
            'Two to eight explicit independent continuation plans required')
    context = continuation._context(baseline, baseline[coverage.PIN], requested, requested_pin, material)
    by_supplement, by_membership, plans = {}, {}, []
    seen_specs, seen_plans = set(), set()
    for ordinal, entry in enumerate(specifications, 1):
        matrix.exact(entry, ('specification', 'specification_bytes_sha256', 'continuation_sha256'))
        spec, spec_pin, plan_pin = (entry[key] for key in
            ('specification', 'specification_bytes_sha256', 'continuation_sha256'))
        plan, products = continuation._project(context, spec, spec_pin)
        require(matrix.pin(plan_pin) and plan[continuation.PIN] == plan_pin
                and spec_pin not in seen_specs and plan_pin not in seen_plans,
                'Distinct independently retained original continuation plans required')
        seen_specs.add(spec_pin)
        seen_plans.add(plan_pin)
        plans.append(plan)
        for row, (selection, supplement) in zip(plan['supplements'], products):
            pin = row['supplement_sha256']
            require(pin not in by_supplement, 'Prepared supplement is repeated across continuation plans')
            by_supplement[pin] = (ordinal, row, selection, supplement)
            for member in row['selected_memberships']:
                pair = member['item_id'], member['source_reference_sha256']
                require(pair not in by_membership, 'Prepared continuation plans overlap in an exact original source membership')
                by_membership[pair] = (ordinal, row['ordinal'], pin)
    capacity = coverage.MAX_SESSIONS - baseline['session_count']
    require(len(by_supplement) <= capacity,
            'Prepared continuation portfolio exceeds remaining retained session capacity')
    return plans, by_supplement, by_membership


def _project(base_sources, retained_sources, requested, requested_pin, material, specifications, *,
             baseline, current, include_products=False):
    require(isinstance(base_sources, list) and isinstance(retained_sources, list)
            and 2 <= len(base_sources) <= coverage.MAX_SESSIONS
            and len(base_sources) + len(retained_sources) <= coverage.MAX_SESSIONS,
            'Explicit bounded baseline and retained continuation session population required')
    base_n = len(base_sources)
    require(baseline['session_count'] == base_n
            and current['session_count'] == base_n + len(retained_sources)
            and current['sessions'][:base_n] == baseline['sessions']
            and current['question_drilldown_sha256'] == baseline['question_drilldown_sha256']
            and current['source_index_sha256'] == baseline['source_index_sha256'],
            'Exact portfolio baseline session prefix differs')
    plans, by_supplement, reservations = _plans(baseline, requested, requested_pin, material, specifications)
    completed = {}
    arrival = []
    for ordinal, entry in enumerate(retained_sources, base_n + 1):
        args = entry['context']
        value, intake_pin, _, _, selection, selection_pin, _, _, _ = args
        supplement_pin = value['supplement_sha256']
        require(supplement_pin in by_supplement and supplement_pin not in completed,
                'Retained session does not correspond to a distinct prepared portfolio supplement')
        plan_ordinal, row, prepared_selection, prepared_supplement = by_supplement[supplement_pin]
        actual = current['sessions'][ordinal - 1]
        require(selection == prepared_selection and digest(selection) == selection_pin == row['selection_bytes_sha256']
                and value['packet_sha256'] == row['packet_sha256'] == prepared_supplement['packet_sha256']
                and value['selection_sha256'] == selection_pin
                and value['supplemented_packet_item_count'] == prepared_supplement['supplemented_packet_item_count']
                and actual['clarification_intake_sha256'] == intake_pin
                and actual['trace_sha256'] == entry['trace_sha256']
                and actual['selected_source_membership_count'] == row['selected_source_membership_count'],
                'Exact retained portfolio response differs from prepared selection')
        completion = {'plan_ordinal': plan_ordinal, 'continuation_ordinal': row['ordinal'],
                      'combined_session_ordinal': ordinal, 'packet_sha256': row['packet_sha256'],
                      'supplement_sha256': supplement_pin, 'selection_bytes_sha256': selection_pin,
                      'clarification_intake_sha256': intake_pin, 'response_sha256': value['response_sha256'],
                      'clarification_review_sha256': actual['clarification_review_sha256'],
                      'trace_sha256': actual['trace_sha256'],
                      'selected_source_membership_count': row['selected_source_membership_count'],
                      'cited_source_membership_count': actual['cited_source_membership_count'],
                      'claim_count': actual['claim_count'], 'citation_count': actual['citation_count'],
                      'question_answered': False, 'original_gate_resolved': False}
        completed[supplement_pin] = completion
        arrival.append(completion)
    before, after = append._pairs(baseline), append._pairs(current)
    require(list(before) == list(after), 'Original portfolio membership order differs')
    membership_rows = []
    for pair, old in before.items():
        updated = after[pair]
        reservation = reservations.get(pair)
        completion = completed.get(reservation[2]) if reservation else None
        if completion is None:
            require(updated == old, 'Unreturned or unreserved portfolio source membership changed')
        else:
            ordinal = completion['combined_session_ordinal']
            require(not old['selected_session_ordinals'] and not old['cited_session_ordinals']
                    and updated['selected_session_ordinals'] == [ordinal]
                    and updated['cited_session_ordinals'] in ([], [ordinal]),
                    'Retained portfolio source membership was not appended exactly once')
        if reservation is not None:
            membership_rows.append({'item_id': pair[0], 'source_reference_sha256': pair[1],
                                    'plan_ordinal': reservation[0], 'continuation_ordinal': reservation[1],
                                    'supplement_sha256': reservation[2],
                                    'state': STATES[1] if completion else STATES[0],
                                    'retained_session_ordinal': completion['combined_session_ordinal'] if completion else None,
                                    'cited_in_retained_session': bool(updated['cited_session_ordinals']),
                                    'source_truth_verified': False})
    require(len(membership_rows) == len(reservations), 'Prepared portfolio membership roster differs')
    members_by_supplement = {}
    for member in membership_rows:
        members_by_supplement.setdefault(member['supplement_sha256'], []).append(member)
    plan_rows = []
    for ordinal, plan in enumerate(plans, 1):
        rows = []
        for prepared in plan['supplements']:
            pin = prepared['supplement_sha256']
            completion = completed.get(pin)
            members = members_by_supplement[pin]
            require(len(members) == prepared['selected_source_membership_count'],
                    'Prepared portfolio supplement membership denominator differs')
            cited = sum(row['cited_in_retained_session'] for row in members)
            require(completion is None or cited == completion['cited_source_membership_count'],
                    'Retained portfolio citation membership count differs')
            rows.append({'continuation_ordinal': prepared['ordinal'],
                         'original_packet_ordinal': prepared['original_packet_ordinal'],
                         'packet_sha256': prepared['packet_sha256'],
                         'selection_bytes_sha256': prepared['selection_bytes_sha256'],
                         'supplement_sha256': pin, 'supplement_bytes_sha256': prepared['supplement_bytes_sha256'],
                         'supplement_byte_count': prepared['supplement_byte_count'],
                         'state': STATES[1] if completion else STATES[0],
                         'selected_source_membership_count': len(members),
                         'cited_source_membership_count': cited,
                         'retained_session': deepcopy(completion),
                         'transmission_verified': False, 'external_distribution_authorized': False})
        retained = [row for row in rows if row['state'] == STATES[1]]
        pending = [row for row in rows if row['state'] == STATES[0]]
        plan_rows.append({'plan_ordinal': ordinal, 'continuation_sha256': plan[continuation.PIN],
                          'specification_bytes_sha256': plan['specification_bytes_sha256'],
                          'prepared_supplement_count': len(rows), 'retained_supplement_count': len(retained),
                          'pending_supplement_count': len(pending),
                          'prepared_source_membership_count': sum(row['selected_source_membership_count'] for row in rows),
                          'retained_source_membership_count': sum(row['selected_source_membership_count'] for row in retained),
                          'pending_source_membership_count': sum(row['selected_source_membership_count'] for row in pending),
                          'prepared_supplement_byte_count': sum(row['supplement_byte_count'] for row in rows),
                          'pending_supplement_byte_count': sum(row['supplement_byte_count'] for row in pending),
                          'supplements': rows, 'all_prepared_supplements_have_retained_sessions': not pending})
    counts = Counter(row['state'] for row in membership_rows)
    reconciled = counts[STATES[1]]
    pending = counts[STATES[0]]
    require(current['selected_source_membership_count'] == baseline['selected_source_membership_count'] + reconciled
            and current['unselected_source_membership_count'] == baseline['unselected_source_membership_count'] - reconciled
            and current['repeated_source_membership_selection_count'] == baseline['repeated_source_membership_selection_count']
            and reconciled + pending == len(reservations),
            'Combined portfolio coverage membership arithmetic differs')
    report = {'format': FORMAT, 'baseline_coverage_sha256': baseline[coverage.PIN],
              'current_coverage_sha256': current[coverage.PIN], 'question_drilldown_sha256': requested_pin,
              'frozen_inventory_count': baseline['frozen_inventory_count'],
              'baseline_session_count': base_n, 'current_session_count': current['session_count'],
              'plan_count': len(plans), 'prepared_supplement_count': len(by_supplement),
              'retained_supplement_count': len(completed),
              'pending_supplement_count': len(by_supplement) - len(completed),
              'prepared_source_membership_count': len(reservations),
              'retained_source_membership_count': reconciled, 'pending_source_membership_count': pending,
              'current_unselected_source_membership_count': current['unselected_source_membership_count'],
              'unselected_memberships_outside_portfolio_count': current['unselected_source_membership_count'] - pending,
              'remaining_session_capacity': coverage.MAX_SESSIONS - current['session_count'],
              'prepared_supplement_byte_count': sum(row['prepared_supplement_byte_count'] for row in plan_rows),
              'pending_supplement_byte_count': sum(row['pending_supplement_byte_count'] for row in plan_rows),
              'plans': plan_rows, 'retained_arrival_order': arrival, 'reserved_memberships': membership_rows,
              'all_prepared_supplements_have_retained_sessions': len(completed) == len(by_supplement),
              'exact_reservations_disjoint': True, 'retained_arrival_order_preserved': True,
              'reservation_is_source_access_grant': False, 'transmission_verified': False,
              'pending_supplements_counted_as_selected': False, 'automatic_selection_performed': False,
              'source_truth_verified': False, 'question_answered': False, 'original_gate_resolved': False,
              'execution_authorized': False, 'external_distribution_authorized': False,
              'atomic_source_snapshot_established': False}
    require(report['unselected_memberships_outside_portfolio_count'] >= 0,
            'Pending portfolio reservation exceeds current unselected denominator')
    report[PIN] = digest(report)
    require(len(canonical(report)) <= MAX_BYTES, 'Private continuation portfolio exceeds byte budget')
    return (report, by_supplement) if include_products else report


def _pending(report, by_supplement, plan_ordinal, continuation_ordinal):
    plan_index = matrix.integer(plan_ordinal, 1, report['plan_count']) - 1
    plan = report['plans'][plan_index]
    index = matrix.integer(continuation_ordinal, 1, plan['prepared_supplement_count']) - 1
    row = plan['supplements'][index]
    require(row['state'] == STATES[0] and row['retained_session'] is None,
            'Requested portfolio supplement already has a retained session')
    ordinal, prepared, selection, result = by_supplement[row['supplement_sha256']]
    require(ordinal == plan_ordinal and prepared['ordinal'] == continuation_ordinal
            and prepared['supplement_sha256'] == row['supplement_sha256']
            and digest(selection) == row['selection_bytes_sha256'],
            'Exact pending portfolio supplement identity differs')
    return deepcopy(selection), deepcopy(result), deepcopy(row)


def project(base_sources, retained_sources, requested, requested_pin, material, specifications):
    require(isinstance(base_sources, list) and isinstance(retained_sources, list),
            'Explicit baseline and retained session populations required')
    baseline = coverage.project(base_sources)
    current = coverage.project(base_sources + retained_sources) if retained_sources else baseline
    return _project(base_sources, retained_sources, requested, requested_pin, material, specifications,
                    baseline=baseline, current=current)


def validate_report(base_sources, retained_sources, requested, requested_pin, material, specifications, report, expected):
    require(matrix.pin(expected) and report.get(PIN) == expected
            and project(base_sources, retained_sources, requested, requested_pin, material, specifications) == report,
            'Exact retained portfolio differs from source reproduction')
    return report


def _transition(previous, current, previous_coverage, current_coverage):
    require(previous['baseline_coverage_sha256'] == current['baseline_coverage_sha256']
            and previous['current_coverage_sha256'] == previous_coverage[coverage.PIN]
            and current['current_coverage_sha256'] == current_coverage[coverage.PIN]
            and previous['plan_count'] == current['plan_count']
            and previous['prepared_supplement_count'] == current['prepared_supplement_count']
            and previous['prepared_source_membership_count'] == current['prepared_source_membership_count']
            and previous_coverage['sessions'] == current_coverage['sessions'][:previous_coverage['session_count']]
            and previous['retained_arrival_order'] == current['retained_arrival_order'][:previous['retained_supplement_count']],
            'Exact portfolio transition must preserve the baseline, plan roster and existing session prefix')
    changes = current['retained_arrival_order'][previous['retained_supplement_count']:]
    require(bool(changes), 'Portfolio transition requires at least one newly retained return')
    old = {(row['item_id'], row['source_reference_sha256']): row for row in previous['reserved_memberships']}
    new = {(row['item_id'], row['source_reference_sha256']): row for row in current['reserved_memberships']}
    require(list(old) == list(new), 'Exact prepared portfolio reservation roster changed')
    memberships = []
    for pair, row in old.items():
        next_row = new[pair]
        if next_row == row:
            continue
        require(row['state'] == STATES[0] and next_row['state'] == STATES[1]
                and all(row[key] == next_row[key] for key in ('plan_ordinal', 'continuation_ordinal', 'supplement_sha256')),
                'Portfolio transition would rewrite an existing retained reservation')
        memberships.append(deepcopy(next_row))
    require(len(memberships) == sum(row['selected_source_membership_count'] for row in changes)
            and previous['pending_source_membership_count'] - len(memberships) == current['pending_source_membership_count'],
            'Portfolio transition membership arithmetic differs')
    report = {'format': TRANSITION_FORMAT, 'baseline_coverage_sha256': current['baseline_coverage_sha256'],
              'previous_coverage_sha256': previous_coverage[coverage.PIN],
              'current_coverage_sha256': current_coverage[coverage.PIN],
              'previous_portfolio_sha256': previous[PIN], 'current_portfolio_sha256': current[PIN],
              'previous_session_count': previous_coverage['session_count'],
              'new_session_count': len(changes), 'current_session_count': current_coverage['session_count'],
              'newly_retained_source_membership_count': len(memberships),
              'remaining_pending_supplement_count': current['pending_supplement_count'],
              'remaining_pending_source_membership_count': current['pending_source_membership_count'],
              'newly_retained_sessions': deepcopy(changes), 'newly_retained_memberships': memberships,
              'previous_session_prefix_preserved': True, 'previous_index_modified': False,
              'source_truth_verified': False, 'question_answered': False, 'original_gate_resolved': False,
              'execution_authorized': False, 'external_distribution_authorized': False,
              'atomic_source_snapshot_established': False}
    report[TRANSITION_PIN] = digest(report)
    require(len(canonical(report)) <= MAX_BYTES, 'Private portfolio transition exceeds byte budget')
    return report


def transition(base_sources, retained_sources, new_sources, requested, requested_pin, material, specifications):
    require(all(isinstance(rows, list) for rows in (base_sources, retained_sources, new_sources))
            and bool(new_sources), 'Explicit new portfolio session population required')
    baseline = coverage.project(base_sources)
    before = coverage.project(base_sources + retained_sources) if retained_sources else baseline
    after = coverage.project(base_sources + retained_sources + new_sources)
    previous = _project(base_sources, retained_sources, requested, requested_pin, material, specifications,
                        baseline=baseline, current=before)
    current = _project(base_sources, retained_sources + new_sources, requested, requested_pin, material, specifications,
                       baseline=baseline, current=after)
    return _transition(previous, current, before, after), current, after
