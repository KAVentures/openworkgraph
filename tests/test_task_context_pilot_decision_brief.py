"""Minimized brief reproduces original suite without exposing case or reviewer IDs."""
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_decision_brief as brief
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_provider_suite import (
    study, all_inputs, make_workspace, spec_for, joint_setup,
)


def prepare(study, *, minimum=2, failed=(), incomplete=(), mode='single',
            source_data=None, source_inputs=None, options=None, reconcile=None):
    roots, _, spec = study
    spec['review_mode'] = mode
    frozen = suite.freeze(roots, spec, source_inputs=source_inputs, options=options, confirmed=True)
    inputs = all_inputs(study, mode, failed=failed, incomplete=incomplete)
    kwargs = {'source_data': source_data, 'options': options, 'reconcile': reconcile}
    original = suite.review(roots, frozen, frozen['suite_sha256'], inputs, confirmed=True, **kwargs)
    policy = brief.specification(frozen['suite_sha256'], original['suite_review_sha256'], minimum)
    return (roots, frozen, frozen['suite_sha256'], inputs, original['suite_review_sha256'],
            policy, ab.digest(policy)), original, kwargs


def evaluate(args, **kwargs):
    return brief.build(*args, confirmed=True, **kwargs)


@pytest.mark.parametrize('mode', ['single', 'dual'])
def test_exact_original_decision_and_numeric_aggregate(study, mode):
    args, original, opts = prepare(study, mode=mode)
    result = evaluate(args, **opts)
    assert result['original_suite_decision'] == original['decision']
    assert result['suite_review_sha256'] == original['suite_review_sha256']
    assert result['provider_count'] == 2 and result['unique_holdout_cases'] == 2
    assert result['review_mode'] == mode
    assert result['member_decision_counts']['declared_criteria_met_review_required'] == 2
    assert [r['member_label'] for r in result['members']] == ['member_01', 'member_02']
    for projected, raw in zip(result['members'], original['members']):
        assert projected['decision'] == raw['decision']
        assert projected['numeric_detail_suppressed'] is False
        for arm in ab.ARMS:
            m = projected['output_quality_and_safety']['arms'][arm]['stable_success']
            assert m['known_true'] == 2 and m['known_false'] == m['unknown'] == 0
            assert projected['declared_cost_per_qualified_success_minor'][arm] == (
                raw['holdout_cost_per_qualified_success_minor'][arm])
        assert projected['implementation_effort_gate'] == raw['effort_gate']
    def strings(value):
        if isinstance(value, dict):
            yield from value.keys()
            for item in value.values():
                yield from strings(item)
        elif isinstance(value, list):
            for item in value:
                yield from strings(item)
        elif isinstance(value, str):
            yield value
    # Schema labels such as range_across_provider_bounds contain the
    # substring provider_b, but do not disclose the provider ID.
    exposed = set(strings(result))
    for secret in ('provider_a', 'provider_b', 'invoice1', 'claim2', 'dev1',
                   'reviewer_one', 'review_id', 'slot_id'):
        assert secret not in exposed
    assert all('private-source-' not in value for value in exposed)
    assert not result['anonymization_verified'] and not result['execution_authorized']
    assert not result['causal_roi_verified'] and not result['billing_verified']
    assert evaluate(args, **opts) == result
    assert result['decision_brief_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'decision_brief_sha256'})
    rendered = brief.render_markdown(result).decode()
    assert 'member_01' in rendered and 'Original suite decision:' in rendered
    assert 'finite-panel bounds' in rendered and 'provider_a' not in rendered


def test_small_panel_suppression_keeps_known_failure(study):
    args, original, opts = prepare(study, minimum=3, failed=('provider_b',))
    result = evaluate(args, **opts)
    assert result['original_suite_decision'] == original['decision'] == 'criteria_not_met'
    assert result['members'][1]['decision'] == 'criteria_not_met'
    assert result['member_decision_counts']['criteria_not_met'] == 1
    for member in result['members']:
        assert member['numeric_detail_suppressed']
        for arm in ab.ARMS:
            assert set(member['output_quality_and_safety']['arms'][arm].values()) == {None}
            assert member['declared_cost_per_qualified_success_minor'][arm] is None
            assert member['declared_implementation_effort']['arms'][arm] is None
        assert set(member['output_quality_and_safety']['primary_minus_control'].values()) == {None}
    assert result['cross_provider_consistency']['numeric_detail_suppressed']
    assert 'criteria_not_met' in brief.render_markdown(result).decode()


def test_unknown_cases_remain_unknown(study):
    args, _, opts = prepare(study, incomplete=('provider_b',))
    result = evaluate(args, **opts)
    m = result['members'][1]['output_quality_and_safety']['arms']['augmented']['stable_success']
    assert m['unknown'] == 2 and m['known_true'] == m['known_false'] == 0
    assert result['original_suite_decision'] == 'additional_evidence_required'
    assert result['members'][1]['declared_cost_per_qualified_success_minor']['augmented'] is None


def test_joint_scope_and_source_specific_suppression(study, tmp_path):
    checks, data, frozen_source = joint_setup(study, tmp_path)
    args, original, opts = prepare(study, source_data=data, source_inputs=frozen_source,
                                   options=checks.options, reconcile=checks.reconcile)
    result = evaluate(args, **opts)
    assert result['evidence_scope'] == 'joint_required'
    for m, raw in zip(result['members'], original['members']):
        joint = m['joint_source_evidence']
        assert joint['source_case_count'] == 1
        assert joint['numeric_detail_suppressed']
        assert joint['arms'] is None and joint['paired_candidate_minus_control'] is None
        assert joint['joint_evidence_gates'] == raw['joint_evidence_summary']['joint_evidence_gates']
        assert not joint['current_source_state_verified']
    assert 'Joint historical-source gates' in brief.render_markdown(result).decode()
    # Joint-required scope cannot be silently reduced to output-only.
    with pytest.raises(ValueError):
        evaluate(args)


@pytest.mark.parametrize('bad', [
    'policy-pin', 'review-pin', 'suite-pin', 'policy-review', 'policy-extra',
    'policy-minimum', 'boolean-minimum', 'altered-input', 'missing-member',
])
def test_original_and_release_policy_independent_pins(study, bad):
    args, original, opts = prepare(study)
    args = list(args)
    if bad == 'policy-pin':
        args[6] = '0'*64
    elif bad == 'review-pin':
        args[4] = '0'*64
        args[5]['suite_review_sha256'] = '0'*64
    elif bad == 'suite-pin':
        args[2] = '0'*64
        args[5]['suite_sha256'] = '0'*64
    elif bad == 'policy-review':
        args[5]['suite_review_sha256'] = '0'*64
    elif bad == 'policy-extra':
        args[5]['extra'] = True
    elif bad == 'policy-minimum':
        args[5]['minimum_cases_for_numeric_detail'] = 0
    elif bad == 'boolean-minimum':
        args[5]['minimum_cases_for_numeric_detail'] = True
    elif bad == 'altered-input':
        args[3]['provider_a']['reviews'][0]['task_success'] = False
    else:
        args[3].pop('provider_b')
    if bad != 'policy-pin':
        args[6] = ab.digest(args[5])
    with pytest.raises(ValueError):
        evaluate(args, **opts)


def test_cli_build_and_exact_verify(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    args, original, opts = prepare((roots, pins, spec_for(roots, pins)))
    frozen = args[1]
    def save(path, value):
        collector.save(path, collector.encode(value))
    for mid, root in roots.items():
        save(root.parent / 'review.json', args[3][mid])
    suite_path = tmp_path / 'suite.json'
    save(suite_path, frozen)
    common = ['--suite-sha256', args[2], '--suite-review-sha256', args[4], '--confirm-local']
    policy_path = tmp_path / 'policy.json'
    assert brief.main(['specification', *common, '--minimum-cases', '2',
                       '--output', str(policy_path)]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ab.digest(ws.load_json(policy_path))
    tail = ['build', *common, '--members', str(members), '--suite', str(suite_path),
            '--specification', str(policy_path), '--specification-sha256', pin]
    report, md = tmp_path / 'brief.json', tmp_path / 'brief.md'
    assert brief.main([*tail, '--output', str(report), '--markdown', str(md)]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == ws.load_json(report)['decision_brief_sha256']
    assert md.read_bytes() == brief.render_markdown(ws.load_json(report))
    assert brief.main([*tail, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == digest
    report.write_bytes(report.read_bytes() + b'\n')
    with pytest.raises(SystemExit) as exc:
        brief.main([*tail, '--verify-report', str(report)])
    assert exc.value.code == 2
