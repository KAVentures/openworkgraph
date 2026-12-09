"""Independent declared acceptance cannot bypass original evidence or dependency gates."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from test_task_context_pilot_delivery_advisory_investigation_plan import reviewed
from test_task_context_pilot_delivery_advisory_investigation_evidence import planned, populated, project


@pytest.fixture
def evidenced(planned):
    value, artifacts = populated(planned)
    return planned, project(planned, value, artifacts)


def declaration(evidenced):
    plan, evidence = evidenced
    return acceptance.declaration(plan, plan[planning.PIN], evidence, evidence[intake.PIN])


def decide(evidenced, value):
    plan, evidence = evidenced
    return acceptance.project(plan, plan[planning.PIN], evidence, evidence[intake.PIN],
                              value, acceptance.digest(value))


def accepted(evidenced):
    value = declaration(evidenced)
    for row in value['tasks']:
        row.update(state='accept_declared_evidence', review_date='2027-01-05',
                   note='Review retained local evidence against original criteria.')
    return value


def test_pending_does_not_infer_review(evidenced):
    result = decide(evidenced, declaration(evidenced))
    assert result['acceptance_disposition_counts']['pending_review'] == 2
    assert not result['all_tasks_have_local_acceptance_declared']
    assert not result['execution_authorized']


def test_all_declared_acceptances_preserve_explicit_limits(evidenced):
    result = decide(evidenced, accepted(evidenced))
    assert result['all_tasks_have_local_acceptance_declared']
    assert result['acceptance_disposition_counts']['local_acceptance_declared'] == 2
    for field in ('reviewer_identity_verified', 'reviewer_independence_verified',
                  'measurement_truth_verified', 'actual_task_execution_verified',
                  'policy_approval_verified', 'production_deployment_approved',
                  'external_distribution_authorized', 'execution_authorized'):
        assert result[field] is False
    assert result['resolved_original_action_count'] == 0


@pytest.mark.parametrize('state,expected', [('pending', 'pending_review'),
                                           ('decline_evidence', 'review_declined'),
                                           ('request_more_evidence', 'more_evidence_requested')])
def test_predecessor_requires_local_acceptance(evidenced, state, expected):
    value = accepted(evidenced)
    value['tasks'][1].update(state=state, note=None if state == 'pending' else 'Review concern',
                             review_date=None if state == 'pending' else '2027-01-05')
    result = decide(evidenced, value)
    second, first = result['tasks']
    assert first['acceptance_disposition'] == expected
    assert second['acceptance_disposition'] == 'predecessor_acceptance_missing'
    assert second['predecessors_without_local_acceptance'] == ['first']
    assert not result['all_tasks_have_local_acceptance_declared']


def test_failed_measurement_cannot_be_accepted(planned):
    value, artifacts = populated(planned, (0, 1))
    evidenced = planned, project(planned, value, artifacts)
    with pytest.raises(ValueError):
        decide(evidenced, accepted(evidenced))


def test_review_date_cannot_precede_accepted_predecessor(evidenced):
    value = accepted(evidenced)
    value['tasks'][0]['review_date'] = '2027-01-04'
    with pytest.raises(ValueError):
        decide(evidenced, value)


def test_late_review_is_explicit_not_a_failed_gate(evidenced):
    value = accepted(evidenced)
    value['tasks'][0]['review_date'] = '2027-01-06'
    result = decide(evidenced, value)
    assert result['tasks'][0]['review_date_after_declared_due_date']
    assert result['all_tasks_have_local_acceptance_declared']


@pytest.mark.parametrize('fault', ['wrong_task', 'wrong_evidence', 'wrong_reviewer',
                                  'unknown_state', 'missing_note', 'invalid_date',
                                  'extra_authority', 'missing_task', 'reorder'])
def test_bad_declaration_refused(evidenced, fault):
    value = accepted(evidenced)
    row = value['tasks'][0]
    if fault == 'wrong_task':
        row['task_sha256'] = '0' * 64
    elif fault == 'wrong_evidence':
        row['task_evidence_sha256'] = '0' * 64
    elif fault == 'wrong_reviewer':
        row['declared_reviewer_label'] = 'owner'
    elif fault == 'unknown_state':
        row['state'] = 'approved'
    elif fault == 'missing_note':
        row['note'] = None
    elif fault == 'invalid_date':
        row['review_date'] = '2027-02-30'
    elif fault == 'extra_authority':
        row['execution_authorized'] = True
    elif fault == 'missing_task':
        value['tasks'].pop()
    else:
        value['tasks'].reverse()
    with pytest.raises(ValueError):
        decide(evidenced, value)


def test_wrong_report_pin(evidenced):
    plan, evidence = evidenced
    value = declaration(evidenced)
    with pytest.raises(ValueError):
        acceptance.project(plan, plan[planning.PIN], evidence, evidence[intake.PIN], value, '0' * 64)


def test_preserves_inputs_and_deterministic_digest(evidenced):
    value = accepted(evidenced)
    saved = deepcopy((evidenced, value))
    result = decide(evidenced, value)
    assert result == decide(evidenced, value)
    assert (evidenced, value) == saved
    assert result[acceptance.PIN] == acceptance.digest({k: v for k, v in result.items() if k != acceptance.PIN})
