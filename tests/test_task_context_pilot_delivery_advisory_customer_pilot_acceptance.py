"""Conservative bounds preserve original critical failures and missing evidence."""
import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from test_task_context_pilot_delivery_advisory_customer_pilot import material, fill, p
from test_task_context_pilot_delivery_advisory_customer_pilot_assessment import complete


def inputs():
    spec, rows = material()
    fill(rows[0], 10)
    rows[0]['safety'] = pilot.judgment(pilot.SAFETY[1], 'source_linked', p('critical'))
    observed = pilot.observations(spec, p(spec), rows)
    declared = assess.template(spec, p(spec), observed, p(observed), 'collector', 'assessor')
    complete(declared['occurrences'][0])
    report = assess.project(spec, p(spec), observed, p(observed), declared, p(declared))
    thresholds = {name: 10000 if name in acceptance.MINIMUMS else 0 for name in acceptance.METRICS}
    criteria = acceptance.specification(spec, p(spec), 'criteria', [
        acceptance.arm_thresholds(arm['arm_id'], thresholds) for arm in spec['arms']])
    index = custody.template(spec, p(spec), observed, p(observed), declared, p(declared))
    evidence = custody.project(spec, p(spec), observed, p(observed), index, p(index), {}, declared, p(declared))
    return (spec, p(spec), observed, p(observed), criteria, p(criteria)), report, evidence


def gate(result, arm, name):
    return next(row for row in result['arms'][arm]['criteria'] if row['criterion'] == name)


def test_missing_assessment_and_outcomes_do_not_become_success_or_failure():
    args, _, _ = inputs()
    value = acceptance.project(*args)
    assert gate(value, 0, 'assessor_qualified_success')['state'] == acceptance.STATES[2]
    assert gate(value, 0, 'matched_outcome_criterion_met')['unresolved_count'] == 2
    assert gate(value, 0, 'complete_declared_cost')['state'] == acceptance.STATES[1]
    assert gate(value, 0, 'either_critical_failure_declared')['state'] == acceptance.STATES[1]
    assert not value['deployment_approved']


def test_favorable_assessment_preserves_original_critical_failure():
    args, report, evidence = inputs()
    value = acceptance.project(*args, assessment=report, assessment_pin=report[assess.PIN],
                               evidence=evidence, evidence_pin=evidence[custody.PIN])
    assert gate(value, 0, 'assessor_qualified_success')['observed_yes_count'] == 1
    assert gate(value, 0, 'either_critical_failure_declared')['observed_yes_count'] == 1
    assert gate(value, 0, 'assessment_evidence_byte_coverage')['observed_no_count'] == 1
    assert value['arms'][0]['reported_or_assessed_critical_failure_present']
    assert not value['source_system_outcomes_independently_verified']


@pytest.mark.parametrize('which', ['pin', 'order', 'missing', 'threshold', 'bool', 'extra', 'wrong_assessment'])
def test_exact_criteria_and_reports_required(which):
    args, report, _ = inputs()
    args = list(args)
    value = args[4]
    if which == 'order': value['arms'].reverse()
    elif which == 'missing': value['arms'][0]['threshold_basis_points'].pop(acceptance.METRICS[0])
    elif which == 'threshold': value['arms'][0]['threshold_basis_points'][acceptance.METRICS[0]] = 10001
    elif which == 'bool': value['arms'][0]['threshold_basis_points'][acceptance.METRICS[0]] = True
    elif which == 'extra': value['deployment_approved'] = True
    args[5] = '0' * 64 if which == 'pin' else p(value)
    with pytest.raises(ValueError):
        acceptance.project(*args, assessment=report,
                           assessment_pin='0' * 64 if which == 'wrong_assessment' else report[assess.PIN])


def test_exact_boundary_integer_arithmetic():
    assert acceptance._gate([True, False], acceptance.MINIMUMS[0], 5000)['state'] == acceptance.STATES[0]
    assert acceptance._gate([True, None], acceptance.MINIMUMS[0], 5001)['state'] == acceptance.STATES[2]
    assert acceptance._gate([True, None], acceptance.MAXIMUMS[0], 4999)['state'] == acceptance.STATES[1]
    assert acceptance._gate([False, None], acceptance.MAXIMUMS[0], 0)['state'] == acceptance.STATES[2]
    assert acceptance._gate([False, False], acceptance.MAXIMUMS[0], 0)['state'] == acceptance.STATES[0]
