"""Preregistered case-stratum acceptance for the existing task-context pilot.

Finite-cohort decision only. No model, source mutation, deployment or
population inference. The public review path recomputes the original review
from its retained private inputs; a submitted decision is never sufficient.
"""
import argparse
from fractions import Fraction
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_economics as econ
from . import task_context_pilot_gate as gate

SPEC = 'openworkgraph.task-context-strata-spec.v1'
FROZEN = 'openworkgraph.task-context-strata-plan.v1'
FORMAT = 'openworkgraph.task-context-strata-review.v1'
MAX_CASES = 200
MAX_LABELS = 40
METRICS = ('stable_success', 'any_wrong')
MIN_KEYS = ('family', 'department', 'intersection', 'critical')
REQUIRED_FLAGS = ('execution_authorized', 'prospective_registration_verified',
                  'population_inference_performed')
require = ab.require


def label(value):
    return isinstance(value, str) and bool(ab.ID.fullmatch(value))


def labels(values):
    require(isinstance(values, list) and 1 <= len(values) <= MAX_LABELS
            and all(label(v) for v in values) and len(set(values)) == len(values),
            'Invalid expected stratum labels')
    return sorted(values)


def criteria_check(plan, plan_pin, materials, criteria, criteria_pin):
    require(isinstance(criteria, dict) and ab.pin(criteria_pin)
            and criteria == gate.freeze(plan, plan_pin, materials, criteria['thresholds'])
            and criteria['criteria_sha256'] == criteria_pin
            and ab.digest({k: v for k, v in criteria.items() if k != 'criteria_sha256'}) == criteria_pin,
            'Original frozen pilot criteria changed')


def freeze(plan, plan_pin, materials, criteria, criteria_pin, spec):
    """Cover every holdout exactly once with explicitly declared labels.

    Expected but unsampled strata are allowed and later fail their sample
    gates. Development cases are not accepted as assignments.
    """
    criteria_check(plan, plan_pin, materials, criteria, criteria_pin)
    gate.exact(spec, ('format', 'families', 'departments', 'required_intersections',
                      'minimum_cases', 'assignments'), 'stratification specification')
    require(spec['format'] == SPEC, 'Invalid stratification format')
    families = labels(spec['families'])
    departments = labels(spec['departments'])
    minima = spec['minimum_cases']
    gate.exact(minima, MIN_KEYS, 'minimum stratum cases')
    require(all(gate.integer(minima[k], 1, MAX_CASES) for k in MIN_KEYS),
            'Invalid stratum minimum')
    cells = spec['required_intersections']
    require(isinstance(cells, list) and len(cells) <= MAX_CASES, 'Invalid expected intersections')
    expected = set()
    for cell in cells:
        gate.exact(cell, ('family', 'department'), 'expected intersection')
        f, d = cell['family'], cell['department']
        require(label(f) and label(d) and f in families and d in departments
                and (f, d) not in expected, 'Unknown or duplicate intersection')
        expected.add((f, d))
    holdout = criteria['holdout_case_ids']
    assignments = spec['assignments']
    require(isinstance(assignments, list) and len(assignments) == len(holdout),
            'Assignments must cover the exact holdout')
    by_case = {}
    for row in assignments:
        gate.exact(row, ('case_id', 'family', 'department', 'critical'), 'case assignment')
        cid, f, d = row['case_id'], row['family'], row['department']
        require(label(cid) and cid in holdout and cid not in by_case
                and label(f) and f in families and label(d) and d in departments
                and type(row['critical']) is bool, 'Invalid or duplicate holdout assignment')
        by_case[cid] = dict(row)
    require(set(by_case) == set(holdout), 'Holdout assignment coverage changed')
    normalized = {
        'format': SPEC, 'families': families, 'departments': departments,
        'required_intersections': [{'family': f, 'department': d} for f, d in sorted(expected)],
        'minimum_cases': dict(minima), 'assignments': [by_case[cid] for cid in holdout],
    }
    body = {
        'format': FROZEN, 'plan_sha256': plan_pin, 'criteria_sha256': criteria_pin,
        'materials_sha256': ab.digest(materials), 'specification': normalized,
        'prospective_registration_verified': False, 'sampling_representative_verified': False,
        'risk_classification_verified': False, 'execution_authorized': False,
    }
    return {**body, 'strata_sha256': ab.digest(body)}


