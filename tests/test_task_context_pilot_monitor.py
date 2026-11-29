"""Fixed-panel monitoring retains calendar gaps, configurations and original gates."""
import shutil
from fractions import Fraction

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_external_capture as capture
from evals import task_context_pilot_gate as gate
from evals import task_context_pilot_monitor as monitor
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_provider_suite import (
    make_workspace, prepare_inputs, spec_for, joint_setup,
)


def save(path, value):
    collector.save(path, collector.encode(value))


def build_window(parent, wid, day, *, mutate=None, failed=(), missing=(), duplicate=False):
    parent.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(parent / mid, mid, mutate)
        shutil.move(str(parent / mid / 'inputs'), str(parent.parent / (parent.name + '-' + mid + '-inputs')))
    frozen = suite.freeze(roots, spec_for(roots, pins), confirmed=True)
    inputs = {}
    for mid, root in roots.items():
        pin = pins[mid]
        if mid not in missing:
            manifest, artifacts, raw_inputs = ws.open_workspace(root, pin)
            plan, profile = artifacts['plan'], artifacts['profile']
            base = (plan, manifest['plan_sha256'], profile, manifest['profile_sha256'], root / 'runs')
            for slot in plan['slots']:
                status = 'failed' if mid in failed else 'completed'
                answer = None if status == 'failed' else (
                    ('Exact synthetic answer for ' + ('same' if duplicate else wid)).encode())
                capture.record(*base, slot['slot_id'], raw_inputs[slot['case_id']][slot['arm'] + '.request'],
                               status, answer, elapsed_ms=100, confirmed=True)
        inputs[mid] = prepare_inputs(root, pin, incomplete=True)
        save(root.parent / 'review.json', inputs[mid])
    original = suite.review(roots, frozen, frozen['suite_sha256'], inputs, confirmed=True)
    return {
        'window_id': wid, 'frozen_suite': frozen, 'suite_sha256': frozen['suite_sha256'],
        'roots': roots, 'inputs': inputs, 'source_data': None,
        'suite_review_sha256': original['suite_review_sha256'], 'declared_review_date': day,
    }


def policy(frozen, *, strict=True):
    return {'format': monitor.SPEC, 'baseline_suite_sha256': frozen['suite_sha256'],
            'declared_freeze_date': '2026-09-01', 'require_unchanged_configuration': strict,
            'maximum_primary_success_loss_bps': 0, 'maximum_primary_wrong_increase_bps': 0,
            'maximum_uplift_loss_bps': 0, 'maximum_relative_cost_increase_bps': 1000,
            'windows': [{'window_id': 'baseline', 'opens_on': '2026-10-01', 'due_on': '2026-10-07'},
                        {'window_id': 'second', 'opens_on': '2026-10-08', 'due_on': '2026-10-14'},
                        {'window_id': 'third', 'opens_on': '2026-10-15', 'due_on': '2026-10-21'}]}


def freeze(first, *, strict=True):
    frozen = first['frozen_suite']
    return monitor.freeze(first['roots'], frozen, first['suite_sha256'],
                          policy(frozen, strict=strict), confirmed=True)


def evaluate(first, plan, windows, day='2026-10-14', **kwargs):
    return monitor.review(first['frozen_suite'], first['suite_sha256'], plan,
                          plan['monitor_sha256'], windows, day, confirmed=True, **kwargs)


@pytest.fixture
def baseline(tmp_path):
    return build_window(tmp_path / 'first', 'baseline', '2026-10-07')


def test_missing_windows_remain_visible_without_future_failure(baseline):
    plan = freeze(baseline)
    r = evaluate(baseline, plan, [baseline], '2026-10-10')
    assert [w['window_state'] for w in r['windows']] == ['reviewed', 'open_missing', 'not_open']
    assert r['monitoring_disposition'] == 'independent_monitoring_review_required'
    r = evaluate(baseline, plan, [baseline], '2026-10-15')
    assert [w['window_state'] for w in r['windows']] == ['reviewed', 'overdue_missing', 'open_missing']
    assert r['monitoring_disposition'] == 'additional_evidence_required'
    assert r['recorded_window_count'] == 1 and r['unique_holdout_cases'] == 2
    assert not r['production_monitoring_performed'] and not r['execution_authorized']


