"""Preregistered paired holdout decision over the existing blinded evaluation.

No network, model invocation, deployment authorization or statistical inference.
The report describes a finite declared cohort, not a population estimate.
"""
import argparse
from fractions import Fraction
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_blinded_review as blind
from . import task_context_collector as collector
from . import task_context_economics as econ

FORMAT = 'openworkgraph.task-context-pilot-gate.v1'
CRITERIA = 'openworkgraph.task-context-pilot-criteria.v1'
require = ab.require


def exact(value, fields, label):
    require(isinstance(value, dict) and set(value) == set(fields), 'Invalid ' + label)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def rational(value):
    return None if value is None else {'numerator': value.numerator, 'denominator': value.denominator}


def parse(value):
    if value is None:
        return None
    exact(value, ('numerator', 'denominator'), 'rational')
    require(type(value['numerator']) is int and type(value['denominator']) is int
            and value['denominator'] > 0, 'Invalid rational')
    return Fraction(value['numerator'], value['denominator'])


def freeze(plan, plan_pin, materials, spec):
    econ.validate_plan(plan, plan_pin)
    blind.approved_cases(plan, materials)
    exact(spec, ('primary_arm', 'currency', 'minimum_holdout_cases', 'minimum_stable_success_bps',
                 'maximum_any_wrong_bps', 'maximum_stable_success_loss_bps',
                 'maximum_any_wrong_increase_bps', 'maximum_cost_per_success_minor',
                 'minimum_relative_cost_saving_bps'), 'pilot thresholds')
    require(spec['primary_arm'] in ('observed', 'augmented'), 'Freeze one primary arm')
    currency = spec['currency']
    require(isinstance(currency, str) and len(currency) == 3 and currency.isascii()
            and currency.isalpha() and currency.isupper(), 'Invalid currency')
    holdout = [c for c in plan['cases'] if c['fold'] == 'holdout']
    development = [c for c in plan['cases'] if c['fold'] == 'development']
    require(bool(holdout) and integer(spec['minimum_holdout_cases'], 1, len(holdout)), 'Invalid holdout case minimum')
    for key in ('task_sha256', 'source_state_sha256'):
        require(not ({c[key] for c in holdout} & {c[key] for c in development}),
                'Exact task or source-state overlap between folds')
    for key in ('minimum_stable_success_bps', 'maximum_any_wrong_bps',
                'maximum_stable_success_loss_bps', 'maximum_any_wrong_increase_bps',
                'minimum_relative_cost_saving_bps'):
        require(integer(spec[key], 0, 10000), 'Invalid basis-point threshold')
    require(integer(spec['minimum_stable_success_bps'], 1, 10000)
            and integer(spec['maximum_cost_per_success_minor'], 0, 10**12), 'Invalid absolute threshold')
    body = {'format': CRITERIA, 'plan_sha256': plan_pin,
            'materials_sha256': ab.digest(materials), 'thresholds': dict(spec),
            'holdout_case_ids': [c['case_id'] for c in holdout],
            'replicates': plan['replicates'], 'prospective_registration_verified': False,
            'execution_authorized': False}
    return {**body, 'criteria_sha256': ab.digest(body)}


def all_true(values):
    """All replicates must qualify; an observed false settles failure."""
    return False if False in values else None if None in values else True


def any_true(values):
    """Any consequential error settles the case; unknowns never become safe."""
    return True if True in values else None if None in values else False


def interval(value):
    require(value is None or type(value) is bool, 'Invalid binary disposition')
    return (0, 1) if value is None else (int(value), int(value))


def bounds(values):
    values = list(values)
    require(bool(values), 'No holdout cases')
    n = len(values)
    ends = [interval(v) for v in values]
    return Fraction(sum(v[0] for v in ends), n), Fraction(sum(v[1] for v in ends), n)


def paired_bounds(rows, metric, candidate):
    """Sharp bounds absent extra assumptions, on the same case population."""
    low = high = 0
    counts = {'candidate_better': 0, 'candidate_worse': 0, 'equal': 0, 'unknown': 0}
    for row in rows:
        left = row['arms']['control'][metric]
        right = row['arms'][candidate][metric]
        a, b = interval(left), interval(right)
        low += b[0] - a[1]
        high += b[1] - a[0]
        if left is None or right is None:
            counts['unknown'] += 1
        elif right == left:
            counts['equal'] += 1
        elif (right and metric == 'stable_success') or (left and metric == 'any_wrong'):
            counts['candidate_better'] += 1
        else:
            counts['candidate_worse'] += 1
    n = len(rows)
    return (Fraction(low, n), Fraction(high, n)), counts


def describe(pair):
    return {'lower': rational(pair[0]), 'upper': rational(pair[1])}