def verify_frozen(plan, plan_pin, materials, criteria, criteria_pin, frozen, strata_pin):
    require(isinstance(frozen, dict) and ab.pin(strata_pin)
            and frozen == freeze(plan, plan_pin, materials, criteria, criteria_pin,
                                 frozen['specification'])
            and frozen['strata_sha256'] == strata_pin
            and ab.digest({k: v for k, v in frozen.items() if k != 'strata_sha256'}) == strata_pin,
            'Frozen strata or independent pin changed')


def group_inventory(spec):
    """Include required empty groups and every observed cross-cell."""
    rows = spec['assignments']
    groups = []
    for key, plural in (('family', 'families'), ('department', 'departments')):
        for value in spec[plural]:
            groups.append((key, {key: value}, [r['case_id'] for r in rows if r[key] == value]))
    cells = {(r['family'], r['department']) for r in spec['required_intersections']}
    cells.update((r['family'], r['department']) for r in rows)
    for f, d in sorted(cells):
        groups.append(('intersection', {'family': f, 'department': d},
                       [r['case_id'] for r in rows if (r['family'], r['department']) == (f, d)]))
    groups.append(('critical', {'critical': True}, [r['case_id'] for r in rows if r['critical']]))
    return groups


def disposition(gates):
    if 'not_met' in gates:
        return 'criteria_not_met'
    if 'unresolved' in gates:
        return 'additional_evidence_required'
    require(all(v == 'met' for v in gates), 'Unexpected gate disposition')
    return 'declared_criteria_met_review_required'


def assess_group(kind, identity, rows, minimum, thresholds):
    primary = thresholds['primary_arm']
    result = {
        'kind': kind, 'identity': dict(identity), 'case_ids': [r['case_id'] for r in rows],
        'case_count': len(rows), 'minimum_cases': minimum,
        'arms': None, 'paired_candidate_minus_control': None,
        'unrecorded_attempts_by_arm': None,
    }
    gates = {'case_count': 'met' if len(rows) >= minimum else 'not_met'}
    keys = ('attempt_coverage', 'stable_success', 'any_wrong',
            'paired_success_loss', 'paired_wrong_increase')
    if not rows:
        gates.update(dict.fromkeys(keys, 'unresolved'))
    else:
        arms = {
            arm: {metric: gate.describe(gate.bounds(r['arms'][arm][metric] for r in rows))
                  for metric in METRICS}
            for arm in ab.ARMS
        }
        pairs = {}
        for arm in ('observed', 'augmented'):
            pairs[arm] = {}
            for metric in METRICS:
                bounds, counts = gate.paired_bounds(rows, metric, arm)
                pairs[arm][metric] = {**gate.describe(bounds), 'case_comparisons': counts}
        missing = {arm: sum(r['arms'][arm]['unrecorded_attempts'] for r in rows)
                   for arm in ab.ARMS}
        result.update(arms=arms, paired_candidate_minus_control=pairs,
                      unrecorded_attempts_by_arm=missing)
        success = gate.bounds(r['arms'][primary]['stable_success'] for r in rows)
        wrong = gate.bounds(r['arms'][primary]['any_wrong'] for r in rows)
        ps, _ = gate.paired_bounds(rows, 'stable_success', primary)
        pw, _ = gate.paired_bounds(rows, 'any_wrong', primary)
        # Critical work has zero allowed consequential wrong actions even
        # when the overall preregistered threshold allows some failures.
        max_wrong = 0 if kind == 'critical' else thresholds['maximum_any_wrong_bps']
        gates.update(
            attempt_coverage='unresolved' if any(missing.values()) else 'met',
            stable_success=gate.threshold(success, Fraction(thresholds['minimum_stable_success_bps'], 10000), True),
            any_wrong=gate.threshold(wrong, Fraction(max_wrong, 10000), False),
            paired_success_loss=gate.threshold(ps, -Fraction(thresholds['maximum_stable_success_loss_bps'], 10000), True),
            paired_wrong_increase=gate.threshold(pw, Fraction(thresholds['maximum_any_wrong_increase_bps'], 10000), False),
        )
    return {**result, 'gates': gates, 'decision': disposition(gates.values())}


def _summarize(plan, plan_pin, materials, criteria, criteria_pin, frozen, strata_pin, original):
    """Internal projection of an original review freshly recomputed by review()."""
    verify_frozen(plan, plan_pin, materials, criteria, criteria_pin, frozen, strata_pin)
    gate.exact(original, ('format', 'blinded_packet_sha256', 'private_key_sha256',
                          'review_input_sha256', 'economics', 'decision', 'execution_authorized',
                          'review_sha256'), 'original pilot review')
    require(original['format'] == 'openworkgraph.task-context-pilot-review.v1'
            and original['execution_authorized'] is False
            and all(ab.pin(original[k]) for k in ('blinded_packet_sha256', 'private_key_sha256',
                                                 'review_input_sha256', 'review_sha256'))
            and original['review_sha256'] == ab.digest({k: v for k, v in original.items()
                                                       if k != 'review_sha256'}),
            'Original pilot review changed')
    decision = gate.assess(plan, plan_pin, materials, criteria, criteria_pin, original['economics'])
    require(decision == original['decision'] and all(decision[k] is False for k in REQUIRED_FLAGS),
            'Original pilot decision does not reproduce')
    return _project_decision(plan_pin, criteria, criteria_pin, frozen, strata_pin,
                             original['review_sha256'], decision)


