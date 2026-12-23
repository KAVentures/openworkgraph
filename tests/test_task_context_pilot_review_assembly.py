"""Private review assembly preserves original opaque review and independent pins."""
import os
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_blinded_review as blind
from evals import task_context_collector as collector
from evals import task_context_external_adjudication as adj
from evals import task_context_pilot_review_assembly as assembly
from evals import task_context_pilot_effort as effort
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_provider_suite as suite
from test_task_context_pilot_provider_suite import make_workspace, prepare_inputs


def save(path, value):
    collector.save(path, collector.encode(value))


def stage(root, pin, body, mode):
    root.mkdir(mode=0o700)
    for folder in assembly._layout(mode):
        (root / folder).mkdir(mode=0o700)
    save(root / 'reviewer' / 'packet.json', body['packet'])
    save(root / 'reviewer' / 'review-template.json', blind.template(body['packet']))
    save(root / 'coordinator' / 'key.json', body['key'])
    save(root / 'coordinator' / 'session.json', body['session'])
    pins = {'format': assembly.PINS, 'workspace_sha256': pin, 'review_mode': mode,
            **{k: body[k] for k in assembly.COMMON_PINS}}
    if mode == 'dual':
        pins['checkpoint_sha256'] = body['checkpoint_sha256']
        save(root / 'adjudicator' / 'packet.json', body['dispute_packet'])
        save(root / 'adjudicator' / 'adjudication-template.json',
             adj.adjudication_template(body['dispute_packet']))
        save(root / 'adjudication-coordinator' / 'checkpoint.json', body['checkpoint'])
    save(root / 'declarations' / 'pins.json', pins)
    for key in ('costs', 'effort', 'reviews') if mode == 'single' else ('costs', 'effort', 'first', 'second', 'decisions'):
        save(root / 'declarations' / (key + '.json'), body[key])


@pytest.fixture(params=['single', 'dual'])
def prepared(tmp_path, request):
    root, pin = make_workspace(tmp_path / 'member', 'provider_a')
    mode = request.param
    body = prepare_inputs(root, pin, mode)
    staging = tmp_path / 'staging'
    stage(staging, pin, body, mode)
    return root, pin, staging, mode, body


def test_assembly_recomputes_original_workspace_and_effort(prepared):
    root, pin, staging, mode, original = prepared
    body, result = assembly.assemble(root, pin, staging, mode, confirmed=True)
    assert body == original
    assert result['review_input_sha256'] == ab.digest(original)
    assert result['output_only_decision'] == 'declared_criteria_met_review_required'
    assert not result['joint_source_review_performed']
    assert not result['suite_review_performed']
    assert not result['execution_authorized']
    assert result['validation_sha256'] == ab.digest({k: v for k, v in result.items()
                                                    if k != 'validation_sha256'})
    destination = root.parent / 'review.json'
    assert assembly.write_bundle(root, pin, staging, mode, destination, confirmed=True) == result
    assert destination.read_bytes() == collector.encode(original)
    if os.name == 'posix':
        assert destination.stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError):
        assembly.write_bundle(root, pin, staging, mode, destination, confirmed=True)


@pytest.mark.parametrize('bad', [
    'extra-file', 'missing-file', 'key-pin', 'session-pin', 'cost-pin', 'effort-pin',
    'wrong-mode', 'workspace-pin', 'template', 'extra-pins', 'output-in-staging',
    'symlink', 'hardlink', 'nonprivate',
])
def test_assembly_rejects_mismatched_custody_and_artifacts(prepared, bad):
    root, pin, staging, mode, _ = prepared
    pins = staging / 'declarations' / 'pins.json'
    target = staging / 'coordinator' / 'key.json'
    destination = root.parent / 'review.json'
    if bad == 'extra-file':
        save(staging / 'extra.json', {})
    elif bad == 'missing-file':
        target.unlink()
    elif bad == 'output-in-staging':
        destination = staging / 'reviewer' / 'private.json'
    elif bad == 'template':
        (staging / 'reviewer' / 'review-template.json').write_bytes(b'[]')
    elif bad == 'symlink':
        other = staging / 'coordinator' / 'real-key'
        target.rename(other)
        target.symlink_to(other)
    elif bad == 'hardlink':
        other = root.parent / 'linked-key'
        os.link(target, other)
    elif bad == 'nonprivate':
        if os.name != 'posix':
            pytest.skip('POSIX mode checks')
        target.chmod(0o644)
    else:
        value = collector.decode(pins.read_bytes())
        if bad == 'key-pin':
            value['key_sha256'] = '0'*64
        elif bad == 'session-pin':
            value['session_sha256'] = '0'*64
        elif bad == 'cost-pin':
            value['costs_sha256'] = '0'*64
        elif bad == 'effort-pin':
            value['effort_sha256'] = '0'*64
        elif bad == 'wrong-mode':
            value['review_mode'] = 'single' if mode == 'dual' else 'dual'
        elif bad == 'workspace-pin':
            value['workspace_sha256'] = '0'*64
        else:
            value['extra'] = False
        pins.write_bytes(collector.encode(value))
    with pytest.raises((ValueError, OSError)):
        assembly.write_bundle(root, pin, staging, mode, destination, confirmed=True)
    assert not destination.exists()


