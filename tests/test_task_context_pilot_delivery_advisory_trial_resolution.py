"""Explicit discrepancy resolution preserves original reviewer observations."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_trial_resolution as resolve
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from test_task_context_pilot_delivery_advisory_trial_agreement import material, run, complete, p


def original():
    args, left, right = material()
    complete(left['units'][0], 0)
    complete(right['units'][0], 1)
    complete(left['units'][1], 0)
    complete(right['units'][1], 0)
    complete(left['units'][2], 2)
    return run(args, left, right)


def prepared():
    report = original()
    pin = report['advisory_trial_review_agreement_sha256']
    template = resolve.template(report, pin, 'resolver')
    return report, pin, template


def test_discrepancy_population_includes_insufficient_review_not_only_disagreement():
    report, pin, template = prepared()
    assert template['original_unit_dimension_count'] == 32
    assert template['original_assessable_agreement_count'] == 4
    assert template['resolution_slot_count'] == 28
    assert sum(row['reason'] == 'assessable_disagreement' for row in template['slots']) == 4
    assert sum(row['reason'] == 'insufficient_assessable_judgments' for row in template['slots']) == 24
    assert all(row['state'] == 'pending' for row in template['declaration']['slots'])
    assert not template['execution_authorized']


def test_explicit_resolve_defer_and_unobserved_judgment():
    report, pin, template = prepared()
    value = template['declaration']
    value['slots'][0].update(state='resolved', declared_resolution_date='2027-01-08',
                             declared_judgment='cannot_assess', private_reason='Evidence is insufficient')
    value['slots'][1].update(state='deferred', declared_resolution_date='2027-01-08',
                             private_reason='Need another independent review')
    saved = deepcopy((report, value))
    result = resolve.project(report, pin, value, p(value))
    assert result['resolution_state_counts'] == {'pending': 26, 'resolved': 1, 'deferred': 1}
    assert result['resolved_cannot_assess_count'] == 1
    assert result['resolved_judgment_not_previously_declared_count'] == 1
    assert b'Evidence is insufficient' not in resolve.canonical(result)
    assert not result['original_reviewer_declarations_changed']
    assert not result['consensus_truth_established']
    assert result == resolve.project(report, pin, value, p(value))
    assert (report, value) == saved


def test_no_discrepancies_is_valid_empty_explicit_declaration():
    args, left, right = material()
    for row in left['units'] + right['units']:
        complete(row)
    report = run(args, left, right)
    pin = report['advisory_trial_review_agreement_sha256']
    value = resolve.template(report, pin, 'resolver')['declaration']
    result = resolve.project(report, pin, value, p(value))
    assert result['original_assessable_agreement_count'] == 32
    assert result['resolution_slot_count'] == 0
    assert result['resolution_state_counts'] == dict.fromkeys(resolve.STATES, 0)
    assert not result['semantic_correctness_independently_verified']


@pytest.mark.parametrize('which', ['resolver', 'report', 'packet', 'missing', 'order', 'slot_pin', 'dimension',
                                   'pending_reason', 'pending_judgment', 'date', 'reason', 'judgment', 'deferred',
                                   'extra', 'wrong_pin'])
def test_invalid_resolution_refused(which):
    report, pin, template = prepared()
    value = template['declaration']
    row = value['slots'][0]
    if which == 'resolver': value['private_resolver_label'] = 'REVIEWER'
    elif which == 'report': value['original_agreement_sha256'] = '0' * 64
    elif which == 'packet': value['review_packet_bytes_sha256'] = '0' * 64
    elif which == 'missing': value['slots'].pop()
    elif which == 'order': value['slots'].reverse()
    elif which == 'slot_pin': row['resolution_slot_sha256'] = '0' * 64
    elif which == 'dimension': row['dimension'] = 'unknown'
    elif which == 'pending_reason': row['private_reason'] = 'implicit'
    elif which == 'pending_judgment': row['declared_judgment'] = 'grounded'
    elif which == 'extra': value['execution_authorized'] = True
    elif which in ('date', 'reason', 'judgment', 'deferred'):
        row.update(state='resolved', declared_resolution_date='2027-01-08',
                   declared_judgment='grounded', private_reason='Explicit reason')
        if which == 'date': row['declared_resolution_date'] = '2027-02-30'
        elif which == 'reason': row['private_reason'] = ''
        elif which == 'judgment': row['declared_judgment'] = 'execute'
        else: row['state'] = 'deferred'
    with pytest.raises(ValueError):
        resolve.project(report, pin, value, '0' * 64 if which == 'wrong_pin' else p(value))


def test_resigned_invalid_original_counts_refused():
    report, _, _ = prepared()
    report['units'][0]['dimensions']['grounding']['declared_counts']['grounded'] += 1
    field = 'advisory_trial_review_agreement_sha256'
    report[field] = p({key: value for key, value in report.items() if key != field})
    with pytest.raises(ValueError):
        resolve.template(report, report[field], 'resolver')
