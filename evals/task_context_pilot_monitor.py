"""Calendar-based fixed-panel regression monitoring for matched AI pilots.

This is an offline evaluator of declared, retained pilot windows, not live
production monitoring. It recomputes every supplied suite from original
artifacts and does not infer generalization, causality or deployment authority.
"""
import argparse
from fractions import Fraction
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_review_assembly as assembly
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_strata as strata
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-monitor-spec.v1'
PLAN = 'openworkgraph.task-context-monitor-plan.v1'
FORMAT = 'openworkgraph.task-context-monitor-review.v1'
INDEX = 'openworkgraph.task-context-monitor-local-index.v1'
MAX_WINDOWS = 12
MAX_MONITOR_SLOTS = 48000
METRICS = (
    'maximum_primary_success_loss_bps',
    'maximum_primary_wrong_increase_bps',
    'maximum_uplift_loss_bps',
    'maximum_relative_cost_increase_bps',
)
CONFIG_KEYS = ('model_id', 'settings_sha256', 'capture_profile', 'request_encoding')
WINDOW_FIELDS = ('window_id', 'frozen_suite', 'suite_sha256', 'roots', 'inputs',
                 'source_data', 'suite_review_sha256', 'declared_review_date')
require = ab.require


def _roster(frozen):
    return [{'member_id': m['member_id'], 'provider': m['provider']}
            for m in frozen['members']]


def _basis(frozen):
    return {
        'matched_case_basis_sha256': frozen['matched_case_basis_sha256'],
        'matched_source_basis_sha256': frozen['matched_source_basis_sha256'],
        'roster': _roster(frozen),
        'review_mode': frozen['specification']['review_mode'],
        'evidence_scope': frozen['specification']['evidence_scope'],
        'minimum_effort_reduction_bps': frozen['specification']['minimum_effort_reduction_bps'],
        'primary_arm': frozen['primary_arm'], 'currency': frozen['currency'],
        'replicates': frozen['replicates'], 'holdout_case_ids': frozen['holdout_case_ids'],
        'planned_provider_slots': frozen['planned_provider_slots'],
    }


def _policy(baseline, specification):
    gate.exact(specification, ('format', 'baseline_suite_sha256', 'declared_freeze_date',
                               'windows', 'require_unchanged_configuration', *METRICS),
               'monitor specification')
    require(specification['format'] == SPEC
            and specification['baseline_suite_sha256'] == baseline['suite_sha256']
            and type(specification['require_unchanged_configuration']) is bool,
            'Invalid baseline or configuration-change policy')
    for key in METRICS:
        require(gate.integer(specification[key], 0, 100000 if key.endswith('cost_increase_bps') else 10000),
                'Invalid regression threshold')
    start = handoff._date(specification['declared_freeze_date'])
    windows = specification['windows']
    require(isinstance(windows, list) and 2 <= len(windows) <= MAX_WINDOWS,
            'Plan two to twelve evaluation windows including baseline')
    ids, last_close = set(), None
    normalized = []
    for row in windows:
        gate.exact(row, ('window_id', 'opens_on', 'due_on'), 'planned monitoring window')
        wid = row['window_id']
        require(ws.safe_case_id(wid) and wid.casefold() not in ids, 'Invalid or duplicate window ID')
        ids.add(wid.casefold())
        opens, due = handoff._date(row['opens_on']), handoff._date(row['due_on'])
        require(start <= opens <= due and (due - opens).days <= 366
                and (last_close is None or opens > last_close),
                'Monitoring windows must be ordered, bounded and nonoverlapping')
        last_close = due
        normalized.append(dict(row))
    require(len(windows) * baseline['planned_provider_slots'] <= MAX_MONITOR_SLOTS,
            'Fixed-panel monitoring attempt budget exceeded')
    return {**specification, 'windows': normalized}


