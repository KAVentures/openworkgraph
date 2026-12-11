"""Single-operator exchange custody without implied transmission or retries."""
import copy
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch_closure as closure
from evals import task_context_pilot_batch_planner as planner
from evals import task_context_pilot_exchange_ledger as ledger
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_batch_closure import import_all
from test_task_context_pilot_batch_history import external_attempt
from test_task_context_pilot_batch_planner import start, spec
from test_task_context_pilot_provider_suite import study, make_workspace, spec_for, joint_setup


def empty(base):
    return ledger.specification(base[2], []), {}


def audit(base, state, entries, **opts):
    return ledger.audit(*base, state, ab.digest(state), entries, confirmed=True, **opts)


def export(base, state, entries, path, eid='first', **opts):
    original = audit(base, state, entries, **opts)
    proposed = planner.preview(*base, spec(base, blocks=1), confirmed=True, **opts)
    return ledger.export_next(
        *base, state, ab.digest(state), entries, original['exchange_ledger_audit_sha256'],
        eid, proposed, proposed['batch_planner_preview_sha256'], path, confirmed=True, **opts)


def returns(base, state, entries, path, *, partial=False, **opts):
    ref = state['exchanges'][-1]
    directory = entries[ref['exchange_id']]['exchange']
    plan = ws.load_json(directory / 'suite-batch.json')
    declarations = ws.load_json(directory / 'returns-template.json')
    path.mkdir(mode=0o700)
    for mid, declaration in declarations.items():
        folder = path / mid
        folder.mkdir(mode=0o700)
        for i, row in enumerate(declaration['rows']):
            if partial and i != 0:
                continue
            if i == 1:
                row.update(status='timeout', elapsed_ms=1200)
            else:
                raw = (mid + ' retained response ' + str(i)).encode()
                row.update(status='completed', elapsed_ms=30, response_sha256=collector.sha(raw))
                collector.save(folder / (row['slot_id'] + '.response'), raw)
    pins = {mid: ab.digest(value) for mid, value in declarations.items()}
    import_all((*base, plan, plan['suite_batch_sha256'], directory / 'requests',
                path, declarations, pins), **opts)
    if partial:
        return None
    closed = closure.close(*base, directory, ref['batch_planner_preview_sha256'],
                           ref['planner_export_sha256'], path, declarations, pins,
                           confirmed=True, **opts)
    return {'exchange': directory, 'returns': path, 'declarations': declarations,
            'declaration_pins': pins, 'closed': closed}


def record(base, state, entries, entry, **opts):
    return ledger.record_closure(*base, state, ab.digest(state), entries, entry,
                                 entry['closed']['closed_exchange_sha256'], confirmed=True, **opts)


def test_sequential_exchange_custody_and_independent_closure(study, tmp_path):
    base = start(study)
    state, entries = empty(base)
    assert audit(base, state, entries)['next_export_permitted_under_declared_ledger']
    state, entries, report = export(base, state, entries, tmp_path / 'exchange1')
    assert report['outstanding_exchange']['state'] == 'outstanding_no_local_receipts'
    assert report['outstanding_exchange']['selected_dispositions']['missing'] == 6
    assert not report['next_export_permitted_under_declared_ledger']
    assert not report['distributed_reservation_created']
    assert not report['execution_authorized']
    assert report == audit(base, state, entries)
    with pytest.raises(ValueError, match='Close the outstanding'):
        export(base, state, entries, tmp_path / 'blocked', 'second')
    assert not (tmp_path / 'blocked').exists()
    entry = returns(base, state, entries, tmp_path / 'returns1')
    report = audit(base, state, entries)
    assert report['outstanding_exchange']['state'] == 'terminal_awaiting_independent_closure'
    assert report['outstanding_exchange']['selected_dispositions']['timeout'] == 2
    assert not report['next_export_permitted_under_declared_ledger']
    state, entries, report = record(base, state, entries, entry)
    assert report['closed_exchange_count'] == 1
    assert report['next_export_permitted_under_declared_ledger']
    state, entries, report = export(base, state, entries, tmp_path / 'exchange2', 'second')
    assert report['declared_exchange_count'] == 2 and report['closed_exchange_count'] == 1
    entry = returns(base, state, entries, tmp_path / 'returns2')
    state, entries, report = record(base, state, entries, entry)
    assert report['closed_exchange_count'] == 2 and report['outstanding_exchange'] is None
    assert not report['declared_history_complete_verified']
    assert report == audit(base, state, entries)


def test_partial_return_never_permits_new_export(study, tmp_path):
    base = start(study)
    state, entries, _ = export(base, *empty(base), tmp_path / 'exchange')
    returns(base, state, entries, tmp_path / 'partial', partial=True)
    report = audit(base, state, entries)
    assert report['outstanding_exchange']['state'] == 'partially_returned'
    assert report['outstanding_exchange']['selected_dispositions']['completed'] == 2
    assert report['outstanding_exchange']['selected_dispositions']['missing'] == 4
    with pytest.raises(ValueError, match='Close the outstanding'):
        export(base, state, entries, tmp_path / 'blocked', 'second')


@pytest.mark.parametrize('which', ['unrelated', 'interrupted'])
def test_live_baseline_conflict_is_reported_without_repair(study, tmp_path, which):
    base = start(study)
    state, entries, _ = export(base, *empty(base), tmp_path / 'exchange')
    if which == 'unrelated':
        sid = external_attempt(base, 'provider_a')
    else:
        report = audit(base, state, entries)
        sid = report['outstanding_exchange']['members'][0]['selected_slots'][0]['slot_id']
        (base[0]['provider_a'] / 'runs' / sid).mkdir(mode=0o700)
    report = audit(base, state, entries)
    assert report['outstanding_exchange']['state'] == 'live_baseline_conflict_requires_review'
    member = report['outstanding_exchange']['members'][0]
    assert member['original_live_baseline_conflict']
    key = 'unrelated_new_terminal_slot_ids' if which == 'unrelated' else 'new_interrupted_slot_ids'
    assert sid in member[key]
    assert not report['next_export_permitted_under_declared_ledger']
    assert not report['execution_authorized']


