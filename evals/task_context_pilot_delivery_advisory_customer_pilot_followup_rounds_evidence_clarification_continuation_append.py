"""Append independently retained continuation returns without rewriting prior coverage.

A prepared supplement is not a completed session. Only an exact retained
response, human review and trace bound to that supplement may enter the
new coverage population. The original index and every prior session
remain unchanged. Partial returns stay explicit.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-append.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_append_sha256'
MAX_BYTES = 16 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _pairs(value):
    rows = {}
    for item in value['items']:
        ident = item['item_id']
        for member in item['source_memberships']:
            pair = ident, member['source_reference_sha256']
            require(pair not in rows, 'Repeated retained source membership')
            rows[pair] = member
    return rows


def _project(previous_sources, appended_sources, requested, requested_pin, material,
             spec, spec_pin, expected_continuation, *, previous_report, combined_report, require_ordinal_order=True):
    """Pure reproduction from independently retained sources, no file access."""
    require(isinstance(previous_sources, list) and 2 <= len(previous_sources) < coverage.MAX_SESSIONS
            and isinstance(appended_sources, list)
            and 1 <= len(appended_sources) <= coverage.MAX_SESSIONS - len(previous_sources),
            'Explicit bounded append-only clarification session population required')
    prior = previous_report
    # The optional already reproduced reports are internal operator reuse,
    # never accepted as a public independent source verification.
    context = continuation._context(prior, prior[coverage.PIN], requested, requested_pin, material)
    plan, products = continuation._project(context, spec, spec_pin)
    require(matrix.pin(expected_continuation) and plan[continuation.PIN] == expected_continuation,
            'Original retained continuation plan changed')
    planned = {row['supplement_sha256']: row for row in plan['supplements']}
    product_by_pin = {row['supplement_sha256']: pair for row, pair in zip(plan['supplements'], products)}
    combined = combined_report
    n = len(previous_sources)
    require(combined['session_count'] == n + len(appended_sources)
            and combined['sessions'][:n] == prior['sessions']
            and combined['question_drilldown_sha256'] == prior['question_drilldown_sha256']
            and combined['original_source_membership_count'] == prior['original_source_membership_count']
            and combined['original_distinct_source_reference_count'] == prior['original_distinct_source_reference_count'],
            'Combined coverage does not preserve exact prior session prefix')
    completed = []
    actual = set()
    for ordinal, entry in enumerate(appended_sources, n + 1):
        args = entry['context']
        value, intake_pin, _, _, selection, selection_pin, _, _, _ = args
        supplement_pin = value['supplement_sha256']
        require(supplement_pin in planned and supplement_pin not in actual,
                'New session does not correspond to a distinct prepared continuation supplement')
        actual.add(supplement_pin)
        row = planned[supplement_pin]
        original_spec, prepared = product_by_pin[supplement_pin]
        require(selection == original_spec and digest(selection) == selection_pin == row['selection_bytes_sha256']
                and value['packet_sha256'] == row['packet_sha256'] == prepared['packet_sha256']
                and value['selection_sha256'] == selection_pin
                and value['supplemented_packet_item_count'] == prepared['supplemented_packet_item_count']
                and combined['sessions'][ordinal - 1]['clarification_intake_sha256'] == intake_pin
                and combined['sessions'][ordinal - 1]['selected_source_membership_count'] == row['selected_source_membership_count'],
                'New retained clarification session differs from exact prepared selection')
        completed.append({'continuation_ordinal': row['ordinal'], 'combined_session_ordinal': ordinal,
                          'packet_sha256': row['packet_sha256'], 'supplement_sha256': supplement_pin,
                          'selection_bytes_sha256': selection_pin, 'clarification_intake_sha256': intake_pin,
                          'response_sha256': value['response_sha256'],
                          'clarification_review_sha256': combined['sessions'][ordinal - 1]['clarification_review_sha256'],
                          'trace_sha256': entry['trace_sha256'],
                          'selected_source_membership_count': row['selected_source_membership_count'],
                          'question_answered': False, 'original_gate_resolved': False})
    ordinals = [row['continuation_ordinal'] for row in completed]
    require(len(ordinals) == len(set(ordinals)), 'Repeated continuation ordinal')
    if require_ordinal_order:
        require(ordinals == sorted(ordinals), 'New sessions must retain original continuation ordinal order')
    expected_pairs = {}
    for entry in completed:
        row = planned[entry['supplement_sha256']]
        for member in row['selected_memberships']:
            pair = member['item_id'], member['source_reference_sha256']
            require(pair not in expected_pairs, 'Continuation repeats an original source membership')
            expected_pairs[pair] = entry['combined_session_ordinal']
    before, after = _pairs(prior), _pairs(combined)
    require(list(before) == list(after), 'Original coverage source membership order differs')
    changes = []
    for pair, row in before.items():
        updated = after[pair]
        earlier = row['selected_session_ordinals']
        later = updated['selected_session_ordinals']
        require(later[:len(earlier)] == earlier
                and updated['cited_session_ordinals'][:len(row['cited_session_ordinals'])] == row['cited_session_ordinals'],
                'Prior exact source selection or citation session history changed')
        if pair not in expected_pairs:
            require(updated == row, 'New coverage contains unplanned source membership change')
            continue
        new_ordinal = expected_pairs[pair]
        require(not earlier and later == [new_ordinal]
                and updated['cited_session_ordinals'] in ([], [new_ordinal]),
                'Prepared unselected membership was not retained exactly once in new coverage')
        changes.append({'item_id': pair[0], 'source_reference_sha256': pair[1],
                        'combined_session_ordinal': new_ordinal,
                        'cited_in_new_session': bool(updated['cited_session_ordinals']),
                        'source_truth_verified': False})
    require(len(changes) == len(expected_pairs)
            and combined['selected_source_membership_count'] == prior['selected_source_membership_count'] + len(changes)
            and combined['unselected_source_membership_count'] == prior['unselected_source_membership_count'] - len(changes)
            and combined['repeated_source_membership_selection_count'] == prior['repeated_source_membership_selection_count'],
            'Append-only continuation coverage arithmetic differs')
    pending = [{'continuation_ordinal': row['ordinal'], 'packet_sha256': row['packet_sha256'],
                'supplement_sha256': row['supplement_sha256'],
                'selected_source_membership_count': row['selected_source_membership_count'],
                'retained_session_supplied': False}
               for row in plan['supplements'] if row['supplement_sha256'] not in actual]
    result = {'format': FORMAT, 'previous_coverage_sha256': prior[coverage.PIN],
              'continuation_sha256': expected_continuation, 'continuation_specification_bytes_sha256': spec_pin,
              'combined_coverage_sha256': combined[coverage.PIN],
              'question_drilldown_sha256': requested_pin,
              'frozen_inventory_count': prior['frozen_inventory_count'],
              'previous_session_count': n, 'appended_session_count': len(completed),
              'combined_session_count': combined['session_count'],
              'prepared_supplement_count': plan['supplement_count'],
              'retained_new_supplement_count': len(completed),
              'pending_prepared_supplement_count': len(pending),
              'all_prepared_supplements_have_retained_sessions': not pending,
              'previous_unselected_source_membership_count': prior['unselected_source_membership_count'],
              'newly_selected_source_membership_count': len(changes),
              'newly_cited_source_membership_count': sum(row['cited_in_new_session'] for row in changes),
              'remaining_unselected_source_membership_count': combined['unselected_source_membership_count'],
              'previous_session_prefix_preserved': True, 'previous_index_modified': False,
              'pending_supplements_counted_as_selected': False, 'automatic_selection_performed': False,
              'new_source_system_evidence_established': False, 'source_truth_verified': False,
              'question_answered': False, 'original_gate_resolved': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'atomic_source_snapshot_established': False,
              'completed': completed, 'pending': pending, 'new_source_memberships': changes}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private continuation append report exceeds byte budget')
    return result, combined


def project(previous_sources, appended_sources, requested, requested_pin, material,
            spec, spec_pin, expected_continuation):
    require(isinstance(previous_sources, list) and isinstance(appended_sources, list),
            'Explicit previous and appended session lists required')
    prior = coverage.project(previous_sources)
    combined = coverage.project(previous_sources + appended_sources)
    return _project(previous_sources, appended_sources, requested, requested_pin, material,
                    spec, spec_pin, expected_continuation, previous_report=prior, combined_report=combined)


def validate_report(previous_sources, appended_sources, requested, requested_pin, material,
                    spec, spec_pin, expected_continuation, report, expected):
    rebuilt, combined = project(previous_sources, appended_sources, requested, requested_pin, material,
                                spec, spec_pin, expected_continuation)
    require(matrix.pin(expected) and report.get(PIN) == expected and rebuilt == report,
            'Exact retained continuation append report differs from reproduction')
    return combined
