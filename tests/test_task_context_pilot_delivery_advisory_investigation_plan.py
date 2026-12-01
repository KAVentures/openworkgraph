"""Private investigation planning preserves exact human proposal dispositions."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_mixed_human_projection as human
from test_task_context_pilot_delivery_advisory_mixed_human_projection import original


@pytest.fixture
def reviewed():
    source = original(4)
    declaration = human.declaration(source, source[human.RETURN_PIN], 'reviewer')
    for row, state in zip(declaration['proposals'], ('investigate', 'need_more_context', 'decline', 'pending')):
        row.update(state=state, note=None if state == 'pending' else 'Explicit review')
    return human.review(source, source[human.RETURN_PIN], declaration, human.digest(declaration))


def task(name='t1', numbers=(1,), deps=(), due='2027-01-05'):
    return planning.task(name, numbers, mode='offline_shadow_evaluation',
                         title='Compare retained observations', objective='Check exact source coverage',
                         owner_label='owner', independent_reviewer_label='reviewer', due_date=due,
                         required_artifacts=[planning.artifact('result', 'test_output', 'Retain test output')],
                         criteria=[planning.criterion('c1', 'missing_count', 'count', 'at_most', 0, 'result')],
                         stop_conditions=['Stop on missing source custody'], depends_on=deps)


def spec(reviewed, tasks):
    value = planning.specification(reviewed, reviewed[human.PIN])
    value['tasks'] = tasks
    return value


def report(reviewed, tasks):
    value = spec(reviewed, tasks)
    return planning.project(reviewed, reviewed[human.PIN], value, planning.digest(value))


def test_exact_proposal_population_and_unplanned_investigation(reviewed):
    result = report(reviewed, [])
    assert result['proposal_planning_counts'] == {
        'pending_human_declaration': 1, 'more_context_declared': 1, 'declined': 1,
        'investigation_not_planned': 1, 'investigation_planned': 0}
    assert not result['all_investigation_proposals_planned']
    assert not result['execution_authorized']


def test_plan_preserves_exact_source_and_topological_order(reviewed):
    result = report(reviewed, [task('t2', deps=('t1',)), task('t1')])
    assert result['declared_topological_task_order'] == ['t1', 't2']
    assert result['tasks'][0]['declared_initial_dependency_state'] == 'awaiting_predecessors'
    assert result['tasks'][1]['declared_initial_dependency_state'] == 'no_predecessors'
    assert result['proposal_coverage'][0]['task_ids'] == ['t2', 't1']
    assert result['proposal_coverage'][0]['proposal_sha256'] == reviewed['proposals'][0]['proposal_sha256']
    assert result['all_investigation_proposals_planned']
    assert not result['policy_approval_verified']
    assert not result['actual_task_execution_verified']
    assert not result['reviewer_identity_verified']
    assert result['resolved_original_action_count'] == 0


@pytest.mark.parametrize('number', [2, 3, 4, 5])
def test_other_dispositions_cannot_be_promoted_to_tasks(reviewed, number):
    with pytest.raises(ValueError):
        report(reviewed, [task(numbers=(number,))])


@pytest.mark.parametrize('fault', ['cycle', 'unknown', 'duplicate', 'case_alias', 'late_predecessor'])
def test_invalid_dependency_graph(reviewed, fault):
    if fault == 'cycle':
        rows = [task('a', deps=('b',)), task('b', deps=('a',))]
    elif fault == 'unknown':
        rows = [task('a', deps=('b',))]
    elif fault == 'duplicate':
        rows = [task('a'), task('a')]
    elif fault == 'case_alias':
        rows = [task('a'), task('A')]
    else:
        rows = [task('a', due='2027-02-01'), task('b', deps=('a',))]
    with pytest.raises(ValueError):
        report(reviewed, rows)


@pytest.mark.parametrize('field,value', [
    ('mode', 'production_write'), ('task_id', '../task'), ('owner_label', 'REVIEWER'),
    ('due_date', '2027-02-30'), ('objective', ''), ('stop_conditions', []),
    ('stop_conditions', ['x', 'x']), ('proposal_numbers', [True]),
    ('proposal_numbers', [1, 1]), ('depends_on', ['t1']),
    ('required_artifacts', []), ('criteria', []),
])
def test_bad_task_scope(reviewed, field, value):
    row = task()
    row[field] = value
    with pytest.raises(ValueError):
        report(reviewed, [row])


@pytest.mark.parametrize('field,value', [
    ('unit', 'undefined'), ('operator', 'approximately'),
    ('threshold', True), ('threshold', -1), ('threshold', 10 ** 12 + 1),
    ('artifact_id', 'missing'), ('metric', '../metric'),
])
def test_bad_criterion(reviewed, field, value):
    row = task()
    row['criteria'][0][field] = value
    with pytest.raises(ValueError):
        report(reviewed, [row])


def test_basis_point_range_and_artifact_kind(reviewed):
    row = task()
    row['criteria'][0].update(unit='basis_points', threshold=10001)
    with pytest.raises(ValueError):
        report(reviewed, [row])
    row['criteria'][0]['threshold'] = 10000
    row['required_artifacts'][0]['kind'] = 'review_note'
    with pytest.raises(ValueError):
        report(reviewed, [row])


def test_unknown_authorization_fields_rejected(reviewed):
    row = task()
    row['execution_authorized'] = True
    with pytest.raises(ValueError):
        report(reviewed, [row])


def test_exact_independent_plan_and_review_pins(reviewed):
    value = spec(reviewed, [task()])
    with pytest.raises(ValueError):
        planning.project(reviewed, reviewed[human.PIN], value, '0' * 64)
    with pytest.raises(ValueError):
        planning.project(reviewed, '0' * 64, value, planning.digest(value))
    value['template_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        planning.project(reviewed, reviewed[human.PIN], value, planning.digest(value))


def test_no_mutation_and_deterministic_digest(reviewed):
    rows = [task()]
    saved = deepcopy((reviewed, rows))
    result = report(reviewed, rows)
    assert result == report(reviewed, rows)
    assert (reviewed, rows) == saved
    assert result[planning.PIN] == planning.digest({k: v for k, v in result.items() if k != planning.PIN})
