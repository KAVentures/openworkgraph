"""Batch exchange preserves exact prepared inputs, original receipts and missing slots."""
import copy
import os

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_external_capture as capture
from evals import task_context_pilot_batch as batch
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_workspace_review as review
from test_task_context_pilot_workspace import setup, prepare
from test_task_context_pilot_workspace_review import costs, grade, session


def spec(root, pin, count=None):
    rows = [s for s in ws.status(root, pin)['slots'] if s['can_import']]
    if count is not None:
        rows = rows[:count]
    return {'format': batch.SPEC, 'workspace_sha256': pin,
            'slot_ids': [r['slot_id'] for r in rows]}


def exchange(root, pin, tmp_path, count=4):
    specification = spec(root, pin, count)
    frozen = batch.freeze(root, pin, specification, confirmed=True)
    bp = frozen['batch_sha256']
    requests, returns = tmp_path / 'requests', tmp_path / 'returns'
    exported = batch.export_requests(root, pin, frozen, bp, requests, confirmed=True)
    assert exported['request_count'] == len(frozen['slots'])
    returns.mkdir(mode=0o700)
    declaration = batch.returns_template(frozen, bp)
    return (root, pin, frozen, bp, requests, returns, declaration)


def respond(args, index, status='completed', raw=b'Exact external reply.', elapsed=12):
    row = args[-1]['rows'][index]
    row.update(status=status, elapsed_ms=elapsed,
               response_sha256=None if raw is None else collector.sha(raw))
    if raw is not None:
        collector.save(args[-2] / (row['slot_id'] + '.response'), raw)


def preflight(args):
    return batch.preflight(*args, ab.digest(args[-1]), confirmed=True)


def import_all(args, pf=None):
    pf = pf or preflight(args)
    return batch.import_returns(*args, ab.digest(args[-1]), pf['preflight_sha256'], confirmed=True)


def test_batch_preserves_baseline_and_original_request_bytes(setup, tmp_path):
    root, pin, _ = prepare(setup)
    first, second = ws.status(root, pin)['slots'][:2]
    retained = ws.import_attempt(root, pin, first['slot_id'], 'failed', confirmed=True)
    (root / 'runs' / second['slot_id']).mkdir(mode=0o700)
    args = exchange(root, pin, tmp_path)
    _, _, plan, _, requests, returns, declaration = args
    assert plan['baseline_inventory'] == {
        'receipts': [{'slot_id': first['slot_id'], 'receipt_sha256': retained['receipt_sha256']}],
        'interrupted_slot_ids': [second['slot_id']]}
    assert plan['slot_count'] == 4
    for slot in plan['slots']:
        raw = (requests / (slot['slot_id'] + '.request')).read_bytes()
        assert len(raw) == slot['request_bytes']
        assert collector.sha(raw) == slot['request_sha256']
    respond(args, 0)
    respond(args, 1, 'failed', b'Error from external client.', None)
    respond(args, 2, 'timeout', None, 1000)
    pf = preflight(args)
    assert pf['counts'] == {'already_imported_exactly': 0, 'ready_for_import': 3, 'pending': 1}
    assert ws.status(root, pin)['dispositions']['missing'] == 16
    result = import_all(args, pf)
    assert len(result['newly_imported_slot_ids']) == 3
    assert result['pending_slot_count'] == 1
    assert result['atomic_batch_import_verified'] is False
    assert result['execution_authorized'] is False
    assert ws.status(root, pin)['dispositions'] == {
        'completed': 1, 'failed': 2, 'timeout': 1, 'interrupted': 1, 'missing': 13}
    assert preflight(args)['counts'] == {
        'already_imported_exactly': 3, 'ready_for_import': 0, 'pending': 1}
    # The same exact returns can be reconciled, but cannot create extra attempts.
    again = import_all(args)
    assert again['newly_imported_slot_ids'] == []
    assert again['already_imported_slot_count'] == 3
    assert ws.status(root, pin)['external_inventory_sha256'] == result['final_workspace_inventory_sha256']


def test_complete_batch_integrates_with_original_review(setup, tmp_path):
    root, pin, _ = prepare(setup)
    args = exchange(root, pin, tmp_path, count=None)
    for i, row in enumerate(args[-1]['rows']):
        respond(args, i, raw=('Exact submitted output ' + str(i)).encode())
    result = import_all(args)
    assert len(result['newly_imported_slot_ids']) == 18
    assert ws.status(root, pin)['all_slots_have_terminal_receipts']
    base = session(root, pin, 'single')
    packet = base[2]
    assert len(packet['entries']) == 18
    assert {e['output'] for e in packet['entries']} == {
        'Exact submitted output ' + str(i) for i in range(18)}
    original = review.review_single(*base, grade(packet), *costs(root, pin))
    assert original['decision'] == 'declared_criteria_met_review_required'