def _project_decision(plan_pin, criteria, criteria_pin, frozen, strata_pin, original_pin, decision):
    """Internal common projection; caller must reverify original evidence and frozen strata."""
    require(ab.pin(original_pin) and all(decision[k] is False for k in REQUIRED_FLAGS),
            'Expected non-authorizing recomputed pilot decision')
    rows = {r['case_id']: r for r in decision['case_rows']}
    require(len(rows) == len(decision['case_rows'])
            and set(rows) == set(criteria['holdout_case_ids']), 'Unexpected holdout population')
    spec = frozen['specification']
    groups = [
        assess_group(kind, identity, [rows[cid] for cid in members],
                     spec['minimum_cases'][kind], criteria['thresholds'])
        for kind, identity, members in group_inventory(spec)
    ]
    combined = disposition(list(decision['gates'].values()) +
                           [v for group in groups for v in group['gates'].values()])
    body = {
        'format': FORMAT, 'plan_sha256': plan_pin, 'criteria_sha256': criteria_pin,
        'strata_sha256': strata_pin, 'pilot_review_sha256': original_pin,
        'pilot_decision_sha256': decision['decision_sha256'],
        'primary_arm': criteria['thresholds']['primary_arm'],
        'overall_decision': decision['decision'], 'groups': groups, 'decision': combined,
        'holdout_case_count': len(rows), 'prospective_registration_verified': False,
        'sampling_representative_verified': False, 'risk_classification_verified': False,
        'population_inference_performed': False, 'business_outcomes_verified': False,
        'subgroup_cost_allocation_performed': False, 'execution_authorized': False,
        'interpretation': 'Finite case-level subgroup gates; strata may overlap. '
                          'No population inference, subgroup cost allocation or rollout authority. '
                          'Critical work has a zero wrong-action threshold.',
    }
    return {**body, 'strata_review_sha256': ab.digest(body)}


def review(plan, plan_pin, root, materials, criteria, criteria_pin, frozen, strata_pin,
           packet, key, key_pin, reviews, costs, costs_pin):
    verify_frozen(plan, plan_pin, materials, criteria, criteria_pin, frozen, strata_pin)
    original = gate.review(plan, plan_pin, root, materials, criteria, criteria_pin,
                           packet, key, key_pin, reviews, costs, costs_pin)
    return _summarize(plan, plan_pin, materials, criteria, criteria_pin, frozen, strata_pin, original)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = commands.add_parser(name)
        for arg in ('plan', 'materials', 'criteria', 'output'):
            p.add_argument('--' + arg, type=Path, required=True)
        for arg in ('plan-sha256', 'criteria-sha256'):
            p.add_argument('--' + arg, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
        else:
            for arg in ('directory', 'strata', 'packet', 'key', 'reviews', 'costs'):
                p.add_argument('--' + arg, type=Path, required=True)
            for arg in ('strata-sha256', 'key-sha256', 'costs-sha256'):
                p.add_argument('--' + arg, required=True)
    a = parser.parse_args(argv)

    def load(path):
        return collector.decode(collector.load(path, collector.MAX_MANIFEST))

    try:
        plan, materials, criteria = load(a.plan), load(a.materials), load(a.criteria)
        base = (plan, a.plan_sha256, materials, criteria, a.criteria_sha256)
        if a.command == 'freeze':
            result = freeze(*base, load(a.specification))
            pin = result['strata_sha256']
        else:
            result = review(plan, a.plan_sha256, a.directory, materials, criteria,
                            a.criteria_sha256, load(a.strata), a.strata_sha256,
                            load(a.packet), load(a.key), a.key_sha256, load(a.reviews),
                            load(a.costs), a.costs_sha256)
            pin = result['strata_review_sha256']
        raw = collector.encode(result)
        require(len(raw) <= econ.MAX_BYTES, 'Strata artifact exceeds local size limit')
        collector.save(a.output, raw)
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Strata review refused; check frozen plan, criteria, assignments and private artifact pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
