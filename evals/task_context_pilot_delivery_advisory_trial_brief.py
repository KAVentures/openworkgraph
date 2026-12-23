"""Private, compact pilot review brief and separate human disposition.

The brief joins exactly study-bound criteria and cost scenario reports. It
does not rank providers, authenticate human judgment, or recommend rollout.
A separate explicitly declared disposition binds the exact brief digest.
"""
from collections import Counter
from copy import deepcopy
from datetime import date
from fractions import Fraction

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_adjudication as review
from . import task_context_pilot_delivery_advisory_trial_policy as policy
from . import task_context_pilot_delivery_advisory_trial_economics as economics

FORMAT = 'openworkgraph.delivery-advisory-trial-review-brief.v1'
PIN = 'advisory_trial_review_brief_sha256'
DECLARATION = 'openworkgraph.delivery-advisory-trial-review-disposition.v1'
DECISION = 'openworkgraph.delivery-advisory-trial-review-disposition-report.v1'
DECISION_PIN = 'advisory_trial_review_disposition_sha256'
MAX_BYTES = 512 * 1024
MAX_DECLARATION_BYTES = 64 * 1024
STATES = ('pending', 'continue_local_evaluation', 'collect_more_evidence',
          'stop_local_evaluation', 'refer_for_separate_governance_review')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest

POLICY_FALSE = ('criteria_declaration_time_independently_verified', 'historical_completeness_verified',
                'reviewer_independence_verified', 'semantic_correctness_independently_verified',
                'statistical_inference_performed', 'provider_ranking_established', 'business_outcome_verified',
                'deployment_approved', 'execution_authorized', 'external_distribution_authorized')
COST_FALSE = ('declared_prices_independently_verified', 'provider_usage_independently_verified',
              'actual_billed_cost_verified', 'missing_attempt_cost_imputed', 'actual_cost_upper_bound_established',
              'all_provider_charges_included', 'business_outcome_verified', 'roi_established',
              'provider_ranking_established', 'execution_authorized', 'external_distribution_authorized')
GATES = ('pinned_structural_completion_coverage', 'pinned_timely_completion_coverage',
         'pinned_usable_declared_usage_coverage',
         *(name + suffix for name in review.DIMENSIONS
           for suffix in ('_favorable_declaration', '_original_adverse_declaration')))


def _signed(value, expected, field, kind, maximum, false_fields):
    review._pinned(value, expected, field, kind)
    require(len(canonical(value)) <= maximum and all(value.get(key) is False for key in false_fields),
            'Exact private nonauthorizing source report required')


def _fraction(value, *, optional=True):
    if value is None:
        require(optional, 'Exact rational value required')
        return None
    matrix.exact(value, ('numerator', 'denominator'))
    a, b = value['numerator'], value['denominator']
    require(type(a) is int and type(b) is int and b > 0 and abs(a) <= 10 ** 30 and b <= 10 ** 30
            and matrix._fraction(Fraction(a, b)) == value, 'Expected bounded canonical exact fraction')
    return Fraction(a, b)


def _gates(row):
    values = row['criteria']
    require(isinstance(values, list) and [item['criterion'] for item in values] == list(GATES),
            'Exact original ordered criteria population required')
    counts = dict.fromkeys(policy.STATES, 0)
    for item in values:
        name = item['criterion']
        original = policy._bound(name, item['frozen_denominator'], item['known_numerator'],
                                 item['unknown_numerator_contribution_count'], item['direction'],
                                 item['threshold_basis_points'])
        require(item == original, 'Criteria interval does not reproduce original exact arithmetic')
        is_transport = name in GATES[:3]
        require(item['frozen_denominator'] == row[
            'frozen_trial_count' if is_transport else 'frozen_task_occurrence_count']
                and (not is_transport or item['unknown_numerator_contribution_count'] == 0)
                and item['direction'] == ('maximum' if name.endswith('_original_adverse_declaration') else 'minimum'),
                'Criteria denominator or direction differs')
        counts[item['state']] += 1
    require(row['criteria_state_counts'] == counts
            and row['all_declared_criteria_met'] is (counts[policy.STATES[0]] == len(values))
            and row['any_declared_criterion_not_met'] is (counts[policy.STATES[1]] > 0)
            and row['any_declared_criterion_unresolved'] is (counts[policy.STATES[2]] > 0)
            and row['deployment_approved'] is False,
            'Original criteria state counts differ')
    return deepcopy(values)