def test_same_fixed_panel_new_inventory_and_no_regression(baseline, tmp_path):
    second = build_window(tmp_path / 'later', 'second', '2026-10-14')
    assert second['suite_sha256'] == baseline['suite_sha256']
    plan = freeze(baseline)
    r = evaluate(baseline, plan, [second, baseline])
    assert r['monitoring_disposition'] == 'independent_monitoring_review_required'
    assert r['recorded_window_count'] == 2 and r['unique_holdout_cases'] == 2
    assert r['preregistered_stratum_count'] > 0
    assert r['subgroup_costs_inferred'] is False
    w = r['windows'][1]['review']
    assert w['previous_recorded_window_id'] == 'baseline'
    for m in w['members']:
        assert m['exact_inventory_matches_prior_window'] is None
        assert m['configuration_changes_vs_baseline'] == []
        assert all(v == 'met' for v in m['monitoring_gates'].values())
        assert len(m['baseline_stratum_comparisons']) == r['preregistered_stratum_count']
        assert all(v == 'met' for g in m['baseline_stratum_comparisons'] for v in g['gates'].values())
        assert all('declared_cost_change' not in g for g in m['baseline_stratum_comparisons'])
        delta = m['baseline_comparison']['primary_stable_success_change']
        assert gate.parse(delta['lower']) == gate.parse(delta['upper']) == 0
    assert not r['independent_runs_verified']
    assert r['monitor_review_sha256'] == ab.digest({
        k: v for k, v in r.items() if k != 'monitor_review_sha256'})
    assert evaluate(baseline, plan, [baseline, second]) == r


def test_duplicate_inventory_requires_review_not_fraud_claim(tmp_path):
    first = build_window(tmp_path / 'first', 'baseline', '2026-10-07', duplicate=True)
    second = build_window(tmp_path / 'later', 'second', '2026-10-14', duplicate=True)
    r = evaluate(first, freeze(first), [first, second])
    assert r['monitoring_disposition'] == 'additional_evidence_required'
    assert all(m['exact_inventory_matches_prior_window'] == 'baseline'
               for m in r['windows'][1]['review']['members'])
    assert not r['independent_runs_verified']


@pytest.mark.parametrize('strict', [True, False])
def test_configuration_change_explicit_even_with_favorable_results(baseline, tmp_path, strict):
    def mutate(spec):
        spec['settings']['temperature'] = 1
        spec['model_id'] += '-new'
    second = build_window(tmp_path / 'later', 'second', '2026-10-14', mutate=mutate)
    r = evaluate(baseline, freeze(baseline, strict=strict), [baseline, second])
    for m in r['windows'][1]['review']['members']:
        assert set(m['configuration_changes_vs_baseline']) == {'model_id', 'settings_sha256'}
        assert m['monitoring_gates'].get('configuration_unchanged') == ('not_met' if strict else None)
    assert r['monitoring_disposition'] == (
        'regression_or_original_criteria_failure' if strict else 'independent_monitoring_review_required')


def test_known_regression_and_late_recorded_window_not_hidden_by_recovery(baseline, tmp_path):
    second = build_window(tmp_path / 'later', 'second', '2026-10-15', failed=('provider_b',))
    third = build_window(tmp_path / 'last', 'third', '2026-10-21')
    r = evaluate(baseline, freeze(baseline), [baseline, second, third], '2026-10-21')
    assert r['windows'][1]['window_state'] == 'reviewed_late'
    m = r['windows'][1]['review']['members'][1]
    assert m['original_member_decision'] == 'criteria_not_met'
    assert m['monitoring_gates']['baseline_primary_success_loss'] == 'not_met'
    assert gate.parse(m['baseline_comparison']['primary_stable_success_change']['upper']) == -1
    assert r['windows'][2]['review']['previous_recorded_window_id'] == 'second'
    assert r['monitoring_disposition'] == 'regression_or_original_criteria_failure'


def test_unknown_regression_bounds_and_no_success_cost(baseline, tmp_path):
    second = build_window(tmp_path / 'later', 'second', '2026-10-14', missing=('provider_b',))
    r = evaluate(baseline, freeze(baseline), [baseline, second])
    m = r['windows'][1]['review']['members'][1]
    assert m['original_member_decision'] == 'additional_evidence_required'
    bounds = m['baseline_comparison']['primary_stable_success_change']
    assert gate.parse(bounds['lower']) == -1 and gate.parse(bounds['upper']) == 0
    assert m['monitoring_gates']['baseline_primary_success_loss'] == 'unresolved'
    assert m['baseline_comparison']['declared_cost_change']['relative_increase'] is None
    assert r['monitoring_disposition'] == 'additional_evidence_required'