def test_incremental_return_reuses_exact_prior_receipts_and_new_preflight(setup, tmp_path):
    root, pin, _ = prepare(setup)
    args = exchange(root, pin, tmp_path)
    respond(args, 0)
    original = import_all(args)
    respond(args, 1, 'timeout', None, 100)
    pf = preflight(args)
    assert pf['counts'] == {'already_imported_exactly': 1, 'ready_for_import': 1, 'pending': 2}
    with pytest.raises(ValueError, match='Preflight changed'):
        batch.import_returns(*args, ab.digest(args[-1]), original['preflight_sha256'], confirmed=True)
    result = import_all(args, pf)
    assert len(result['newly_imported_slot_ids']) == 1
    assert result['already_imported_slot_count'] == 1
    assert result['pending_slot_count'] == 2


def test_partial_io_failure_before_next_slot_can_resume(setup, tmp_path, monkeypatch):
    root, pin, _ = prepare(setup)
    args = exchange(root, pin, tmp_path)
    for i in range(3):
        respond(args, i)
    pf = preflight(args)
    original = capture.record
    calls = 0

    def stop_after_first(*a, **k):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError('synthetic pre-write failure')
        return original(*a, **k)

    with monkeypatch.context() as patch:
        patch.setattr(capture, 'record', stop_after_first)
        with pytest.raises(OSError):
            import_all(args, pf)
    assert ws.status(root, pin)['dispositions']['completed'] == 1
    with pytest.raises(ValueError, match='Preflight changed'):
        import_all(args, pf)
    result = import_all(args)
    assert result['already_imported_slot_count'] == 1
    assert len(result['newly_imported_slot_ids']) == 2


def test_partial_io_failure_inside_slot_remains_interrupted(setup, tmp_path, monkeypatch):
    root, pin, _ = prepare(setup)
    args = exchange(root, pin, tmp_path)
    respond(args, 0)
    respond(args, 1)
    original = collector.save

    def interrupted(path, raw):
        if path.name == 'external-receipt.json':
            raise OSError('synthetic interruption before receipt write')
        return original(path, raw)

    pf = preflight(args)
    with monkeypatch.context() as patch:
        patch.setattr(collector, 'save', interrupted)
        with pytest.raises(OSError):
            import_all(args, pf)
    assert ws.status(root, pin)['dispositions']['interrupted'] == 1
    with pytest.raises(ValueError, match='interrupted import'):
        preflight(args)
    assert (root / 'runs' / args[-1]['rows'][0]['slot_id']).is_dir()


@pytest.mark.parametrize('bad', [
    'missing-row', 'duplicate-row', 'unknown-slot', 'extra-field', 'wrong-format', 'wrong-batch',
    'pending-response', 'pending-elapsed', 'completed-no-response', 'invalid-status', 'boolean-elapsed',
    'negative-elapsed', 'large-elapsed', 'bad-response-pin', 'modified-response', 'missing-response',
    'extra-response', 'modified-request', 'missing-request', 'extra-request',
    'nonprivate-file', 'symlink', 'hardlink', 'bad-text', 'empty-text',
])
def test_preflight_validates_entire_return_set_before_any_write(setup, tmp_path, bad):
    root, pin, _ = prepare(setup)
    args = exchange(root, pin, tmp_path)
    respond(args, 0)
    respond(args, 1)
    row = args[-1]['rows'][1]
    rp = args[-2] / (row['slot_id'] + '.response')
    qp = args[-3] / (row['slot_id'] + '.request')
    if bad == 'missing-row':
        args[-1]['rows'].pop()
    elif bad == 'duplicate-row':
        args[-1]['rows'][1] = copy.deepcopy(args[-1]['rows'][0])
    elif bad == 'unknown-slot':
        row['slot_id'] = '0'*64
    elif bad == 'extra-field':
        row['execution_authorized'] = True
    elif bad == 'wrong-format':
        args[-1]['format'] = 'unknown'
    elif bad == 'wrong-batch':
        args[-1]['batch_sha256'] = '0'*64
    elif bad == 'pending-response':
        row.update(status='pending', elapsed_ms=None)
    elif bad == 'pending-elapsed':
        args[-1]['rows'][-1]['elapsed_ms'] = 1
    elif bad == 'completed-no-response':
        row['response_sha256'] = None
    elif bad == 'invalid-status':
        row['status'] = 'success'
    elif bad == 'boolean-elapsed':
        row['elapsed_ms'] = True
    elif bad == 'negative-elapsed':
        row['elapsed_ms'] = -1
    elif bad == 'large-elapsed':
        row['elapsed_ms'] = 10**9 + 1
    elif bad == 'bad-response-pin':
        row['response_sha256'] = '0'*64
    elif bad == 'modified-response':
        rp.write_bytes(b'changed')
    elif bad == 'missing-response':
        rp.unlink()
    elif bad == 'extra-response':
        collector.save(args[-2] / 'extra.response', b'extra')
    elif bad == 'modified-request':
        qp.write_bytes(b'changed')
    elif bad == 'missing-request':
        qp.unlink()
    elif bad == 'extra-request':
        collector.save(args[-3] / 'extra.request', b'extra')
    elif bad == 'nonprivate-file':
        if os.name != 'posix':
            pytest.skip('POSIX mode check')
        rp.chmod(0o644)
    elif bad == 'symlink':
        other = tmp_path / 'separate.txt'
        rp.rename(other)
        rp.symlink_to(other)
    elif bad == 'hardlink':
        os.link(rp, tmp_path / 'linked.txt')
    else:
        raw = b'\xff' if bad == 'bad-text' else b' '
        rp.write_bytes(raw)
        row['response_sha256'] = collector.sha(raw)
    with pytest.raises((ValueError, OSError, UnicodeError)):
        preflight(args)
    assert not list((root / 'runs').iterdir())