@pytest.mark.parametrize('which', ['ledger-pin', 'audit-pin', 'preview-pin', 'stale-audit',
                                  'changed-request', 'extra-index', 'fabricated-closure', 'duplicate-id'])
def test_exact_pins_and_custody_are_mandatory(study, tmp_path, which):
    base = start(study)
    state, entries = empty(base)
    if which in ('ledger-pin', 'audit-pin', 'preview-pin', 'stale-audit'):
        report = audit(base, state, entries)
        proposed = planner.preview(*base, spec(base, blocks=1), confirmed=True)
        args = [*base, state, ab.digest(state), entries, report['exchange_ledger_audit_sha256'],
                'first', proposed, proposed['batch_planner_preview_sha256'], tmp_path / 'exchange']
        if which == 'stale-audit':
            external_attempt(base, 'provider_a')
        else:
            args[{'ledger-pin': 4, 'audit-pin': 6, 'preview-pin': 9}[which]] = '0'*64
        with pytest.raises(ValueError):
            ledger.export_next(*args, confirmed=True)
        assert not (tmp_path / 'exchange').exists()
        return
    state, entries, _ = export(base, state, entries, tmp_path / 'exchange')
    if which == 'changed-request':
        next((entries['first']['exchange'] / 'requests').glob('*/*.request')).write_bytes(b'changed')
    elif which == 'extra-index':
        entries['other'] = entries['first']
    elif which == 'fabricated-closure':
        entries['first']['closed'] = {'closed_exchange_sha256': '0'*64}
    else:
        state['exchanges'].append({**state['exchanges'][0], 'exchange_id': 'FIRST'})
    with pytest.raises((ValueError, KeyError, OSError)):
        audit(base, state, entries)


def test_changed_closure_cannot_reopen_export_gate(study, tmp_path):
    base = start(study)
    state, entries, _ = export(base, *empty(base), tmp_path / 'exchange')
    entry = returns(base, state, entries, tmp_path / 'returns')
    bad = copy.deepcopy(entry)
    bad['closed']['execution_authorized'] = True
    with pytest.raises(ValueError):
        record(base, state, entries, bad)
    assert not audit(base, state, entries)['next_export_permitted_under_declared_ledger']


def test_joint_required_scope_is_preserved(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    opts = {'source_inputs': sources, 'options': checks.options}
    base = start(study, **opts)
    with pytest.raises(ValueError):
        audit(base, *empty(base))
    state, entries, _ = export(base, *empty(base), tmp_path / 'exchange', **opts)
    entry = returns(base, state, entries, tmp_path / 'returns', **opts)
    state, entries, report = record(base, state, entries, entry, **opts)
    assert report['closed_exchange_count'] == 1
    assert not report['business_outcomes_verified']


def test_cli_initialization_export_audit_and_closure(tmp_path, capsys):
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
    first, first_index = tmp_path / 'ledger0.json', tmp_path / 'index0.json'
    assert ledger.main(['initialize', *common, '--next-ledger', str(first),
                        '--next-index', str(first_index)]) == 0
    pin = capsys.readouterr().out.strip()
    flags = ['--ledger', str(first), '--ledger-sha256', pin, '--index', str(first_index)]
    report_path = tmp_path / 'audit0.json'
    assert ledger.main(['audit', *common, *flags, '--output', str(report_path)]) == 0
    ap = capsys.readouterr().out.strip()
    proposed = planner.preview(*base, spec(base, blocks=1), confirmed=True)
    second, second_index = tmp_path / 'ledger1.json', tmp_path / 'index1.json'
    directory = tmp_path / 'exchange'
    assert ledger.main(['export-next', *common, *flags, '--audit-sha256', ap,
                        '--exchange-id', 'first', '--preview', write('preview', proposed),
                        '--preview-sha256', proposed['batch_planner_preview_sha256'],
                        '--exchange', str(directory), '--next-ledger', str(second),
                        '--next-index', str(second_index)]) == 0
    pin = capsys.readouterr().out.strip()
    state = ws.load_json(second)
    assert ab.digest(state) == pin
    flags = ['--ledger', str(second), '--ledger-sha256', pin, '--index', str(second_index)]
    entries = {'first': {'exchange': directory, **dict.fromkeys(ledger.ENTRY_FIELDS[1:])}}
    entry = returns(base, state, entries, tmp_path / 'returns')
    closure_entry = {k: str(v) if k in ('exchange', 'returns') else write(k, v)
                     for k, v in entry.items()}
    third, third_index = tmp_path / 'ledger2.json', tmp_path / 'index2.json'
    assert ledger.main(['record-closure', *common, *flags,
                        '--closure-entry', write('closure-entry', closure_entry),
                        '--closed-sha256', entry['closed']['closed_exchange_sha256'],
                        '--next-ledger', str(third), '--next-index', str(third_index)]) == 0
    pin = capsys.readouterr().out.strip()
    flags = ['--ledger', str(third), '--ledger-sha256', pin, '--index', str(third_index)]
    report_path = tmp_path / 'audit2.json'
    assert ledger.main(['audit', *common, *flags, '--output', str(report_path)]) == 0
    digest = capsys.readouterr().out.strip()
    assert ws.load_json(report_path)['closed_exchange_count'] == 1
    assert ledger.main(['audit', *common, *flags, '--verify-report', str(report_path)]) == 0
    assert capsys.readouterr().out.strip() == digest
