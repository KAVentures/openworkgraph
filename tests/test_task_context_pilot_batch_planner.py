"""Whole matched block planning and original exchange interoperability."""
import copy
import os

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch_planner as planner
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_suite_batch as sb
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_provider_suite import study, joint_setup, make_workspace, spec_for


def start(study, *, source_inputs=None, options=None):
    roots, _, spec = study
    frozen = suite.freeze(roots, spec, source_inputs=source_inputs, options=options, confirmed=True)
    return roots, frozen, frozen['suite_sha256']


def spec(base, fold='holdout', blocks=2, slots=512, size=128*1024*1024, member=64*1024*1024):
    return planner.specification(base[2], fold, blocks, slots, size, member)


def preview(base, **kwargs):
    return planner.preview(*base, spec(base, **kwargs), confirmed=True)


def slots(base, block):
    roots, frozen, _ = base
    for member in frozen['members']:
        mid, pin = member['member_id'], member['workspace_sha256']
        for row in ws.status(roots[mid], pin)['slots']:
            if row['case_id'] == block['case_id'] and row['replicate'] == block['replicate']:
                yield roots[mid], pin, row


def test_preview_is_read_only_and_selects_whole_blocks(study, tmp_path):
    base = start(study)
    before = sorted(str(p) for p in tmp_path.rglob('*'))
    result = preview(base, blocks=2)
    assert sorted(str(p) for p in tmp_path.rglob('*')) == before
    assert result['selected_block_count'] == 2
    assert result['selected_provider_slot_count'] == 12
    assert result['block_dispositions']['other_fold'] == 2
    assert result['block_dispositions']['batch_budget_exhausted'] == 2
    assert sum(result['selected_request_bytes_by_member'].values()) == result['selected_request_bytes']
    assert len(result['original_batch_specification']['selection']) == 6
    for block in result['blocks']:
        assert set(r['arm'] for r in block['selection']) == set(ab.ARMS)
        assert block['provider_slots'] == 6
        assert block['dispositions']['missing'] == 6
        if block['disposition'] == 'selected':
            assert block['fold'] == 'holdout'
    assert not result['reservation_created'] and not result['execution_authorized']
    assert result == preview(base, blocks=2)


def test_fold_and_size_limits_do_not_split_blocks(study):
    base = start(study)
    one = preview(base, fold='development', blocks=5, slots=7)
    assert one['selected_block_count'] == 1
    assert one['selected_provider_slot_count'] == 6
    assert one['block_dispositions']['other_fold'] == 4
    empty = preview(base, size=1)
    assert empty['selected_block_count'] == 0
    assert empty['block_dispositions']['block_exceeds_budget'] == 4
    assert empty['original_batch_specification'] is None
    empty = preview(base, member=1)
    assert empty['selected_block_count'] == 0
    with pytest.raises(ValueError):
        preview(base, slots=5)


def test_terminal_mixed_and_interrupted_blocks_not_retried(study):
    base = start(study)
    initial = preview(base, blocks=4)
    selected = [b for b in initial['blocks'] if b['fold'] == 'holdout']
    for root, pin, row in slots(base, selected[0]):
        ws.import_attempt(root, pin, row['slot_id'], 'failed', confirmed=True)
    root, pin, row = next(slots(base, selected[1]))
    ws.import_attempt(root, pin, row['slot_id'], 'timeout', confirmed=True)
    root, pin, row = next(slots(base, selected[2]))
    (root / 'runs' / row['slot_id']).mkdir(mode=0o700)
    result = preview(base, blocks=4)
    indexed = {(b['case_id'], b['replicate']): b for b in result['blocks']}
    states = [indexed[(b['case_id'], b['replicate'])]['disposition'] for b in selected]
    assert states == ['already_terminal', 'mixed_requires_review',
                      'interrupted_requires_review', 'selected']
    assert result['selected_provider_slot_count'] == 6
    assert not result['retry_performed']


