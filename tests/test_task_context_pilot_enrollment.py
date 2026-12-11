"""Enrollment reuses exact original matched workspace and suite contracts."""
import copy
import os

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_enrollment as enroll
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_suite_batch as batch
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_provider_suite import all_inputs, joint_setup, spec_for
from test_task_context_pilot_workspace import specification


@pytest.fixture
def setup(tmp_path):
    base = specification()
    spec = {'format': enroll.SPEC, **{k: base[k] for k in enroll.COMMON_FIELDS},
            'review_mode': 'single', 'evidence_scope': 'output_only',
            'minimum_effort_reduction_bps': 2000, 'members': []}
    sources, requests, destination = (tmp_path / name for name in ('sources', 'requests', 'members'))
    sources.mkdir(mode=0o700)
    requests.mkdir(mode=0o700)
    for case in spec['cases']:
        folder = sources / case['case_id']
        folder.mkdir(mode=0o700)
        collector.save(folder / 'source.bin', ('private-source-' + case['case_id']).encode())
    for mid in ('provider_a', 'provider_b'):
        profile = {**base['profile'], 'provider': mid}
        spec['members'].append({'member_id': mid, 'model_id': mid + '-model',
                                'settings': {'temperature': 0, 'provider': mid},
                                'request_encoding': 'plain_utf8', 'profile': profile})
        folder = requests / mid
        folder.mkdir(mode=0o700)
        for case in spec['cases']:
            case_dir = folder / case['case_id']
            case_dir.mkdir(mode=0o700)
            for arm in ab.ARMS:
                collector.save(case_dir / (arm + '.request'),
                               (case['task'] + '\n' + mid + '-' + arm).encode())
    return spec, sources, requests, destination


def prepare(setup):
    spec, sources, requests, destination = setup
    plan = enroll.preflight(spec, sources, requests, confirmed=True)
    pin = plan['enrollment_sha256']
    receipt = enroll.prepare(spec, sources, requests, plan, pin, destination, confirmed=True)
    roots = {m['member_id']: destination / m['member_id'] / 'workspace' for m in plan['members']}
    return plan, pin, receipt, roots


@pytest.mark.parametrize('mode', ['single', 'dual'])
def test_exact_common_source_and_original_provider_suite(setup, mode):
    spec, sources, requests, destination = setup
    spec['review_mode'] = mode
    plan, pin, receipt, roots = prepare(setup)
    assert plan['planned_provider_slots'] == 36
    assert plan['common_case_count'] == 3 and plan['unique_holdout_cases'] == 2
    assert not plan['execution_authorized'] and not plan['source_state_verified']
    assert receipt['prepared_member_count'] == 2
    assert not receipt['suite_frozen'] and not receipt['atomic_preparation_verified']
    assert plan == enroll.preflight(spec, sources, requests, confirmed=True)
    assert len({m['workspace_sha256'] for m in plan['members']}) == 2
    for m in plan['members']:
        mid = m['member_id']
        manifest, artifacts, inputs = ws.open_workspace(roots[mid], m['workspace_sha256'])
        for cid, files in inputs.items():
            assert files['source.bin'] == (sources / cid / 'source.bin').read_bytes()
            for arm in ab.ARMS:
                name = arm + '.request'
                assert files[name] == (requests / mid / cid / name).read_bytes()
        assert ab.digest(manifest['inputs']) == m['input_inventory_sha256']
    frozen = enroll.finalize(destination, plan, pin, confirmed=True)
    assert frozen['matched_case_basis_sha256'] == plan['matched_case_basis_sha256']
    assert frozen['specification']['review_mode'] == mode
    assert frozen['specification']['evidence_scope'] == 'output_only'
    assert frozen == enroll.finalize(destination, plan, pin, confirmed=True)
    workspace_pins = {m['member_id']: m['workspace_sha256'] for m in plan['members']}
    assert suite.freeze(roots, spec_for(roots, workspace_pins, mode=mode), confirmed=True) == frozen
    status = batch.status(roots, frozen, frozen['suite_sha256'], confirmed=True)
    assert status['all_members_missing_count'] == 18
    inputs = all_inputs((roots, workspace_pins, frozen['specification']), mode)
    result = suite.review(roots, frozen, frozen['suite_sha256'], inputs, confirmed=True)
    assert result['decision'] == 'declared_criteria_met_review_required'
    with pytest.raises(ValueError, match='before collecting any attempts'):
        enroll.finalize(destination, plan, pin, confirmed=True)


