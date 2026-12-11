"""Exact task revision and transitive dependency impact, never implicit evidence reuse."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment_delta as delta


def task(name, deps=(), title=None):
    body = {'task_id': name, 'proposal_numbers': [1], 'depends_on': list(deps),
            'mode': 'local_read_only_review', 'title': title or name, 'objective': 'Inspect evidence',
            'owner_label': 'owner', 'independent_reviewer_label': 'reviewer', 'due_date': '2027-01-05',
            'required_artifacts': [], 'criteria': [], 'stop_conditions': ['Stop on missing source']}
    return {**body, 'task_sha256': delta.digest(body)}


def test_exact_contract_change_and_transitive_dependency_impact():
    old = [task('a'), task('b', ['a']), task('c', ['b']), task('d')]
    new = [task('c', ['b']), task('b', ['a']), task('a', title='Changed title'), task('d'), task('e', ['c'])]
    rows = delta.compare(old, new)
    assert [row['task_id'] for row in rows] == ['a', 'b', 'c', 'd', 'e']
    assert [row['dependency_impact'] for row in rows] == [
        'changed_contract', 'predecessor_contract_changed', 'predecessor_contract_changed',
        'unchanged_contract', 'new_task']
    assert rows[0]['changed_contract_fields'] == ['title']
    assert rows[1]['changed_ancestor_task_ids'] == rows[2]['changed_ancestor_task_ids'] == ['a']
    assert rows[4]['changed_ancestor_task_ids'] == ['a']
    assert all(row['requires_new_plan_evidence_declaration'] for row in rows)
    assert all(not row['prior_evidence_carried_forward'] and not row['prior_acceptance_carried_forward']
               and not row['execution_authorized'] for row in rows)


def test_removed_tasks_remain_visible_and_new_tasks_have_null_previous_digest():
    rows = delta.compare([task('old')], [task('new')])
    assert [row['contract_change'] for row in rows] == ['removed_task', 'new_task']
    assert rows[0]['current_task_sha256'] is None
    assert rows[1]['previous_task_sha256'] is None
    assert not rows[0]['requires_new_plan_evidence_declaration']
    assert rows[1]['requires_new_plan_evidence_declaration']


def test_dependency_replacement_is_explicit_contract_change():
    old = [task('a'), task('b', ['a'])]
    new = [task('c'), task('b', ['c'])]
    rows = delta.compare(old, new)
    assert rows[1]['changed_contract_fields'] == ['depends_on']
    assert rows[1]['previous_predecessors'] == ['a']
    assert rows[1]['current_predecessors'] == ['c']
    assert rows[1]['changed_ancestor_task_ids'] == ['c']


def test_no_changes_are_not_implicitly_accepted():
    rows = delta.compare([task('a')], [task('a')])
    assert rows[0]['contract_change'] == 'unchanged_contract'
    assert not rows[0]['prior_evidence_carried_forward']
    assert delta.compare([], []) == []


@pytest.mark.parametrize('which', ['duplicate', 'case_alias', 'case_rename', 'bad_digest',
                                  'unknown_dep', 'cycle', 'old_cycle', 'duplicate_dep', 'self_dep',
                                  'invalid_id', 'too_many', 'missing_field'])
def test_invalid_task_inventory_is_refused(which):
    old = [task('a')]
    new = [task('a')]
    if which == 'duplicate':
        new.append(task('a'))
    elif which == 'case_alias':
        new.append(task('A'))
    elif which == 'case_rename':
        new = [task('A')]
    elif which == 'bad_digest':
        new[0]['task_sha256'] = '0' * 64
    elif which == 'unknown_dep':
        new = [task('a', ['missing'])]
    elif which == 'cycle':
        new = [task('a', ['b']), task('b', ['a'])]
    elif which == 'old_cycle':
        old = [task('a', ['b']), task('b', ['a'])]
    elif which == 'duplicate_dep':
        new = [task('a'), task('b', ['a', 'a'])]
    elif which == 'self_dep':
        new = [task('a', ['a'])]
    elif which == 'invalid_id':
        new = [task('../a')]
    elif which == 'too_many':
        new = [task('a' + str(n)) for n in range(65)]
    else:
        del new[0]['objective']
    with pytest.raises(ValueError):
        delta.compare(old, new)


def test_deterministic_without_input_mutation():
    old, new = [task('a'), task('b', ['a'])], [task('a', title='Changed'), task('b', ['a'])]
    saved = deepcopy((old, new))
    result = delta.compare(old, new)
    assert result == delta.compare(old, new)
    result[1]['current_predecessors'].clear()
    assert (old, new) == saved