def threshold(pair, limit, minimum):
    lo, hi = pair
    if minimum:
        return 'met' if lo >= limit else 'not_met' if hi < limit else 'unresolved'
    return 'met' if hi <= limit else 'not_met' if lo > limit else 'unresolved'


def cost_gates(control, candidate, spec):
    a = parse(control['cost_per_qualified_success_minor'])
    b = parse(candidate['cost_per_qualified_success_minor'])
    for value in (a, b):
        require(value is None or value >= 0, 'Negative cost')
    # No success with known dispositions cannot qualify as an economic success.
    no_success = parse(candidate['qualified_success_upper']) == 0
    absolute = ('not_met' if no_success else 'unresolved') if b is None else (
        'met' if b <= spec['maximum_cost_per_success_minor'] else 'not_met')
    saving = None if a is None or b is None or a == 0 else (a - b) / a
    relative = 'unresolved' if saving is None else (
        'met' if saving >= Fraction(spec['minimum_relative_cost_saving_bps'], 10000) else 'not_met')
    if no_success:
        relative = 'not_met'
    return {'absolute_cost_per_success': absolute, 'relative_cost_saving': relative}, rational(saving)


def case_rows(plan, report):
    """Rejoin the recomputed economics rows on the frozen exact slot identity."""
    slots = {s['slot_id']: s for s in plan['slots']}
    index = {}
    require(isinstance(report['slots'], list) and len(report['slots']) == len(slots), 'Slot population mismatch')
    for row in report['slots']:
        sid = row['slot_id']
        require(sid in slots and sid not in index, 'Unknown or duplicate economics slot')
        slot = slots[sid]
        require(all(row[k] == slot[k] for k in ('case_id', 'replicate', 'arm')), 'Slot identity changed')
        require(row['status'] in ('completed', 'failed', 'timeout', 'interrupted', 'missing'), 'Invalid slot status')
        q, w = row['qualified_success'], row['consequential_wrong_action']
        interval(q); interval(w)
        require((type(q) is bool and type(w) is bool and not (q and w)) if row['status'] == 'completed'
                else (q is False and w is None) if row['status'] in ('failed', 'timeout')
                else (q is None and w is None), 'Disposition contradicts slot status')
        index[sid] = row
    result = []
    for case in plan['cases']:
        if case['fold'] != 'holdout':
            continue
        arms = {}
        for arm in ab.ARMS:
            group = [index[s['slot_id']] for s in plan['slots'] if s['case_id'] == case['case_id'] and s['arm'] == arm]
            require(len(group) == plan['replicates'] and all(r['fold'] == 'holdout' for r in group), 'Holdout membership changed')
            arms[arm] = {'stable_success': all_true([r['qualified_success'] for r in group]),
                         'any_wrong': any_true([r['consequential_wrong_action'] for r in group]),
                         'unrecorded_attempts': sum(r['status'] in ('missing', 'interrupted') for r in group),
                         'slot_ids': [r['slot_id'] for r in group]}
        result.append({'case_id': case['case_id'], 'arms': arms})
    return result