@pytest.mark.parametrize('bad', [
    'duplicate-member', 'duplicate-provider', 'member-alias', 'invalid-member', 'one-member',
    'unapproved-case', 'duplicate-case', 'bad-scope', 'bad-mode', 'bool-reduction',
    'missing-source', 'extra-source', 'missing-request', 'extra-request',
    'duplicate-request', 'bad-text', 'empty-request', 'symlink', 'hardlink', 'nonprivate',
    'extra-member-folder', 'nested-inputs',
])
def test_preflight_validates_all_members_before_writing(setup, bad):
    spec, sources, requests, dest = setup
    folder = requests / 'provider_b' / 'claim2'
    req = folder / 'augmented.request'
    if bad == 'duplicate-member':
        spec['members'][1]['member_id'] = 'provider_a'
    elif bad == 'duplicate-provider':
        spec['members'][1]['profile']['provider'] = 'PROVIDER_A'
    elif bad == 'member-alias':
        spec['members'][1]['member_id'] = 'PROVIDER_A'
    elif bad == 'invalid-member':
        spec['members'][1]['member_id'] = '../other'
    elif bad == 'one-member':
        spec['members'].pop()
    elif bad == 'unapproved-case':
        spec['cases'][0]['approved'] = False
    elif bad == 'duplicate-case':
        spec['cases'][1]['case_id'] = 'invoice1'
    elif bad == 'bad-scope':
        spec['evidence_scope'] = 'unknown'
    elif bad == 'bad-mode':
        spec['review_mode'] = 'unknown'
    elif bad == 'bool-reduction':
        spec['minimum_effort_reduction_bps'] = True
    elif bad == 'missing-source':
        (sources / 'claim2' / 'source.bin').unlink()
    elif bad == 'extra-source':
        collector.save(sources / 'claim2' / 'extra.bin', b'extra')
    elif bad == 'missing-request':
        req.unlink()
    elif bad == 'extra-request':
        collector.save(folder / 'extra.request', b'extra')
    elif bad == 'duplicate-request':
        req.write_bytes((folder / 'control.request').read_bytes())
    elif bad == 'bad-text':
        req.write_bytes(b'\xff')
    elif bad == 'empty-request':
        req.write_bytes(b'')
    elif bad == 'symlink':
        other = req.parent / 'observed.request'
        req.unlink()
        req.symlink_to(other)
    elif bad == 'hardlink':
        os.link(req, dest.parent / 'outside.request')
    elif bad == 'nonprivate':
        if os.name != 'posix':
            pytest.skip('POSIX mode check')
        req.chmod(0o644)
    elif bad == 'extra-member-folder':
        (requests / 'extra').mkdir(mode=0o700)
    else:
        requests = sources
    with pytest.raises((ValueError, OSError, UnicodeError)):
        enroll.preflight(spec, sources, requests, confirmed=True)
    assert not dest.exists()


def test_explicit_json_provider_settings_and_request_bytes(setup):
    spec, sources, requests, dest = setup
    member = spec['members'][1]
    member['request_encoding'] = 'openai_chat_json'
    settings = {'model': member['model_id'], 'temperature': 0, 'max_tokens': 1024, 'stream': False}
    member['settings'] = settings
    for case in spec['cases']:
        for arm in ab.ARMS:
            raw = {**settings, 'messages': [{'role': 'system', 'content': 'Exact task only'},
                                            {'role': 'user', 'content': case['task'] + ' ' + arm}]}
            path = requests / member['member_id'] / case['case_id'] / (arm + '.request')
            path.write_bytes(collector.encode(raw))
    plan, pin, _, roots = prepare(setup)
    frozen = enroll.finalize(dest, plan, pin, confirmed=True)
    assert frozen['members'][1]['request_encoding'] == 'openai_chat_json'
    assert frozen['members'][0]['request_encoding'] == 'plain_utf8'
    bad = requests / member['member_id'] / 'claim2' / 'control.request'
    raw = collector.decode(bad.read_bytes())
    raw['temperature'] = 1
    bad.write_bytes(collector.encode(raw))
    with pytest.raises(ValueError, match='shared settings'):
        enroll.preflight(spec, sources, requests, confirmed=True)


