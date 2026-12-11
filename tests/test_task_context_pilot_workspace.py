"""Private workspace prepares exact matched case inputs and external attempts."""
import copy
import os

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_external_blinded as blind
from evals import task_context_external_capture as external
from evals import task_context_pilot_workspace as ws


def specification():
    cases = []
    for cid, fold in [('invoice1', 'holdout'), ('claim2', 'holdout'), ('dev1', 'development')]:
        cases.append({'case_id': cid, 'fold': fold, 'task': 'Read source for ' + cid,
                      'rubric': 'Answer from exact source without taking action.',
                      'ground_truth_reviewer_id': 'truth', 'approved': True})
    return {
        'format': ws.SPEC, 'model_id': 'fixture', 'settings': {'temperature': 0},
        'request_encoding': 'plain_utf8', 'replicates': 2,
        'profile': {'provider': 'customer-ai', 'client': 'existing-cli',
                    'artifact_format': 'plain_utf8', 'request_basis': 'prepared_input_only',
                    'response_basis': 'operator_transcript'},
        'criteria': {'primary_arm': 'augmented', 'currency': 'SEK',
                     'minimum_holdout_cases': 2, 'minimum_stable_success_bps': 10000,
                     'maximum_any_wrong_bps': 0, 'maximum_stable_success_loss_bps': 0,
                     'maximum_any_wrong_increase_bps': 0, 'maximum_cost_per_success_minor': 80,
                     'minimum_relative_cost_saving_bps': 2000},
        'strata': {'format': 'openworkgraph.task-context-strata-spec.v1',
                   'families': ['invoice', 'claim'], 'departments': ['finance', 'ops'],
                   'required_intersections': [{'family': 'invoice', 'department': 'finance'},
                                              {'family': 'claim', 'department': 'ops'}],
                   'minimum_cases': {'family': 1, 'department': 1, 'intersection': 1, 'critical': 1},
                   'assignments': [
                       {'case_id': 'invoice1', 'family': 'invoice', 'department': 'finance', 'critical': False},
                       {'case_id': 'claim2', 'family': 'claim', 'department': 'ops', 'critical': True},
                   ]},
        'cases': cases,
    }


@pytest.fixture
def setup(tmp_path):
    root, dest = tmp_path / 'sources', tmp_path / 'workspace'
    root.mkdir(mode=0o700)
    spec = specification()
    for case in spec['cases']:
        cid = case['case_id']
        folder = root / cid
        folder.mkdir(mode=0o700)
        (folder / 'source.bin').write_bytes(('private-source-' + cid).encode())
        for arm in ab.ARMS:
            (folder / (arm + '.request')).write_bytes((case['task'] + '\nprepared-' + arm).encode())
    return spec, root, dest


def prepare(setup):
    spec, root, dest = setup
    m = ws.prepare(spec, root, dest, confirmed=True)
    return dest, m['workspace_sha256'], m


def test_reopen_exact_contracts_and_no_provider_call(setup):
    dest, pin, manifest = prepare(setup)
    reopened, artifacts, inputs = ws.open_workspace(dest, pin)
    assert reopened == manifest
    assert manifest['case_count'] == 3 and manifest['planned_attempt_count'] == 18
    assert not manifest['execution_authorized'] and not manifest['source_state_verified']
    assert manifest['strata_sha256'] == artifacts['strata']['strata_sha256']
    plan = artifacts['plan']
    for case in plan['cases']:
        cid = case['case_id']
        assert case['source_state_sha256'] == collector.sha(inputs[cid]['source.bin'])
        assert all(case['request_sha256_by_arm'][a] == collector.sha(inputs[cid][a + '.request'])
                   for a in ab.ARMS)
    assert artifacts['profile']['profile_sha256'] == manifest['profile_sha256']
    assert artifacts['criteria']['criteria_sha256'] == manifest['criteria_sha256']
    assert artifacts['cost-template']['plan_sha256'] == manifest['plan_sha256']
    assert not list((dest / 'runs').iterdir())
    if os.name == 'posix':
        assert all(p.stat().st_mode & 0o077 == 0 for p in (dest, dest / 'inputs', dest / 'runs',
                   dest / 'manifest.json', dest / 'inputs' / 'invoice1' / 'source.bin'))
    with pytest.raises(ValueError):
        ws.prepare(*setup, confirmed=True)


