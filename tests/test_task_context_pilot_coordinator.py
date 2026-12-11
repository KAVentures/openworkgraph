"""Read-only coordinator worklist uses original verified pilot stages."""
import copy
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_coordinator as coordinator
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_workspace_review as output
from test_task_context_pilot_provider_suite import (
    study, make_workspace, spec_for, prepare_inputs, joint_setup,
)
from test_task_context_pilot_workspace_review import fill, session


def empty(frozen):
    return {m['member_id']: {'stage': coordinator.stage_template(m), 'session': None,
                            'review_input': None, 'source_return': None}
            for m in frozen['members']}


def pins(evidence):
    return {mid: ab.digest(item['stage']) for mid, item in evidence.items()}


def build(study, **options):
    roots, _, spec = study
    frozen = suite.freeze(roots, spec, confirmed=True, **options)
    return roots, frozen, frozen['suite_sha256'], empty(frozen)


def inspect(args, **opts):
    return coordinator.inspect(*args, pins(args[-1]), confirmed=True, **opts)


def row(report, mid):
    return next(m for m in report['members'] if m['member_id'] == mid)


def put_session(item, args):
    _, _, packet, key, key_pin, saved, saved_pin = args
    item['session'] = dict(zip(coordinator.SESSION_FIELDS, (packet, key, key_pin, saved, saved_pin)))
    item['stage'].update(session_sha256=saved_pin, key_sha256=key_pin)


def put_review(item, value):
    item['review_input'] = value
    item['stage'].update(session_sha256=value['session_sha256'],
                         key_sha256=value['key_sha256'], review_input_sha256=ab.digest(value))


def put_source(item, value):
    item['source_return'] = {k: value[k] for k in ('assignments', 'assignments_sha256', 'documents_dir')}
    item['stage']['source_assignments_sha256'] = value['assignments_sha256']


def test_empty_readiness_reports_missing_attempts_without_inference(study):
    args = build(study)
    report = inspect(args)
    assert report['coordinator_disposition'] == 'suite_inputs_incomplete'
    assert report['planned_provider_slots'] == 36
    assert report['unique_holdout_cases'] == 2
    assert report['member_reviews_recomputed'] == 0
    assert report['suite_review_sha256'] is None
    assert not report['full_suite_review_recomputed']
    assert report['action_counts']['collect_missing_attempts'] == 2
    assert report['action_counts']['prepare_review_session'] == 2
    assert not report['execution_authorized']
    assert not report['deployment_readiness_verified']
    for member in report['members']:
        assert member['dispositions']['missing'] == 18
        assert member['next_missing_slot_id']
        assert member['session'] is None
        assert member['output_review'] is None
    assert inspect(args) == report
    assert report['coordinator_readiness_sha256'] == ab.digest({
        k: v for k, v in report.items() if k != 'coordinator_readiness_sha256'})


def test_partial_review_stage_and_known_failure_preserved(study):
    args = build(study)
    roots, workspace_pins, _ = study
    fill(roots['provider_a'], workspace_pins['provider_a'])
    put_session(args[-1]['provider_a'], session(roots['provider_a'], workspace_pins['provider_a']))
    report = inspect(args)
    a = row(report, 'provider_a')
    assert a['session']['review_entry_count'] == 18
    assert a['all_slots_have_terminal_receipts']
    assert a['recommended_review_actions'] == ['assemble_independent_review']
    put_review(args[-1]['provider_a'], prepare_inputs(
        roots['provider_a'], workspace_pins['provider_a'], incomplete=True))
    # A separately prepared review packet is intentionally not identical.
    with pytest.raises(ValueError, match='Separate and assembled session'):
        inspect(args)
    args[-1]['provider_a']['session'] = None
    report = inspect(args)
    a = row(report, 'provider_a')
    assert a['member_review']['decision'] == 'declared_criteria_met_review_required'
    assert a['recommended_review_actions'] == ['await_other_members']
    put_review(args[-1]['provider_b'], prepare_inputs(
        roots['provider_b'], workspace_pins['provider_b'], failed=True))
    report = inspect(args)
    assert report['full_suite_review_recomputed']
    assert report['coordinator_disposition'] == 'known_review_failure'
    assert report['original_suite_decision'] == 'criteria_not_met'
    assert row(report, 'provider_b')['known_review_failure']
    assert 'review_known_failure' in row(report, 'provider_b')['recommended_review_actions']


