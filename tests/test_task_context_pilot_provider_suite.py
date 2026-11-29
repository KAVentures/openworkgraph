"""Provider suites use exact common cases and independently recomputed reviews."""
import copy
from pathlib import Path

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_external_adjudication as adj
from evals import task_context_pilot_effort as effort
from evals import task_context_pilot_joint_evidence as joint
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_source_cohort as source
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_workspace_review as output
from test_task_context_pilot_workspace import specification
from test_task_context_pilot_workspace_review import costs, fill, grade, session, ROSTER
from test_task_context_pilot_effort import complete, cell
from test_task_context_pilot_source_cohort import Checks


def make_workspace(parent, provider, mutate=None):
    parent.mkdir(mode=0o700)
    inputs, root = parent / 'inputs', parent / 'workspace'
    inputs.mkdir(mode=0o700)
    spec = specification()
    spec['profile']['provider'] = provider
    spec['model_id'] = provider + '-model'
    spec['settings'] = {'temperature': 0, 'provider': provider}
    if mutate:
        mutate(spec)
    for case in spec['cases']:
        cid = case['case_id']
        folder = inputs / cid
        folder.mkdir(mode=0o700)
        (folder / 'source.bin').write_bytes(('private-source-' + cid).encode())
        for arm in ab.ARMS:
            (folder / (arm + '.request')).write_bytes((case['task'] + '\n' + provider + '-' + arm).encode())
    manifest = ws.prepare(spec, inputs, root, confirmed=True)
    return root, manifest['workspace_sha256']


def spec_for(roots, pins, *, mode='single', reduction=2000):
    return {'format': suite.SPEC, 'review_mode': mode, 'evidence_scope': 'output_only',
            'minimum_effort_reduction_bps': reduction,
            'members': [{'member_id': mid, 'workspace_sha256': pins[mid],
                         'source_plan_sha256': None, 'joint_criteria_sha256': None}
                        for mid in roots]}


@pytest.fixture
def study(tmp_path):
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(tmp_path / mid, mid)
    return roots, pins, spec_for(roots, pins)


def prepare_inputs(root, pin, mode='single', *, incomplete=False, failed=False):
    if not incomplete:
        fill(root, pin, status='failed' if failed else 'completed')
    _, _, packet, key, key_pin, saved, saved_pin = session(root, pin, mode, allow_incomplete=incomplete)
    plan = ws.open_workspace(root, pin)[1]['plan']
    cost, cost_pin = costs(root, pin)
    effort_spec = complete(plan, pin)
    result = {
        'packet': packet, 'key': key, 'key_sha256': key_pin,
        'session': saved, 'session_sha256': saved_pin, 'costs': cost, 'costs_sha256': cost_pin,
        'effort': effort_spec, 'effort_sha256': ab.digest(effort_spec),
    }
    if mode == 'single':
        result['reviews'] = grade(packet)
    else:
        first, second = grade(packet, ROSTER['first']), grade(packet, ROSTER['second'])
        dp, cp = output.prepare_disputes(root, pin, packet, key, key_pin, saved, saved_pin,
                                         first, second, confirmed=True)
        result.update(first=first, second=second, dispute_packet=dp, checkpoint=cp,
                      checkpoint_sha256=cp['checkpoint_sha256'], decisions=[])
    return result


def all_inputs(study, mode='single', incomplete=(), failed=()):
    roots, pins, _ = study
    return {mid: prepare_inputs(root, pins[mid], mode,
                                incomplete=mid in incomplete, failed=mid in failed)
            for mid, root in roots.items()}


def evaluate(study, frozen, inputs, **kwargs):
    roots = study[0]
    return suite.review(roots, frozen, frozen['suite_sha256'], inputs, confirmed=True, **kwargs)


