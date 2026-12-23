"""Compare two exactly pinned pilot briefs under unchanged declared criteria and tariffs.

This is a retained-snapshot comparison. It does not infer chronology,
independently reproduce original attempts, or treat a different digest as
proof of progress. Cost changes are descriptive scenario changes only.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-trial-brief-revision.v1'
PIN = 'advisory_trial_brief_revision_sha256'
MAX_BYTES = 512 * 1024
require = brief.require
canonical = brief.canonical
digest = brief.digest


def _delta(left, right):
    a, b = brief._fraction(left), brief._fraction(right)
    return matrix._fraction(b - a) if a is not None and b is not None else None


def _criterion(left, right):
    identity = ('criterion', 'direction', 'threshold_basis_points', 'frozen_denominator')
    require(all(left[key] == right[key] for key in identity), 'Exact original criterion identity must remain fixed')
    return {**{key: left[key] for key in identity},
            'previous_state': left['state'], 'current_state': right['state'],
            'state_changed': left['state'] != right['state'],
            'previous_known_numerator': left['known_numerator'], 'current_known_numerator': right['known_numerator'],
            'known_numerator_delta': right['known_numerator'] - left['known_numerator'],
            'unknown_contribution_delta': (right['unknown_numerator_contribution_count']
                                           - left['unknown_numerator_contribution_count']),
            'lower_possible_fraction_delta': _delta(left['lower_possible_fraction'], right['lower_possible_fraction']),
            'upper_possible_fraction_delta': _delta(left['upper_possible_fraction'], right['upper_possible_fraction']),
            'original_adverse_count_decreased': (left['criterion'].endswith('_original_adverse_declaration')
                                                  and right['known_numerator'] < left['known_numerator'])}


def _arm(left, right):
    identity = ('arm_id', 'endpoint', 'model', 'max_completion_tokens', 'maximum_declared_local_elapsed_ms')
    require(all(left[key] == right[key] for key in identity), 'Exact original arm configuration must remain fixed')
    previous, current = brief._gates(left), brief._gates(right)
    rows = [_criterion(a, b) for a, b in zip(previous, current)]
    a, b = left['cost_scenario'], right['cost_scenario']
    require(a['frozen_trial_count'] == b['frozen_trial_count']
            and a['frozen_task_occurrence_count'] == b['frozen_task_occurrence_count'],
            'Original economics frozen denominator differs')
    for item in (a, b):
        n = matrix.integer(item['frozen_trial_count'], 1, matrix.MAX_TRIALS)
        measured = matrix.integer(item['computed_scenario_trial_count'], 0, n)
        require(item['unmeasured_trial_count'] == n - measured
                and item['actual_billed_cost_known'] is False
                and item['all_frozen_trial_scenario_costs_known'] is (measured == n)
                and (item['all_frozen_trial_scenario_cost'] is not None) is (measured == n),
                'Retained economics coverage differs')
    transitions = Counter((row['previous_state'], row['current_state']) for row in rows)
    return {'arm_id': left['arm_id'], 'previous_arm_review_row_sha256': left['arm_review_row_sha256'],
            'current_arm_review_row_sha256': right['arm_review_row_sha256'],
            'criterion_state_change_count': sum(row['state_changed'] for row in rows),
            'original_adverse_criterion_count_decreased': sum(row['original_adverse_count_decreased'] for row in rows),
            'criterion_transitions': [{'previous': old, 'current': new, 'count': count}
                                      for (old, new), count in sorted(transitions.items())],
            'criteria': rows,
            'previous_measured_cost_trial_count': a['computed_scenario_trial_count'],
            'current_measured_cost_trial_count': b['computed_scenario_trial_count'],
            'measured_cost_trial_count_delta': b['computed_scenario_trial_count'] - a['computed_scenario_trial_count'],
            'observed_scenario_subtotal_delta': _delta(a['observed_occurrence_scenario_subtotal'],
                                                     b['observed_occurrence_scenario_subtotal']),
            'both_complete_scenario_total_delta': _delta(a['all_frozen_trial_scenario_cost'],
                                                        b['all_frozen_trial_scenario_cost']),
            'observed_subtotal_change_confounded_by_coverage': (
                a['computed_scenario_trial_count'] != b['computed_scenario_trial_count']),
            'identical_measured_population_verified': False,
            'actual_cost_change_verified': False}


def project(previous, previous_pin, current, current_pin):
    left, right = brief._brief(previous, previous_pin), brief._brief(current, current_pin)
    identity = ('frozen_specification_sha256', 'criteria_specification_bytes_sha256',
                'tariff_roster_bytes_sha256', 'declared_study_id', 'currency',
                'frozen_arm_count', 'frozen_trial_count', 'frozen_task_occurrence_count')
    require(all(previous[key] == current[key] for key in identity),
            'Comparison requires the same frozen study, declared criteria, tariff and population')
    arms = [_arm(a, b) for a, b in zip(left, right)]
    result = {'format': FORMAT, **{key: deepcopy(previous[key]) for key in identity},
              'previous_review_brief_sha256': previous_pin, 'current_review_brief_sha256': current_pin,
              'previous_trial_report_sha256': previous['trial_report_sha256'],
              'current_trial_report_sha256': current['trial_report_sha256'],
              'previous_agreement_sha256': previous['original_agreement_sha256'],
              'current_agreement_sha256': current['original_agreement_sha256'],
              'same_exact_brief': previous_pin == current_pin,
              'arms': arms, 'criterion_state_change_count': sum(row['criterion_state_change_count'] for row in arms),
              'original_adverse_criterion_count_decreased': sum(
                  row['original_adverse_criterion_count_decreased'] for row in arms),
              'retained_attempt_sources_reproduced_in_this_operation': False,
              'historical_completeness_verified': False, 'chronology_independently_verified': False,
              'semantic_improvement_established': False, 'causal_effect_established': False,
              'actual_billed_cost_verified': False, 'provider_ranking_established': False,
              'deployment_approved': False, 'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private pilot snapshot comparison exceeds byte budget')
    return result