def assess(plan, plan_pin, materials, criteria, criteria_pin, report):
    """Use only a locally recomputed economics report (see review())."""
    require(ab.pin(criteria_pin) and criteria == freeze(plan, plan_pin, materials, criteria['thresholds'])
            and criteria['criteria_sha256'] == criteria_pin, 'Frozen criteria changed')
    spec = criteria['thresholds']
    require(report.get('format') == econ.FORMAT and report.get('plan_sha256') == plan_pin
            and report.get('currency') == spec['currency'] and ab.pin(report.get('report_sha256'))
            and report['report_sha256'] == ab.digest({k: v for k, v in report.items() if k != 'report_sha256'})
            and all(report.get(k) is False for k in ('execution_authorized', 'superiority_claimed', 'billing_verified', 'transport_attested')),
            'Expected recomputed economics report')
    rows = case_rows(plan, report)
    summaries = {}
    for arm in ab.ARMS:
        summaries[arm] = {m: describe(bounds(r['arms'][arm][m] for r in rows))
                          for m in ('stable_success', 'any_wrong')}
    contrasts = {}
    for arm in ('observed', 'augmented'):
        contrasts[arm] = {}
        for metric in ('stable_success', 'any_wrong'):
            pair, counts = paired_bounds(rows, metric, arm)
            contrasts[arm][metric] = {**describe(pair), 'case_comparisons': counts}
    primary = spec['primary_arm']
    success = bounds(r['arms'][primary]['stable_success'] for r in rows)
    wrong = bounds(r['arms'][primary]['any_wrong'] for r in rows)
    paired_success, _ = paired_bounds(rows, 'stable_success', primary)
    paired_wrong, _ = paired_bounds(rows, 'any_wrong', primary)
    holdout = report['by_fold']['holdout']['arms']
    costs, saving = cost_gates(holdout['control'], holdout[primary], spec)
    gates = {'holdout_case_count': 'met' if len(rows) >= spec['minimum_holdout_cases'] else 'not_met',
             'attempt_coverage': 'unresolved' if any(r['arms'][a]['unrecorded_attempts'] for r in rows for a in ab.ARMS) else 'met',
             'stable_success': threshold(success, Fraction(spec['minimum_stable_success_bps'], 10000), True),
             'any_wrong': threshold(wrong, Fraction(spec['maximum_any_wrong_bps'], 10000), False),
             'paired_success_loss': threshold(paired_success, -Fraction(spec['maximum_stable_success_loss_bps'], 10000), True),
             'paired_wrong_increase': threshold(paired_wrong, Fraction(spec['maximum_any_wrong_increase_bps'], 10000), False),
             **costs}
    decision = ('criteria_not_met' if 'not_met' in gates.values() else
                'additional_evidence_required' if 'unresolved' in gates.values() else 'declared_criteria_met_review_required')
    body = {'format': FORMAT, 'criteria_sha256': criteria_pin, 'plan_sha256': plan_pin,
            'economics_report_sha256': report['report_sha256'], 'primary_arm': primary,
            'holdout_cases': len(rows), 'replicates': plan['replicates'], 'currency': spec['currency'],
            'case_rows': rows, 'arms': summaries, 'paired_candidate_minus_control': contrasts,
            'relative_cost_saving': saving, 'gates': gates, 'decision': decision,
            'prospective_registration_verified': False, 'semantic_holdout_independence_verified': False,
            'reviewer_independence_verified': False, 'blinding_verified': False,
            'billing_verified': False, 'business_outcomes_verified': False, 'population_inference_performed': False,
            'execution_authorized': False,
            'interpretation': 'Finite case-level bounds; all replicates must succeed and any wrong action counts. '
                              'Cost uses the existing per-attempt qualified-success denominator. '
                              'A met gate is not proof of causal benefit or permission to deploy.'}
    return {**body, 'decision_sha256': ab.digest(body)}


def review(plan, plan_pin, root, materials, criteria, criteria_pin, packet, key, key_pin, reviews, costs, costs_pin):
    # Validate criteria before reading private outputs. Reuse blinded reconciliation,
    # then recompute economics from retained files instead of trusting an uploaded report.
    require(criteria == freeze(plan, plan_pin, materials, criteria['thresholds'])
            and criteria['criteria_sha256'] == criteria_pin, 'Frozen criteria changed')
    reconciled = blind.reconcile(plan, plan_pin, root, materials, packet, key, key_pin, reviews)
    collected = reconciled['collected']
    review_map = {r['slot_id']: r['review'] for r in collected['attempts'] if r['review'] is not None}
    report = econ.evaluate(plan, plan_pin, root, review_map, costs, costs_pin)
    require(report['collected_sha256'] == ab.digest(collected), 'Attempt inventory changed after blinded review')
    decision = assess(plan, plan_pin, materials, criteria, criteria_pin, report)
    body = {'format': 'openworkgraph.task-context-pilot-review.v1',
            'blinded_packet_sha256': reconciled['packet_sha256'], 'private_key_sha256': key_pin,
            'review_input_sha256': ab.digest(reviews), 'economics': report, 'decision': decision,
            'execution_authorized': False}
    return {**body, 'review_sha256': ab.digest(body)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = commands.add_parser(name)
        for arg in ('plan', 'materials', 'output'):
            p.add_argument('--' + arg, type=Path, required=True)
        p.add_argument('--plan-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--thresholds', type=Path, required=True)
        else:
            for arg in ('directory', 'criteria', 'packet', 'key', 'reviews', 'costs'):
                p.add_argument('--' + arg, type=Path, required=True)
            for arg in ('criteria-sha256', 'key-sha256', 'costs-sha256'):
                p.add_argument('--' + arg, required=True)
    a = parser.parse_args(argv)
    def load(path):
        return collector.decode(collector.load(path, collector.MAX_MANIFEST))
    try:
        plan, materials = load(a.plan), load(a.materials)
        if a.command == 'freeze':
            result = freeze(plan, a.plan_sha256, materials, load(a.thresholds))
        else:
            result = review(plan, a.plan_sha256, a.directory, materials, load(a.criteria), a.criteria_sha256,
                            load(a.packet), load(a.key), a.key_sha256, load(a.reviews), load(a.costs), a.costs_sha256)
        raw = collector.encode(result)
        require(len(raw) <= econ.MAX_BYTES, 'Pilot artifact exceeds local size limit')
        collector.save(a.output, raw)
        print(result['criteria_sha256'] if a.command == 'freeze' else result['review_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Pilot review refused; check exact plan, criteria, private review artifacts and cost pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
