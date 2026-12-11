"""Managed return import preserves exact original live batch requirements."""
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch_closure as closure
from evals import task_context_pilot_exchange_return as exchange_return
from evals import task_context_pilot_exchange_store as store
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_suite_batch as sb
from test_task_context_pilot_batch_planner import start
from test_task_context_pilot_exchange_store import initialize, proposal, inspect
from test_task_context_pilot_batch_history import external_attempt
from test_task_context_pilot_provider_suite import study, make_workspace, spec_for, joint_setup


def opened(base, tmp_path, **opts):
    root, head = initialize(base, tmp_path, **opts)
    head = store.export_next(*proposal(base, root, head, tmp_path / 'exchange', **opts),
                             confirmed=True, **opts)
    return root, head


def prepare(base, root, head, destination, *, partial=False):
    row = head['ledger']['exchanges'][-1]
    exchange = ws.private_dir(head['index'][row['exchange_id']]['exchange'])
    declarations = ws.load_json(exchange / 'returns-template.json')
    destination.mkdir(mode=0o700)
    for mid, declaration in declarations.items():
        folder = destination / mid
        folder.mkdir(mode=0o700)
        for i, item in enumerate(declaration['rows']):
            if partial and i != 0:
                continue
            if i == 1:
                item.update(status='timeout', elapsed_ms=1200)
            else:
                raw = (mid + ' retained response ' + str(i)).encode()
                item.update(status='completed', elapsed_ms=30, response_sha256=collector.sha(raw))
                collector.save(folder / (item['slot_id'] + '.response'), raw)
    pins = {mid: ab.digest(value) for mid, value in declarations.items()}
    return (*base, root, head['revision_sha256'], destination, declarations, pins)


def preflight(args, **opts):
    return exchange_return.preflight(*args, confirmed=True, **opts)


def import_approved(args, report, **opts):
    return exchange_return.import_approved(*args, report['managed_return_preflight_sha256'],
                                           confirmed=True, **opts)


def test_partial_then_complete_returns_without_reopening_exchange(study, tmp_path):
    base = start(study)
    root, head = opened(base, tmp_path)
    partial = prepare(base, root, head, tmp_path / 'partial', partial=True)
    before = preflight(partial)
    assert before['provider_slot_counts'] == {'already_imported_exactly': 0, 'ready_for_import': 2, 'pending': 4}
    assert before == preflight(partial)
    result = import_approved(partial, before)
    assert result['newly_imported_provider_slot_count'] == 2
    assert result['final_provider_slot_counts']['pending'] == 4
    assert not result['all_selected_slots_terminal']
    assert not result['execution_authorized'] and not result['atomic_import_verified']
    assert inspect(base, root, head)['ledger_audit']['outstanding_exchange']['state'] == 'partially_returned'
    with pytest.raises(ValueError, match='preflight changed'):
        import_approved(partial, before)
    full = prepare(base, root, head, tmp_path / 'full')
    current = preflight(full)
    assert current['provider_slot_counts'] == {'already_imported_exactly': 2, 'ready_for_import': 4, 'pending': 0}
    result = import_approved(full, current)
    assert result['newly_imported_provider_slot_count'] == 4
    assert result['all_selected_slots_terminal']
    assert result['independent_closure_still_required']
    assert not inspect(base, root, head)['next_export_permitted_under_managed_store']
    final = preflight(full)
    assert final['managed_return_preflight_sha256'] == result['final_managed_preflight_sha256']
    noop = import_approved(full, final)
    assert noop['newly_imported_provider_slot_count'] == 0
    ref = head['ledger']['exchanges'][-1]
    exchange = root.parent / 'exchange'
    report = closure.close(*base, exchange, ref['batch_planner_preview_sha256'],
                           ref['planner_export_sha256'], *full[-3:], confirmed=True)
    assert report['terminal_provider_slot_count'] == 6


@pytest.mark.parametrize('which', ['pin', 'changed-return', 'declaration-pin', 'changed-request',
                                  'unrelated', 'interrupted', 'stale-head', 'lock'])
