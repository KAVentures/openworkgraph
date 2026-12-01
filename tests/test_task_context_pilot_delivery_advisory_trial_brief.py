"""One compact private brief binds exact criteria and cost reports."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_trial_brief as brief
from evals import task_context_pilot_delivery_advisory_trial_policy as policy
from evals import task_context_pilot_delivery_advisory_trial_economics as economics
from evals import task_context_pilot_delivery_advisory_review_client_metrics as metrics
from test_task_context_pilot_delivery_advisory_trial_policy import inputs, p


def material():
    args = inputs()
    spec, spec_pin, report, report_pin = args[:4]
    criteria = policy.project(*args)
    prices = []
    for i, arm in enumerate(spec['arms'], 1):
        value = metrics.tariff(arm['endpoint'], arm['model'], 'USD', '2027-01-08', i * 1000000, 0)
        prices.append(economics.arm_tariff(arm['arm_id'], value, p(value)))
    tariffs = economics.specification(spec, spec_pin, 'scenario', prices)
    costs = economics.project(spec, spec_pin, report, report_pin, tariffs, p(tariffs))
    return [spec, spec_pin, criteria, criteria[policy.PIN], costs, costs[economics.PIN]]


def test_brief_keeps_exact_common_denominator_and_source_digests():
    args = material()
    result = brief.project(*args)
    assert result['frozen_trial_count'] == 8
    assert result['frozen_task_occurrence_count'] == 16
    assert result['frozen_arm_count'] == 2
    assert result['criteria_report_sha256'] == args[3]
    assert result['economics_report_sha256'] == args[5]
    assert len(result['arms'][0]['criteria']) == 11
    assert result['arms'][0]['cost_scenario']['computed_scenario_trial_count'] == 2
    assert result['arms'][0]['cost_scenario']['all_frozen_trial_scenario_cost'] is None
    assert not result['human_disposition_declared']
    assert not result['provider_ranking_established']
    assert not result['deployment_approved']
    assert b'Private review note' not in brief.canonical(result)


@pytest.mark.parametrize('which', ['pin', 'matrix', 'arm_order', 'denominator', 'criterion', 'state_count',
                                   'cost_count', 'cost_ratio', 'authority', 'currency'])
def test_resigned_conflicting_report_is_refused(which):
    args = material()
    criteria, costs = args[2], args[4]
    if which == 'matrix': costs['trial_report_sha256'] = '0' * 64
    elif which == 'arm_order': criteria['arms'].reverse()
    elif which == 'denominator': criteria['arms'][0]['frozen_trial_count'] += 1
    elif which == 'criterion': criteria['arms'][0]['criteria'][0]['upper_possible_numerator'] += 1
    elif which == 'state_count': criteria['arms'][0]['criteria_state_counts'][policy.STATES[0]] += 1
    elif which == 'cost_count': costs['arms'][0]['computed_scenario_trial_count'] += 1
    elif which == 'cost_ratio': costs['arms'][0]['observed_subtotal_per_measured_task_occurrence'] = {
        'numerator': 999, 'denominator': 1}
    elif which == 'authority': costs['actual_billed_cost_verified'] = True
    elif which == 'currency': costs['currency'] = 'not-a-currency'
    for pos, field in ((2, policy.PIN), (4, economics.PIN)):
        value = args[pos]
        value[field] = p({key: item for key, item in value.items() if key != field})
        args[pos + 1] = value[field]
    if which == 'pin':
        args[3] = '0' * 64
    with pytest.raises(ValueError):
        brief.project(*args)


def test_separate_explicit_disposition_does_not_authorize_deployment():
    value = brief.project(*material())
    pin = value[brief.PIN]
    declaration = brief.declaration(value, pin, 'decision-owner')
    declaration['arms'][0].update(state='refer_for_separate_governance_review',
                                  declared_date='2027-01-08', private_reason='Outstanding evidence needs governance review')
    saved = deepcopy((value, declaration))
    result = brief.disposition(value, pin, declaration, p(declaration))
    assert result['disposition_state_counts']['pending'] == 1
    assert result['arms'][0]['governance_referral_with_outstanding_criteria']
    assert not result['decision_authority_verified']
    assert not result['deployment_approved'] and not result['execution_authorized']
    assert b'Outstanding evidence needs governance review' not in brief.canonical(result)
    assert (value, declaration) == saved


@pytest.mark.parametrize('which', ['brief_pin', 'arm_pin', 'reorder', 'missing', 'state', 'pending_reason',
                                   'date', 'reason', 'extra', 'declaration_pin'])
def test_invalid_disposition_refused(which):
    value = brief.project(*material())
    pin = value[brief.PIN]
    declared = brief.declaration(value, pin, 'owner')
    row = declared['arms'][0]
    if which == 'brief_pin': declared['review_brief_sha256'] = '0' * 64
    elif which == 'arm_pin': row['arm_review_row_sha256'] = '0' * 64
    elif which == 'reorder': declared['arms'].reverse()
    elif which == 'missing': declared['arms'].pop()
    elif which == 'state': row['state'] = 'approve_deployment'
    elif which == 'pending_reason': row['private_reason'] = 'implicit'
    elif which == 'extra': declared['execution_authorized'] = True
    elif which in ('date', 'reason'):
        row.update(state='collect_more_evidence', declared_date='2027-01-08', private_reason='Need evidence')
        if which == 'date': row['declared_date'] = '2027-02-30'
        else: row['private_reason'] = ''
    with pytest.raises(ValueError):
        brief.disposition(value, pin, declared, '0' * 64 if which == 'declaration_pin' else p(declared))


def test_brief_does_not_mutate_source_reports():
    args = material()
    saved = deepcopy(args)
    value = brief.project(*args)
    value['arms'][0]['criteria'].clear()
    assert args == saved


def test_brief_arm_denominators_are_reusable_by_all_downstream_validators():
    value = brief.project(*material())
    rows = brief._brief(value, value[brief.PIN])
    for row in rows:
        assert row['frozen_trial_count'] == 4
        assert row['frozen_task_occurrence_count'] == 8
        assert brief._gates(row) == row['criteria']
    value['arms'][0]['frozen_trial_count'] += 1
    value['arms'][0]['arm_review_row_sha256'] = p({key: item for key, item in value['arms'][0].items()
                                                 if key != 'arm_review_row_sha256'})
    value[brief.PIN] = p({key: item for key, item in value.items() if key != brief.PIN})
    with pytest.raises(ValueError):
        brief._brief(value, value[brief.PIN])