def test_exact_original_export_and_import(study, tmp_path):
    base = start(study)
    proposed = preview(base, blocks=1)
    pp = proposed['batch_planner_preview_sha256']
    exchange = tmp_path / 'exchange'
    result = planner.export(*base, proposed, pp, exchange, confirmed=True)
    ep = result['planner_export_sha256']
    assert set(p.name for p in exchange.iterdir()) == set(planner.EXPORT_FILES)
    assert result == planner.verify_export(*base, exchange, pp, ep, confirmed=True)
    if os.name == 'posix':
        assert all(p.stat().st_mode & 0o077 == 0 for p in exchange.rglob('*'))
    frozen_batch = ws.load_json(exchange / 'suite-batch.json')
    declarations = ws.load_json(exchange / 'returns-template.json')
    returns = tmp_path / 'returns'
    returns.mkdir(mode=0o700)
    for mid, declaration in declarations.items():
        folder = returns / mid
        folder.mkdir(mode=0o700)
        for row in declaration['rows']:
            raw = b'Exact retained provider output'
            row.update(status='completed', elapsed_ms=23, response_sha256=collector.sha(raw))
            collector.save(folder / (row['slot_id'] + '.response'), raw)
    pins = {mid: ab.digest(value) for mid, value in declarations.items()}
    args = (*base, frozen_batch, frozen_batch['suite_batch_sha256'],
            exchange / 'requests', returns, declarations, pins)
    preflight = sb.preflight(*args, confirmed=True)
    imported = sb.import_returns(*args, preflight['suite_preflight_sha256'], confirmed=True)
    assert imported['final_provider_slot_counts']['already_imported_exactly'] == 6
    assert planner.verify_export(*base, exchange, pp, ep, confirmed=True) == result
    after = preview(base, blocks=1)
    assert after['block_dispositions']['already_terminal'] == 1
    assert after['selected_block_count'] == 1


@pytest.mark.parametrize('bad', ['pin', 'preview', 'status', 'occupied', 'overlap', 'empty', 'confirm'])
def test_export_requires_approved_current_preview(study, tmp_path, bad):
    base = start(study)
    proposed = preview(base, size=1 if bad == 'empty' else 128*1024*1024)
    pp = proposed['batch_planner_preview_sha256']
    destination = tmp_path / 'exchange'
    if bad == 'pin':
        pp = '0'*64
    elif bad == 'preview':
        proposed['execution_authorized'] = True
    elif bad == 'status':
        block = next(b for b in proposed['blocks'] if b['disposition'] == 'selected')
        root, pin, row = next(slots(base, block))
        ws.import_attempt(root, pin, row['slot_id'], 'failed', confirmed=True)
    elif bad == 'occupied':
        destination.mkdir(mode=0o700)
    elif bad == 'overlap':
        destination = next(iter(base[0].values())) / 'exchange'
    with pytest.raises((ValueError, OSError)):
        planner.export(*base, proposed, pp, destination, confirmed=bad != 'confirm')
    assert not destination.exists() or not list(destination.iterdir())


@pytest.mark.parametrize('bad', ['request', 'template', 'receipt', 'preview', 'batch', 'pin', 'extra'])
def test_verify_export_checks_exact_artifacts(study, tmp_path, bad):
    base = start(study)
    proposed = preview(base)
    pp = proposed['batch_planner_preview_sha256']
    destination = tmp_path / 'exchange'
    result = planner.export(*base, proposed, pp, destination, confirmed=True)
    pin = result['planner_export_sha256']
    if bad == 'request':
        next((destination / 'requests').glob('*/*.request')).write_bytes(b'changed')
    elif bad == 'pin':
        pin = '0'*64
    elif bad == 'extra':
        collector.save(destination / 'extra.json', b'{}')
    else:
        file = {'template': 'returns-template.json', 'receipt': 'export-receipt.json',
                'preview': 'preview.json', 'batch': 'suite-batch.json'}[bad]
        (destination / file).write_bytes(b'{}')
    with pytest.raises((ValueError, KeyError, OSError)):
        planner.verify_export(*base, destination, pp, pin, confirmed=True)


def test_joint_required_scope_is_not_bypassed(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    opts = {'source_inputs': sources, 'options': checks.options, 'confirmed': True}
    base = start(study, source_inputs=sources, options=checks.options)
    with pytest.raises(ValueError):
        preview(base)
    proposed = planner.preview(*base, spec(base), **opts)
    pp = proposed['batch_planner_preview_sha256']
    destination = tmp_path / 'exchange'
    result = planner.export(*base, proposed, pp, destination, **opts)
    assert planner.verify_export(*base, destination, pp, result['planner_export_sha256'], **opts) == result


def test_cli_complete_preview_export_verify(tmp_path, capsys):
    import shutil
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    base = start((roots, pins, spec_for(roots, pins)))
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    common = ['--members', str(members), '--suite', write('suite', base[1]),
              '--suite-sha256', base[2], '--confirm-local']
    proposal = tmp_path / 'preview.json'
    assert planner.main(['preview', *common, '--specification', write('spec', spec(base)),
                         '--output', str(proposal)]) == 0
    pp = capsys.readouterr().out.strip()
    exchange = tmp_path / 'exchange'
    tail = ['--preview-sha256', pp, '--exchange', str(exchange)]
    assert planner.main(['export', *common, *tail, '--preview', str(proposal)]) == 0
    ep = capsys.readouterr().out.strip()
    assert ep == ws.load_json(exchange / 'planner-export.json')['planner_export_sha256']
    assert planner.main(['verify', *common, *tail, '--export-sha256', ep]) == 0
    assert capsys.readouterr().out.strip() == ep