def _cost(row):
    n = matrix.integer(row['frozen_trial_count'], 1, matrix.MAX_TRIALS)
    count = matrix.integer(row['computed_scenario_trial_count'], 0, n)
    planned = matrix.integer(row['frozen_task_occurrence_count'], 1, matrix.MAX_TRIALS * 32)
    measured = matrix.integer(row['computed_scenario_task_occurrence_count'], 0, planned)
    require(row['unmeasured_trial_count'] == n - count
            and row['unmeasured_task_occurrence_count'] == planned - measured
            and row['observed_scenario_cost_coverage'] == matrix._fraction(Fraction(count, n)),
            'Original economics coverage does not reconcile')
    matrix.exact(row['scenario_state_counts'], economics.STATES)
    require(sum(matrix.integer(value, 0, n) for value in row['scenario_state_counts'].values()) == n
            and row['scenario_state_counts'][economics.STATES[-1]] == count,
            'Original cost scenario state denominator differs')
    stats = row['observed_occurrence_cost_statistics']
    require(stats['observed_count'] == count, 'Original measured cost count differs')
    subtotal = _fraction(stats['sum'])
    require((subtotal is None) == (count == 0) and (subtotal is None or subtotal >= 0),
            'Missing or negative original measured subtotal')
    require((measured == 0) == (count == 0), 'Original measured task coverage differs')
    for key, denominator in (('observed_subtotal_per_measured_task_occurrence', measured),
                             ('observed_subtotal_divided_by_all_frozen_task_occurrences', planned)):
        expected = subtotal / denominator if subtotal is not None and denominator else None
        require(_fraction(row[key]) == expected, 'Original descriptive cost ratio differs')
    require(row['all_frozen_trial_scenario_costs_known'] is (count == n)
            and _fraction(row['all_frozen_trial_scenario_cost']) == (subtotal if count == n else None)
            and row['actual_billed_cost_known'] is False,
            'Original economics total does not preserve missingness')
    distinct = matrix.integer(row['distinct_measured_result_tariff_binding_count'], 0, count)
    distinct_subtotal = _fraction(row['distinct_result_tariff_scenario_subtotal'])
    require(row['repeated_measured_result_tariff_occurrence_count'] == count - distinct
            and (distinct_subtotal is None) == (distinct == 0)
            and (distinct_subtotal is None or 0 <= distinct_subtotal <= subtotal),
            'Original distinct receipt scenario subtotal differs')
    return {key: deepcopy(row[key]) for key in (
        'frozen_trial_count', 'frozen_task_occurrence_count', 'computed_scenario_trial_count',
        'unmeasured_trial_count', 'computed_scenario_task_occurrence_count', 'unmeasured_task_occurrence_count',
        'observed_scenario_cost_coverage', 'all_frozen_trial_scenario_costs_known',
        'all_frozen_trial_scenario_cost', 'distinct_result_tariff_scenario_subtotal',
        'repeated_measured_result_tariff_occurrence_count',
        'observed_subtotal_per_measured_task_occurrence',
        'observed_subtotal_divided_by_all_frozen_task_occurrences')} | {
            'observed_occurrence_scenario_subtotal': deepcopy(stats['sum']),
            'actual_billed_cost_known': False}