def freeze(roots, baseline, baseline_pin, specification, *, source_inputs=None,
           options=None, confirmed=False):
    """Freeze planned calendar windows and the exact fixed-panel basis."""
    require(confirmed is True, 'Explicit fixed-panel monitoring approval required')
    suite.verify(roots, baseline, baseline_pin, source_inputs=source_inputs, options=options)
    policy = _policy(baseline, specification)
    body = {
        'format': PLAN, 'baseline_suite_sha256': baseline_pin,
        'specification': policy, 'fixed_panel_basis': _basis(baseline),
        'planned_window_count': len(policy['windows']),
        'prospective_registration_verified': False,
        'calendar_dates_attested': False, 'production_monitoring_performed': False,
        'execution_authorized': False,
    }
    result = {**body, 'monitor_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def verify(roots, baseline, baseline_pin, plan, plan_pin, *, source_inputs=None, options=None):
    require(isinstance(plan, dict) and ab.pin(plan_pin) and plan.get('monitor_sha256') == plan_pin
            and ab.digest({k: v for k, v in plan.items() if k != 'monitor_sha256'}) == plan_pin,
            'Monitor plan or independent digest changed')
    expected = freeze(roots, baseline, baseline_pin, plan['specification'],
                      source_inputs=source_inputs, options=options, confirmed=True)
    require(ws.same_json(plan, expected), 'Monitor plan no longer reproduces')


def _source_inputs(frozen, data):
    return handoff._source_inputs(frozen, data)


def _paths(window):
    values = list(window['roots'].values())
    if window['source_data'] is not None:
        values.extend(r['documents_dir'] for r in window['source_data'].values())
    return values


def _validate_windows(baseline, plan, windows, as_of):
    require(isinstance(windows, list) and 1 <= len(windows) <= plan['planned_window_count'],
            'Provide at least the baseline and only planned monitoring windows')
    now = handoff._date(as_of)
    require(now >= handoff._date(plan['specification']['declared_freeze_date']),
            'Monitoring date precedes declared freeze')
    schedule = plan['specification']['windows']
    by_id = {r['window_id']: r for r in schedule}
    found, protected = {}, []
    used_targets = set()
    for window in windows:
        gate.exact(window, WINDOW_FIELDS, 'monitoring window artifacts')
        wid = window['window_id']
        require(wid in by_id and wid not in found, 'Unknown or duplicate monitoring window')
        require(ab.pin(window['suite_sha256']) and ab.pin(window['suite_review_sha256']),
                'Each supplied window needs independently retained suite and result digests')
        day = handoff._date(window['declared_review_date'])
        require(handoff._date(by_id[wid]['opens_on']) <= day <= now,
                'Window review date is before its opening or after as-of date')
        frozen = window['frozen_suite']
        require(frozen['suite_sha256'] == window['suite_sha256']
                and ws.same_json(_basis(frozen), plan['fixed_panel_basis']),
                'Monitoring window changed the fixed case, criteria, provider or source basis')
        paths = _paths(window)
        output.disjoint_outputs(paths, protected)
        for i, path in enumerate(paths):
            output.disjoint_outputs([path], paths[i+1:])
        protected.extend(paths)
        if window['source_data'] is not None:
            for data in window['source_data'].values():
                for target in data['source_plan']['specification']['targets']:
                    ref = target['resource_ref']
                    require(ref not in used_targets, 'Source target reused across monitoring windows')
                    used_targets.add(ref)
        found[wid] = window
    first = schedule[0]['window_id']
    require(first in found and found[first]['suite_sha256'] == baseline['suite_sha256'],
            'Original baseline window is mandatory')
    ordered = [found[r['window_id']] for r in schedule if r['window_id'] in found]
    dates = [handoff._date(r['declared_review_date']) for r in ordered]
    require(all(a < b for a, b in zip(dates, dates[1:])),
            'Submitted monitoring reviews must be chronological')
    return found


def _source_inventory(window):
    """Check original exact assigned document bytes without reading providers."""
    if window['source_data'] is None:
        return None
    result = {}
    for mid, data in window['source_data'].items():
        mapping, documents = source._document_inventory(data['source_plan'], data['assignments'],
                                                         data['documents_dir'])
        require(ab.digest(data['assignments']) == data['assignments_sha256'],
                'Source assignment digest changed')
        result[mid] = {'assignment_sha256': data['assignments_sha256'],
                       'document_inventory': sorted(documents), 'mapping_sha256': ab.digest(mapping)}
    return result


def _review_window(window, *, options, reconcile):
    report = suite.review(window['roots'], window['frozen_suite'], window['suite_sha256'],
                          window['inputs'], source_data=window['source_data'],
                          options=options, reconcile=reconcile, confirmed=True)
    require(report['suite_review_sha256'] == window['suite_review_sha256']
            and report['execution_authorized'] is False
            and report['business_outcomes_verified'] is False,
            'Monitoring window does not reproduce independently retained suite result')
    return report


def _configuration(window, member):
    root = window['roots'][member['member_id']]
    _, artifacts, _ = ws.open_workspace(root, member['workspace_sha256'])
    requests = [{'case_id': row['case_id'],
                 'request_sha256_by_arm': row['request_sha256_by_arm']}
                for row in artifacts['plan']['cases']]
    return {**{k: member[k] for k in CONFIG_KEYS},
            'request_inventory_sha256': ab.digest(requests)}


def _metric(row, arm, metric):
    return row['arms'][arm][metric]


def _paired_change(old_rows, new_rows, arm, metric):
    """Finite paired change bounds, without treating unknowns as successes."""
    require([r['case_id'] for r in old_rows] == [r['case_id'] for r in new_rows]
            and bool(old_rows), 'Fixed-panel case population changed')
    low = high = 0
    counts = {'increased': 0, 'decreased': 0, 'unchanged': 0, 'unknown': 0}
    for a, b in zip(old_rows, new_rows):
        x, y = _metric(a, arm, metric), _metric(b, arm, metric)
        lo, hi = gate.interval(x)
        l2, h2 = gate.interval(y)
        low += l2 - hi
        high += h2 - lo
        if x is None or y is None:
            counts['unknown'] += 1
        else:
            counts['increased' if y > x else 'decreased' if y < x else 'unchanged'] += 1
    n = len(old_rows)
    return (Fraction(low, n), Fraction(high, n)), counts


def _uplift_change(old_rows, new_rows, primary):
    """Change in within-window candidate-minus-control stable success."""
    a, _ = gate.paired_bounds(old_rows, 'stable_success', primary)
    b, _ = gate.paired_bounds(new_rows, 'stable_success', primary)
    return b[0] - a[1], b[1] - a[0]


def _cost_change(old, new, primary):
    a = gate.parse(old['holdout_cost_per_qualified_success_minor'][primary])
    b = gate.parse(new['holdout_cost_per_qualified_success_minor'][primary])
    require(all(v is None or v >= 0 for v in (a, b)), 'Unexpected negative declared cost')
    relative = None if a is None or b is None or a == 0 else (b - a) / a
    return {'baseline_cost_minor': gate.rational(a), 'current_cost_minor': gate.rational(b),
            'relative_increase': gate.rational(relative)}, relative


def _quality_compare(a, b, primary, policy, *, critical=False):
    success, success_counts = _paired_change(a, b, primary, 'stable_success')
    wrong, wrong_counts = _paired_change(a, b, primary, 'any_wrong')
    uplift = _uplift_change(a, b, primary)
    limit = lambda key: Fraction(policy[key], 10000)
    gates = {
        'primary_success_loss': gate.threshold(success, -limit(METRICS[0]), True),
        'primary_wrong_increase': gate.threshold(wrong, Fraction(0) if critical else limit(METRICS[1]), False),
        'paired_uplift_loss': gate.threshold(uplift, -limit(METRICS[2]), True),
    }
    return {
        'primary_stable_success_change': {**gate.describe(success), 'case_changes': success_counts},
        'primary_any_wrong_change': {**gate.describe(wrong), 'case_changes': wrong_counts},
        'stable_success_uplift_change': gate.describe(uplift),
        'gates': gates,
    }


def _compare(previous, current, primary, policy):
    a, b = previous['holdout_case_metrics'], current['holdout_case_metrics']
    result = _quality_compare(a, b, primary, policy)
    cost, relative = _cost_change(previous, current, primary)
    result['declared_cost_change'] = cost
    result['gates']['relative_cost_increase'] = (
        'unresolved' if relative is None else
        'met' if relative <= Fraction(policy[METRICS[3]], 10000) else 'not_met')
    return result


def _stratum_inventory(window):
    """Reuse the exact frozen strata, including declared empty groups."""
    member = window['frozen_suite']['members'][0]
    _, artifacts, _ = ws.open_workspace(window['roots'][member['member_id']],
                                        member['workspace_sha256'])
    if 'strata' not in artifacts:
        return None
    return strata.group_inventory(artifacts['strata']['specification'])


def _stratified_compare(previous, current, primary, policy, groups):
    if groups is None:
        return None
    result = []
    a = {r['case_id']: r for r in previous['holdout_case_metrics']}
    b = {r['case_id']: r for r in current['holdout_case_metrics']}
    require(set(a) == set(b), 'Monitoring stratum population changed')
    for kind, identity, ids in groups:
        require(len(set(ids)) == len(ids) and all(cid in a for cid in ids),
                'Unknown or duplicate monitoring stratum case')
        if not ids:
            comparison = {'primary_stable_success_change': None, 'primary_any_wrong_change': None,
                          'stable_success_uplift_change': None,
                          'gates': dict.fromkeys(('primary_success_loss', 'primary_wrong_increase',
                                                  'paired_uplift_loss'), 'unresolved')}
        else:
            comparison = _quality_compare([a[cid] for cid in ids], [b[cid] for cid in ids],
                                          primary, policy, critical=kind == 'critical')
        result.append({'kind': kind, 'identity': identity, 'case_count': len(ids), **comparison})
    return result


def _status(original, gates, duplicate):
    if original == 'criteria_not_met' or 'not_met' in gates:
        return 'regression_or_original_criteria_failure'
    if original == 'additional_evidence_required' or 'unresolved' in gates or duplicate:
        return 'additional_evidence_required'
    require(original == 'declared_criteria_met_review_required' and all(v == 'met' for v in gates),
            'Unexpected original decision or monitoring gate')
    return 'independent_monitoring_review_required'


def _projection(plan, found, reports, configurations, groups, as_of):
    policy = plan['specification']
    schedule = policy['windows']
    baseline_id = schedule[0]['window_id']
    primary = plan['fixed_panel_basis']['primary_arm']
    base_report = reports[baseline_id]
    base_configs = configurations[baseline_id]
    previous_id = None
    seen_inventories = {}
    rows = []
    now = handoff._date(as_of)
    for planned in schedule:
        wid = planned['window_id']
        opens, due = handoff._date(planned['opens_on']), handoff._date(planned['due_on'])
        if wid not in found:
            status = 'not_open' if now < opens else 'overdue_missing' if now > due else 'open_missing'
            rows.append({**planned, 'window_state': status, 'review': None,
                         'monitoring_disposition': ('additional_evidence_required'
                                                    if status == 'overdue_missing' else None)})
            continue
        report, window = reports[wid], found[wid]
        late = handoff._date(window['declared_review_date']) > due
        members = []
        for m, original in zip(plan['fixed_panel_basis']['roster'], report['members']):
            mid = m['member_id']
            require(mid == original['member_id'], 'Provider member order changed')
            current_cfg = configurations[wid][mid]
            changed = [key for key in current_cfg if not ws.same_json(current_cfg[key], base_configs[mid][key])]
            # Exact reuse is a review warning even if a deterministic client could
            # produce identical evidence twice. It is not proof of fraud.
            inv = original['retained_inventory_sha256']
            prior = seen_inventories.get((mid, inv))
            seen_inventories.setdefault((mid, inv), wid)
            baseline_cmp = previous_cmp = baseline_groups = previous_groups = None
            gates = {}
            if wid != baseline_id:
                base_member = next(x for x in base_report['members'] if x['member_id'] == mid)
                previous = next(x for x in reports[previous_id]['members'] if x['member_id'] == mid)
                baseline_cmp = _compare(base_member, original, primary, policy)
                previous_cmp = _compare(previous, original, primary, policy)
                baseline_groups = _stratified_compare(base_member, original, primary, policy, groups)
                previous_groups = _stratified_compare(previous, original, primary, policy, groups)
                gates = {**{'baseline_' + k: v for k, v in baseline_cmp['gates'].items()},
                         **{'previous_' + k: v for k, v in previous_cmp['gates'].items()}}
                if policy['require_unchanged_configuration']:
                    gates['configuration_unchanged'] = 'not_met' if changed else 'met'
            group_gates = [v for group in (baseline_groups or []) + (previous_groups or [])
                           for v in group['gates'].values()]
            disposition = _status(original['decision'], list(gates.values()) + group_gates, prior is not None)
            members.append({
                'member_id': mid, 'provider': original['provider'],
                'original_member_decision': original['decision'],
                'workspace_review_sha256': original['workspace_review_sha256'],
                'joint_review_sha256': original['joint_review_sha256'],
                'retained_inventory_sha256': inv,
                'configuration_changes_vs_baseline': changed,
                'configuration_sha256': ab.digest(current_cfg),
                'exact_inventory_matches_prior_window': prior,
                'baseline_comparison': baseline_cmp,
                'previous_recorded_comparison': previous_cmp,
                'baseline_stratum_comparisons': baseline_groups,
                'previous_recorded_stratum_comparisons': previous_groups,
                'monitoring_gates': gates, 'monitoring_disposition': disposition,
            })
        dispositions = [m['monitoring_disposition'] for m in members]
        status = ('regression_or_original_criteria_failure'
                  if 'regression_or_original_criteria_failure' in dispositions else
                  'additional_evidence_required' if 'additional_evidence_required' in dispositions
                  else 'independent_monitoring_review_required')
        rows.append({
            **planned, 'window_state': 'reviewed_late' if late else 'reviewed',
            'review': {'suite_sha256': window['suite_sha256'],
                       'suite_review_sha256': report['suite_review_sha256'],
                       'declared_review_date': window['declared_review_date'],
                       'original_suite_decision': report['decision'],
                       'previous_recorded_window_id': previous_id, 'members': members},
            'monitoring_disposition': status,
        })
        previous_id = wid
    # Retain historical failures even when newer windows look favorable.
    dispositions = [r['monitoring_disposition'] for r in rows]
    overall = ('regression_or_original_criteria_failure'
               if 'regression_or_original_criteria_failure' in dispositions else
               'additional_evidence_required' if 'additional_evidence_required' in dispositions
               else 'independent_monitoring_review_required')
    return rows, overall


def review(baseline, baseline_pin, plan, plan_pin, windows, as_of, *,
           options=None, reconcile=None, confirmed=False):
    require(confirmed is True, 'Explicit local fixed-panel monitoring review required')
    found = _validate_windows(baseline, plan, windows, as_of)
    first = found[plan['specification']['windows'][0]['window_id']]
    verify(first['roots'], baseline, baseline_pin, plan, plan_pin,
           source_inputs=_source_inputs(baseline, first['source_data']), options=options)
    reports, configs, source_inventories = {}, {}, {}
    for wid, window in found.items():
        source_inventories[wid] = _source_inventory(window)
        reports[wid] = _review_window(window, options=options, reconcile=reconcile)
        configs[wid] = {m['member_id']: _configuration(window, m)
                        for m in window['frozen_suite']['members']}
    groups = _stratum_inventory(first)
    rows, overall = _projection(plan, found, reports, configs, groups, as_of)
    # Check the immutable plans and inventories again before emitting.
    _validate_windows(baseline, plan, windows, as_of)
    for wid, window in found.items():
        frozen = window['frozen_suite']
        suite.verify(window['roots'], frozen, window['suite_sha256'],
                     source_inputs=_source_inputs(frozen, window['source_data']), options=options)
        require(_stratum_inventory(window) == groups, 'Monitoring strata changed')
        require(_source_inventory(window) == source_inventories[wid],
                'Monitoring source document inventory changed')
        for m, original in zip(frozen['members'], reports[wid]['members']):
            require(ws.status(window['roots'][m['member_id']], m['workspace_sha256'])
                    ['external_inventory_sha256'] == original['retained_inventory_sha256']
                    and _configuration(window, m) == configs[wid][m['member_id']],
                    'Monitoring window attempt inventory or configuration changed')
    verify(first['roots'], baseline, baseline_pin, plan, plan_pin,
           source_inputs=_source_inputs(baseline, first['source_data']), options=options)
    body = {
        'format': FORMAT, 'monitor_sha256': plan_pin, 'baseline_suite_sha256': baseline_pin,
        'declared_as_of_date': as_of, 'planned_window_count': len(rows),
        'recorded_window_count': len(reports),
        'preregistered_stratum_count': None if groups is None else len(groups),
        'subgroup_costs_inferred': False,
        'unique_holdout_cases': len(plan['fixed_panel_basis']['holdout_case_ids']),
        'windows': rows, 'monitoring_disposition': overall,
        'calendar_dates_attested': False, 'production_monitoring_performed': False,
        'independent_runs_verified': False, 'provider_identity_verified': False,
        'causal_drift_attribution_verified': False, 'population_inference_performed': False,
        'business_outcomes_verified': False, 'billing_verified': False,
        'execution_authorized': False,
        'interpretation': 'Finite fixed-panel regression review of declared, retained windows. '
                          'Missing and duplicate inventory warnings remain visible. No live production '
                          'observation, independently attested runs, causal drift attribution or deployment grant.',
    }
    result = {**body, 'monitor_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _load_index(index):
    gate.exact(index, ('format', 'windows'), 'monitor local index')
    require(index['format'] == INDEX and isinstance(index['windows'], list)
            and 1 <= len(index['windows']) <= MAX_WINDOWS, 'Invalid monitoring index')
    windows, protected = [], []
    for row in index['windows']:
        gate.exact(row, ('window_id', 'suite_file', 'members_directory', 'suite_sha256',
                         'suite_review_sha256', 'declared_review_date'), 'monitor window locator')
        paths = [Path(row[k]) for k in ('suite_file', 'members_directory')]
        require(all(p.is_absolute() and not p.is_symlink() for p in paths),
                'Use explicit absolute local artifact paths')
        suite_file, members_dir = paths
        protected.extend(paths)
        frozen = collector.decode(assembly._private_file(suite_file))
        roots, inputs, data = suite._load_members(frozen['specification'], members_dir, reviewing=True)
        windows.append({
            'window_id': row['window_id'], 'frozen_suite': frozen, 'roots': roots, 'inputs': inputs,
            'source_data': data, **{k: row[k] for k in ('suite_sha256', 'suite_review_sha256',
                                                        'declared_review_date')},
        })
    return windows, protected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = sub.add_parser(name)
        p.add_argument('--baseline-suite', type=Path, required=True)
        p.add_argument('--baseline-suite-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--members', type=Path, required=True)
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--monitor', type=Path, required=True)
            p.add_argument('--monitor-sha256', required=True)
            p.add_argument('--index', type=Path, required=True)
            p.add_argument('--as-of', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        baseline = ws.load_json(a.baseline_suite)
        protected = [a.baseline_suite]
        if a.command == 'freeze':
            roots, _, data = suite._load_members(baseline['specification'], a.members)
            options, _ = source._local_checkers() if data is not None else (None, None)
            result = freeze(roots, baseline, a.baseline_suite_sha256, ws.load_json(a.specification),
                            source_inputs=data, options=options, confirmed=True)
            pin = result['monitor_sha256']
            protected.extend((a.members, a.specification))
        else:
            plan = ws.load_json(a.monitor)
            windows, paths = _load_index(collector.decode(assembly._private_file(a.index)))
            options, reconcile = source._local_checkers() if baseline['specification']['evidence_scope'] == 'joint_required' else (None, None)
            result = review(baseline, a.baseline_suite_sha256, plan, a.monitor_sha256, windows, a.as_of,
                            options=options, reconcile=reconcile, confirmed=True)
            pin = result['monitor_review_sha256']
            protected.extend([a.monitor, a.index, *paths])
        if a.output:
            output.disjoint_outputs([a.output], protected)
            require(not a.output.exists() and not a.output.is_symlink(), 'Use new exclusive private output')
            ws.private_dir(a.output.parent)
            collector.save(a.output, ws.json_bytes(result))
        else:
            output.disjoint_outputs([a.verify_report], protected)
            require(assembly._private_file(a.verify_report) == ws.json_bytes(result),
                    'Saved monitor report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Monitoring review refused; inspect exact fixed-panel plans, retained windows and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