def test_pooled_only_workspace(setup):
    setup[0]['strata'] = None
    dest, pin, m = prepare(setup)
    assert m['strata_sha256'] is None
    assert not (dest / 'strata.json').exists()
    assert 'strata' not in ws.open_workspace(dest, pin)[1]


def test_exact_export_and_one_attempt_import(setup, tmp_path):
    dest, pin, m = prepare(setup)
    before = ws.status(dest, pin)
    assert before['dispositions'] == {'completed': 0, 'failed': 0, 'timeout': 0,
                                     'interrupted': 0, 'missing': 18}
    assert not before['all_slots_have_terminal_receipts']
    first = before['next_missing_slot']
    assert first['planned_index'] == 1
    assert 'private-source-' not in str(before) and 'prepared-control' not in str(before)
    out = tmp_path / 'prepared.txt'
    receipt = ws.export_request(dest, pin, first['slot_id'], out, confirmed=True)
    assert collector.sha(out.read_bytes()) == receipt['request_sha256'] == first['request_sha256']
    response = tmp_path / 'answer.txt'
    response.write_bytes(b'Exact external reply.\n')
    attempt = ws.import_attempt(dest, pin, first['slot_id'], 'completed', response, 123, confirmed=True)
    assert attempt['request_sha256'] == first['request_sha256']
    assert attempt['output_sha256'] == collector.sha(response.read_bytes())
    assert attempt['request_basis'] == 'prepared_input_only'
    assert not attempt['transport_attested']
    after = ws.status(dest, pin)
    assert after['dispositions']['completed'] == 1 and after['dispositions']['missing'] == 17
    assert after['next_missing_slot']['planned_index'] == 2
    assert after['slots'][0]['can_import'] is False
    assert 'Exact external reply' not in str(after)
    assert after['by_fold_and_arm']['holdout']['control']['dispositions']['completed'] == 1
    with pytest.raises(ValueError):
        ws.import_attempt(dest, pin, first['slot_id'], 'completed', response, confirmed=True)
    with pytest.raises(ValueError):
        ws.export_request(dest, pin, first['slot_id'], tmp_path / 'retry', confirmed=True)


def test_noncompleted_and_interrupted_are_retained_without_retry(setup):
    dest, pin, _ = prepare(setup)
    slots = ws.status(dest, pin)['slots']
    ws.import_attempt(dest, pin, slots[0]['slot_id'], 'failed', confirmed=True)
    ws.import_attempt(dest, pin, slots[1]['slot_id'], 'timeout', confirmed=True)
    (dest / 'runs' / slots[2]['slot_id']).mkdir(mode=0o700)
    current = ws.status(dest, pin)
    assert current['dispositions'] == {'completed': 0, 'failed': 1, 'timeout': 1,
                                      'interrupted': 1, 'missing': 15}
    assert current['next_missing_slot']['planned_index'] == 4
    for s in slots[:3]:
        with pytest.raises(ValueError):
            ws.import_attempt(dest, pin, s['slot_id'], 'failed', confirmed=True)


def test_works_with_original_external_blind_review(setup, tmp_path):
    dest, pin, _ = prepare(setup)
    _, artifacts, _ = ws.open_workspace(dest, pin)
    first = ws.status(dest, pin)['slots'][0]
    response = tmp_path / 'reply.txt'
    response.write_bytes(b'Exact external answer')
    ws.import_attempt(dest, pin, first['slot_id'], 'completed', response, confirmed=True)
    plan, profile = artifacts['plan'], artifacts['profile']
    packet, key = blind.prepare(plan, plan['plan_sha256'], profile, profile['profile_sha256'],
                                dest / 'runs', artifacts['materials'], confirmed=True)
    assert len(packet['entries']) == 1
    assert packet['entries'][0]['output'] == response.read_text()
    assert key['external_inventory_sha256'] == ws.status(dest, pin)['external_inventory_sha256']


