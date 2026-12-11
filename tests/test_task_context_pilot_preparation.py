"""Unified preparation must reproduce all original pilot contracts."""
import copy
import os

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_context_evidence as evidence
from evals import task_context_pilot_enrollment as enrollment
from evals import task_context_pilot_preparation as prep
from evals import task_context_pilot_requests as requests
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_context_evidence import approved, prepare
from test_task_context_pilot_enrollment import setup
from test_task_context_pilot_evidence_acceptance import original_inputs
from test_task_context_pilot_provider_suite import joint_setup, spec_for


def inputs(approved):
    spec, es, artifacts, contexts, instruction, rendered, sources, members = approved
    return spec, es, {'artifacts': artifacts, 'instruction': instruction, 'sources': sources}


def bundle(approved, tmp_path):
    args = inputs(approved)
    plan = prep.preflight(*args, confirmed=True)
    pin = plan['unified_preparation_sha256']
    destination = tmp_path / 'unified'
    receipt = prep.prepare(*args, plan, pin, destination, confirmed=True)
    return (*args, plan, pin, destination, receipt['unified_preparation_receipt_sha256']), receipt


def test_preflight_has_no_side_effect_and_reproduces_original_pipeline(approved, tmp_path):
    args = inputs(approved)
    before = sorted(str(p) for p in tmp_path.rglob('*'))
    plan = prep.preflight(*args, confirmed=True)
    assert sorted(str(p) for p in tmp_path.rglob('*')) == before
    assert plan['planned_provider_slots'] == 36
    assert plan['provider_count'] == 2 and plan['unique_holdout_cases'] == 2
    assert plan['evidence_scope'] == 'output_only'
    assert not plan['execution_authorized']
    assert prep.preflight(*args, confirmed=True) == plan
    spec, es, artifacts, contexts, instruction, rendered, sources, members = approved
    cp, cpin, _ = prepare(approved)
    rp = requests.preflight(spec, instruction, contexts, confirmed=True)
    requests.export(spec, instruction, contexts, rp, rp['request_plan_sha256'], rendered, confirmed=True)
    ep = enrollment.preflight(spec, sources, rendered, confirmed=True)
    assert plan['context_plan_sha256'] == cpin
    assert plan['request_plan_sha256'] == rp['request_plan_sha256']
    assert plan['enrollment_sha256'] == ep['enrollment_sha256']
    assert plan['replicated_workspace_input_bytes'] == ep['replicated_input_bytes']


def test_prepare_finalize_and_verify_after_attempt_collection(approved, tmp_path):
    base, receipt = bundle(approved, tmp_path)
    root = base[-2]
    assert set(p.name for p in root.iterdir()) == set(prep.BASE_FILES)
    assert not receipt['suite_frozen'] and not receipt['execution_authorized']
    if os.name == 'posix':
        assert all(p.stat().st_mode & 0o077 == 0 for p in root.rglob('*'))
    final = prep.finalize(*base, confirmed=True)
    assert final['original_suite_frozen'] and not final['execution_authorized']
    assert final['input_lineage_pins'] == ws.load_json(root / 'input-lineage-pins.json')
    frozen = ws.load_json(root / 'suite.json')
    assert final['suite_sha256'] == frozen['suite_sha256']
    fp = final['unified_finalization_sha256']
    assert prep.verify(*base, fp, confirmed=True) == final
    roots = {m['member_id']: root / 'members' / m['member_id'] / 'workspace'
             for m in frozen['members']}
    review_inputs = original_inputs(roots, frozen)
    report = suite.review(roots, frozen, frozen['suite_sha256'], review_inputs, confirmed=True)
    assert report['decision'] == 'declared_criteria_met_review_required'
    for mid, value in review_inputs.items():
        collector.save(roots[mid].parent / 'review.json', ws.json_bytes(value))
    assert prep.verify(*base, fp, reviewing=True, confirmed=True) == final
    with pytest.raises(ValueError):
        prep.verify(*base, fp, confirmed=True)
    with pytest.raises(ValueError):
        prep.finalize(*base, confirmed=True)


@pytest.mark.parametrize('bad', [
    'plan-pin', 'plan', 'source', 'artifact', 'instruction', 'occupied',
    'overlap', 'no-confirmation',
])
def test_preparation_refuses_changed_or_unapproved_inputs(approved, tmp_path, bad):
    spec, es, paths = inputs(approved)
    plan = prep.preflight(spec, es, paths, confirmed=True)
    pin = plan['unified_preparation_sha256']
    destination = tmp_path / 'unified'
    if bad == 'plan-pin':
        pin = '0'*64
    elif bad == 'plan':
        plan['execution_authorized'] = True
    elif bad == 'source':
        (paths['sources'] / 'invoice1' / 'source.bin').write_bytes(b'changed')
    elif bad == 'artifact':
        (paths['artifacts'] / 'invoice1' / 'base.txt').write_bytes(b'changed')
    elif bad == 'instruction':
        paths['instruction'].write_bytes(b'changed')
    elif bad == 'occupied':
        destination.mkdir(mode=0o700)
    elif bad == 'overlap':
        destination = paths['artifacts'] / 'bundle'
    with pytest.raises((ValueError, OSError)):
        prep.prepare(spec, es, paths, plan, pin, destination,
                     confirmed=bad != 'no-confirmation')
    assert not destination.exists() or not list(destination.iterdir())