def test_managed_import_refuses_changed_original_inputs(study, tmp_path, which):
    base = start(study)
    root, head = opened(base, tmp_path)
    args = list(prepare(base, root, head, tmp_path / 'returns'))
    before = preflight(args)
    pin = before['managed_return_preflight_sha256']
    if which == 'pin':
        pin = '0'*64
    elif which == 'changed-return':
        next(args[5].glob('*/*.response')).write_bytes(b'changed')
    elif which == 'declaration-pin':
        args[7]['provider_a'] = '0'*64
    elif which == 'changed-request':
        next((tmp_path / 'exchange' / 'requests').glob('*/*.request')).write_bytes(b'changed')
    elif which == 'unrelated':
        external_attempt(base, 'provider_a')
    elif which == 'interrupted':
        external_attempt(base, 'provider_a', interrupted=True)
    elif which == 'stale-head':
        args[4] = ws.load_json(root / 'revisions' / '000000.json')['revision_sha256']
    else:
        (root / 'lock').mkdir(mode=0o700)
    with pytest.raises((ValueError, OSError)):
        exchange_return.import_approved(*args, pin, confirmed=True)
    for member in base[1]['members']:
        state = ws.status(base[0][member['member_id']], member['workspace_sha256'])
        selected = {row['slot_id'] for m in before['original_suite_preflight']['member_preflights']
                    if m['member_id'] == member['member_id'] for row in m['preflight']['rows']}
        assert all(r['status'] == 'missing' for r in state['slots'] if r['slot_id'] in selected)


def test_partial_filesystem_import_requires_new_exact_preflight(study, tmp_path, monkeypatch):
    base = start(study)
    root, head = opened(base, tmp_path)
    args = prepare(base, root, head, tmp_path / 'returns')
    before = preflight(args)
    original = sb.batch.import_returns
    calls = []
    def interrupted(*a, **k):
        if calls:
            raise OSError('synthetic interruption between provider imports')
        calls.append(True)
        return original(*a, **k)
    with monkeypatch.context() as m:
        m.setattr(sb.batch, 'import_returns', interrupted)
        with pytest.raises(OSError):
            import_approved(args, before)
    current = preflight(args)
    assert current['provider_slot_counts']['already_imported_exactly'] == 3
    assert current['provider_slot_counts']['ready_for_import'] == 3
    with pytest.raises(ValueError, match='preflight changed'):
        import_approved(args, before)
    result = import_approved(args, current)
    assert result['newly_imported_provider_slot_count'] == 3
    assert result['all_selected_slots_terminal']


def test_joint_required_scope_not_bypassed(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    opts = {'source_inputs': sources, 'options': checks.options}
    base = start(study, **opts)
    root, head = opened(base, tmp_path, **opts)
    args = prepare(base, root, head, tmp_path / 'returns')
    with pytest.raises(ValueError):
        preflight(args)
    report = preflight(args, **opts)
    assert import_approved(args, report, **opts)['all_selected_slots_terminal']


def test_cli_preflight_import_and_current_report_verification(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    base = start((roots, pins, spec_for(roots, pins)))
    root, head = opened(base, tmp_path)
    args = prepare(base, root, head, tmp_path / 'returns')
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    common = ['--members', str(members), '--suite', write('suite', base[1]),
              '--suite-sha256', base[2], '--store', str(root),
              '--head-sha256', head['revision_sha256'], '--returns', str(args[5]),
              '--declarations', write('declarations', args[6]),
              '--declaration-pins', write('pins', args[7]), '--confirm-local']
    report = tmp_path / 'preflight.json'
    assert exchange_return.main(['preflight', *common, '--output', str(report)]) == 0
    pin = capsys.readouterr().out.strip()
    assert exchange_return.main(['preflight', *common, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == pin
    result = tmp_path / 'import.json'
    assert exchange_return.main(['import-approved', *common, '--preflight-sha256', pin,
                                 '--output', str(result)]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == ws.load_json(result)['managed_return_import_sha256']
    assert ws.load_json(result)['all_selected_slots_terminal']
    with pytest.raises(SystemExit) as exc:
        exchange_return.main(['preflight', *common, '--verify-report', str(report)])
    assert exc.value.code == 2