def test_same_cases_different_provider_settings_no_pooled_sample(study):
    roots, _, spec = study
    frozen = suite.freeze(roots, spec, confirmed=True)
    assert frozen['planned_provider_slots'] == 36
    assert len(frozen['holdout_case_ids']) == 2
    assert len({m['settings_sha256'] for m in frozen['members']}) == 2
    assert len({m['plan_sha256'] for m in frozen['members']}) == 2
    inputs = all_inputs(study)
    result = evaluate(study, frozen, inputs)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['unique_holdout_cases'] == 2 and result['provider_count'] == 2
    assert len(result['cross_provider_consistency']['unique_case_consistency']) == 2
    assert all(r['arms']['augmented']['all_providers_stable_success'] is True
               for r in result['cross_provider_consistency']['unique_case_consistency'])
    assert all(m['effort_gate'] == 'met' for m in result['members'])
    assert not result['provider_ranked'] and not result['independent_case_population_pooled']
    assert not result['business_outcomes_verified'] and not result['execution_authorized']
    assert result['suite_review_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'suite_review_sha256'})
    assert evaluate(study, frozen, inputs) == result


def test_failed_provider_cannot_be_averaged_away(study):
    frozen = suite.freeze(study[0], study[2], confirmed=True)
    inputs = all_inputs(study, failed=('provider_b',))
    result = evaluate(study, frozen, inputs)
    assert result['decision'] == 'criteria_not_met'
    assert [m['decision'] for m in result['members']] == [
        'declared_criteria_met_review_required', 'criteria_not_met']
    assert all(r['arms']['augmented']['all_providers_stable_success'] is False
               for r in result['cross_provider_consistency']['unique_case_consistency'])


def test_missing_provider_attempts_and_effort_never_become_pass(study):
    frozen = suite.freeze(study[0], study[2], confirmed=True)
    inputs = all_inputs(study, incomplete=('provider_b',))
    b = inputs['provider_b']
    b['effort']['fixed_by_fold_arm']['holdout']['augmented']['setup'] = None
    b['effort_sha256'] = ab.digest(b['effort'])
    result = evaluate(study, frozen, inputs)
    assert result['decision'] == 'additional_evidence_required'
    assert result['members'][1]['effort_gate'] == 'unresolved'
    matrix = result['cross_provider_consistency']['unique_case_consistency']
    assert all(r['arms']['augmented']['all_providers_stable_success'] is None for r in matrix)


def test_effort_failure_separate_from_original_quality_cost(study):
    frozen = suite.freeze(study[0], study[2], confirmed=True)
    inputs = all_inputs(study)
    b = inputs['provider_b']
    b['effort']['fixed_by_fold_arm']['holdout']['augmented']['setup'] = cell(1000)
    b['effort_sha256'] = ab.digest(b['effort'])
    result = evaluate(study, frozen, inputs)
    member = result['members'][1]
    assert member['original_decision'] == 'declared_criteria_met_review_required'
    assert member['effort_gate'] == 'not_met'
    assert result['decision'] == 'criteria_not_met'


def test_dual_mode_preserves_declared_review_and_no_bypass(study):
    roots, pins, spec = study
    spec['review_mode'] = 'dual'
    frozen = suite.freeze(roots, spec, confirmed=True)
    inputs = all_inputs(study, 'dual')
    assert evaluate(study, frozen, inputs)['decision'] == 'declared_criteria_met_review_required'
    b = inputs['provider_b']
    b['session']['review_mode'] = 'single'
    with pytest.raises(ValueError):
        evaluate(study, frozen, inputs)


@pytest.mark.parametrize('bad', [
    'missing-member', 'extra-member', 'wrong-pin', 'modified-frozen',
    'wrong-cost-provider', 'effort-pin', 'wrong-review-key', 'wrong-review-mode',
])
def test_review_refuses_omitted_members_and_changed_artifacts(study, bad):
    roots, _, spec = study
    frozen = suite.freeze(roots, spec, confirmed=True)
    inputs = all_inputs(study)
    pin = frozen['suite_sha256']
    b = inputs['provider_b']
    if bad == 'missing-member':
        inputs.pop('provider_b')
    elif bad == 'extra-member':
        inputs['extra'] = b
    elif bad == 'wrong-pin':
        pin = '0'*64
    elif bad == 'modified-frozen':
        frozen['execution_authorized'] = 0
    elif bad == 'wrong-cost-provider':
        b['costs']['provider'] = 'provider_a'
        b['costs_sha256'] = ab.digest(b['costs'])
    elif bad == 'effort-pin':
        b['effort_sha256'] = '0'*64
    elif bad == 'wrong-review-key':
        b['key_sha256'] = '0'*64
    else:
        b['session']['review_mode'] = 'dual'
    with pytest.raises(ValueError):
        suite.review(roots, frozen, pin, inputs, confirmed=True)


@pytest.mark.parametrize('bad', ['rubric', 'case-order', 'replicates', 'criteria', 'strata', 'provider'])
def test_freeze_requires_identical_declared_case_basis(tmp_path, bad):
    roots, pins = {}, {}
    roots['a'], pins['a'] = make_workspace(tmp_path / 'a', 'provider_a')

    def modify(spec):
        if bad == 'rubric':
            spec['cases'][0]['rubric'] += ' New.'
        elif bad == 'case-order':
            spec['cases'].reverse()
        elif bad == 'replicates':
            spec['replicates'] = 3
        elif bad == 'criteria':
            spec['criteria']['maximum_any_wrong_bps'] = 1
        elif bad == 'strata':
            spec['strata'] = None
        else:
            spec['profile']['provider'] = 'provider_a'

    roots['b'], pins['b'] = make_workspace(tmp_path / 'b', 'provider_b', modify)
    with pytest.raises(ValueError):
        suite.freeze(roots, spec_for(roots, pins), confirmed=True)


@pytest.mark.parametrize('bad', ['duplicate-id', 'duplicate-pin', 'one-member', 'joint-pin', 'threshold'])
def test_freeze_rejects_bad_member_declaration(study, bad):
    roots, _, spec = study
    if bad == 'duplicate-id':
        spec['members'][1]['member_id'] = 'PROVIDER_A'
    elif bad == 'duplicate-pin':
        spec['members'][1]['workspace_sha256'] = spec['members'][0]['workspace_sha256']
    elif bad == 'one-member':
        spec['members'].pop()
    elif bad == 'joint-pin':
        spec['members'][0]['source_plan_sha256'] = 'a'*64
    else:
        spec['minimum_effort_reduction_bps'] = True
    with pytest.raises(ValueError):
        suite.freeze(roots, spec, confirmed=True)


def joint_setup(study, tmp_path, *, reuse=False, resource_offset=0):
    roots, pins, spec = study
    checks = Checks()
    sources = {}
    spec['evidence_scope'] = 'joint_required'
    for i, member in enumerate(spec['members']):
        mid = member['member_id']
        root, pin = roots[mid], pins[mid]
        plan = ws.open_workspace(root, pin)[1]['plan']
        scope = [{'case_id': c['case_id'], 'basis': 'source_operation_required'
                  if c['case_id'] == 'claim2' else 'read_only_information_task'}
                 for c in plan['cases'] if c['fold'] == 'holdout']
        targets = [{'slot_id': s['slot_id'], 'idea_id': 'idea_a', 'project_id': 'project_a',
                    'idea_revision': 3, 'terminal_activity_id': 'review',
                    'expected_operation': 'github_pr_merged',
                    'resource_ref': 'owg:r:' + f'{resource_offset + j + (0 if reuse else i * 100):032x}'}
                   for j, s in enumerate(plan['slots']) if s['case_id'] == 'claim2']
        sp = source.freeze(root, pin, {'format': source.SPEC, 'case_scope': scope, 'targets': targets},
                           options=checks.options, confirmed=True)
        jc = joint.freeze(root, pin, sp, sp['source_plan_sha256'],
                          {'format': joint.SPEC, 'minimum_source_cases': 1,
                           'minimum_document_coverage_bps': 10000,
                           'minimum_primary_joint_success_bps': 10000,
                           'maximum_primary_joint_success_loss_bps': 0},
                          options=checks.options, confirmed=True)
        member.update(source_plan_sha256=sp['source_plan_sha256'],
                      joint_criteria_sha256=jc['joint_criteria_sha256'])
        folder = tmp_path / (mid + '-docs')
        folder.mkdir(mode=0o700)
        assignments = source.document_template(sp)
        for row, target in zip(assignments['assignments'], sp['specification']['targets']):
            row['document_sha256'] = checks.retain(folder, target, 'verified')
        sources[mid] = {'source_plan': sp, 'joint_criteria': jc, 'assignments': assignments,
                        'assignments_sha256': ab.digest(assignments), 'documents_dir': folder}
    freeze_sources = {mid: {k: v[k] for k in ('source_plan', 'joint_criteria')} for mid, v in sources.items()}
    return checks, sources, freeze_sources


def test_joint_required_recomputes_source_gate_per_provider(study, tmp_path):
    checks, sources, freeze_sources = joint_setup(study, tmp_path)
    frozen = suite.freeze(study[0], study[2], source_inputs=freeze_sources,
                          options=checks.options, confirmed=True)
    inputs = all_inputs(study)
    result = evaluate(study, frozen, inputs, source_data=sources, options=checks.options,
                      reconcile=checks.reconcile)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert all(ab.pin(m['joint_review_sha256']) for m in result['members'])
    b = sources['provider_b']
    row = b['assignments']['assignments'][0]
    (b['documents_dir'] / (row['document_sha256'] + '.json')).unlink()
    row['document_sha256'] = None
    b['assignments_sha256'] = ab.digest(b['assignments'])
    result = evaluate(study, frozen, inputs, source_data=sources, options=checks.options,
                      reconcile=checks.reconcile)
    assert result['members'][1]['output_only_decision'] == 'declared_criteria_met_review_required'
    assert result['members'][1]['original_decision'] == 'additional_evidence_required'
    assert result['decision'] == 'additional_evidence_required'


def test_joint_scope_refuses_reused_records_across_providers(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path, reuse=True)
    with pytest.raises(ValueError, match='Source target reused'):
        suite.freeze(study[0], study[2], source_inputs=sources, options=checks.options, confirmed=True)


def test_joint_scope_cannot_drop_source_evidence(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    frozen = suite.freeze(study[0], study[2], source_inputs=sources, options=checks.options, confirmed=True)
    with pytest.raises(ValueError):
        evaluate(study, frozen, all_inputs(study), options=checks.options)