@pytest.mark.parametrize('bad', ['dates', 'duplicate-id', 'wrong-baseline', 'bool-limit',
                                 'negative', 'bad-strict', 'overlap', 'one-window'])
def test_frozen_policy_refuses_bad_schedule_and_thresholds(baseline, bad):
    spec = policy(baseline['frozen_suite'])
    if bad == 'dates':
        spec['windows'][0]['due_on'] = '2026-10-00'
    elif bad == 'duplicate-id':
        spec['windows'][1]['window_id'] = 'BASELINE'
    elif bad == 'wrong-baseline':
        spec['baseline_suite_sha256'] = '0'*64
    elif bad == 'bool-limit':
        spec['maximum_primary_success_loss_bps'] = False
    elif bad == 'negative':
        spec['maximum_relative_cost_increase_bps'] = -1
    elif bad == 'bad-strict':
        spec['require_unchanged_configuration'] = 1
    elif bad == 'overlap':
        spec['windows'][1]['opens_on'] = '2026-10-07'
    else:
        spec['windows'] = spec['windows'][:1]
    with pytest.raises(ValueError):
        monitor.freeze(baseline['roots'], baseline['frozen_suite'], baseline['suite_sha256'],
                       spec, confirmed=True)


def test_wrong_population_refused_even_when_new_suite_is_valid(baseline, tmp_path):
    def mutate(spec):
        spec['cases'][0]['rubric'] += ' New.'
    second = build_window(tmp_path / 'later', 'second', '2026-10-14', mutate=mutate)
    with pytest.raises(ValueError, match='changed the fixed case'):
        evaluate(baseline, freeze(baseline), [baseline, second])


@pytest.mark.parametrize('bad', ['wrong-result', 'wrong-plan', 'early', 'future',
                                 'unknown-window', 'duplicate-window', 'shared-roots', 'no-baseline'])
def test_exact_window_identity_custody_and_dates_required(baseline, tmp_path, bad):
    second = build_window(tmp_path / 'later', 'second', '2026-10-14')
    plan = freeze(baseline)
    windows = [baseline, second]
    if bad == 'wrong-result':
        second['suite_review_sha256'] = '0'*64
    elif bad == 'wrong-plan':
        plan['execution_authorized'] = 0
    elif bad == 'early':
        second['declared_review_date'] = '2026-10-07'
    elif bad == 'future':
        second['declared_review_date'] = '2026-10-15'
    elif bad == 'unknown-window':
        second['window_id'] = 'unknown'
    elif bad == 'duplicate-window':
        second['window_id'] = 'baseline'
    elif bad == 'shared-roots':
        second['roots'] = baseline['roots']
    else:
        windows = [second]
    with pytest.raises(ValueError):
        evaluate(baseline, plan, windows)


def test_exact_declared_cost_increase_gate(baseline, tmp_path):
    second = build_window(tmp_path / 'later', 'second', '2026-10-14')
    # Increase primary per-attempt model cost by 10% while staying within
    # original absolute/relative thresholds using smaller baseline costs.
    for window, factor in ((baseline, 1), (second, 2)):
        for mid, data in window['inputs'].items():
            plan = ws.open_workspace(window['roots'][mid],
                                     next(m['workspace_sha256'] for m in window['frozen_suite']['members']
                                          if m['member_id'] == mid))[1]['plan']
            slots = {s['slot_id']: s for s in plan['slots']}
            for row in data['costs']['slot_costs']:
                if slots[row['slot_id']]['arm'] == 'augmented':
                    row['model']['minor_units'] = 30 * factor
            data['costs_sha256'] = ab.digest(data['costs'])
        r = suite.review(window['roots'], window['frozen_suite'], window['suite_sha256'],
                         window['inputs'], confirmed=True)
        window['suite_review_sha256'] = r['suite_review_sha256']
    result = evaluate(baseline, freeze(baseline), [baseline, second])
    assert all(m['original_member_decision'] == 'declared_criteria_met_review_required'
               for m in result['windows'][1]['review']['members'])
    for member in result['windows'][1]['review']['members']:
        assert gate.parse(member['baseline_comparison']['declared_cost_change']['relative_increase']) == 1
        assert member['monitoring_gates']['baseline_relative_cost_increase'] == 'not_met'
    assert result['monitoring_disposition'] == 'regression_or_original_criteria_failure'