def test_known_failure_survives_absent_other_member(study):
    args = build(study)
    root, pin = study[0]['provider_a'], study[1]['provider_a']
    put_review(args[-1]['provider_a'], prepare_inputs(root, pin, failed=True))
    result = inspect(args)
    assert result['coordinator_disposition'] == 'known_review_failure'
    assert result['member_reviews_recomputed'] == 1
    assert not result['full_suite_review_recomputed']
    assert result['original_suite_decision'] is None


@pytest.mark.parametrize('mode', ['single', 'dual'])
def test_all_original_inputs_recompute_exact_suite(study, mode):
    roots, workspace_pins, spec = study
    spec['review_mode'] = mode
    args = build(study)
    inputs = {}
    for mid, root in roots.items():
        inputs[mid] = prepare_inputs(root, workspace_pins[mid], mode)
        put_review(args[-1][mid], inputs[mid])
    original = suite.review(roots, args[1], args[2], inputs, confirmed=True)
    result = inspect(args)
    assert result['suite_review_sha256'] == original['suite_review_sha256']
    assert result['original_suite_decision'] == original['decision']
    assert result['coordinator_disposition'] == 'declared_criteria_met_review_required'
    assert result['member_reviews_recomputed'] == 2
    assert all(r['recommended_review_actions'] == ['independent_suite_review'] for r in result['members'])
    assert all(r['session']['review_mode'] == mode for r in result['members'])
    assert 'Exact external' not in str(result)
    assert 'private-source-' not in str(result)
    assert 'private_key_sha256' not in str(result)
    assert inspect(args) == result


def test_interrupted_and_missing_attempts_explicitly_remain(study):
    args = build(study)
    root, pin = study[0]['provider_a'], study[1]['provider_a']
    slots = ws.status(root, pin)['slots']
    ws.import_attempt(root, pin, slots[0]['slot_id'], 'timeout', confirmed=True)
    (root / 'runs' / slots[1]['slot_id']).mkdir(mode=0o700)
    result = inspect(args)
    a = row(result, 'provider_a')
    assert a['dispositions']['interrupted'] == a['dispositions']['timeout'] == 1
    assert a['dispositions']['missing'] == 16
    assert a['recommended_review_actions'] == ['investigate_interrupted_attempts',
                                               'collect_missing_attempts', 'prepare_review_session']
    assert a['next_missing_slot_id'] == slots[2]['slot_id']


def test_stale_session_not_silently_reported_as_missing(study):
    args = build(study)
    root, pin = study[0]['provider_a'], study[1]['provider_a']
    original = session(root, pin, allow_incomplete=True)
    put_session(args[-1]['provider_a'], original)
    assert row(inspect(args), 'provider_a')['session']['review_entry_count'] == 0
    sid = ws.status(root, pin)['next_missing_slot']['slot_id']
    ws.import_attempt(root, pin, sid, 'failed', confirmed=True)
    with pytest.raises(ValueError):
        inspect(args)


@pytest.mark.parametrize('bad', [
    'missing-member', 'extra-member', 'missing-pin', 'wrong-pin', 'extra-field',
    'wrong-member', 'wrong-workspace', 'unpaired-session', 'review-without-session',
    'unexpected-session', 'unexpected-review', 'source-in-output-only', 'unexpected-source',
])
def test_exact_stage_declarations_and_population(study, bad):
    args = build(study)
    evidence = args[-1]
    item = evidence['provider_a']
    stage = item['stage']
    if bad == 'missing-member':
        evidence.pop('provider_b')
    elif bad == 'extra-member':
        evidence['extra'] = copy.deepcopy(item)
    elif bad == 'extra-field':
        stage['extra'] = True
    elif bad == 'wrong-member':
        stage['member_id'] = 'provider_b'
    elif bad == 'wrong-workspace':
        stage['workspace_sha256'] = '0'*64
    elif bad == 'unpaired-session':
        stage['session_sha256'] = '0'*64
    elif bad == 'review-without-session':
        stage['review_input_sha256'] = '0'*64
    elif bad == 'unexpected-session':
        item['session'] = {}
    elif bad == 'unexpected-review':
        item['review_input'] = {}
    elif bad == 'source-in-output-only':
        stage['source_assignments_sha256'] = '0'*64
    elif bad == 'unexpected-source':
        item['source_return'] = {'documents_dir': study[0]['provider_a']}
    pp = pins(evidence)
    if bad == 'missing-pin':
        pp.pop('provider_a')
    elif bad == 'wrong-pin':
        pp['provider_a'] = '0'*64
    with pytest.raises((ValueError, KeyError)):
        coordinator.inspect(*args, pp, confirmed=True)