@pytest.mark.parametrize('bad', ['unknown', 'duplicate', 'occupied', 'interrupted', 'empty',
                                 'wrong-workspace', 'wrong-format', 'too-many'])
def test_frozen_selection_rejects_nonmissing_and_invalid_slots(setup, bad):
    root, pin, _ = prepare(setup)
    value = spec(root, pin, 4)
    if bad == 'unknown':
        value['slot_ids'][0] = '0'*64
    elif bad == 'duplicate':
        value['slot_ids'][1] = value['slot_ids'][0]
    elif bad == 'occupied':
        ws.import_attempt(root, pin, value['slot_ids'][0], 'failed', confirmed=True)
    elif bad == 'interrupted':
        (root / 'runs' / value['slot_ids'][0]).mkdir(mode=0o700)
    elif bad == 'empty':
        value['slot_ids'] = []
    elif bad == 'wrong-workspace':
        value['workspace_sha256'] = '0'*64
    elif bad == 'wrong-format':
        value['format'] = 'unknown'
    else:
        value['slot_ids'] = [f'{i:064x}' for i in range(129)]
    with pytest.raises(ValueError):
        batch.freeze(root, pin, value, confirmed=True)


def test_unrelated_attempt_and_changed_receipt_refused(setup, tmp_path):
    root, pin, _ = prepare(setup)
    args = exchange(root, pin, tmp_path)
    respond(args, 0)
    import_all(args)
    row = args[-1]['rows'][0]
    row['elapsed_ms'] += 1
    with pytest.raises(ValueError, match='Existing batch receipt differs'):
        preflight(args)
    row['elapsed_ms'] -= 1
    outside = next(s for s in ws.status(root, pin)['slots']
                   if s['slot_id'] not in args[2]['specification']['slot_ids'])
    ws.import_attempt(root, pin, outside['slot_id'], 'failed', confirmed=True)
    with pytest.raises(ValueError, match='unrelated attempt'):
        preflight(args)


def test_preflight_and_import_require_independent_pins_and_confirmation(setup, tmp_path):
    root, pin, _ = prepare(setup)
    args = exchange(root, pin, tmp_path)
    respond(args, 0)
    with pytest.raises(ValueError):
        batch.preflight(*args, '0'*64, confirmed=True)
    with pytest.raises(ValueError):
        batch.preflight(*args, ab.digest(args[-1]))
    with pytest.raises(ValueError):
        batch.import_returns(*args, ab.digest(args[-1]), '0'*64, confirmed=True)
    assert not list((root / 'runs').iterdir())


def test_exact_cli_freeze_export_template_preflight_import(setup, tmp_path, capsys):
    root, pin, _ = prepare(setup)
    specification, plan, export_receipt, returns_path, declaration, preflight_path, import_receipt = (
        tmp_path / (name + '.json') for name in
        ('specification', 'plan', 'export', 'unused', 'declaration', 'preflight', 'import'))
    collector.save(specification, collector.encode(spec(root, pin, 2)))
    common = ['--workspace', str(root), '--workspace-sha256', pin, '--confirm-local']
    assert batch.main(['freeze', *common, '--specification', str(specification),
                       '--output', str(plan)]) == 0
    bp = capsys.readouterr().out.strip()
    frozen = ws.load_json(plan)
    assert frozen['batch_sha256'] == bp
    common += ['--batch', str(plan), '--batch-sha256', bp]
    requests, returns = tmp_path / 'requests', tmp_path / 'returns'
    returns.mkdir(mode=0o700)
    assert batch.main(['export', *common, '--output', str(requests),
                       '--receipt', str(export_receipt)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(export_receipt)['export_receipt_sha256']
    assert batch.main(['template', *common, '--output', str(declaration)]) == 0
    value = ws.load_json(declaration)
    assert capsys.readouterr().out.strip() == ab.digest(value)
    respond((root, pin, frozen, bp, requests, returns, value), 0)
    declaration.write_bytes(collector.encode(value))
    common += ['--requests', str(requests), '--returns', str(returns),
               '--declaration', str(declaration), '--declaration-sha256', ab.digest(value)]
    assert batch.main(['preflight', *common, '--output', str(preflight_path)]) == 0
    pf = capsys.readouterr().out.strip()
    assert ws.load_json(preflight_path)['preflight_sha256'] == pf
    assert batch.main(['import', *common, '--preflight-sha256', pf,
                       '--output', str(import_receipt)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(import_receipt)['import_receipt_sha256']
    assert ws.status(root, pin)['dispositions']['completed'] == 1
