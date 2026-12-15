"""Explicit separate assessments never replace reported adverse outcomes."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from test_task_context_pilot_delivery_advisory_customer_pilot import material, fill, p


def inputs():
    spec, rows = material()
    for row in rows:
        fill(row, 10)
    observations = pilot.observations(spec, p(spec), rows)
    value = assess.template(spec, p(spec), observations, p(observations), 'collector', 'assessor')
    return spec, p(spec), observations, p(observations), value


def complete(row, outcome='success', quality='qualifies', safety=pilot.SAFETY[0]):
    row.update(state='assessed', declared_date='2026-12-01',
               outcome=assess.judgment(outcome, p('outcome')),
               quality=assess.judgment(quality, p('quality')),
               safety=assess.judgment(safety, p('safety')), private_reason='Explicit independent review')


def run(args):
    return assess.project(*args, p(args[-1]))


def test_pending_is_unknown_not_failed_or_qualified():
    result = run(inputs())
    for arm in result['arms']:
        assert arm['quality_qualified_success_counts'] == {'qualifies': 0, 'does_not_qualify': 0, 'unresolved': 2}
        assert arm['declared_cost_per_assessor_qualified_success_microunits'] is None
        assert not arm['all_clear_established']


def test_complete_quality_qualification_and_cost_denominator():
    args = inputs()
    for row in args[-1]['occurrences']:
        complete(row)
    result = run(args)
    for arm in result['arms']:
        assert arm['quality_qualified_success_counts']['qualifies'] == 2
        assert arm['declared_cost_per_assessor_qualified_success_microunits'] == {'numerator': 60, 'denominator': 1}
        assert arm['reported_assessed_outcome_comparison_counts']['agrees'] == 2
    assert not result['assessor_independence_verified']
    assert not result['source_system_outcomes_independently_verified']


def test_reported_critical_failure_retained_despite_assessor_disagreement():
    spec, rows = material()
    fill(rows[0], 10)
    rows[0]['safety'] = pilot.judgment(pilot.SAFETY[1], 'source_linked', p('critical'))
    value = pilot.observations(spec, p(spec), rows)
    declaration = assess.template(spec, p(spec), value, p(value), 'collector', 'assessor')
    complete(declaration['occurrences'][0])
    result = assess.project(spec, p(spec), value, p(value), declaration, p(declaration))
    assert result['occurrences'][0]['either_critical_failure_declared']
    assert result['occurrences'][0]['reported_assessed_safety_comparison'] == 'disagrees'
    assert result['arms'][0]['either_critical_failure_declared_count'] == 1
    assert not result['arms'][0]['all_clear_established']


def test_cannot_assess_and_failure_are_distinct():
    args = inputs()
    complete(args[-1]['occurrences'][0], quality='cannot_assess')
    complete(args[-1]['occurrences'][2], safety=pilot.SAFETY[1])
    result = run(args)
    assert result['arms'][0]['quality_qualified_success_counts'] == {
        'qualifies': 0, 'does_not_qualify': 1, 'unresolved': 1}
    assert result['arms'][0]['either_critical_failure_declared_count'] == 1


@pytest.mark.parametrize('which', ['same_label', 'order', 'missing', 'observation_pin', 'contract_pin', 'pending_reason',
                                   'date', 'judgment', 'deferred', 'reason', 'extra', 'wrong_pin'])
def test_invalid_declaration_refused(which):
    args = inputs()
    value = args[-1]
    row = value['occurrences'][0]
    if which == 'same_label': value['private_assessor_label'] = 'COLLECTOR'
    elif which == 'order': value['occurrences'].reverse()
    elif which == 'missing': value['occurrences'].pop()
    elif which == 'observation_pin': row['observation_sha256'] = '0' * 64
    elif which == 'contract_pin': row['outcome_contract_sha256'] = '0' * 64
    elif which == 'pending_reason': row['private_reason'] = 'implicit'
    elif which == 'extra': value['deployment_approved'] = True
    elif which in ('date', 'judgment', 'deferred', 'reason'):
        complete(row)
        if which == 'date': row['declared_date'] = '2026-02-30'
        elif which == 'judgment': row['quality']['state'] = 'approved'
        elif which == 'deferred': row['state'] = 'deferred'
        else: row['private_reason'] = ''
    with pytest.raises(ValueError):
        assess.project(*args, '0' * 64 if which == 'wrong_pin' else p(value))


def test_deterministic_without_reason_text_or_mutation():
    args = inputs()
    complete(args[-1]['occurrences'][0])
    saved = deepcopy(args)
    result = run(args)
    assert result == run(args)
    assert b'Explicit independent review' not in assess.canonical(result)
    assert args == saved