@pytest.mark.parametrize('bad', [
    'receipt-pin', 'stage-plan', 'context', 'request', 'workspace',
    'export-receipt', 'enrollment-receipt', 'extra-file', 'attempt',
])
def test_finalize_refuses_changed_bundle_or_attempt(approved, tmp_path, bad):
    base, receipt = bundle(approved, tmp_path)
    base = list(base)
    root = base[-2]
    if bad == 'receipt-pin':
        base[-1] = '0'*64
    elif bad == 'stage-plan':
        (root / 'context-plan.json').write_bytes(b'{}')
    elif bad == 'context':
        (root / 'contexts' / 'invoice1' / 'control.context').write_bytes(b'changed')
    elif bad == 'request':
        (root / 'requests' / 'provider_a' / 'invoice1' / 'control.request').write_bytes(b'changed')
    elif bad == 'workspace':
        (root / 'members' / 'provider_a' / 'workspace' / 'inputs' / 'invoice1' / 'control.request').write_bytes(b'changed')
    elif bad == 'export-receipt':
        (root / 'context-export.json').write_bytes(b'{}')
    elif bad == 'enrollment-receipt':
        (root / 'enrollment-receipt.json').write_bytes(b'{}')
    elif bad == 'extra-file':
        collector.save(root / 'unexpected.json', b'{}')
    else:
        member = receipt['prepared_members'][0]
        workspace = root / 'members' / member['member_id'] / 'workspace'
        wp = member['workspace_sha256']
        sid = ws.status(workspace, wp)['next_missing_slot']['slot_id']
        ws.import_attempt(workspace, wp, sid, 'failed', confirmed=True)
    with pytest.raises((ValueError, OSError)):
        prep.finalize(*base, confirmed=True)
    assert not (root / 'suite.json').exists()


@pytest.mark.parametrize('bad', ['final-pin', 'final-report', 'lineage-pins', 'suite', 'original-source'])
def test_final_verification_never_trusts_self_reported_digest(approved, tmp_path, bad):
    base, _ = bundle(approved, tmp_path)
    final = prep.finalize(*base, confirmed=True)
    root = base[-2]
    fp = final['unified_finalization_sha256']
    if bad == 'final-pin':
        fp = '0'*64
    elif bad == 'final-report':
        (root / 'finalization.json').write_bytes(b'{}')
    elif bad == 'lineage-pins':
        (root / 'input-lineage-pins.json').write_bytes(b'{}')
    elif bad == 'suite':
        (root / 'suite.json').write_bytes(b'{}')
    else:
        (base[2]['sources'] / 'invoice1' / 'source.bin').write_bytes(b'changed')
    with pytest.raises((ValueError, KeyError)):
        prep.verify(*base, fp, confirmed=True)


def test_joint_required_cannot_silently_finalize_output_only(approved, tmp_path):
    spec, es, paths = inputs(approved)
    spec['evidence_scope'] = 'joint_required'
    es['enrollment_specification_sha256'] = ab.digest(spec)
    base, receipt = bundle(approved, tmp_path)
    root = base[-2]
    assert receipt['joint_source_registration_required']
    with pytest.raises(ValueError):
        prep.finalize(*base, confirmed=True)
    ep = ws.load_json(root / 'enrollment-plan.json')
    roots = {m['member_id']: root / 'members' / m['member_id'] / 'workspace' for m in ep['members']}
    pins = {m['member_id']: m['workspace_sha256'] for m in ep['members']}
    registration = tmp_path / 'registration'
    registration.mkdir(mode=0o700)
    checks, _, sources = joint_setup((roots, pins, spec_for(roots, pins)), registration)
    rp = {}
    for mid, row in sources.items():
        collector.save(roots[mid].parent / 'source-plan.json', ws.json_bytes(row['source_plan']))
        collector.save(roots[mid].parent / 'joint-criteria.json', ws.json_bytes(row['joint_criteria']))
        rp[mid] = {'source_plan_sha256': row['source_plan']['source_plan_sha256'],
                   'joint_criteria_sha256': row['joint_criteria']['joint_criteria_sha256']}
    with pytest.raises(ValueError):
        prep.finalize(*base, options=checks.options, confirmed=True)
    final = prep.finalize(*base, rp, options=checks.options, confirmed=True)
    assert final['evidence_scope'] == 'joint_required'
    assert prep.verify(*base, final['unified_finalization_sha256'],
                       options=checks.options, confirmed=True) == final


def test_cli_complete_private_preparation(approved, tmp_path, capsys):
    spec, es, paths = inputs(approved)
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    common = ['--enrollment-spec', write('enrollment-spec', spec),
              '--evidence-spec', write('evidence-spec', es), '--confirm-local']
    for k, path in paths.items():
        common.extend(('--' + k, str(path)))
    plan_path = tmp_path / 'preflight.json'
    assert prep.main(['preflight', *common, '--output', str(plan_path)]) == 0
    pin = capsys.readouterr().out.strip()
    root = tmp_path / 'unified'
    common.extend(('--plan', str(plan_path), '--plan-sha256', pin, '--bundle', str(root)))
    assert prep.main(['prepare', *common]) == 0
    rp = capsys.readouterr().out.strip()
    assert rp == ws.load_json(root / 'preparation-receipt.json')['unified_preparation_receipt_sha256']
    common.extend(('--receipt-sha256', rp))
    assert prep.main(['finalize', *common]) == 0
    fp = capsys.readouterr().out.strip()
    assert fp == ws.load_json(root / 'finalization.json')['unified_finalization_sha256']
    assert prep.main(['verify', *common, '--finalization-sha256', fp]) == 0
    assert capsys.readouterr().out.strip() == fp
