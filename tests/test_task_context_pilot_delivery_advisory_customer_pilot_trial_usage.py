"""Frozen trial mapping preserves missing and repeated exact receipts."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_trial_usage as usage
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from test_task_context_pilot_delivery_advisory_trial_matrix import observed, p


def inputs():
    cases = [matrix.case('case-a', p('scope-a'), p('exchange-a'), p('packet-a'), p('handoff-a'), 1),
             matrix.case('case-b', p('scope-b'), p('exchange-b'), p('packet-b'), p('handoff-b'), 1)]
    arms = [matrix.arm('arm-a', 'https://api.example.com/v1/chat/completions', 'mock-a', 4096),
            matrix.arm('arm-b', 'https://api.example.com/v1/chat/completions', 'mock-b', 4096)]
    ts = matrix.specification('trial', cases, arms, 2, [
        matrix.request(c['case_id'], a['arm_id'], p([c['case_id'], a['arm_id']]))
        for c in cases for a in arms])
    cs = pilot.specification('customer', 'SEK', [
        pilot.case(c['case_id'], 'invoices', c['scope_sha256'], p(c['case_id'] + '-contract')) for c in cases],
        [pilot.arm('native', pilot.MODES[0], p('native')), pilot.arm('owg', pilot.MODES[1], p('owg'))])
    mappings = usage.template(cs, p(cs), ts, p(ts))
    for slot, row in zip(pilot.slots(cs, p(cs)), mappings['occurrences']):
        case_index = 0 if slot['case_id'] == 'case-a' else 1
        arm_index = 0 if slot['arm_id'] == 'native' else 1
        row['assignment'] = usage.assignment(cs['cases'][case_index], cs['arms'][arm_index],
                                             ts['cases'][case_index], ts['arms'][arm_index])
    observations = [observed(slot, matrix.STATES[-1], 100, i * 10)
                    for i, slot in enumerate(matrix.trials(ts, p(ts)), 1)]
    report = matrix.project(ts, p(ts), observations)
    return cs, ts, observations, report, mappings


def run(args):
    cs, ts, _, report, mappings = args
    return usage.project(cs, p(cs), ts, p(ts), report, report[matrix.PIN], mappings, p(mappings))


def test_complete_roster_derivative_is_consumable_by_telemetry_import():
    args = inputs()
    value = run(args)
    assert value['mapped_trial_count'] == 8
    assert [row['complete_declared_input_tokens'] for row in value['occurrences']] == [30, 70, 110, 150]
    raw = usage.normalized_csv(value, value[usage.PIN])
    spec = args[0]
    catalog = telemetry.catalog(spec, p(spec), [('trial-usage', sha256(raw).hexdigest(), raw)])
    result = telemetry.project(spec, p(spec), catalog, catalog[telemetry.CATALOG_PIN])
    rows = result['observations']['occurrences']
    assert [row['metrics']['provider_input_tokens']['value'] for row in rows] == [30, 70, 110, 150]
    assert all(row['metrics']['implementation_human_minutes'] is None for row in rows)
    assert all(row['metrics']['retry_count'] is None for row in rows)
    assert all(row['outcome'] is None for row in rows)
    assert not value['provider_usage_independently_verified']


def test_missing_trial_usage_blocks_full_occurrence_not_partial_subtotal():
    cs, ts, observations, _, mappings = inputs()
    observations[1] = observed(matrix.trials(ts, p(ts))[1], matrix.STATES[-1], 100, None)
    report = matrix.project(ts, p(ts), observations)
    value = run((cs, ts, observations, report, mappings))
    first = value['occurrences'][0]
    assert first['state'] == 'missing_consistent_usage'
    assert first['observed_declared_input_token_subtotal'] == 10
    assert first['complete_declared_input_tokens'] is None
    assert value['arms'][0]['full_population_declared_input_tokens'] is None
    assert b'c0001,' not in usage.normalized_csv(value, value[usage.PIN])


def test_repeated_exact_receipt_blocks_full_usage_even_if_consistent():
    cs, ts, observations, _, mappings = inputs()
    observations[1] = {**deepcopy(observations[0]), 'trial_id': observations[1]['trial_id'],
                       'inspection_sha256': p('another-inspection')}
    report = matrix.project(ts, p(ts), observations)
    value = run((cs, ts, observations, report, mappings))
    first = value['occurrences'][0]
    assert first['state'] == 'repeated_exact_result'
    assert first['repeated_exact_result_trial_count'] == 2
    assert first['complete_declared_input_tokens'] is None


def test_unmapped_customer_case_keeps_frozen_denominator():
    args = inputs()
    args[-1]['occurrences'][0]['assignment'] = None
    value = run(args)
    assert value['frozen_occurrence_count'] == 4
    assert value['unmapped_trial_count'] == 2
    assert value['occurrences'][0]['state'] == 'unmapped'
    assert value['occurrences'][0]['complete_declared_input_tokens'] is None


@pytest.mark.parametrize('which', ['order', 'missing', 'scope', 'arm', 'extra', 'duplicate', 'report'])
def test_exact_mappings_and_original_trial_arithmetic_required(which):
    cs, ts, observations, report, mappings = inputs()
    if which == 'order': mappings['occurrences'].reverse()
    elif which == 'missing': mappings['occurrences'].pop()
    elif which == 'scope': mappings['occurrences'][0]['assignment']['customer_case_sha256'] = '0' * 64
    elif which == 'arm': mappings['occurrences'][0]['assignment']['trial_arm_sha256'] = '0' * 64
    elif which == 'extra': mappings['occurrences'][0]['trial_ids'] = ['v0001']
    elif which == 'duplicate': mappings['occurrences'][1]['assignment'] = deepcopy(mappings['occurrences'][0]['assignment'])
    elif which == 'report': report['trials'][0]['provider_declared_usage']['total_tokens'] += 1
    with pytest.raises(ValueError):
        run((cs, ts, observations, report, mappings))
