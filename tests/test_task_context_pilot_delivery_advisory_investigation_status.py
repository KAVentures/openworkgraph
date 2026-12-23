"""Categorical status preserves missingness and local coordination boundaries."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_investigation_status as status
from test_task_context_pilot_delivery_advisory_investigation_plan import reviewed
from test_task_context_pilot_delivery_advisory_investigation_evidence import planned, populated, project
from test_task_context_pilot_delivery_advisory_investigation_acceptance import evidenced, accepted, decide


def page(plan, evidence=None, review=None, value=None, cursor=None):
    return status.page(plan, plan[planning.PIN], evidence, evidence[intake.PIN] if evidence else None,
                       review, review[acceptance.PIN] if review else None,
                       value or status.query('task'), cursor)


def test_no_retained_evidence_is_distinct_from_explicit_missing(planned):
    absent = page(planned)
    explicit = project(planned, intake.declaration(planned, planned[planning.PIN]), {})
    present = page(planned, explicit)
    assert not absent['coverage']['evidence_report_retained']
    assert present['coverage']['evidence_report_retained']
    assert absent['rows'][0]['retained_artifact_count'] is None
    assert present['rows'][0]['retained_artifact_count'] == 0
    assert absent['rows'][0]['evidence_disposition'] is None
    assert present['rows'][0]['evidence_disposition'] == 'not_started_declared'


def test_proposal_population_retains_original_dispositions(planned):
    result = page(planned, value=status.query('proposal'))
    assert [row['suggested_local_operation'] for row in result['rows']] == [
        'inspect_planned_tasks', 'obtain_more_original_context', 'retain_declined_proposal',
        'await_original_human_declaration']
    assert result['coverage']['original_proposal_count'] == 4


def test_declared_threshold_failure_and_dependency_block(planned):
    value, artifacts = populated(planned, (0, 1))
    evidence = project(planned, value, artifacts)
    result = page(planned, evidence)
    assert [row['suggested_local_operation'] for row in result['rows']] == [
        'inspect_predecessor_evidence', 'inspect_unmet_threshold']
    criteria = page(planned, evidence, value=status.query('criterion'))
    assert [row['declared_observed_value'] for row in criteria['rows']] == [0, 1]


def test_pending_and_accepted_review_have_distinct_status(evidenced):
    plan, evidence = evidenced
    pending = page(plan, evidence)
    result = page(plan, evidence, decide(evidenced, accepted(evidenced)))
    assert all(row['suggested_local_operation'] == 'await_local_acceptance' for row in pending['rows'])
    assert all(row['suggested_local_operation'] == 'retain_local_acceptance_declaration' for row in result['rows'])
    assert not result['production_deployment_approved']
    assert not result['execution_authorized']


def test_status_omits_private_notes_labels_and_advice(evidenced):
    plan, evidence = evidenced
    raw = status.canonical(page(plan, evidence, decide(evidenced, accepted(evidenced))))
    for secret in (b'Untrusted suggestion', b'Review retained local evidence',
                   b'declared_owner_label', b'declared_reviewer_label', b'private_blocked_reason'):
        assert secret not in raw


@pytest.mark.parametrize('kind', status.KINDS)
def test_exact_pagination_and_order(evidenced, kind):
    plan, evidence = evidenced
    review = decide(evidenced, accepted(evidenced))
    value = status.query(kind, max_rows=1)
    rows, cursor = [], None
    while True:
        result = page(plan, evidence, review, value, cursor)
        assert result['coverage']['rows_before_page'] == len(rows)
        rows.extend(result['rows'])
        cursor = result['next_cursor']
        if cursor is None:
            break
    assert rows == page(plan, evidence, review, status.query(kind))['rows']


def test_exact_task_and_proposal_filters(evidenced):
    plan, evidence = evidenced
    value = status.query('criterion', task_ids=['first'], proposal_numbers=[1])
    result = page(plan, evidence, value=value)
    assert len(result['rows']) == 1
    assert result['rows'][0]['task_id'] == 'first'
    with pytest.raises(ValueError):
        page(plan, evidence, value=status.query('task', task_ids=['unknown']))
    with pytest.raises(ValueError):
        page(plan, evidence, value=status.query('task', proposal_numbers=[32]))


def test_cursor_bound_to_all_source_pins(evidenced):
    plan, evidence = evidenced
    value = status.query('task', max_rows=1)
    first = page(plan, evidence, value=value)
    with pytest.raises(ValueError):
        page(plan, evidence, decide(evidenced, accepted(evidenced)), value, first['next_cursor'])
    with pytest.raises(ValueError):
        page(plan, evidence, value=status.query('task', max_rows=2), cursor=first['next_cursor'])


def test_bad_query_and_cursor(evidenced):
    plan, evidence = evidenced
    for args in ({'task_ids': ['first', 'first']}, {'max_rows': True},
                 {'max_bytes': 4095}, {'next_operation': 'execute'}):
        with pytest.raises(ValueError):
            status.query('task', **args)
    value = status.query('task', max_rows=1)
    cursor = page(plan, evidence, value=value)['next_cursor']
    cursor['offset'] = 2
    with pytest.raises(ValueError):
        page(plan, evidence, value=value, cursor=cursor)


def test_determinism_and_no_mutation(evidenced):
    plan, evidence = evidenced
    review = decide(evidenced, accepted(evidenced))
    saved = deepcopy((plan, evidence, review))
    first = page(plan, evidence, review)
    assert first == page(plan, evidence, review)
    assert (plan, evidence, review) == saved
    assert first[status.PIN] == status.digest({k: v for k, v in first.items() if k != status.PIN})
