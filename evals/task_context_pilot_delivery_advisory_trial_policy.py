"""Frozen descriptive pilot criteria; no inferred approval or provider ranking.

Every criterion uses the original planned denominator. Unknown evidence
is represented by an interval rather than imputed favorable or unfavorable.
Explicit resolution never erases original adverse reviewer declarations.
The caller independently reproduces the retained agreement and trial sources.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_query as query
from . import task_context_pilot_delivery_advisory_trial_adjudication as review
from . import task_context_pilot_delivery_advisory_trial_resolution as resolve
from . import task_context_pilot_delivery_advisory_trial_agreement as agree

SPEC = 'openworkgraph.delivery-advisory-trial-criteria.v1'
FORMAT = 'openworkgraph.delivery-advisory-trial-criteria-report.v1'
PIN = 'advisory_trial_criteria_sha256'
MAX_SPEC_BYTES = 64 * 1024
MAX_REPORT_BYTES = 2 * 1024 * 1024
BASIS = 10000
STATES = ('meets_declared_criterion', 'does_not_meet_declared_criterion', 'unresolved')
OUTCOMES = ('favorable', 'unfavorable', 'cannot_assess', 'unresolved')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def criteria(arm_id, *, minimum_completion_bps, minimum_timely_completion_bps, maximum_elapsed_ms,
             minimum_usage_coverage_bps, minimum_favorable_bps, maximum_original_adverse_bps):
    return {'arm_id': arm_id, 'minimum_completion_bps': minimum_completion_bps,
            'minimum_timely_completion_bps': minimum_timely_completion_bps, 'maximum_elapsed_ms': maximum_elapsed_ms,
            'minimum_usage_coverage_bps': minimum_usage_coverage_bps,
            'minimum_favorable_bps': deepcopy(minimum_favorable_bps),
            'maximum_original_adverse_bps': deepcopy(maximum_original_adverse_bps)}


def validate(spec, spec_pin, value, expected):
    matrix.validate(spec, spec_pin)
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'declared_policy_id', 'arm_criteria'))
    require(value['format'] == SPEC and value['frozen_specification_sha256'] == spec_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_SPEC_BYTES,
            'Independent exact study-bound criteria declaration required')
    matrix.label(value['declared_policy_id'])
    rows = value['arm_criteria']
    require(isinstance(rows, list) and len(rows) == len(spec['arms'])
            and [row['arm_id'] for row in rows] == [row['arm_id'] for row in spec['arms']],
            'Each frozen arm requires one exact ordered criteria declaration')
    for row in rows:
        matrix.exact(row, ('arm_id', 'minimum_completion_bps', 'minimum_timely_completion_bps',
                           'maximum_elapsed_ms', 'minimum_usage_coverage_bps', 'minimum_favorable_bps',
                           'maximum_original_adverse_bps'))
        for key in ('minimum_completion_bps', 'minimum_timely_completion_bps', 'minimum_usage_coverage_bps'):
            matrix.integer(row[key], 0, BASIS)
        matrix.integer(row['maximum_elapsed_ms'], 0, 2 ** 53 - 1)
        for key in ('minimum_favorable_bps', 'maximum_original_adverse_bps'):
            matrix.exact(row[key], review.DIMENSIONS)
            for threshold in row[key].values():
                matrix.integer(threshold, 0, BASIS)
    return value


def specification(spec, spec_pin, policy_id, arm_criteria):
    value = {'format': SPEC, 'frozen_specification_sha256': spec_pin, 'declared_policy_id': policy_id,
             'arm_criteria': deepcopy(list(arm_criteria))}
    return validate(spec, spec_pin, value, digest(value))


def _ratio(count, population):
    return matrix._fraction(Fraction(count, population))


def _bound(name, population, known_count, unknown_count, direction, threshold):
    """Bounds over the fixed population, not a statistical confidence interval."""
    matrix.integer(population, 1, matrix.MAX_TRIALS * 32)
    matrix.integer(known_count, 0, population)
    matrix.integer(unknown_count, 0, population - known_count)
    matrix.integer(threshold, 0, BASIS)
    require(direction in ('minimum', 'maximum'), 'Supported threshold direction required')
    lower = known_count
    upper = known_count + unknown_count
    if direction == 'minimum':
        state = STATES[0] if lower * BASIS >= threshold * population else (
            STATES[1] if upper * BASIS < threshold * population else STATES[2])
    else:
        state = STATES[0] if upper * BASIS <= threshold * population else (
            STATES[1] if lower * BASIS > threshold * population else STATES[2])
    return {'criterion': name, 'direction': direction, 'threshold_basis_points': threshold,
            'frozen_denominator': population, 'known_numerator': known_count,
            'unknown_numerator_contribution_count': unknown_count,
            'lower_possible_numerator': lower, 'upper_possible_numerator': upper,
            'lower_possible_fraction': _ratio(lower, population),
            'upper_possible_fraction': _ratio(upper, population), 'state': state,
            'statistical_confidence_interval': False}


def _original_units(spec, report, agreement, agreement_pin):
    units, _ = resolve._source(agreement, agreement_pin)
    require(agreement['frozen_specification_sha256'] == report['frozen_specification_sha256']
            and agreement['trial_report_sha256'] == report[matrix.PIN],
            'Original review agreement must bind exact frozen trial report')
    trials = {row['trial_id']: row for row in report['trials']}
    task_counts = {row['case_id']: row['selected_task_count'] for row in spec['cases']}
    planned_per_arm = sum(task_counts.values()) * spec['replicates']
    require(agreement['frozen_task_occurrence_count'] == planned_per_arm * len(spec['arms']),
            'Original review frozen task denominator differs')
    mapped = {}
    per_trial = Counter()
    for unit in units:
        trial = trials.get(unit['trial_id'])
        require(trial is not None and trial['state'] == 'complete_pinned'
                and all(unit[key] == trial[key] for key in ('case_id', 'arm_id', 'replicate')),
                'Review unit does not bind exact pinned trial occurrence')
        # The agreement's original private mapping has one selected unit
        # per original reference. It deliberately omits task identifiers.
        key = unit['review_unit_sha256']
        # Repeated identical observation/advice bytes in different trials
        # are not distinct semantic evidence, but remain distinct planned
        # occurrences. The selected original unit is identified by its
        # exact opaque review reference plus trial occurrence.
        require(unit['review_reference'] not in mapped and matrix.pin(key),
                'Duplicate or invalid original review reference')
        mapped[unit['review_reference']] = unit
        per_trial[unit['trial_id']] += 1
    require(all(count == task_counts[trials[trial_id]['case_id']] for trial_id, count in per_trial.items()),
            'Selected pinned trial must retain every original task occurrence')
    for arm, summary in zip(spec['arms'], agreement['arms']):
        name = arm['arm_id']
        selected = sum(unit['arm_id'] == name for unit in units)
        complete = sum(task_counts[trial['case_id']] for trial in trials.values()
                       if trial['arm_id'] == name and trial['state'] == 'complete_pinned')
        require(summary['arm_id'] == name and summary['frozen_task_occurrence_count'] == planned_per_arm
                and summary['selected_unit_count'] == selected
                and summary['pinned_completed_task_occurrence_count'] == complete,
                'Original arm review coverage does not reconcile')
    require(len(agreement['arms']) == len(spec['arms']), 'Original arm population differs')
    return units, planned_per_arm


def _classify(unit, dimension, slots, reviewer_count):
    states = review.DIMENSIONS[dimension]
    counts = unit['dimensions'][dimension]['declared_counts']
    assessable = unit['dimensions'][dimension]['assessable_judgment_count']
    adverse = counts[states[1]] > 0
    # Absence of an adverse declaration is known only if every declared
    # reviewer supplied an assessable judgment for this occurrence.
    adverse_known_absent = not adverse and assessable == reviewer_count
    slot = slots.get((unit['review_reference'], dimension))
    source = 'unresolved_original_review'
    judgment = None
    if slot is not None:
        if slot['state'] == 'resolved':
            judgment = slot['declared_judgment']
            source = 'explicit_resolver_declaration'
        elif slot['state'] == 'deferred':
            source = 'explicitly_deferred'
    elif assessable == reviewer_count and unit['dimensions'][dimension]['all_assessable_judgments_agree']:
        judgment = next(state for state in states[:-1] if counts[state] > 0)
        source = 'all_declared_reviewers_assessable_and_agree'
    elif assessable >= 2 and unit['dimensions'][dimension]['all_assessable_judgments_agree']:
        source = 'partial_assessable_agreement'
    outcome = OUTCOMES[states.index(judgment)] if judgment is not None else OUTCOMES[-1]
    return {'outcome': outcome, 'basis': source, 'original_adverse_declared': adverse,
            'original_adverse_known_absent': adverse_known_absent}


def _arm(spec, report, units, planned_tasks, slots, agreement, policy):
    name = policy['arm_id']
    trials = [row for row in report['trials'] if row['arm_id'] == name]
    completed = [row for row in trials if row['state'] == 'complete_pinned']
    timely = [row for row in completed if row['local_transport_elapsed_ms'] <= policy['maximum_elapsed_ms']]
    usable = [row for row in completed if row['provider_declared_usage']['state'] == matrix.USAGE_STATES[-1]]
    population = len(trials)
    # These three criteria assess retained snapshot coverage. A missing
    # pinned completion does not count as a completed/timely/usage-bearing
    # trial, irrespective of whether the request may actually have run.
    gates = [
        _bound('pinned_structural_completion_coverage', population, len(completed), 0,
               'minimum', policy['minimum_completion_bps']),
        _bound('pinned_timely_completion_coverage', population, len(timely), 0,
               'minimum', policy['minimum_timely_completion_bps']),
        _bound('pinned_usable_declared_usage_coverage', population, len(usable), 0,
               'minimum', policy['minimum_usage_coverage_bps']),
    ]
    chosen = [unit for unit in units if unit['arm_id'] == name]
    n = agreement['declared_reviewer_count']
    dimensions = []
    for key in review.DIMENSIONS:
        rows = [_classify(unit, key, slots, n) for unit in chosen]
        outcome_counts = Counter(row['outcome'] for row in rows)
        missing = planned_tasks - len(rows)
        unknown = missing + outcome_counts['unresolved'] + outcome_counts['cannot_assess']
        adverse = sum(row['original_adverse_declared'] for row in rows)
        known_absent = sum(row['original_adverse_known_absent'] for row in rows)
        adverse_unknown = planned_tasks - adverse - known_absent
        dimensions.append({'dimension': key, 'frozen_task_occurrence_count': planned_tasks,
                           'selected_unit_count': len(rows), 'unselected_or_uncompleted_occurrence_count': missing,
                           'selected_declared_outcome_counts': {state: outcome_counts[state] for state in OUTCOMES},
                           'original_adverse_declared_count': adverse,
                           'original_adverse_known_absent_count': known_absent,
                           'original_adverse_unknown_count': adverse_unknown,
                           'selected_outcome_basis_counts': dict(sorted(Counter(row['basis'] for row in rows).items()))})
        gates.append(_bound(key + '_favorable_declaration', planned_tasks, outcome_counts['favorable'],
                            unknown, 'minimum', policy['minimum_favorable_bps'][key]))
        gates.append(_bound(key + '_original_adverse_declaration', planned_tasks, adverse, adverse_unknown,
                            'maximum', policy['maximum_original_adverse_bps'][key]))
    counts = Counter(row['state'] for row in gates)
    return {'arm_id': name, 'frozen_trial_count': population, 'frozen_task_occurrence_count': planned_tasks,
            'maximum_declared_local_elapsed_ms': policy['maximum_elapsed_ms'],
            'criteria': gates, 'dimensions': dimensions,
            'criteria_state_counts': {state: counts[state] for state in STATES},
            'all_declared_criteria_met': counts[STATES[0]] == len(gates),
            'any_declared_criterion_not_met': counts[STATES[1]] > 0,
            'any_declared_criterion_unresolved': counts[STATES[2]] > 0,
            'deployment_approved': False}


def project(spec, spec_pin, report, report_pin, agreement, agreement_pin, declaration, declaration_pin,
            policy, policy_pin):
    validate(spec, spec_pin, policy, policy_pin)
    query.source(spec, spec_pin, report, report_pin)
    units, planned_tasks = _original_units(spec, report, agreement, agreement_pin)
    require((declaration is None) == (declaration_pin is None), 'Complete optional resolution custody required')
    resolution = None if declaration is None else resolve.project(agreement, agreement_pin, declaration, declaration_pin)
    # Even absent a retained resolution declaration, preserve the original
    # discrepancy slots as pending, without inventing a resolver identity.
    if resolution is None:
        originals, _, _ = resolve._population(agreement, agreement_pin)
        slots = {(row['review_reference'], row['dimension']): {**row, 'state': 'pending'} for row in originals}
    else:
        slots = {(row['review_reference'], row['dimension']): row for row in resolution['slots']}
    arms = [_arm(spec, report, units, planned_tasks, slots, agreement, row) for row in policy['arm_criteria']]
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin, 'trial_report_sha256': report_pin,
              'original_agreement_sha256': agreement_pin, 'resolution_declaration_bytes_sha256': declaration_pin,
              'resolution_report_sha256': resolution[resolve.PIN] if resolution is not None else None,
              'criteria_specification_bytes_sha256': policy_pin,
              'declared_policy_id': policy['declared_policy_id'], 'arms': arms,
              'all_original_adverse_declarations_preserved': True,
              'criteria_declaration_time_independently_verified': False,
              'historical_completeness_verified': False, 'reviewer_independence_verified': False,
              'semantic_correctness_independently_verified': False, 'statistical_inference_performed': False,
              'provider_ranking_established': False, 'business_outcome_verified': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private pilot criteria report exceeds byte budget')
    return result
