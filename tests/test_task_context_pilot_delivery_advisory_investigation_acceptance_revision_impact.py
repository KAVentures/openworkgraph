"""Dependency impacts preserve local declarations that lose reconciled acceptance."""
from collections import Counter
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_acceptance_revision_impact as impact
from evals import task_context_pilot_delivery_advisory_investigation_acceptance_patch as patch
from test_task_context_pilot_delivery_advisory_investigation_acceptance_patch import task, PLAN, EVIDENCE


def sign(value, field):
    value[field] = patch.digest({key: item for key, item in value.items() if key != field})
    return value


def report(declaration):
    rows = []
    for row, deps in zip(declaration['tasks'], ([], ['a'], ['b'], [])):
        missing = [name for name in deps if next(item for item in rows if item['task_id'] == name)['acceptance_disposition'] != impact.DISPOSITIONS[-1]]
        state = {'pending': 'pending_review', 'decline_evidence': 'review_declined',
                 'request_more_evidence': 'more_evidence_requested'}.get(
                     row['state'], 'predecessor_acceptance_missing' if missing else 'local_acceptance_declared')
        rows.append({**deepcopy(row), 'depends_on': deps, 'predecessors_without_local_acceptance': missing,
                     'acceptance_disposition': state, 'original_task_evidence_disposition': 'declared_criteria_met',
                     'execution_authorized': False})
    states = dict.fromkeys(impact.DISPOSITIONS, 0)
    states.update(Counter(row['acceptance_disposition'] for row in rows))
    declared = dict.fromkeys(patch.STATES, 0)
    declared.update(Counter(row['state'] for row in rows))
    value = {'format': impact.SOURCE_FORMAT, 'investigation_plan_sha256': PLAN,
             'investigation_evidence_sha256': EVIDENCE, 'acceptance_declaration_sha256': patch.digest(declaration),
             'task_count': len(rows), 'tasks': rows, 'acceptance_disposition_counts': states,
             'declared_review_counts': declared,
             'all_tasks_have_local_acceptance_declared': states[impact.DISPOSITIONS[-1]] == len(rows),
             **dict.fromkeys(('reviewer_identity_verified', 'reviewer_independence_verified',
                  'measurement_truth_verified', 'actual_task_execution_verified', 'policy_approval_verified',
                  'production_deployment_approved', 'historical_completeness_verified', 'execution_authorized',
                  'external_distribution_authorized'), False), 'resolved_original_action_count': 0}
    return sign(value, impact.SOURCE_PIN)


@pytest.fixture
def revisions():
    old = {'format': patch.DECLARATION, 'investigation_plan_sha256': PLAN,
           'investigation_evidence_sha256': EVIDENCE,
           'tasks': [task(name, 'accept_declared_evidence') for name in ('a', 'b', 'c', 'd')]}
    change = patch.patch(PLAN, EVIDENCE, old, patch.digest(old),
                         [patch.edit(old['tasks'][0], state='pending', reason='Withdraw earlier decision')],
                         '2027-01-06')
    new, receipt = patch.project(PLAN, EVIDENCE, old, patch.digest(old), change, patch.digest(change))
    return report(old), report(new), receipt


def project(sources):
    old, new, receipt = sources
    return impact.project(old, old[impact.SOURCE_PIN], new, new[impact.SOURCE_PIN], receipt, receipt[patch.PIN])


def test_transitive_acceptance_loss_without_editing_dependent_declarations(revisions):
    result = project(revisions)
    rows = {row['task_id']: row for row in result['tasks']}
    assert result['previous_local_acceptance_count'] == 4
    assert result['current_local_acceptance_count'] == 1
    assert result['local_acceptance_lost_count'] == 3
    assert rows['a']['impact'] == 'direct_declaration_edit'
    assert rows['b']['impact'] == rows['c']['impact'] == 'predecessor_disposition_changed'
    assert rows['c']['changed_ancestor_declaration_task_ids'] == ['a']
    assert rows['c']['current_declared_state'] == 'accept_declared_evidence'
    assert rows['c']['current_acceptance_disposition'] == 'predecessor_acceptance_missing'
    assert rows['d']['impact'] == 'unchanged_declaration_and_disposition'
    assert not result['execution_authorized']
    assert b'Withdraw earlier decision' not in impact.canonical(result)


@pytest.mark.parametrize('which', ['wrong_evidence', 'wrong_old_pin', 'wrong_task', 'bad_counts',
                                  'bad_gap', 'fake_disposition', 'receipt_scope', 'receipt_changed', 'authority'])
def test_resigned_invalid_sources_refused(revisions, which):
    old, new, receipt = deepcopy(revisions)
    if which == 'wrong_old_pin':
        with pytest.raises(ValueError):
            impact.project(old, '0' * 64, new, new[impact.SOURCE_PIN], receipt, receipt[patch.PIN])
        return
    if which == 'wrong_evidence':
        new['investigation_evidence_sha256'] = '0' * 64
    elif which == 'wrong_task':
        new['tasks'][1]['task_sha256'] = '0' * 64
    elif which == 'bad_counts':
        new['acceptance_disposition_counts']['pending_review'] = 0
    elif which == 'bad_gap':
        new['tasks'][1]['predecessors_without_local_acceptance'] = []
    elif which == 'fake_disposition':
        new['tasks'][1]['acceptance_disposition'] = 'local_acceptance_declared'
    elif which == 'receipt_scope':
        receipt['previous_acceptance_declaration_sha256'] = '0' * 64
    elif which == 'receipt_changed':
        receipt['tasks'][0]['changed'] = False
    else:
        new['execution_authorized'] = True
    with pytest.raises(ValueError):
        project((old, sign(new, impact.SOURCE_PIN), sign(receipt, patch.PIN)))


def test_determinism_and_no_mutation(revisions):
    saved = deepcopy(revisions)
    first = project(revisions)
    assert first == project(revisions)
    first['tasks'][0]['changed_ancestor_declaration_task_ids'].append('other')
    assert revisions == saved