def test_pair_bounds_are_sharp_for_unknown_binary_cases():
    def row(cid, control, candidate):
        return {'case_id': cid, 'arms': {'control': {'stable_success': control},
                                         'augmented': {'stable_success': candidate}}}
    old = [row('a', True, None), row('b', True, True)]
    new = [row('a', None, False), row('b', True, True)]
    bounds, counts = monitor._paired_change(old, new, 'augmented', 'stable_success')
    assert bounds == (Fraction(-1, 2), Fraction(0))
    assert counts == {'increased': 0, 'decreased': 0, 'unchanged': 1, 'unknown': 1}
    assert monitor._uplift_change(old, new, 'augmented') == (Fraction(-1, 2), Fraction(1, 2))


def test_cli_index_and_exact_review_reproduction(baseline, tmp_path, capsys):
    second = build_window(tmp_path / 'later', 'second', '2026-10-14')
    plan = freeze(baseline)
    plan_path = tmp_path / 'monitor.json'
    save(plan_path, plan)
    index = {'format': monitor.INDEX, 'windows': []}
    paths = {}
    for w in (baseline, second):
        path = tmp_path / (w['window_id'] + '-suite.json')
        paths[w['window_id']] = path
        save(path, w['frozen_suite'])
        parent = next(iter(w['roots'].values())).parent.parent
        index['windows'].append({
            'window_id': w['window_id'], 'suite_file': str(path), 'members_directory': str(parent),
            **{k: w[k] for k in ('suite_sha256', 'suite_review_sha256', 'declared_review_date')},
        })
    ip = tmp_path / 'index.json'
    save(ip, index)
    common = ['review', '--baseline-suite', str(paths['baseline']),
              '--baseline-suite-sha256', baseline['suite_sha256'],
              '--monitor', str(plan_path), '--monitor-sha256', plan['monitor_sha256'],
              '--index', str(ip), '--as-of', '2026-10-14', '--confirm-local']
    out = tmp_path / 'report.json'
    assert monitor.main([*common, '--output', str(out)]) == 0
    digest = capsys.readouterr().out.strip()
    assert ws.load_json(out)['monitor_review_sha256'] == digest
    assert monitor.main([*common, '--verify-report', str(out)]) == 0
    assert capsys.readouterr().out.strip() == digest


def test_subgroup_regression_is_not_averaged_away():
    def row(cid, success, wrong):
        return {'case_id': cid, 'arms': {'control': {'stable_success': True, 'any_wrong': False},
                                         'augmented': {'stable_success': success, 'any_wrong': wrong}}}
    old = {'holdout_case_metrics': [row('a', True, False), row('b', True, False)]}
    new = {'holdout_case_metrics': [row('a', False, True), row('b', True, False)]}
    limits = {'maximum_primary_success_loss_bps': 5000,
              'maximum_primary_wrong_increase_bps': 10000, 'maximum_uplift_loss_bps': 5000}
    pooled = monitor._quality_compare(old['holdout_case_metrics'], new['holdout_case_metrics'],
                                      'augmented', limits)
    assert all(v == 'met' for v in pooled['gates'].values())
    groups = [('department', {'department': 'ops'}, ['a']),
              ('critical', {'critical': True}, ['a']),
              ('family', {'family': 'empty'}, [])]
    actual = monitor._stratified_compare(old, new, 'augmented', limits, groups)
    assert actual[0]['gates']['primary_success_loss'] == 'not_met'
    assert actual[0]['gates']['primary_wrong_increase'] == 'met'
    assert actual[1]['gates']['primary_wrong_increase'] == 'not_met'
    assert actual[2]['case_count'] == 0
    assert set(actual[2]['gates'].values()) == {'unresolved'}
    assert actual[2]['primary_stable_success_change'] is None
    assert monitor._stratified_compare(old, new, 'augmented', limits, None) is None


