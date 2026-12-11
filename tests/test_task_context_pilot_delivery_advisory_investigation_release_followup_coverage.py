"""Selected facts remain visible even when advice never references them."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_release_handoff as handoff
from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from evals import task_context_pilot_delivery_advisory_investigation_release_followup_coverage as coverage
from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from test_task_context_pilot_delivery_advisory_investigation_release_handoff import selected, prepared
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_query import releases
from test_task_context_pilot_delivery_advisory_investigation_cohort import roster
from test_task_context_pilot_delivery_advisory_investigation_release_plan import task


@pytest.fixture
def reviewed_facts(selected):
    files, custody = prepared(selected)
    request_raw = files[handoff.REQUEST_FILE]
    request = json.loads(request_raw)
    value = {'format': handoff.RESPONSE, 'packet_bytes_sha256': request['packet_bytes_sha256'],
             'proposals': [
                 {'proposal_number': 1, 'category': 'investigate_missingness',
                  'references': ['r001', 'r002'], 'rationale': 'Inspect coverage.', 'uncertainty': 'Local only.'},
                 {'proposal_number': 2, 'category': 'investigate_retention',
                  'references': ['r002'], 'rationale': 'Inspect retention.', 'uncertainty': 'Local only.'},
                 {'proposal_number': 3, 'category': 'request_more_context',
                  'references': ['r003'], 'rationale': 'Request more context.', 'uncertainty': 'Local only.'}]}
    raw = handoff.canonical(value)
    returned = handoff.review(request_raw, custody, custody[handoff.PIN], raw, sha256(raw).hexdigest())
    declaration = decision.declaration(returned, returned[handoff.RETURN_PIN], 'reviewer')
    for row, state in zip(declaration['proposals'], ('investigate', 'investigate', 'decline')):
        row.update(state=state, declared_review_date='2027-01-05', note='Private explicit declaration')
    decisions = decision.review(returned, returned[handoff.RETURN_PIN], declaration, decision.digest(declaration))
    return (request_raw, custody, custody[handoff.PIN], returned, returned[handoff.RETURN_PIN],
            decisions, decisions[decision.PIN])


def plan(source, tasks):
    report, pin = source[-2:]
    value = planning.specification(report, pin)
    value['tasks'] = tasks
    result = planning.project(report, pin, value, planning.digest(value))
    return result, result[planning.PIN]


def shared_task():
    value = task(number=1)
    value['proposal_numbers'] = [1, 2]
    return value


def evidence(plan_source, *, observed=False):
    report, pin = plan_source
    value = intake.declaration(report, pin)
    artifacts = {}
    if observed:
        for row, original in zip(value['tasks'], report['tasks']):
            row['state'] = 'evidence_retained_declared'
            raw = planning.canonical(intake.metric_artifact(original, 'metric', [
                {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': 0}]))
            row['artifacts'][0].update(state='retained', bytes_sha256=sha256(raw).hexdigest(), byte_count=len(raw))
            artifacts[(row['task_id'], 'metric')] = raw
    result = intake.project(report, pin, value, planning.digest(value), artifacts)
    return result, result[intake.PIN]


def accepted(plan_source, evidence_source, *, accept=False):
    value = acceptance.declaration(*plan_source, *evidence_source)
    if accept:
        for row in value['tasks']:
            row.update(state='accept_declared_evidence', review_date='2027-01-06', note='Private acceptance note')
    result = acceptance.project(*plan_source, *evidence_source, value, planning.digest(value))
    return result, result[acceptance.PIN]


def test_frozen_fact_denominator_with_overlapping_proposals_and_shared_task(reviewed_facts):
    plan_source = plan(reviewed_facts, [shared_task()])
    result = coverage.project(*reviewed_facts, *plan_source)
    assert result['selected_fact_count'] == 4
    assert result['original_proposal_count'] == 3
    assert result['distinct_planned_task_count'] == 1
    assert result['fact_proposal_edge_count'] == 4
    assert result['proposal_task_edge_count'] == 2
    assert result['fact_task_edge_count'] == 2
    assert [row['followup_state'] for row in result['facts']] == [
        'followup_evidence_unobserved', 'followup_evidence_unobserved',
        'no_investigate_declaration', 'unreferenced_by_returned_advice']
    assert result['facts'][1]['linked_proposal_numbers'] == [1, 2]
    assert result['facts'][1]['linked_task_ids'] == ['followup']
    assert not result['all_selected_facts_have_linked_local_acceptance_declared']


def test_unplanned_eligible_proposal_cannot_be_hidden_by_other_planned_proposal(reviewed_facts):
    plan_source = plan(reviewed_facts, [task(number=1)])
    result = coverage.project(*reviewed_facts, *plan_source)
    assert result['facts'][0]['followup_state'] == 'followup_evidence_unobserved'
    assert result['facts'][1]['followup_state'] == 'investigation_unplanned'
    assert result['proposals'][1]['followup_state'] == 'investigation_unplanned'


@pytest.mark.parametrize('observed,reviewed,accept,expected', [
    (False, False, False, 'followup_criteria_incomplete'),
    (True, False, False, 'followup_acceptance_unobserved'),
    (True, True, False, 'followup_acceptance_incomplete'),
    (True, True, True, 'all_linked_local_acceptance_declared'),
])
def test_evidence_and_acceptance_distinguish_absence_and_declarations(reviewed_facts, observed, reviewed, accept, expected):
    plan_source = plan(reviewed_facts, [shared_task()])
    evidence_source = evidence(plan_source, observed=observed)
    review = accepted(plan_source, evidence_source, accept=accept) if reviewed else (None, None)
    result = coverage.project(*reviewed_facts, *plan_source, *evidence_source, *review)
    assert result['facts'][0]['followup_state'] == expected
    assert result['facts'][1]['followup_state'] == expected
    assert result['facts'][2]['followup_state'] == 'no_investigate_declaration'
    assert result['facts'][3]['followup_state'] == 'unreferenced_by_returned_advice'
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    assert not result['business_outcome_verified']
    assert not result['all_selected_facts_have_linked_local_acceptance_declared']
    assert result['all_investigate_proposals_have_linked_local_acceptance_declared'] is accept


@pytest.mark.parametrize('fault', ['custody_pin', 'decision_pin', 'plan_pin', 'wrong_plan', 'changed_request'])
def test_tampered_or_incompatible_sources_refused(reviewed_facts, fault):
    inputs = list(deepcopy(reviewed_facts))
    plan_source = list(plan(reviewed_facts, [shared_task()]))
    if fault == 'custody_pin':
        inputs[2] = '0' * 64
    elif fault == 'decision_pin':
        inputs[-1] = '0' * 64
    elif fault == 'plan_pin':
        plan_source[1] = '0' * 64
    elif fault == 'wrong_plan':
        plan_source[0]['proposal_coverage'][0]['task_ids'] = []
        plan_source[0][planning.PIN] = planning.digest({
            k: v for k, v in plan_source[0].items() if k != planning.PIN})
        plan_source[1] = plan_source[0][planning.PIN]
    else:
        inputs[0] += b' '
    with pytest.raises(ValueError):
        coverage.project(*inputs, *plan_source)


def test_no_mutation_and_no_private_prose(reviewed_facts):
    plan_source = plan(reviewed_facts, [shared_task()])
    saved = deepcopy((reviewed_facts, plan_source))
    result = coverage.project(*reviewed_facts, *plan_source)
    assert result == coverage.project(*reviewed_facts, *plan_source)
    assert (reviewed_facts, plan_source) == saved
    assert result[coverage.PIN] == coverage.digest({k: v for k, v in result.items() if k != coverage.PIN})
    raw = coverage.canonical(result)
    assert b'Inspect coverage.' not in raw
    assert b'Private explicit declaration' not in raw
