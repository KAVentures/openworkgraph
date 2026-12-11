"""Finite-cohort implementation person-time accounting, separate from runtime cost.

All values are explicit declarations. Time released is not cash savings.
Missing cells stay unknown, and shared work must be explicitly allocated.
No model invocation, billing attestation or deployment decision.
"""
from collections import Counter
from fractions import Fraction

from . import task_context_ablation as ab
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws

FORMAT = 'openworkgraph.task-context-implementation-effort.v1'
SPEC = 'openworkgraph.task-context-implementation-effort-spec.v1'
FIXED = ('setup', 'maintenance', 'training')
CASE = ('discovery', 'skill_authoring', 'implementation_review', 'handoff')
BASES = ('measured', 'estimated', 'allocated', 'declared_zero')
MAX_MINUTES = 10**7
require = ab.require


def _cell(value):
    if value is None:
        return None
    gate.exact(value, ('person_minutes', 'basis', 'source_sha256'), 'implementation effort component')
    minutes, basis, pin = value['person_minutes'], value['basis'], value['source_sha256']
    require(gate.integer(minutes, 0, MAX_MINUTES) and basis in BASES
            and (pin is None or ab.pin(pin))
            and (basis not in ('measured', 'allocated') or ab.pin(pin))
            and (basis != 'declared_zero' or minutes == 0 and pin is None),
            'Invalid implementation effort evidence basis')
    return dict(value)


def _components(value, fields):
    gate.exact(value, fields, 'effort components')
    return {k: _cell(value[k]) for k in fields}


def template(plan, workspace_pin):
    require(ab.pin(workspace_pin), 'Expected independently pinned workspace')
    return {
        'format': SPEC, 'workspace_sha256': workspace_pin,
        'plan_sha256': plan['plan_sha256'],
        'scope': 'implementation_person_time_excludes_task_runtime',
        'fixed_by_fold_arm': {
            fold: {arm: dict.fromkeys(FIXED) for arm in ab.ARMS}
            for fold in ('development', 'holdout')},
        'cases': [{'case_id': c['case_id'], 'arm': arm, 'components': dict.fromkeys(CASE)}
                  for c in plan['cases'] for arm in ab.ARMS],
    }


def validate(plan, workspace_pin, spec, spec_pin):
    gate.exact(spec, ('format', 'workspace_sha256', 'plan_sha256', 'scope',
                      'fixed_by_fold_arm', 'cases'), 'implementation effort specification')
    require(ab.pin(spec_pin) and ab.digest(spec) == spec_pin and spec['format'] == SPEC
            and spec['workspace_sha256'] == workspace_pin
            and spec['plan_sha256'] == plan['plan_sha256']
            and spec['scope'] == 'implementation_person_time_excludes_task_runtime',
            'Implementation effort specification or independent pin changed')
    expected = {(c['case_id'], arm) for c in plan['cases'] for arm in ab.ARMS}
    rows = spec['cases']
    require(isinstance(rows, list) and len(rows) == len(expected),
            'Every planned case and arm requires an explicit effort row')
    by_case = {}
    for row in rows:
        gate.exact(row, ('case_id', 'arm', 'components'), 'case effort')
        key = row['case_id'], row['arm']
        require(key in expected and key not in by_case, 'Unknown or duplicate case effort row')
        by_case[key] = _components(row['components'], CASE)
    require(set(by_case) == expected, 'Case effort population changed')
    fixed = spec['fixed_by_fold_arm']
    gate.exact(fixed, ('development', 'holdout'), 'fixed effort folds')
    result = {}
    for fold in ('development', 'holdout'):
        gate.exact(fixed[fold], ab.ARMS, 'fixed effort arms')
        result[fold] = {arm: _components(fixed[fold][arm], FIXED) for arm in ab.ARMS}
    return result, by_case


def _summarize(cells):
    known = [v for v in cells if v is not None]
    subtotal = sum(v['person_minutes'] for v in known)
    missing = len(cells) - len(known)
    return {
        'known_person_minutes_subtotal': subtotal, 'unknown_components': missing,
        'complete_declared_person_minutes': None if missing else subtotal,
        'basis_counts': dict(sorted(Counter(v['basis'] for v in known).items())),
        'component_count': len(cells),
    }


def _delta(left, right):
    a, b = left['complete_declared_person_minutes'], right['complete_declared_person_minutes']
    if a is None or b is None:
        return {'candidate_minus_control_person_minutes': None, 'relative_person_time_reduction': None}
    return {'candidate_minus_control_person_minutes': b - a,
            'relative_person_time_reduction': gate.rational(Fraction(a - b, a)) if a else None}


def evaluate(plan, workspace_pin, spec, spec_pin):
    fixed, cases = validate(plan, workspace_pin, spec, spec_pin)
    folds = {}
    for fold in ('development', 'holdout'):
        ids = [c['case_id'] for c in plan['cases'] if c['fold'] == fold]
        arms = {}
        for arm in ab.ARMS:
            components = {}
            for key in FIXED:
                components[key] = _summarize([fixed[fold][arm][key]])
            for key in CASE:
                components[key] = _summarize([cases[cid, arm][key] for cid in ids])
            all_cells = list(fixed[fold][arm].values()) + [
                v for cid in ids for v in cases[cid, arm].values()]
            arms[arm] = {
                **_summarize(all_cells), 'planned_cases': len(ids),
                'by_component': components,
            }
        folds[fold] = {'arms': arms, 'candidate_minus_control': {
            arm: _delta(arms['control'], arms[arm]) for arm in ('observed', 'augmented')}}
    # Setup and training in development are real effort and may not vanish
    # when only holdout task performance is reported.
    combined = {}
    for arm in ab.ARMS:
        cells = [fixed[fold][arm][key] for fold in fixed for key in FIXED]
        cells += [cases[c['case_id'], arm][key] for c in plan['cases'] for key in CASE]
        combined[arm] = _summarize(cells)
    body = {
        'format': FORMAT, 'workspace_sha256': workspace_pin,
        'plan_sha256': plan['plan_sha256'], 'effort_spec_sha256': spec_pin,
        'by_fold': folds, 'full_implementation': {
            'arms': combined, 'candidate_minus_control': {
                arm: _delta(combined['control'], combined[arm]) for arm in ('observed', 'augmented')}},
        'scope': spec['scope'], 'time_sources_verified': False,
        'shared_time_allocation_verified': False, 'double_counting_prevention_verified': False,
        'cash_savings_inferred': False, 'runtime_economics_modified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Declared implementation person-minutes, including setup and maintenance '
                          'and both folds. Excludes task runtime, per-attempt review and cost ledger. '
                          'Missing components block totals; allocated/estimated time is not verified.',
    }
    result = {**body, 'effort_report_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def criterion(report, primary_arm, minimum_reduction_bps):
    require(primary_arm in ('observed', 'augmented')
            and gate.integer(minimum_reduction_bps, 0, 10000), 'Invalid effort criterion')
    ratio = gate.parse(report['full_implementation']['candidate_minus_control'][primary_arm]
                       ['relative_person_time_reduction'])
    return 'unresolved' if ratio is None else (
        'met' if ratio >= Fraction(minimum_reduction_bps, 10000) else 'not_met')