def test_pooled_only_suite_does_not_invent_strata(tmp_path):
    def mutate(spec):
        spec['strata'] = None
    first = build_window(tmp_path / 'first', 'baseline', '2026-10-07', mutate=mutate)
    second = build_window(tmp_path / 'later', 'second', '2026-10-14', mutate=mutate)
    result = evaluate(first, freeze(first), [first, second])
    assert result['preregistered_stratum_count'] is None
    assert all(m['baseline_stratum_comparisons'] is None for m in result['windows'][1]['review']['members'])
    assert result['monitoring_disposition'] == 'independent_monitoring_review_required'


def test_calendar_gap_preserved_between_recorded_windows(baseline, tmp_path):
    third = build_window(tmp_path / 'last', 'third', '2026-10-21')
    result = evaluate(baseline, freeze(baseline), [baseline, third], '2026-10-21')
    assert result['windows'][1]['window_state'] == 'overdue_missing'
    assert result['windows'][2]['review']['previous_recorded_window_id'] == 'baseline'
    assert result['monitoring_disposition'] == 'additional_evidence_required'


def _as_joint(window, tmp_path, resource_offset):
    tmp_path.mkdir(mode=0o700)
    roots = window['roots']
    pins = {m['member_id']: m['workspace_sha256'] for m in window['frozen_suite']['members']}
    spec = spec_for(roots, pins)
    checks, data, frozen_source = joint_setup((roots, pins, spec), tmp_path,
                                              resource_offset=resource_offset)
    frozen = suite.freeze(roots, spec, source_inputs=frozen_source, options=checks.options,
                          confirmed=True)
    report = suite.review(roots, frozen, frozen['suite_sha256'], window['inputs'],
                          source_data=data, options=checks.options, reconcile=checks.reconcile,
                          confirmed=True)
    window.update(frozen_suite=frozen, suite_sha256=frozen['suite_sha256'],
                  source_data=data, suite_review_sha256=report['suite_review_sha256'])
    return checks, frozen_source


def test_joint_monitor_recomputes_retained_source_checks(baseline, tmp_path):
    second = build_window(tmp_path / 'later', 'second', '2026-10-14')
    checks, base_source = _as_joint(baseline, tmp_path / 'joint-first', 0)
    other, _ = _as_joint(second, tmp_path / 'joint-second', 1000)
    checks.documents.update(other.documents)
    frozen = baseline['frozen_suite']
    plan = monitor.freeze(baseline['roots'], frozen, baseline['suite_sha256'], policy(frozen),
                          source_inputs=base_source, options=checks.options, confirmed=True)
    kwargs = {'options': checks.options, 'reconcile': checks.reconcile}
    result = evaluate(baseline, plan, [baseline, second], **kwargs)
    assert result['monitoring_disposition'] == 'independent_monitoring_review_required'
    assert all(ab.pin(m['joint_review_sha256']) for m in result['windows'][1]['review']['members'])
    # An omitted original source document changes the recomputed original
    # suite result, even if output-only and monitoring metrics remain stable.
    data = second['source_data']['provider_b']
    row = data['assignments']['assignments'][0]
    (data['documents_dir'] / (row['document_sha256'] + '.json')).unlink()
    row['document_sha256'] = None
    data['assignments_sha256'] = ab.digest(data['assignments'])
    with pytest.raises(ValueError, match='does not reproduce'):
        evaluate(baseline, plan, [baseline, second], **kwargs)
    report = suite.review(second['roots'], second['frozen_suite'], second['suite_sha256'],
                          second['inputs'], source_data=second['source_data'], confirmed=True, **kwargs)
    second['suite_review_sha256'] = report['suite_review_sha256']
    result = evaluate(baseline, plan, [baseline, second], **kwargs)
    assert result['windows'][1]['review']['original_suite_decision'] == 'additional_evidence_required'
    assert result['monitoring_disposition'] == 'additional_evidence_required'


def test_joint_monitor_refuses_reused_source_targets_across_windows(baseline, tmp_path):
    second = build_window(tmp_path / 'later', 'second', '2026-10-14')
    checks, base_source = _as_joint(baseline, tmp_path / 'joint-first', 0)
    _as_joint(second, tmp_path / 'joint-second', 0)
    frozen = baseline['frozen_suite']
    plan = monitor.freeze(baseline['roots'], frozen, baseline['suite_sha256'], policy(frozen),
                          source_inputs=base_source, options=checks.options, confirmed=True)
    with pytest.raises(ValueError, match='Source target reused'):
        evaluate(baseline, plan, [baseline, second], options=checks.options, reconcile=checks.reconcile)