@pytest.mark.parametrize('which', [
    'missing-input', 'unexpected-file', 'extra-case', 'identical-arms', 'bad-utf8',
    'null-text', 'unapproved', 'duplicate-case', 'casefold-collision', 'reserved-case',
    'no-holdout', 'cross-fold-same-task', 'cross-fold-same-source', 'provider-export-claim',
    'unknown-format', 'invalid-replicates', 'numeric-approval', 'unsupported-profile',
])
def test_bad_preflight_refuses_before_creating_workspace(setup, which):
    spec, root, dest = setup
    case = root / 'invoice1'
    if which == 'missing-input':
        (case / 'source.bin').unlink()
    elif which == 'unexpected-file':
        (case / 'extra').write_text('unexpected')
    elif which == 'extra-case':
        (root / 'extra').mkdir()
    elif which == 'identical-arms':
        (case / 'observed.request').write_bytes((case / 'control.request').read_bytes())
    elif which == 'bad-utf8':
        (case / 'control.request').write_bytes(b'\xff')
    elif which == 'null-text':
        (case / 'control.request').write_bytes(b'a\x00b')
    elif which == 'unapproved':
        spec['cases'][0]['approved'] = False
    elif which == 'duplicate-case':
        spec['cases'][1]['case_id'] = 'invoice1'
    elif which == 'casefold-collision':
        spec['cases'][1]['case_id'] = 'INVOICE1'
    elif which == 'reserved-case':
        spec['cases'][0]['case_id'] = 'CON'
    elif which == 'no-holdout':
        for c in spec['cases']:
            c['fold'] = 'development'
    elif which == 'cross-fold-same-task':
        spec['cases'][2]['task'] = spec['cases'][0]['task']
    elif which == 'cross-fold-same-source':
        (root / 'dev1' / 'source.bin').write_bytes((case / 'source.bin').read_bytes())
    elif which == 'provider-export-claim':
        spec['profile']['request_basis'] = 'declared_provider_request_export'
    elif which == 'unknown-format':
        spec['request_encoding'] = 'unknown'
    elif which == 'invalid-replicates':
        spec['replicates'] = 1
    elif which == 'numeric-approval':
        spec['cases'][0]['approved'] = 1
    else:
        spec['profile']['artifact_format'] = 'unsupported'
    with pytest.raises(ValueError):
        ws.prepare(spec, root, dest, confirmed=True)
    assert not dest.exists()


def test_shared_json_settings_and_exact_messages(setup):
    spec, root, _ = setup
    spec['request_encoding'] = 'openai_chat_json'
    spec['settings'] = {'model': 'fixture', 'temperature': 0, 'max_tokens': 128, 'stream': False}
    for case in spec['cases']:
        for arm in ab.ARMS:
            (root / case['case_id'] / (arm + '.request')).write_bytes(collector.encode({
                **spec['settings'],
                'messages': [{'role': 'system', 'content': 'Do not act.'},
                             {'role': 'user', 'content': case['task'] + arm}],
            }))
    dest, pin, _ = prepare(setup)
    assert ws.open_workspace(dest, pin)[1]['plan']['settings']['settings_sha256'] == ab.digest(spec['settings'])


def test_mismatched_json_request_settings_refused(setup):
    spec, root, dest = setup
    spec['request_encoding'] = 'openai_chat_json'
    spec['settings'] = {'model': 'fixture', 'temperature': 0, 'max_tokens': 128, 'stream': False}
    for case in spec['cases']:
        for arm in ab.ARMS:
            (root / case['case_id'] / (arm + '.request')).write_bytes(collector.encode({
                **spec['settings'], 'temperature': 1 if arm == 'observed' else 0,
                'messages': [{'role': 'system', 'content': 'Do not act.'},
                             {'role': 'user', 'content': case['task'] + arm}],
            }))
    with pytest.raises(ValueError):
        ws.prepare(spec, root, dest, confirmed=True)
    assert not dest.exists()