def test_no_implicit_consent_or_mutation_of_workspace(prepared):
    root, pin, staging, mode, _ = prepared
    with pytest.raises(ValueError):
        assembly.assemble(root, pin, staging, mode)
    with pytest.raises(ValueError):
        assembly.write_bundle(root, pin, staging, mode, root / 'review.json', confirmed=True)
    ws.open_workspace(root, pin)


def test_cli_template_and_exact_bundle_reproduction(prepared, capsys):
    root, pin, staging, mode, original = prepared
    common = ['--workspace', str(root), '--workspace-sha256', pin, '--confirm-local']
    dest = root.parent / 'effort-template.json'
    assert assembly.main(['effort-template', *common, '--output', str(dest)]) == 0
    plan = ws.open_workspace(root, pin)[1]['plan']
    assert ws.load_json(dest) == effort.template(plan, pin)
    assert capsys.readouterr().out.strip() == ab.digest(ws.load_json(dest))
    args = [*common, '--staging', str(staging), '--mode', mode]
    bundle = root.parent / 'review.json'
    assert assembly.main(['assemble', *args, '--output', str(bundle)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(original)
    assert assembly.main(['verify-bundle', *args, '--bundle', str(bundle)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(original)
    bundle.write_bytes(bundle.read_bytes() + b'\n')
    with pytest.raises(SystemExit) as exc:
        assembly.main(['verify-bundle', *args, '--bundle', str(bundle)])
    assert exc.value.code == 2


def test_assembled_inputs_integrate_with_suite(tmp_path, capsys):
    parent = tmp_path / 'members'
    parent.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(parent / mid, mid)
        # Retain original synthetic preparation inputs outside member custody.
        shutil.move(str(parent / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    spec = {'format': suite.SPEC, 'review_mode': 'single', 'evidence_scope': 'output_only',
            'minimum_effort_reduction_bps': 2000, 'members': [
                {'member_id': mid, 'workspace_sha256': pins[mid],
                 'source_plan_sha256': None, 'joint_criteria_sha256': None} for mid in roots]}
    frozen = suite.freeze(roots, spec, confirmed=True)
    specfile, suitefile = tmp_path / 'suite-spec.json', tmp_path / 'suite.json'
    save(specfile, spec)
    common = ['--members', str(parent), '--confirm-local']
    assert suite.main(['freeze', *common, '--specification', str(specfile), '--output', str(suitefile)]) == 0
    assert capsys.readouterr().out.strip() == frozen['suite_sha256']
    assert ws.load_json(suitefile) == frozen
    inputs = {}
    for mid, root in roots.items():
        body = prepare_inputs(root, pins[mid], 'single')
        staging = tmp_path / (mid + '-staging')
        stage(staging, pins[mid], body, 'single')
        dest = root.parent / 'review.json'
        assembly.write_bundle(root, pins[mid], staging, 'single', dest, confirmed=True)
        inputs[mid] = ws.load_json(dest)
    result = suite.review(roots, frozen, frozen['suite_sha256'], inputs, confirmed=True)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['unique_holdout_cases'] == 2
    reportfile = tmp_path / 'report.json'
    args = ['review', *common, '--suite', str(suitefile), '--suite-sha256', frozen['suite_sha256']]
    assert suite.main([*args, '--output', str(reportfile)]) == 0
    assert capsys.readouterr().out.strip() == result['suite_review_sha256']
    assert ws.load_json(reportfile) == result
    assert suite.main([*args, '--verify-report', str(reportfile)]) == 0
    assert capsys.readouterr().out.strip() == result['suite_review_sha256']
