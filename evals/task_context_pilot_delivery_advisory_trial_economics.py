"""Exact flat-rate cost scenarios for the full frozen advisory trial roster.

Retained usage and explicitly declared tariffs are not independently verified
billing evidence. Missing attempt or usage observations never become zero
cost. Repeated exact result digests are exposed separately from occurrence
costs; neither view estimates actual billed cost or return on investment.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_query as query
from . import task_context_pilot_delivery_advisory_review_client_metrics as metrics

SPEC = 'openworkgraph.delivery-advisory-trial-tariff-roster.v1'
FORMAT = 'openworkgraph.delivery-advisory-trial-economics-report.v1'
PIN = 'advisory_trial_economics_sha256'
MAX_SPEC_BYTES = 192 * 1024
MAX_REPORT_BYTES = 1024 * 1024
SCALE = 10 ** 12
STATES = ('no_pinned_completion', 'declared_usage_unavailable', 'computed_flat_rate_scenario')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def arm_tariff(arm_id, tariff, tariff_pin):
    return {'arm_id': matrix.label(arm_id), 'tariff': deepcopy(tariff), 'tariff_bytes_sha256': tariff_pin}


def validate(spec, spec_pin, value, expected):
    matrix.validate(spec, spec_pin)
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'declared_scenario_id', 'arm_tariffs'))
    require(value['format'] == SPEC and value['frozen_specification_sha256'] == spec_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_SPEC_BYTES,
            'Independent exact study-bound tariff roster required')
    matrix.label(value['declared_scenario_id'])
    rows = value['arm_tariffs']
    require(isinstance(rows, list) and len(rows) == len(spec['arms'])
            and [row['arm_id'] for row in rows] == [row['arm_id'] for row in spec['arms']],
            'Each frozen arm requires one exact ordered tariff declaration')
    currencies = set()
    for arm, row in zip(spec['arms'], rows):
        matrix.exact(row, ('arm_id', 'tariff', 'tariff_bytes_sha256'))
        tariff = metrics.validate_tariff(row['tariff'], row['tariff_bytes_sha256'])
        require(tariff['endpoint'] == arm['endpoint'] and tariff['model'] == arm['model'],
                'Tariff must bind exact frozen arm endpoint and model')
        currencies.add(tariff['currency'])
    require(len(currencies) == 1, 'Same declared currency required; no implicit FX conversion')
    return value


def specification(spec, spec_pin, scenario_id, tariffs):
    value = {'format': SPEC, 'frozen_specification_sha256': spec_pin,
             'declared_scenario_id': scenario_id, 'arm_tariffs': deepcopy(list(tariffs))}
    return validate(spec, spec_pin, value, digest(value))


def _amount(value):
    return matrix._fraction(Fraction(value, SCALE)) if value is not None else None


def _divide(value, denominator):
    return matrix._fraction(Fraction(value, SCALE * denominator)) if value is not None and denominator else None


def _cost(row, tariff):
    if row['state'] != 'complete_pinned':
        return STATES[0], None, None
    usage = row['provider_declared_usage']
    if usage['state'] != matrix.USAGE_STATES[-1]:
        return STATES[1], None, None
    return (STATES[2], usage['prompt_tokens'] * tariff['input_microunits_per_million_tokens'],
            usage['completion_tokens'] * tariff['output_microunits_per_million_tokens'])


def _costs(rows):
    return [row['scaled_cost'] for row in rows if row['scaled_cost'] is not None]


def _stats(values):
    original = matrix._stats(values)
    result = {'observed_count': original['observed_count']}
    for key in ('minimum', 'maximum', 'sum'):
        result[key] = _amount(original[key])
    for key in ('median', 'mean'):
        value = original[key]
        result[key] = (matrix._fraction(Fraction(value['numerator'], value['denominator'] * SCALE))
                       if value is not None else None)
    return result


def _summary(rows):
    require(bool(rows), 'Explicit frozen trial population required')
    counts = Counter(row['state'] for row in rows)
    costs = _costs(rows)
    total = sum(costs) if costs else None
    planned_tasks = sum(row['planned_task_occurrence_count'] for row in rows)
    measured_tasks = sum(row['planned_task_occurrence_count'] for row in rows if row['scaled_cost'] is not None)
    distinct = {}
    for row in rows:
        if row['scaled_cost'] is None:
            continue
        key = (row['client_result_sha256'], row['tariff_bytes_sha256'])
        require(key not in distinct or distinct[key] == row['scaled_cost'],
                'Identical retained result and tariff cannot bind conflicting scenario cost')
        distinct.setdefault(key, row['scaled_cost'])
    return {'frozen_trial_count': len(rows), 'frozen_task_occurrence_count': planned_tasks,
            'scenario_state_counts': {state: counts[state] for state in STATES},
            'computed_scenario_trial_count': len(costs), 'unmeasured_trial_count': len(rows) - len(costs),
            'computed_scenario_task_occurrence_count': measured_tasks,
            'unmeasured_task_occurrence_count': planned_tasks - measured_tasks,
            'observed_scenario_cost_coverage': matrix._fraction(Fraction(len(costs), len(rows))),
            'observed_occurrence_cost_statistics': _stats(costs),
            'observed_subtotal_per_measured_task_occurrence': _divide(total, measured_tasks),
            'observed_subtotal_divided_by_all_frozen_task_occurrences': _divide(total, planned_tasks),
            'all_frozen_trial_scenario_costs_known': len(costs) == len(rows),
            'all_frozen_trial_scenario_cost': _amount(total) if len(costs) == len(rows) else None,
            'distinct_measured_result_tariff_binding_count': len(distinct),
            'repeated_measured_result_tariff_occurrence_count': len(costs) - len(distinct),
            'distinct_result_tariff_scenario_subtotal': _amount(sum(distinct.values())) if distinct else None,
            'actual_billed_cost_known': False}


def project(spec, spec_pin, report, report_pin, tariffs, tariffs_pin):
    validate(spec, spec_pin, tariffs, tariffs_pin)
    rows = query.source(spec, spec_pin, report, report_pin)
    cases = {row['case_id']: row for row in spec['cases']}
    prices = {row['arm_id']: row for row in tariffs['arm_tariffs']}
    result_rows = []
    internal = []
    for row in rows:
        price = prices[row['arm_id']]
        state, input_scaled, output_scaled = _cost(row, price['tariff'])
        total_scaled = input_scaled + output_scaled if input_scaled is not None else None
        entry = {'trial_id': row['trial_id'], 'case_id': row['case_id'], 'arm_id': row['arm_id'],
                 'replicate': row['replicate'], 'trial_state': row['state'], 'state': state,
                 'request_sha256': row['request_sha256'], 'client_result_sha256': row['client_result_sha256'],
                 'tariff_bytes_sha256': price['tariff_bytes_sha256'],
                 'planned_task_occurrence_count': cases[row['case_id']]['selected_task_count'],
                 'provider_declared_usage': deepcopy(row['provider_declared_usage']),
                 'input_currency_units': _amount(input_scaled), 'output_currency_units': _amount(output_scaled),
                 'scenario_currency_units': _amount(total_scaled)}
        result_rows.append(entry)
        internal.append({**entry, 'scaled_cost': total_scaled})
    arms = [{'arm_id': arm['arm_id'], **_summary([row for row in internal if row['arm_id'] == arm['arm_id']])}
            for arm in spec['arms']]
    case_rows = [{'case_id': case['case_id'], **_summary([row for row in internal if row['case_id'] == case['case_id']])}
                 for case in spec['cases']]
    indexed = {(row['case_id'], row['arm_id'], row['replicate']): row for row in internal}
    pairs = []
    for i, left in enumerate(spec['arms']):
        for right in spec['arms'][i + 1:]:
            counts = dict.fromkeys(('both_measured', 'left_only_measured', 'right_only_measured', 'neither_measured'), 0)
            differences = []
            paired_rows = []
            for case in spec['cases']:
                for replicate in range(1, spec['replicates'] + 1):
                    a = indexed[case['case_id'], left['arm_id'], replicate]
                    b = indexed[case['case_id'], right['arm_id'], replicate]
                    left_cost, right_cost = a['scaled_cost'], b['scaled_cost']
                    measured = (left_cost is not None, right_cost is not None)
                    category = {(True, True): 'both_measured', (True, False): 'left_only_measured',
                                (False, True): 'right_only_measured', (False, False): 'neither_measured'}[measured]
                    counts[category] += 1
                    difference = right_cost - left_cost if measured == (True, True) else None
                    if difference is not None:
                        differences.append(difference)
                    paired_rows.append({'case_id': case['case_id'], 'replicate': replicate,
                                        'left_trial_id': a['trial_id'], 'right_trial_id': b['trial_id'],
                                        'state': category, 'right_minus_left_currency_units': _amount(difference)})
            pairs.append({'left_arm_id': left['arm_id'], 'right_arm_id': right['arm_id'],
                          'frozen_case_replicate_count': len(spec['cases']) * spec['replicates'],
                          'paired_scenario_coverage_counts': counts,
                          'right_minus_left_scenario_cost_for_both_measured': _stats(differences),
                          'pairs': paired_rows})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin, 'trial_report_sha256': report_pin,
              'tariff_roster_bytes_sha256': tariffs_pin, 'declared_scenario_id': tariffs['declared_scenario_id'],
              'currency': tariffs['arm_tariffs'][0]['tariff']['currency'],
              'overall': _summary(internal), 'arms': arms, 'cases': case_rows, 'pairwise': pairs,
              'trials': result_rows, 'declared_prices_independently_verified': False,
              'provider_usage_independently_verified': False, 'actual_billed_cost_verified': False,
              'missing_attempt_cost_imputed': False, 'actual_cost_upper_bound_established': False,
              'all_provider_charges_included': False, 'business_outcome_verified': False,
              'roi_established': False, 'provider_ranking_established': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private economics scenario report exceeds byte budget')
    return result