def project(spec, spec_pin, criteria, criteria_pin, costs, costs_pin):
    """Join independently reproduced source reports without copying raw advice."""
    matrix.validate(spec, spec_pin)
    _signed(criteria, criteria_pin, policy.PIN, policy.FORMAT, policy.MAX_REPORT_BYTES, POLICY_FALSE)
    _signed(costs, costs_pin, economics.PIN, economics.FORMAT, economics.MAX_REPORT_BYTES, COST_FALSE)
    require(criteria['frozen_specification_sha256'] == costs['frozen_specification_sha256'] == spec_pin
            and criteria['trial_report_sha256'] == costs['trial_report_sha256'],
            'Pilot brief requires exactly the same frozen study and trial report')
    require(all(matrix.pin(value) for value in (criteria['trial_report_sha256'],
        criteria['original_agreement_sha256'], criteria['criteria_specification_bytes_sha256'],
        costs['tariff_roster_bytes_sha256'])), 'Exact original source digests required')
    require(criteria['resolution_report_sha256'] is None or matrix.pin(criteria['resolution_report_sha256']),
            'Invalid original optional resolution digest')
    names = [row['arm_id'] for row in spec['arms']]
    require([row['arm_id'] for row in criteria['arms']] == names
            and [row['arm_id'] for row in costs['arms']] == names, 'Original arm population differs')
    currency = costs['currency']
    require(isinstance(currency, str) and len(currency) == 3 and currency.isascii()
            and currency.isalpha() and currency.isupper(), 'Explicit common scenario currency required')
    planned_trials = len(spec['cases']) * spec['replicates']
    planned_tasks = sum(row['selected_task_count'] for row in spec['cases']) * spec['replicates']
    rows = []
    for arm, gates, price in zip(spec['arms'], criteria['arms'], costs['arms']):
        require(gates['frozen_trial_count'] == price['frozen_trial_count'] == planned_trials
                and gates['frozen_task_occurrence_count'] == price['frozen_task_occurrence_count'] == planned_tasks,
                'Original criteria and economics denominator differs')
        items = _gates(gates)
        cost = _cost(price)
        require(cost['computed_scenario_trial_count'] == items[2]['known_numerator'],
                'Economics measured population differs from usable declared usage coverage')
        row = {'arm_id': arm['arm_id'], 'model': arm['model'], 'endpoint': arm['endpoint'],
               'max_completion_tokens': arm['max_completion_tokens'],
               'frozen_trial_count': planned_trials, 'frozen_task_occurrence_count': planned_tasks,
               'maximum_declared_local_elapsed_ms': gates['maximum_declared_local_elapsed_ms'],
               'criteria_state_counts': deepcopy(gates['criteria_state_counts']),
               'criteria': items, 'cost_scenario': cost,
               'all_declared_criteria_met': gates['all_declared_criteria_met'],
               'any_declared_criterion_not_met': gates['any_declared_criterion_not_met'],
               'any_declared_criterion_unresolved': gates['any_declared_criterion_unresolved'],
               'deployment_approved': False}
        row['arm_review_row_sha256'] = digest(row)
        rows.append(row)
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'trial_report_sha256': criteria['trial_report_sha256'],
              'criteria_report_sha256': criteria_pin, 'economics_report_sha256': costs_pin,
              'original_agreement_sha256': criteria['original_agreement_sha256'],
              'resolution_report_sha256': criteria['resolution_report_sha256'],
              'criteria_specification_bytes_sha256': criteria['criteria_specification_bytes_sha256'],
              'tariff_roster_bytes_sha256': costs['tariff_roster_bytes_sha256'],
              'declared_study_id': spec['declared_study_id'], 'currency': currency,
              'frozen_arm_count': len(rows), 'frozen_trial_count': planned_trials * len(rows),
              'frozen_task_occurrence_count': planned_tasks * len(rows), 'arms': rows,
              'human_disposition_declared': False, 'semantic_correctness_independently_verified': False,
              'actual_billed_cost_verified': False, 'criteria_bounds_are_confidence_intervals': False,
              'provider_ranking_established': False, 'business_outcome_verified': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private pilot review brief exceeds byte budget')
    return result


