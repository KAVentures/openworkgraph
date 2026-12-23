"""Managed closure packages preserve the original live and historical contracts."""
import shutil

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_exchange_closure_package as package
from evals import task_context_pilot_exchange_history_bundle as history_bundle
from evals import task_context_pilot_exchange_store as store
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_batch_planner import start
from test_task_context_pilot_exchange_return import opened, prepare, preflight, import_approved
from test_task_context_pilot_exchange_store import proposal, inspect
from test_task_context_pilot_batch_history import external_attempt
from test_task_context_pilot_provider_suite import study, make_workspace, spec_for, joint_setup


def collected(base, root, head, directory, **opts):
    args = prepare(base, root, head, directory)
    import_approved(args, preflight(args, **opts), **opts)
    return args


def prepared(args, target, **opts):
    return package.prepare(*args, target, confirmed=True, **opts)


def record(args, target, receipt, **opts):
    return package.record_approved(*args[:5], target, receipt['managed_closure_package_sha256'],
                                   confirmed=True, **opts)


def test_separate_approval_and_historical_verification(study, tmp_path):
    base = start(study)
    root, head = opened(base, tmp_path)
    args = collected(base, root, head, tmp_path / 'returns')
    target = tmp_path / 'closure'
    receipt = prepared(args, target)
    pin = receipt['managed_closure_package_sha256']
    assert set(p.name for p in target.iterdir()) == set(package.FILES)
    assert receipt['terminal_provider_slot_count'] == 6
    assert receipt['original_terminal_receipt_population_reconciled']
    assert not receipt['execution_authorized']
    assert package.verify_open(*args[:5], target, pin, confirmed=True) == receipt
    assert inspect(base, root, head)['ledger_audit']['outstanding_exchange']['state'] == 'terminal_awaiting_independent_closure'
    with pytest.raises(ValueError):
        package.verify_recorded(*args[:5], target, pin, confirmed=True)
    closed = record(args, target, receipt)
    assert closed['sequence'] == head['sequence'] + 1
    assert closed['ledger']['exchanges'][-1]['closed_exchange_sha256'] == receipt['original_closed_exchange_sha256']
    assert package.verify_recorded(*base, root, closed['revision_sha256'], target, pin, confirmed=True) == receipt
    with pytest.raises(ValueError):
        record(args, target, receipt)
    second = store.export_next(*proposal(base, root, closed, tmp_path / 'second', 'second'), confirmed=True)
    second_args = collected(base, root, second, tmp_path / 'second-returns')
    second_target = tmp_path / 'second-closure'
    second_receipt = prepared(second_args, second_target)
    final = record(second_args, second_target, second_receipt)
    assert package.verify_recorded(*base, root, final['revision_sha256'], target, pin, confirmed=True) == receipt
    report = history_bundle.export(*base, root, final['revision_sha256'], tmp_path / 'history', confirmed=True)
    assert report['declared_exchange_count'] == 2
    assert report['covered_terminal_provider_slots'] == 12


@pytest.mark.parametrize('which', ['unimported', 'partial', 'unrelated', 'interrupted'])
def test_nonterminal_or_invalid_live_state_cannot_prepare(study, tmp_path, which):
    base = start(study)
    root, head = opened(base, tmp_path)
    args = prepare(base, root, head, tmp_path / 'returns', partial=which == 'partial')
    if which != 'unimported':
        import_approved(args, preflight(args))
    if which == 'unrelated':
        external_attempt(base, 'provider_a')
    elif which == 'interrupted':
        external_attempt(base, 'provider_a', interrupted=True)
    target = tmp_path / 'closure'
    with pytest.raises(ValueError):
        prepared(args, target)
    assert not target.exists()


@pytest.mark.parametrize('which', ['package-pin', 'closed', 'declarations', 'index', 'receipt',
                                  'return', 'extra-file', 'stale-head', 'lock', 'unrelated'])
def test_changed_package_or_state_cannot_record(study, tmp_path, which):
    base = start(study)
    root, head = opened(base, tmp_path)
    args = list(collected(base, root, head, tmp_path / 'returns'))
    target = tmp_path / 'closure'
    receipt = prepared(args, target)
    if which == 'package-pin':
        receipt['managed_closure_package_sha256'] = '0'*64
    elif which == 'return':
        next(args[5].glob('*/*.response')).write_bytes(b'changed')
    elif which == 'extra-file':
        collector.save(target / 'unexpected.json', b'{}')
    elif which == 'stale-head':
        args[4] = ws.load_json(root / 'revisions' / '000000.json')['revision_sha256']
    elif which == 'lock':
        (root / 'lock').mkdir(mode=0o700)
    elif which == 'unrelated':
        external_attempt(base, 'provider_a')
    else:
        name = {'closed': 'closed.json', 'declarations': 'declarations.json',
                'index': 'closure-entry.json', 'receipt': 'closure-package.json'}[which]
        (target / name).write_bytes(b'{}')
    with pytest.raises((ValueError, KeyError, OSError)):
        record(args, target, receipt)
    assert not (root / 'revisions' / '000002.json').exists()


def test_joint_required_scope_not_bypassed(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    opts = {'source_inputs': sources, 'options': checks.options}
    base = start(study, **opts)
    root, head = opened(base, tmp_path, **opts)
    args = collected(base, root, head, tmp_path / 'returns', **opts)
    target = tmp_path / 'closure'
    with pytest.raises(ValueError):
        prepared(args, target)
    receipt = prepared(args, target, **opts)
    closed = record(args, target, receipt, **opts)
    assert package.verify_recorded(*base, root, closed['revision_sha256'], target,
                                   receipt['managed_closure_package_sha256'], confirmed=True, **opts) == receipt


def test_cli_prepare_verify_record_and_historical_verify(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    base = start((roots, pins, spec_for(roots, pins)))
    root, head = opened(base, tmp_path)
    args = collected(base, root, head, tmp_path / 'returns')
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    target = tmp_path / 'closure'
    common = ['--members', str(members), '--suite', write('suite', base[1]),
              '--suite-sha256', base[2], '--store', str(root),
              '--bundle', str(target), '--confirm-local']
    flags = ['--head-sha256', head['revision_sha256']]
    assert package.main(['prepare', *common, *flags, '--returns', str(args[5]),
                         '--declarations', write('declarations', args[6]),
                         '--declaration-pins', write('pins', args[7])]) == 0
    pin = capsys.readouterr().out.strip()
    flags.extend(('--package-sha256', pin))
    assert package.main(['verify-open', *common, *flags]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert package.main(['record-approved', *common, *flags]) == 0
    new_pin = capsys.readouterr().out.strip()
    assert package.main(['verify-recorded', *common, '--head-sha256', new_pin,
                         '--package-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
