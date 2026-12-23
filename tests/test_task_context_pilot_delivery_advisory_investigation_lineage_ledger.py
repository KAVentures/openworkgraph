"""Reconcile scope transition custody without inventing a complete work history."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger as ledger
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension as extension
from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_session import fixture, signed
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope import PRIVATE, pair, review


def snapshot(value, counts):
    stage = value['stages'][-1]
    summary = {'format': ledger.SUMMARY_FORMAT, 'scope_sha256': value[scope.PIN],
               'lineage_progress_sha256': value['progress_report']['sha256'],
               'plan_lineage_sha256': value['lineage_report']['sha256'], 'version_count': len(value['stages']),
               'latest_plan_sha256': stage['investigation_plan_sha256'],
               'latest_evidence_sha256': ledger._report_pin(stage, 'evidence'),
               'latest_acceptance_sha256': ledger._report_pin(stage, 'acceptance'),
               'current_planned_task_count': sum(counts), 'current_local_acceptance_count': counts[-1],
               'current_planned_task_progress_counts': dict(zip(ledger.STATES, counts)),
               'original_proposal_count': 4, 'execution_authorized': False,
               'external_distribution_authorized': False, 'business_outcome_verified': False,
               'resolved_original_action_count': 0}
    summary, pin = signed(summary, ledger.SUMMARY_PIN)
    return ledger.snapshot(value, value[scope.PIN], summary, pin)


def chain():
    values = fixture()
    initial = snapshot(values[0], (1, 0, 0, 0, 0))
    receipt = session.complete(*values)
    first = snapshot(values[12], (0, 0, 1, 0, 0))
    first_step = ledger.transition('evidence_revision', receipt, receipt[session.PIN], first)
    old = first['scope']
    last = {**old['stages'][-1], 'acceptance': review('review-two')}
    accepted = scope.replace_progress(old, old[scope.PIN], 'acceptance_revision', pair('accepted'),
                                      [*old['stages'][:-1], last])
    second = snapshot(accepted, (0, 0, 0, 0, 1))
    acceptance = {**receipt, 'kind': 'acceptance_revision', 'original_scope_sha256': old[scope.PIN],
                  'updated_scope_sha256': accepted[scope.PIN],
                  'previous_lineage_progress_sha256': old['progress_report']['sha256'],
                  'current_lineage_progress_sha256': accepted['progress_report']['sha256'],
                  'current_acceptance_sha256': last['acceptance']['report_sha256'],
                  'local_acceptance_newly_declared_count': 1}
    acceptance, apin = signed(acceptance, session.PIN)
    second_step = ledger.transition('acceptance_revision', acceptance, apin, second)
    plan = extension.plan_entry(PRIVATE + 'spec-next', '1' * 64, PRIVATE + 'plan-next', '2' * 64)
    amend = extension.amendment_entry(PRIVATE + 'decl-next', '3' * 64, PRIVATE + 'amend-next', '4' * 64)
    current = extension.extend(accepted, accepted[scope.PIN], plan, amend, pair('new-lineage'), pair('new-progress'))
    third = snapshot(current, (2, 0, 0, 0, 0))
    bundle = {'format': ledger.EXTENSION_FORMAT, 'original_scope_sha256': accepted[scope.PIN],
              'updated_scope_sha256': current[scope.PIN],
              'previous_plan_lineage_sha256': accepted['lineage_report']['sha256'],
              'current_plan_lineage_sha256': current['lineage_report']['sha256'],
              'previous_lineage_progress_sha256': accepted['progress_report']['sha256'],
              'current_lineage_progress_sha256': current['progress_report']['sha256'],
              'previous_version_count': 2, 'current_version_count': 3,
              'retained_amendment_sha256': amend['report_sha256'], 'current_plan_sha256': plan['report_sha256'],
              'current_planned_task_count': 2, 'current_evidence_sha256': None, 'current_acceptance_sha256': None,
              'earlier_task_occurrences_preserved': True, 'earlier_proposal_occurrences_preserved': True,
              'prior_evidence_carried_forward': False, 'prior_acceptance_carried_forward': False,
              'actual_task_execution_verified': False, 'business_outcome_verified': False,
              'production_deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    bundle, bpin = signed(bundle, ledger.EXTENSION_PIN)
    return initial, [first_step, second_step, ledger.transition('plan_extension', bundle, bpin, third)]


def test_chain_preserves_history_without_counting_new_version_as_withdrawal():
    initial, steps = chain()
    result = ledger.project(initial, steps)
    assert result['transition_kind_counts'] == dict.fromkeys(ledger.KINDS, 1)
    assert result['local_acceptance_gain_occurrences'] == 1
    assert result['local_acceptance_loss_occurrences'] == 0
    assert result['earlier_version_acceptance_occurrences_at_extension'] == 1
    assert result['current']['version_count'] == 3
    assert result['current']['local_acceptance_count'] == 0
    assert not result['historical_completeness_verified'] and not result['execution_authorized']
    assert ledger.canonical(PRIVATE).strip()[1:-1] not in ledger.canonical(result)


def test_zero_transitions_is_an_explicit_baseline():
    initial, _ = chain()
    result = ledger.project(initial, [])
    assert result['initial'] == result['current']
    assert result['transition_count'] == 0
    assert not result['historical_completeness_verified']


@pytest.mark.parametrize('which', ['fork', 'replay', 'wrong_kind', 'wrong_pin', 'bad_counts', 'bad_previous',
                                  'bad_extension', 'carry_forward', 'authority', 'false_completion',
                                  'summary_pin', 'summary_scope', 'summary_authority', 'summary_count',
                                  'summary_missingness', 'proposal_population', 'oversize'])
def test_invalid_or_stale_chain_refused(which):
    initial, steps = chain()
    if which == 'fork': steps[1] = deepcopy(steps[0])
    elif which == 'replay': steps.append(deepcopy(steps[0]))
    elif which == 'wrong_kind': steps[0]['kind'] = 'plan_extension'
    elif which == 'wrong_pin': steps[0]['receipt_sha256'] = '0' * 64
    elif which == 'oversize': steps = steps * (ledger.MAX_TRANSITIONS + 1)
    elif which.startswith('summary_') or which == 'proposal_population':
        row = steps[1]['current']
        summary = row['summary']
        if which == 'summary_pin': row['summary_sha256'] = '0' * 64
        else:
            if which == 'summary_scope': summary['scope_sha256'] = '0' * 64
            elif which == 'summary_authority': summary['execution_authorized'] = True
            elif which == 'summary_count': summary['current_local_acceptance_count'] = 0
            elif which == 'summary_missingness':
                summary['current_planned_task_progress_counts'][ledger.STATES[0]] = 1
                summary['current_planned_task_count'] += 1
            else: summary['original_proposal_count'] += 1
            _, row['summary_sha256'] = signed(summary, ledger.SUMMARY_PIN)
    else:
        index = 2 if which in ('bad_extension', 'carry_forward') else 1
        row = steps[index]
        receipt = row['receipt']
        if which == 'bad_counts': receipt['local_acceptance_newly_declared_count'] = 0
        elif which == 'bad_previous': receipt['original_scope_sha256'] = initial['scope_sha256']
        elif which == 'bad_extension': receipt['current_version_count'] += 1
        elif which == 'carry_forward': receipt['prior_acceptance_carried_forward'] = True
        elif which == 'authority': receipt['actual_task_execution_verified'] = True
        else: receipt['local_revision_applied'] = False
        _, row['receipt_sha256'] = signed(receipt, ledger.EXTENSION_PIN if index == 2 else session.PIN)
    with pytest.raises(ValueError):
        ledger.project(initial, steps)


def test_determinism_and_no_mutation():
    initial, steps = chain()
    saved = deepcopy((initial, steps))
    result = ledger.project(initial, steps)
    assert result == ledger.project(initial, steps)
    result['transitions'][0]['previous']['task_progress_counts'].clear()
    assert (initial, steps) == saved


def test_adjacent_report_snapshots_do_not_share_mutable_references():
    report = ledger.project(*chain())
    first, second, third = report['transitions']
    prior = deepcopy(first['current'])
    second['previous']['task_progress_counts'].clear()
    assert first['current'] == prior
    current = deepcopy(report['current'])
    third['current']['task_progress_counts'].clear()
    assert report['current'] == current


def repeated_progress_chain():
    initial, steps = chain()
    steps = steps[:2]
    accepted = steps[-1]['current']['scope']
    # A new retained review can be pending without becoming an absent
    # review report. Re-acceptance can then reproduce the exact earlier
    # logical progress digest while its private file custody is distinct.
    old = accepted
    for label, accepted_count in (('withdrawn', 0), ('reaccepted', 1)):
        last = {**old['stages'][-1], 'acceptance': review(label)}
        target = pair(label + '-progress')
        if accepted_count:
            target['sha256'] = accepted['progress_report']['sha256']
            last['acceptance']['report_sha256'] = accepted['stages'][-1]['acceptance']['report_sha256']
        new = scope.replace_progress(old, old[scope.PIN], 'acceptance_revision', target,
                                     [*old['stages'][:-1], last])
        current = snapshot(new, (0, 0, 0, 1 - accepted_count, accepted_count))
        receipt = {**steps[-1]['receipt'], 'original_scope_sha256': old[scope.PIN],
                   'updated_scope_sha256': new[scope.PIN],
                   'previous_lineage_progress_sha256': old['progress_report']['sha256'],
                   'current_lineage_progress_sha256': new['progress_report']['sha256'],
                   'current_acceptance_sha256': last['acceptance']['report_sha256'],
                   'local_acceptance_lost_count': 1 - accepted_count,
                   'local_acceptance_newly_declared_count': accepted_count}
        receipt, pin = signed(receipt, session.PIN)
        steps.append(ledger.transition('acceptance_revision', receipt, pin, current))
        old = new
    return initial, steps


def test_exact_progress_recurrence_with_distinct_scope_and_receipt_is_not_replay():
    report = ledger.project(*repeated_progress_chain())
    assert report['recurring_progress_occurrence_count'] == 1
    assert report['transitions'][-1]['previous_occurrence_of_current_progress'] == 2
    assert report['local_acceptance_gain_occurrences'] == 2
    assert report['local_acceptance_loss_occurrences'] == 1
    assert report['current']['local_acceptance_count'] == 1
    assert report['transitions'][-1]['current']['scope_sha256'] != report['transitions'][1]['current']['scope_sha256']
