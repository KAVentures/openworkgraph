"""Explicit amendment intent preserves original task order and exact preconditions."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_plan_author as author
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment_delta as delta
from test_task_context_pilot_delivery_advisory_investigation_plan_amendment_delta import task
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage import plan, sign

SCOPE = 'f' * 64


def contract(row):
    return {key: deepcopy(row[key]) for key in delta.TASK_KEYS}


def material():
    old, _ = plan([task('a'), task('b', ['a']), task('c')], 1)
    old['template_sha256'] = 'e' * 64
    spec = {'format': author.SPEC, 'human_review_sha256': old['human_review_sha256'],
            'template_sha256': old['template_sha256'], 'tasks': [contract(row) for row in old['tasks']]}
    old['specification_sha256'] = author.digest(spec)
    old, pin = sign(old, author.PLAN_PIN)
    value = {'format': author.FORMAT, 'scope_sha256': SCOPE, 'previous_plan_sha256': pin,
             'previous_specification_sha256': old['specification_sha256'], 'reviewer_label': 'reviewer',
             'declared_amendment_date': '2027-01-08', 'policy': author.POLICIES[1],
             'private_overall_reason': 'Private overall reason', 'task_edits': [
                 {'operation': 'replace', 'task_id': 'a', 'previous_task_sha256': old['tasks'][0]['task_sha256'],
                  'task': contract(task('a', title='New objective')), 'private_reason': 'Private change'},
                 {'operation': 'remove', 'task_id': 'c', 'previous_task_sha256': old['tasks'][2]['task_sha256'],
                  'task': None, 'private_reason': 'Private removal'},
                 {'operation': 'add', 'task_id': 'd', 'previous_task_sha256': None,
                  'task': contract(task('d', ['b'])), 'private_reason': 'Private addition'}]}
    return old, pin, value


def run(old, pin, value):
    return author.project(SCOPE, old, pin, value, author.digest(value))


def test_exact_full_spec_and_transitive_change_population():
    old, pin, value = material()
    spec, reasons, receipt = run(old, pin, value)
    assert [row['task_id'] for row in spec['tasks']] == ['a', 'b', 'd']
    assert spec['tasks'][1] == contract(old['tasks'][1])
    assert set(reasons) == {'a', 'c', 'd'}
    assert receipt['current_specification_sha256'] == author.digest(spec)
    assert [row['contract_change'] for row in receipt['task_changes']] == [
        'changed_contract', 'unchanged_contract', 'removed_task', 'new_task']
    assert receipt['task_changes'][1]['dependency_impact'] == 'predecessor_contract_changed'
    assert b'Private' not in author.canonical(receipt)
    assert not receipt['full_plan_semantics_verified'] and not receipt['amendment_applied']
    assert not receipt['previous_acceptance_carried_forward'] and not receipt['execution_authorized']


def test_strict_policy_permits_only_new_tasks():
    old, pin, value = material()
    value['policy'] = author.POLICIES[0]
    value['task_edits'] = value['task_edits'][-1:]
    spec, _, _ = run(old, pin, value)
    assert [row['task_id'] for row in spec['tasks']] == ['a', 'b', 'c', 'd']


@pytest.mark.parametrize('which', ['scope', 'plan', 'spec', 'policy', 'missing_reason', 'bad_date', 'bad_reviewer',
    'empty', 'stale', 'duplicate', 'unknown_operation', 'unknown_task', 'existing_add', 'add_pin', 'rename', 'case_alias',
    'remove_contract', 'missing_contract_field', 'no_op', 'unknown_predecessor', 'cycle', 'old_spec', 'authority'])
def test_invalid_or_stale_edits_refused(which):
    old, pin, value = material()
    rows = value['task_edits']
    if which == 'scope': value['scope_sha256'] = '0' * 64
    elif which == 'plan': value['previous_plan_sha256'] = '0' * 64
    elif which == 'spec': value['previous_specification_sha256'] = '0' * 64
    elif which == 'policy': value['policy'] = author.POLICIES[0]
    elif which == 'missing_reason': rows[0]['private_reason'] = None
    elif which == 'bad_date': value['declared_amendment_date'] = '2027-02-30'
    elif which == 'bad_reviewer': value['reviewer_label'] = '../reviewer'
    elif which == 'empty': rows.clear()
    elif which == 'stale': rows[0]['previous_task_sha256'] = '0' * 64
    elif which == 'duplicate': rows.append(deepcopy(rows[0]))
    elif which == 'unknown_operation': rows[0]['operation'] = 'execute'
    elif which == 'unknown_task': rows[1]['task_id'] = 'missing'
    elif which == 'existing_add': rows[-1].update(task_id='b', task=contract(old['tasks'][1]))
    elif which == 'add_pin': rows[-1]['previous_task_sha256'] = 'a' * 64
    elif which == 'rename': rows[0]['task']['task_id'] = 'renamed'
    elif which == 'case_alias': rows[-1].update(task_id='A', task=contract(task('A')))
    elif which == 'remove_contract': rows[1]['task'] = contract(old['tasks'][2])
    elif which == 'missing_contract_field': del rows[0]['task']['objective']
    elif which == 'no_op': rows[0]['task'] = contract(old['tasks'][0])
    elif which == 'unknown_predecessor': rows[-1]['task']['depends_on'] = ['c']
    elif which == 'cycle': rows[0]['task']['depends_on'] = ['b']
    else:
        old['specification_sha256' if which == 'old_spec' else 'execution_authorized'] = '0' * 64 if which == 'old_spec' else True
        old, pin = sign(old, author.PLAN_PIN)
        value['previous_plan_sha256'] = pin
    with pytest.raises(ValueError):
        run(old, pin, value)


def test_no_mutation_and_wrong_pin_refused():
    old, pin, value = material()
    saved = deepcopy((old, pin, value))
    assert run(old, pin, value) == run(old, pin, value)
    assert (old, pin, value) == saved
    with pytest.raises(ValueError):
        author.project(SCOPE, old, pin, value, '0' * 64)