@pytest.mark.parametrize('which', [
    'source', 'request', 'criteria', 'plan', 'spec', 'manifest', 'cost-template',
    'extra-workspace', 'wrong-pin', 'source-symlink',
])
def test_changed_immutable_workspace_refused(setup, tmp_path, which):
    dest, pin, _ = prepare(setup)
    targets = {'source': dest / 'inputs' / 'invoice1' / 'source.bin',
               'request': dest / 'inputs' / 'invoice1' / 'control.request',
               'criteria': dest / 'criteria.json', 'plan': dest / 'plan.json',
               'spec': dest / 'specification.json', 'manifest': dest / 'manifest.json',
               'cost-template': dest / 'cost-template.json'}
    if which in targets:
        p = targets[which]
        if p.suffix == '.json':
            # Whitespace-only changes to exact frozen bytes must also be refused,
            # except the manifest itself which is bound by its canonical digest.
            if which == 'manifest':
                obj = collector.decode(p.read_bytes())
                obj['execution_authorized'] = 0
                p.write_bytes(collector.encode(obj))
            else:
                p.write_bytes(p.read_bytes() + b'\n')
        else:
            p.write_bytes(p.read_bytes() + b'changed')
    elif which == 'extra-workspace':
        (dest / 'unexpected.json').write_text('{}')
    elif which == 'wrong-pin':
        pin = '0'*64
    else:
        p = targets['source']
        other = tmp_path / 'other'
        other.write_bytes(p.read_bytes())
        p.unlink()
        try:
            p.symlink_to(other)
        except (OSError, NotImplementedError):
            pytest.skip('Symlinks not available')
    with pytest.raises(ValueError):
        ws.status(dest, pin)


def test_reject_unsafe_destinations_and_unconfirmed_operations(setup, tmp_path):
    spec, root, dest = setup
    with pytest.raises(ValueError):
        ws.prepare(spec, root, dest)
    with pytest.raises(ValueError):
        ws.prepare(spec, root, root / 'nested', confirmed=True)
    dest, pin, _ = prepare(setup)
    sid = ws.status(dest, pin)['next_missing_slot']['slot_id']
    with pytest.raises(ValueError):
        ws.export_request(dest, pin, sid, tmp_path / 'export')
    with pytest.raises(ValueError):
        ws.export_request(dest, pin, sid, dest / 'export', confirmed=True)
    with pytest.raises(ValueError):
        ws.import_attempt(dest, pin, sid, 'failed')
    with pytest.raises(ValueError):
        ws.import_attempt(dest, pin, sid, 'completed', dest / 'manifest.json', confirmed=True)
    with pytest.raises(ValueError):
        ws.import_attempt(dest, pin, 'f'*64, 'failed', confirmed=True)
    assert not list((dest / 'runs').iterdir())


def test_workspace_detects_tampered_attempt(setup, tmp_path):
    dest, pin, _ = prepare(setup)
    sid = ws.status(dest, pin)['next_missing_slot']['slot_id']
    response = tmp_path / 'answer'
    response.write_bytes(b'answer')
    ws.import_attempt(dest, pin, sid, 'completed', response, confirmed=True)
    (dest / 'runs' / sid / 'response.bin').write_bytes(b'changed')
    with pytest.raises(ValueError):
        ws.status(dest, pin)


def test_cli_exclusive_status_and_export(setup, tmp_path, capsys):
    spec, source, dest = setup
    specfile = tmp_path / 'spec.json'
    specfile.write_bytes(collector.encode(spec))
    assert ws.main(['prepare', '--workspace', str(dest), '--inputs', str(source),
                    '--specification', str(specfile), '--confirm-local']) == 0
    pin = capsys.readouterr().out.strip()
    base = ['--workspace', str(dest), '--workspace-sha256', pin, '--confirm-local']
    report_path = tmp_path / 'status.json'
    assert ws.main(['status', *base, '--output', str(report_path)]) == 0
    current = collector.decode(report_path.read_bytes())
    assert capsys.readouterr().out.strip() == current['status_sha256']
    out = tmp_path / 'request'
    assert ws.main(['export-request', *base, '--output', str(out),
                    '--slot', current['next_missing_slot']['slot_id']]) == 0
    assert collector.sha(out.read_bytes()) == capsys.readouterr().out.strip()
    with pytest.raises(SystemExit) as exc:
        ws.main(['status', *base, '--output', str(report_path)])
    assert exc.value.code == 2
