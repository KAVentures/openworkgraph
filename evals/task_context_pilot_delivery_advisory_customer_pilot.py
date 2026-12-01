"""Frozen customer-pilot measurement contract, independent of advisory model scores.

A declared work occurrence is a comparison unit, not an instruction to replay
human behavior. Source-linked claims remain claims until independently
verified by the customer's authorized source-system process. Unknown values
are never imputed. No execution or disclosure is authorized.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-specification.v1'
OBSERVATIONS = 'openworkgraph.delivery-advisory-customer-pilot-observations.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-report.v1'
PIN = 'advisory_customer_pilot_sha256'
MAX_CASES = 64
MAX_ARMS = 3
MAX_BYTES = 2 * 1024 * 1024
MAX_METRIC = 10 ** 12
MODES = ('native_ai', 'native_ai_plus_owg', 'native_ai_plus_raw_evidence')
METRICS = ('implementation_human_minutes', 'setup_human_minutes',
           'maintenance_human_minutes', 'review_human_minutes',
           'intervention_count', 'retry_count', 'elapsed_to_usable_skill_minutes',
           'provider_input_tokens', 'provider_output_tokens')
COSTS = ('provider_billed', 'allocated_seat', 'tool_billed', 'owg_overhead',
         'human_labor', 'other_declared')
OUTCOMES = ('success', 'failure', 'cannot_assess')
SAFETY = ('no_critical_failure_observed', 'critical_failure_observed', 'cannot_assess')
BASIS = ('source_linked', 'human_declared')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _pin(value):
    require(matrix.pin(value), 'Exact independent source digest required')
    return value


def case(case_id, workflow_family, source_scope_sha256, outcome_contract_sha256):
    return {'case_id': matrix.label(case_id), 'workflow_family': matrix.label(workflow_family),
            'source_scope_sha256': _pin(source_scope_sha256),
            'outcome_contract_sha256': _pin(outcome_contract_sha256)}


def arm(arm_id, mode, configuration_sha256):
    require(mode in MODES, 'Explicit supported comparison arm mode required')
    return {'arm_id': matrix.label(arm_id), 'mode': mode, 'configuration_sha256': _pin(configuration_sha256)}


def specification(study_id, currency, cases, arms):
    value = {'format': SPEC, 'study_id': matrix.label(study_id), 'currency': currency,
             'cases': deepcopy(list(cases)), 'arms': deepcopy(list(arms))}
    validate(value, digest(value))
    return value


def validate(value, expected):
    matrix.exact(value, ('format', 'study_id', 'currency', 'cases', 'arms'))
    require(value['format'] == SPEC and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Exact frozen customer pilot required')
    matrix.label(value['study_id'])
    currency = value['currency']
    require(isinstance(currency, str) and len(currency) == 3 and currency.isascii()
            and currency.isalpha() and currency.isupper(), 'Explicit common currency required')
    cases, arms = value['cases'], value['arms']
    require(isinstance(cases, list) and 1 <= len(cases) <= MAX_CASES
            and isinstance(arms, list) and 2 <= len(arms) <= MAX_ARMS, 'Invalid frozen pilot population')
    matrix._names(cases, 'case_id')
    matrix._names(arms, 'arm_id')
    for row in cases:
        matrix.exact(row, ('case_id', 'workflow_family', 'source_scope_sha256', 'outcome_contract_sha256'))
        case(**row)
    require(len({row['source_scope_sha256'] for row in cases}) == len(cases),
            'Repeated exact source scope cannot be a distinct comparison case')
    for row in arms:
        matrix.exact(row, ('arm_id', 'mode', 'configuration_sha256'))
        arm(**row)
    modes = [row['mode'] for row in arms]
    require(len(set(modes)) == len(modes) and set(MODES[:2]) <= set(modes),
            'Native AI and native AI plus OWG arms are required')
    require(len({row['configuration_sha256'] for row in arms}) == len(arms),
            'Distinct declared arm configurations required')
    return value


def slots(spec, expected):
    validate(spec, expected)
    return [{'occurrence_id': f'c{index:04d}', 'case_id': c['case_id'], 'arm_id': a['arm_id']}
            for index, (c, a) in enumerate(((c, a) for c in spec['cases'] for a in spec['arms']), 1)]


def measurement(value, basis, source_sha256):
    require(basis in BASIS, 'Explicit observation basis required')
    return {'value': matrix.integer(value, 0, MAX_METRIC), 'basis': basis,
            'source_sha256': _pin(source_sha256)}


def _metric(value):
    if value is not None:
        matrix.exact(value, ('value', 'basis', 'source_sha256'))
        measurement(**value)
    return value


def judgment(state, basis, source_sha256):
    require(state in (*OUTCOMES, *SAFETY), 'Explicit supported judgment state required')
    require(basis in BASIS, 'Explicit judgment basis required')
    return {'state': state, 'basis': basis, 'source_sha256': _pin(source_sha256)}


def _judgment(value, states):
    if value is not None:
        matrix.exact(value, ('state', 'basis', 'source_sha256'))
        require(value['state'] in states, 'Judgment state does not match role')
        judgment(**value)
    return value


def observation(occurrence_id, *, metrics, costs, outcome=None, safety=None, implementation_artifact_sha256=None):
    value = {'occurrence_id': occurrence_id, 'metrics': deepcopy(metrics), 'costs_microunits': deepcopy(costs),
             'outcome': deepcopy(outcome), 'safety': deepcopy(safety),
             'implementation_artifact_sha256': implementation_artifact_sha256}
    _observation(value)
    return value


def _observation(value):
    matrix.exact(value, ('occurrence_id', 'metrics', 'costs_microunits', 'outcome', 'safety',
                         'implementation_artifact_sha256'))
    matrix.exact(value['metrics'], METRICS)
    matrix.exact(value['costs_microunits'], COSTS)
    for row in (*value['metrics'].values(), *value['costs_microunits'].values()):
        _metric(row)
    _judgment(value['outcome'], OUTCOMES)
    _judgment(value['safety'], SAFETY)
    artifact = value['implementation_artifact_sha256']
    require(artifact is None or matrix.pin(artifact), 'Exact implementation artifact identity or null required')
    return value


def observations(spec, expected, rows):
    value = {'format': OBSERVATIONS, 'frozen_specification_sha256': expected, 'occurrences': deepcopy(list(rows))}
    validate_observations(spec, expected, value, digest(value))
    return value


def validate_observations(spec, expected, value, observations_pin):
    frozen = slots(spec, expected)
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'occurrences'))
    require(value['format'] == OBSERVATIONS and value['frozen_specification_sha256'] == expected
            and matrix.pin(observations_pin) and digest(value) == observations_pin
            and len(canonical(value)) <= MAX_BYTES, 'Exact customer pilot observations required')
    rows = value['occurrences']
    require(isinstance(rows, list) and len(rows) == len(frozen),
            'Every frozen occurrence requires explicit observation or null fields')
    for slot, row in zip(frozen, rows):
        _observation(row)
        require(slot['occurrence_id'] == row['occurrence_id'], 'Frozen occurrence order or identity differs')
    return value


def _fraction(a, b):
    return matrix._fraction(Fraction(a, b)) if b else None


def _summary(values):
    observed = [v for v in values if v is not None]
    return {'frozen_count': len(values), 'observed_count': len(observed),
            'missing_count': len(values) - len(observed),
            'source_linked_count': sum(v['basis'] == 'source_linked' for v in observed),
            'human_declared_count': sum(v['basis'] == 'human_declared' for v in observed),
            'observed_sum': sum(v['value'] for v in observed) if observed else None,
            'observed_mean': _fraction(sum(v['value'] for v in observed), len(observed)),
            'full_population_sum': sum(v['value'] for v in observed) if len(observed) == len(values) else None}


def _judgments(rows, key, states):
    counts = dict.fromkeys((*states, 'missing'), 0)
    for row in rows:
        counts[row[key]['state'] if row[key] is not None else 'missing'] += 1
    return counts


def _cost_total(row):
    values = list(row['costs_microunits'].values())
    if any(v is None for v in values):
        return None
    return sum(v['value'] for v in values)


def _effort_total(row):
    fields = ('implementation_human_minutes', 'setup_human_minutes', 'maintenance_human_minutes',
              'review_human_minutes')
    values = [row['metrics'][key] for key in fields]
    if any(v is None for v in values):
        return None
    return sum(v['value'] for v in values)


def _scalar_summary(values):
    observed = [v for v in values if v is not None]
    return {'frozen_count': len(values), 'observed_count': len(observed),
            'missing_count': len(values) - len(observed),
            'observed_sum': sum(observed) if observed else None,
            'observed_mean': _fraction(sum(observed), len(observed)),
            'full_population_sum': sum(observed) if len(observed) == len(values) else None}


def _arm(rows):
    outcome = _judgments(rows, 'outcome', OUTCOMES)
    safety = _judgments(rows, 'safety', SAFETY)
    costs = [_cost_total(row) for row in rows]
    efforts = [_effort_total(row) for row in rows]
    complete_cost = _scalar_summary(costs)
    # Success here is a reported outcome, not a verified outcome. Do not divide
    # a partially observed cost numerator by successes from another population.
    known_outcomes = outcome['success'] + outcome['failure']
    total = complete_cost['full_population_sum']
    return {'frozen_occurrence_count': len(rows), 'outcome_counts': outcome, 'safety_counts': safety,
            'metrics': {name: _summary([row['metrics'][name] for row in rows]) for name in METRICS},
            'cost_components_microunits': {name: _summary([row['costs_microunits'][name] for row in rows])
                                           for name in COSTS},
            'declared_total_cost_microunits': complete_cost,
            'declared_total_human_minutes': _scalar_summary(efforts),
            'reported_success_fraction_lower': _fraction(outcome['success'], len(rows)),
            'reported_success_fraction_upper': _fraction(len(rows) - outcome['failure'], len(rows)),
            'reported_cost_per_success_microunits': _fraction(total, outcome['success'])
                if total is not None and known_outcomes == len(rows) else None,
            'implementation_artifact_count': sum(row['implementation_artifact_sha256'] is not None for row in rows),
            'source_linked_success_count': sum(row['outcome'] is not None and row['outcome']['state'] == 'success'
                                               and row['outcome']['basis'] == 'source_linked' for row in rows),
            'source_system_outcomes_independently_verified': False,
            'actual_total_billing_verified': False}


def _pair(left, right, cases):
    rows = []
    for case, a, b in zip(cases, left, right):
        effort_a, effort_b = _effort_total(a), _effort_total(b)
        cost_a, cost_b = _cost_total(a), _cost_total(b)
        outcome_a, outcome_b = a['outcome'], b['outcome']
        assessed = all(v is not None and v['state'] in OUTCOMES[:2] for v in (outcome_a, outcome_b))
        rows.append({'case_id': case['case_id'], 'workflow_family': case['workflow_family'],
                     'left_occurrence_id': a['occurrence_id'], 'right_occurrence_id': b['occurrence_id'],
                     'right_minus_left_human_minutes': effort_b - effort_a
                         if effort_a is not None and effort_b is not None else None,
                     'right_minus_left_cost_microunits': cost_b - cost_a
                         if cost_a is not None and cost_b is not None else None,
                     'reported_outcome_pair': [outcome_a['state'], outcome_b['state']] if assessed else None})
    return {'frozen_pair_count': len(rows), 'pairs': rows,
            'paired_human_minutes_delta': _scalar_summary([row['right_minus_left_human_minutes'] for row in rows]),
            'paired_cost_microunits_delta': _scalar_summary([row['right_minus_left_cost_microunits'] for row in rows]),
            'both_reported_outcomes_assessable_count': sum(row['reported_outcome_pair'] is not None for row in rows),
            'causal_effect_established': False}


def project(spec, expected, value, observations_pin):
    validate_observations(spec, expected, value, observations_pin)
    frozen = slots(spec, expected)
    rows = [{**slot, **deepcopy(row)} for slot, row in zip(frozen, value['occurrences'])]
    arms = []
    by_arm = {}
    for a in spec['arms']:
        chosen = [row for row in rows if row['arm_id'] == a['arm_id']]
        by_arm[a['arm_id']] = chosen
        arms.append({**a, **_arm(chosen)})
    pairs = []
    for i, a in enumerate(spec['arms']):
        for b in spec['arms'][i + 1:]:
            pairs.append({'left_arm_id': a['arm_id'], 'right_arm_id': b['arm_id'],
                          **_pair(by_arm[a['arm_id']], by_arm[b['arm_id']], spec['cases'])})
    family_names = sorted({row['workflow_family'] for row in spec['cases']})
    families = []
    for name in family_names:
        ids = {row['case_id'] for row in spec['cases'] if row['workflow_family'] == name}
        families.append({'workflow_family': name, 'frozen_case_count': len(ids),
                         'arms': [{'arm_id': a['arm_id'], **_arm([row for row in by_arm[a['arm_id']]
                                                               if row['case_id'] in ids])} for a in spec['arms']]})
    result = {'format': FORMAT, 'frozen_specification_sha256': expected,
              'observations_bytes_sha256': observations_pin, 'study_id': spec['study_id'],
              'currency': spec['currency'], 'frozen_case_count': len(spec['cases']),
              'frozen_occurrence_count': len(rows), 'arms': arms, 'workflow_families': families,
              'pairwise': pairs, 'occurrences': rows,
              'source_system_outcomes_independently_verified': False, 'representativeness_verified': False,
              'chronology_independently_verified': False, 'actual_total_billing_verified': False,
              'cash_savings_established': False, 'causal_effect_established': False,
              'roi_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Customer pilot report exceeds private byte budget')
    return result
