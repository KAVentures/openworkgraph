"""Common investigation contracts preserve release-reviewed proposal provenance."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from test_task_context_pilot_delivery_advisory_investigation_release_plan_source import reviewed


def task(number=2, due='2027-01-05', name='followup', depends_on=()):
    return planning.task(name, [number], depends_on=depends_on, mode='local_read_only_review',
                         title='Inspect missing coverage', objective='Check exact original retained observations',
                         owner_label='owner', independent_reviewer_label='reviewer', due_date=due,
                         required_artifacts=[planning.artifact('metric', 'metric_observation', 'Missing count')],
                         criteria=[planning.criterion('c1', 'missing_count', 'count', 'equal', 0, 'metric')],
                         stop_conditions=['Stop on missing source custody'])


def project(source, tasks):
    value = planning.specification(source, source[decision.PIN])
    value['tasks'] = tasks
    return planning.project(source, source[decision.PIN], value, planning.digest(value))


def test_release_plan_binds_all_original_dispositions_and_exact_origin():
    source = reviewed()
    plan = project(source, [task()])
    assert plan['human_review_sha256'] == source[decision.PIN]
    assert plan['release_review_origin'] == {
        'source_kind': 'release_review', 'release_decision_sha256': source[decision.PIN],
        'release_return_report_sha256': source['return_report_sha256'],
        'release_declaration_sha256': source['declaration_sha256']}
    assert [row['planning_state'] for row in plan['proposal_coverage']] == [
        'pending_human_declaration', 'investigation_planned', 'more_context_declared', 'declined']
    assert plan['tasks'][0]['original_proposals'][0]['proposal_sha256'] == source['proposals'][1]['proposal_sha256']
    assert plan['tasks'][0]['original_proposals'][0]['human_declaration_sha256'] == planning.digest(source['proposals'][1])
    assert not plan['execution_authorized']
    assert not plan['policy_approval_verified']


@pytest.mark.parametrize('number,due', [(1, '2027-01-05'), (3, '2027-01-05'), (4, '2027-01-05'),
                                       (2, '2027-01-04')])
def test_release_plan_refuses_ineligible_or_predating_task(number, due):
    with pytest.raises(ValueError):
        project(reviewed(), [task(number, due)])


def test_empty_plan_does_not_claim_investigation_completed():
    plan = project(reviewed(), [])
    assert plan['proposal_coverage'][1]['planning_state'] == 'investigation_not_planned'
    assert not plan['all_investigation_proposals_planned']
    assert not plan['actual_task_execution_verified']


def test_shared_evidence_and_acceptance_pipeline_preserves_release_plan_identity():
    source = reviewed()
    plan = project(source, [task()])
    pin = plan[planning.PIN]
    value = intake.declaration(plan, pin)
    row = value['tasks'][0]
    row['state'] = 'evidence_retained_declared'
    raw = planning.canonical(intake.metric_artifact(plan['tasks'][0], 'metric', [
        {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': 0}]))
    from hashlib import sha256
    row['artifacts'][0].update(state='retained', bytes_sha256=sha256(raw).hexdigest(),
                               byte_count=len(raw))
    result = intake.project(plan, pin, value, planning.digest(value), {('followup', 'metric'): raw})
    assert result['investigation_plan_sha256'] == pin
    assert result['all_tasks_have_declared_criteria_met']
    assert not result['measurement_truth_verified']
    evidence_pin = result[intake.PIN]
    review = acceptance.declaration(plan, pin, result, evidence_pin)
    review['tasks'][0].update(state='accept_declared_evidence', review_date='2027-01-06',
                              note='Inspect original declared criterion evidence')
    accepted = acceptance.project(plan, pin, result, evidence_pin, review, planning.digest(review))
    assert accepted['investigation_plan_sha256'] == pin
    assert accepted['all_tasks_have_local_acceptance_declared']
    assert not accepted['execution_authorized']
    assert not accepted['production_deployment_approved']


def test_shared_dependency_order_unchanged_for_release_origin():
    plan = project(reviewed(), [task(name='second', depends_on=['first']), task(name='first')])
    assert plan['declared_topological_task_order'] == ['first', 'second']
    assert plan['tasks'][0]['declared_initial_dependency_state'] == 'awaiting_predecessors'


def test_release_plan_deterministic_without_source_mutation():
    source = reviewed()
    tasks = [task()]
    saved = deepcopy((source, tasks))
    first = project(source, tasks)
    assert first == project(source, tasks)
    assert (source, tasks) == saved
    assert first[planning.PIN] == planning.digest({k: v for k, v in first.items() if k != planning.PIN})