@pytest.mark.parametrize('bad', ['review-pin', 'key-pin', 'session-pin', 'wrong-mode', 'altered-grades'])
def test_malformed_complete_review_refused_not_demoted(study, bad):
    args = build(study)
    root, pin = study[0]['provider_a'], study[1]['provider_a']
    data = prepare_inputs(root, pin, 'dual' if bad == 'wrong-mode' else 'single')
    item = args[-1]['provider_a']
    put_review(item, data)
    if bad in ('review-pin', 'key-pin', 'session-pin'):
        item['stage'][{'review-pin': 'review_input_sha256', 'key-pin': 'key_sha256',
                       'session-pin': 'session_sha256'}[bad]] = '0'*64
    elif bad == 'altered-grades':
        data['reviews'].pop()
        item['stage']['review_input_sha256'] = ab.digest(data)
    with pytest.raises(ValueError):
        inspect(args)


def test_joint_source_stage_required_and_original_result_recomputed(study, tmp_path):
    checks, data, frozen_source = joint_setup(study, tmp_path)
    opts = {'source_inputs': frozen_source, 'options': checks.options}
    args = build(study, **opts)
    opts['reconcile'] = checks.reconcile
    result = inspect(args, **opts)
    assert result['action_counts']['retain_source_documents'] == 2
    for mid, root in study[0].items():
        put_review(args[-1][mid], prepare_inputs(root, study[1][mid]))
    output_only = inspect(args, **opts)
    assert output_only['member_reviews_recomputed'] == 0
    assert all(r['output_review']['output_only_decision'] == 'declared_criteria_met_review_required'
               for r in output_only['members'])
    put_source(args[-1]['provider_a'], data['provider_a'])
    intermediate = inspect(args, **opts)
    assert intermediate['member_reviews_recomputed'] == 1
    assert row(intermediate, 'provider_a')['source_review']['historical_source_review_only']
    assert row(intermediate, 'provider_b')['member_review'] is None
    put_source(args[-1]['provider_b'], data['provider_b'])
    result = inspect(args, **opts)
    original = suite.review(args[0], args[1], args[2],
                            {mid: item['review_input'] for mid, item in args[-1].items()},
                            source_data=data, options=checks.options, reconcile=checks.reconcile,
                            confirmed=True)
    assert result['suite_review_sha256'] == original['suite_review_sha256']
    assert result['full_suite_review_recomputed']
    assert all(ab.pin(r['member_review']['joint_review_sha256']) for r in result['members'])
    # Missing a retained document is not a favorable result or a silently absent stage.
    doc = next(iter(data['provider_a']['documents_dir'].iterdir()))
    doc.unlink()
    with pytest.raises(ValueError):
        inspect(args, **opts)


def test_cli_partial_and_complete_stage_reproduction(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, workspace_pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], workspace_pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    frozen = suite.freeze(roots, spec_for(roots, workspace_pins), confirmed=True)
    pin = frozen['suite_sha256']
    def write(path, value):
        collector.save(path, collector.encode(value))
    suite_file = tmp_path / 'suite.json'
    write(suite_file, frozen)
    common = ['--members', str(members), '--suite', str(suite_file),
              '--suite-sha256', pin, '--confirm-local']
    template = tmp_path / 'template.json'
    assert coordinator.main(['template', *common, '--output', str(template)]) == 0
    stages = ws.load_json(template)
    assert capsys.readouterr().out.strip() == ab.digest(stages)
    staging = tmp_path / 'staging'
    staging.mkdir(mode=0o700)
    for mid, root in roots.items():
        folder = staging / mid
        folder.mkdir(mode=0o700)
        if mid == 'provider_a':
            data = prepare_inputs(root, workspace_pins[mid])
            stages[mid].update(review_input_sha256=ab.digest(data),
                               session_sha256=data['session_sha256'], key_sha256=data['key_sha256'])
            write(folder / 'review.json', data)
        write(folder / 'stage.json', stages[mid])
    pins_file = tmp_path / 'pins.json'
    write(pins_file, {mid: ab.digest(value) for mid, value in stages.items()})
    args = ['inspect', *common, '--staging', str(staging), '--stage-pins', str(pins_file)]
    path = tmp_path / 'report.json'
    assert coordinator.main([*args, '--output', str(path)]) == 0
    digest = capsys.readouterr().out.strip()
    report = ws.load_json(path)
    assert report['coordinator_readiness_sha256'] == digest
    assert report['member_reviews_recomputed'] == 1
    assert coordinator.main([*args, '--verify-report', str(path)]) == 0
    assert capsys.readouterr().out.strip() == digest
    write(staging / 'provider_b' / 'unexpected.json', {})
    with pytest.raises(SystemExit) as exc:
        coordinator.main([*args, '--verify-report', str(path)])
    assert exc.value.code == 2
