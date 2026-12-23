"""Exact amendment declarations preserve original proposals and prohibit silent evidence reuse."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment as amendment
from test_task_context_pilot_delivery_advisory_investigation_release_plan_source import reviewed
from test_task_context_pilot_delivery_advisory_investigation_release_plan import task, project


@pytest.fixture
def plans():
    source = reviewed()
    before = project(source, [task(name='a'), task(name='b', depends_on=['a']), task(name='removed')])
    changed = task(name='a')
    changed['title'] = 'Amended investigation'
    after = project(source, [changed, task(name='b', depends_on=['a']), task(name='new')])
    return source, source[decision.PIN], before, before[planning.PIN], after, after[planning.PIN]


def declaration(plans, policy='allow_explicit_task_amendments'):
    value = amendment.declaration(*plans, 'reviewer', '2027-01-06', policy)
    value['private_overall_reason'] = 'Explicit local amendment of original tasks.'
    for row in value['task_changes']:
        if row['contract_change'] != 'unchanged_contract':
            row['private_reason'] = 'Explain exact contract change.'
    return value


def project_amendment(plans, value):
    return amendment.project(*plans, value, amendment.digest(value))


def test_amendment_preserves_original_proposal_and_task_populations(plans):
    result = project_amendment(plans, declaration(plans))
    assert result['original_proposal_count'] == 4
    assert result['previous_task_count'] == result['current_task_count'] == 3
    assert result['task_change_counts'] == {'unchanged_contract': 1, 'changed_contract': 1,
                                             'new_task': 1, 'removed_task': 1}
    assert result['dependency_impact_counts']['predecessor_contract_changed'] == 1
    assert result['task_changes'][1]['changed_ancestor_task_ids'] == ['a']
    assert result['proposal_changes'][1]['added_task_ids'] == ['new']
    assert result['proposal_changes'][1]['removed_task_ids'] == ['removed']
    assert not result['previous_task_contracts_preserved']
    assert not result['previous_evidence_carried_forward']
    assert not result['previous_acceptance_carried_forward']
    assert not result['execution_authorized']


def test_strict_policy_refuses_changed_and_removed_prior_contracts(plans):
    with pytest.raises(ValueError, match='Strict'):
        project_amendment(plans, declaration(plans, 'require_exact_prior_task_contracts'))


def test_strict_policy_accepts_addition_without_reusing_evidence(plans):
    source, source_pin, before, before_pin, _, _ = plans
    tasks = [{key: row[key] for key in planning.TASK_KEYS} for row in before['tasks']]
    after = project(source, [*tasks, task(name='added')])
    args = (source, source_pin, before, before_pin, after, after[planning.PIN])
    result = project_amendment(args, declaration(args, 'require_exact_prior_task_contracts'))
    assert result['previous_task_contracts_preserved']
    assert result['task_change_counts']['new_task'] == 1
    assert result['unchanged_contracts_requiring_new_plan_evidence_declaration_count'] == 3
    assert all(row['requires_new_plan_evidence_declaration'] for row in result['task_changes'])


@pytest.mark.parametrize('fault', ['missing_row', 'wrong_task', 'wrong_pin', 'changed_state',
                                  'missing_reason', 'unchanged_reason', 'missing_overall_reason',
                                  'predating_review', 'bad_label', 'unknown_policy', 'extra_field'])
def test_invalid_amendment_declarations_refused(plans, fault):
    value = declaration(plans)
    if fault == 'missing_row':
        value['task_changes'].pop()
    elif fault == 'wrong_task':
        value['task_changes'][0]['task_id'] = 'other'
    elif fault == 'wrong_pin':
        value['task_changes'][0]['previous_task_sha256'] = '0' * 64
    elif fault == 'changed_state':
        value['task_changes'][0]['contract_change'] = 'unchanged_contract'
    elif fault == 'missing_reason':
        value['task_changes'][0]['private_reason'] = None
    elif fault == 'unchanged_reason':
        value['task_changes'][1]['private_reason'] = 'Unexpected'
    elif fault == 'missing_overall_reason':
        value['private_overall_reason'] = None
    elif fault == 'predating_review':
        value['declared_amendment_date'] = '2027-01-04'
    elif fault == 'bad_label':
        value['private_reviewer_label'] = '../reviewer'
    elif fault == 'unknown_policy':
        value['policy'] = 'approve'
    else:
        value['execution_authorized'] = True
    with pytest.raises(ValueError):
        project_amendment(plans, value)


def test_same_plan_or_changed_source_refused(plans):
    source, pin, before, before_pin, after, after_pin = plans
    with pytest.raises(ValueError):
        amendment.template(source, pin, before, before_pin, before, before_pin)
    altered = deepcopy(after)
    altered['human_review_sha256'] = '0' * 64
    altered[planning.PIN] = planning.digest({k: v for k, v in altered.items() if k != planning.PIN})
    with pytest.raises(ValueError):
        amendment.template(source, pin, before, before_pin, altered, altered[planning.PIN])


def test_exact_determinism_and_no_mutation(plans):
    value = declaration(plans)
    saved = deepcopy((plans, value))
    result = project_amendment(plans, value)
    assert result == project_amendment(plans, value)
    assert (plans, value) == saved
    assert result[amendment.PIN] == amendment.digest({k: v for k, v in result.items() if k != amendment.PIN})