@pytest.mark.parametrize('bad', ['source', 'request', 'spec', 'pin', 'plan', 'occupied'])
def test_preparation_refuses_changed_preflight_before_writes(setup, bad):
    spec, sources, requests, dest = setup
    plan = enroll.preflight(spec, sources, requests, confirmed=True)
    pin = plan['enrollment_sha256']
    if bad == 'source':
        (sources / 'claim2' / 'source.bin').write_bytes(b'changed source')
    elif bad == 'request':
        (requests / 'provider_b' / 'claim2' / 'augmented.request').write_bytes(b'changed request')
    elif bad == 'spec':
        spec['review_mode'] = 'dual'
    elif bad == 'pin':
        pin = '0'*64
    elif bad == 'plan':
        plan['execution_authorized'] = 0
    else:
        dest.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        enroll.prepare(spec, sources, requests, plan, pin, dest, confirmed=True)
    assert not dest.exists() or not list(dest.iterdir())


def test_finalize_joint_scope_requires_every_original_source_registration(setup, tmp_path):
    setup[0]['evidence_scope'] = 'joint_required'
    plan, pin, receipt, roots = prepare(setup)
    assert receipt['joint_source_registration_required']
    with pytest.raises(ValueError):
        enroll.finalize(setup[-1], plan, pin, confirmed=True)
    workspace_pins = {m['member_id']: m['workspace_sha256'] for m in plan['members']}
    original_spec = spec_for(roots, workspace_pins)
    checks, data, frozen_source = joint_setup((roots, workspace_pins, original_spec), tmp_path)
    registration = {}
    for mid, root in roots.items():
        sp, jc = frozen_source[mid]['source_plan'], frozen_source[mid]['joint_criteria']
        collector.save(root.parent / 'source-plan.json', ws.json_bytes(sp))
        collector.save(root.parent / 'joint-criteria.json', ws.json_bytes(jc))
        registration[mid] = {'source_plan_sha256': sp['source_plan_sha256'],
                             'joint_criteria_sha256': jc['joint_criteria_sha256']}
    with pytest.raises(ValueError):
        enroll.finalize(setup[-1], plan, pin, confirmed=True)
    wrong = copy.deepcopy(registration)
    wrong['provider_b']['source_plan_sha256'] = '0'*64
    with pytest.raises(ValueError):
        enroll.finalize(setup[-1], plan, pin, wrong, options=checks.options, confirmed=True)
    frozen = enroll.finalize(setup[-1], plan, pin, registration, options=checks.options, confirmed=True)
    assert frozen['specification']['evidence_scope'] == 'joint_required'
    assert frozen == suite.freeze(roots, original_spec, source_inputs=frozen_source,
                                  options=checks.options, confirmed=True)
    inputs = all_inputs((roots, workspace_pins, original_spec))
    report = suite.review(roots, frozen, frozen['suite_sha256'], inputs, source_data=data,
                          options=checks.options, reconcile=checks.reconcile, confirmed=True)
    assert report['decision'] == 'declared_criteria_met_review_required'


def test_explicit_confirmation_and_original_layout(setup):
    spec, sources, requests, dest = setup
    with pytest.raises(ValueError):
        enroll.preflight(spec, sources, requests)
    plan, pin, _, roots = prepare(setup)
    with pytest.raises(ValueError):
        enroll.finalize(dest, plan, pin)
    with pytest.raises(ValueError):
        enroll.finalize(dest, plan, pin, {}, confirmed=True)
    collector.save(roots['provider_a'].parent / 'unexpected.json', b'{}')
    with pytest.raises(ValueError):
        enroll.finalize(dest, plan, pin, confirmed=True)


def test_cli_preflight_prepare_and_finalize(setup, tmp_path, capsys):
    spec, sources, requests, dest = setup
    spec_file, plan_file, receipt_file, suite_file = [
        tmp_path / (name + '.json') for name in ('spec', 'plan', 'receipt', 'suite')]
    collector.save(spec_file, ws.json_bytes(spec))
    args = ['--specification', str(spec_file), '--sources', str(sources),
            '--requests', str(requests), '--confirm-local']
    assert enroll.main(['preflight', *args, '--output', str(plan_file)]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ws.load_json(plan_file)['enrollment_sha256']
    tail = ['--enrollment', str(plan_file), '--enrollment-sha256', pin]
    assert enroll.main(['prepare', *args, *tail, '--output', str(dest),
                        '--receipt', str(receipt_file)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(receipt_file)['preparation_sha256']
    assert enroll.main(['finalize', *tail, '--members', str(dest), '--confirm-local',
                        '--output', str(suite_file)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(suite_file)['suite_sha256']