def _brief(brief, expected):
    _signed(brief, expected, PIN, FORMAT, MAX_BYTES, (
        'human_disposition_declared', 'semantic_correctness_independently_verified',
        'actual_billed_cost_verified', 'criteria_bounds_are_confidence_intervals',
        'provider_ranking_established', 'business_outcome_verified', 'deployment_approved',
        'execution_authorized', 'external_distribution_authorized'))
    rows = brief['arms']
    require(isinstance(rows, list) and len(rows) == matrix.integer(brief['frozen_arm_count'], 1, matrix.MAX_ARMS),
            'Original brief arm population differs')
    matrix._names(rows, 'arm_id')
    require(sum(matrix.integer(row['frozen_trial_count'], 1, matrix.MAX_TRIALS) for row in rows) == brief['frozen_trial_count']
            and sum(matrix.integer(row['frozen_task_occurrence_count'], 1, matrix.MAX_TRIALS * 32) for row in rows)
                == brief['frozen_task_occurrence_count'], 'Original brief frozen denominator differs')
    for row in rows:
        require(row['frozen_trial_count'] == row['cost_scenario']['frozen_trial_count']
                and row['frozen_task_occurrence_count'] == row['cost_scenario']['frozen_task_occurrence_count'],
                'Original arm and cost frozen denominators differ')
        _gates(row)
        require(row['arm_review_row_sha256'] == digest({key: value for key, value in row.items()
                                                       if key != 'arm_review_row_sha256'})
                and row['deployment_approved'] is False, 'Original brief arm digest differs')
    return rows


def declaration(brief, expected, reviewer):
    rows = _brief(brief, expected)
    matrix.label(reviewer)
    return {'format': DECLARATION, 'review_brief_sha256': expected, 'private_decision_owner_label': reviewer,
            'arms': [{'arm_id': row['arm_id'], 'arm_review_row_sha256': row['arm_review_row_sha256'],
                      'state': 'pending', 'declared_date': None, 'private_reason': None} for row in rows]}


def disposition(brief, expected, value, declaration_pin):
    rows = _brief(brief, expected)
    original = declaration(brief, expected, value['private_decision_owner_label'])
    matrix.exact(value, original)
    require(matrix.pin(declaration_pin) and digest(value) == declaration_pin
            and len(canonical(value)) <= MAX_DECLARATION_BYTES
            and all(value[key] == original[key] for key in original if key != 'arms'),
            'Independent exact original human disposition declaration required')
    require(isinstance(value['arms'], list) and len(value['arms']) == len(rows),
            'Every frozen arm needs an explicit disposition or pending state')
    outputs = []
    for row, pending, arm in zip(value['arms'], original['arms'], rows):
        matrix.exact(row, pending)
        require(row['arm_id'] == pending['arm_id'] and row['arm_review_row_sha256'] == pending['arm_review_row_sha256']
                and row['state'] in STATES, 'Disposition does not bind exact original arm')
        if row['state'] == 'pending':
            require(row == pending, 'Pending disposition cannot contain inferred reasoning')
        else:
            day = row['declared_date']
            require(isinstance(day, str) and date.fromisoformat(day).isoformat() == day,
                    'Explicit canonical declared disposition date required')
            review._text(row['private_reason'], 2000)
        outputs.append({'arm_id': row['arm_id'], 'arm_review_row_sha256': row['arm_review_row_sha256'],
                        'state': row['state'], 'declared_date': row['declared_date'],
                        'private_reason_sha256': digest(row['private_reason']) if row['private_reason'] else None,
                        'all_declared_criteria_met': arm['all_declared_criteria_met'],
                        'any_declared_criterion_not_met': arm['any_declared_criterion_not_met'],
                        'any_declared_criterion_unresolved': arm['any_declared_criterion_unresolved'],
                        'governance_referral_with_outstanding_criteria':
                            row['state'] == STATES[-1] and not arm['all_declared_criteria_met'],
                        'deployment_approved': False})
    counts = Counter(row['state'] for row in outputs)
    result = {'format': DECISION, 'review_brief_sha256': expected, 'declaration_bytes_sha256': declaration_pin,
              'private_decision_owner_label': value['private_decision_owner_label'],
              'frozen_arm_count': len(rows), 'disposition_state_counts': {state: counts[state] for state in STATES},
              'arms': outputs, 'decision_owner_identity_verified': False, 'decision_authority_verified': False,
              'semantic_correctness_independently_verified': False, 'provider_ranking_established': False,
              'business_outcome_verified': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[DECISION_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private pilot disposition report exceeds byte budget')
    return result
