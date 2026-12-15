"""Closed exchanges retain exact returned receipts without weakening live import."""
import copy
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch_closure as closure
from evals import task_context_pilot_batch_planner as planner
from evals import task_context_pilot_suite_batch as sb
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_batch_planner import start, spec
from test_task_context_pilot_provider_suite import study, joint_setup, make_workspace, spec_for


def exchange(base, parent, *, pending=False, opts=None):
    opts = opts or {}
    parent.mkdir(mode=0o700)
    proposed = planner.preview(*base, spec(base, blocks=1), confirmed=True, **opts)
    pp = proposed['batch_planner_preview_sha256']
    directory = parent / 'exchange'
    exported = planner.export(*base, proposed, pp, directory, confirmed=True, **opts)
    ep = exported['planner_export_sha256']
    plan = ws.load_json(directory / 'suite-batch.json')
    declarations = ws.load_json(directory / 'returns-template.json')
    returns = parent / 'returns'
    returns.mkdir(mode=0o700)
    for mid, declaration in declarations.items():
        folder = returns / mid
        folder.mkdir(mode=0o700)
        for i, row in enumerate(declaration['rows']):
            if pending and i == 0:
                continue
            if i == 1:
                row.update(status='timeout', elapsed_ms=1200)
                continue
            raw = (mid + ' retained response ' + str(i)).encode()
            row.update(status='completed', elapsed_ms=30, response_sha256=collector.sha(raw))
            collector.save(folder / (row['slot_id'] + '.response'), raw)
    pins = {mid: ab.digest(value) for mid, value in declarations.items()}
    args = (*base, plan, plan['suite_batch_sha256'], directory / 'requests', returns, declarations, pins)
    return (*base, directory, pp, ep, returns, declarations, pins), args


def import_all(args, **opts):
    preflight = sb.preflight(*args, confirmed=True, **opts)
    return sb.import_returns(*args, preflight['suite_preflight_sha256'], confirmed=True, **opts)


def close(args, **opts):
    return closure.close(*args, confirmed=True, **opts)


def verify(args, report, **opts):
    return closure.verify(*args, report, report['closed_exchange_sha256'], confirmed=True, **opts)


def test_closed_exchange_survives_later_batch_without_weakening_live_import(study, tmp_path):
    base = start(study)
    first, first_import = exchange(base, tmp_path / 'first')
    result = import_all(first_import)
    report = close(first)
    assert report['closing_suite_preflight_sha256'] == result['final_suite_preflight_sha256']
    assert report['terminal_provider_slot_count'] == 6
    assert report['selected_tuple_count'] == 3
    assert report['all_selected_terminal_receipts_match']
    assert not report['business_outcomes_verified'] and not report['execution_authorized']
    assert sum(r['status'] == 'timeout' for m in report['members'] for r in m['selected_receipts']) == 2
    assert report == verify(first, report)
    second, second_import = exchange(base, tmp_path / 'second')
    import_all(second_import)
    report2 = close(second)
    assert report2['closed_exchange_sha256'] != report['closed_exchange_sha256']
    assert verify(first, report) == report
    assert verify(second, report2) == report2
    # The original live verifier must remain strict.
    with pytest.raises(ValueError):
        sb.preflight(*first_import, confirmed=True)
    with pytest.raises(ValueError):
        close(first)


def test_pending_and_unimported_returns_cannot_close(study, tmp_path):
    base = start(study)
    first, args = exchange(base, tmp_path / 'first', pending=True)
    with pytest.raises(ValueError):
        close(first)
    import_all(args)
    with pytest.raises(ValueError, match='pending'):
        close(first)


@pytest.mark.parametrize('bad', ['closure-pin', 'closure', 'response', 'request',
                                 'declaration-pin', 'extra-file', 'selected-receipt',
                                 'baseline-receipt'])
def test_exact_history_and_baseline_receipt_custody(study, tmp_path, bad):
    base = start(study)
    first, first_import = exchange(base, tmp_path / 'first')
    import_all(first_import)
    first_report = close(first)
    second, second_import = exchange(base, tmp_path / 'second')
    import_all(second_import)
    report = close(second)
    args = list(second)
    pin = report['closed_exchange_sha256']
    if bad == 'closure-pin':
        pin = '0'*64
    elif bad == 'closure':
        report['execution_authorized'] = True
    elif bad == 'response':
        next(args[6].glob('*/*.response')).write_bytes(b'changed')
    elif bad == 'request':
        next((args[3] / 'requests').glob('*/*.request')).write_bytes(b'changed')
    elif bad == 'declaration-pin':
        args[8]['provider_a'] = '0'*64
    elif bad == 'extra-file':
        collector.save(args[6] / 'provider_a' / 'extra.response', b'changed')
    elif bad == 'selected-receipt':
        sid = report['members'][0]['selected_receipts'][0]['slot_id']
        shutil.rmtree(base[0]['provider_a'] / 'runs' / sid)
    else:
        sid = first_report['members'][0]['selected_receipts'][0]['slot_id']
        shutil.rmtree(base[0]['provider_a'] / 'runs' / sid)
    with pytest.raises((ValueError, KeyError, OSError)):
        closure.verify(*args, report, pin, confirmed=True)


def test_declared_prior_interruption_not_re_attested(study, tmp_path):
    base = start(study)
    member = base[1]['members'][0]
    root, pin = base[0][member['member_id']], member['workspace_sha256']
    dev = next(row for row in ws.status(root, pin)['slots'] if row['case_id'] not in base[1]['holdout_case_ids'])
    interrupted = root / 'runs' / dev['slot_id']
    interrupted.mkdir(mode=0o700)
    first, args = exchange(base, tmp_path / 'first')
    import_all(args)
    report = close(first)
    assert dev['slot_id'] in report['members'][0]['baseline_interrupted_slot_ids']
    assert not report['historical_interruption_attested']
    # Manual cleanup is deliberately outside this module; the historic
    # closure retains the original declaration, not a claim about today.
    interrupted.rmdir()
    assert verify(first, report) == report
    with pytest.raises(ValueError):
        close(first)


def test_joint_required_scope_not_bypassed(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    opts = {'source_inputs': sources, 'options': checks.options}
    base = start(study, **opts)
    first, args = exchange(base, tmp_path / 'first', opts=opts)
    import_all(args, **opts)
    report = close(first, **opts)
    assert verify(first, report, **opts) == report
    with pytest.raises(ValueError):
        verify(first, report)


def test_cli_close_and_verify_after_later_attempts(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    base = start((roots, pins, spec_for(roots, pins)))
    args, import_args = exchange(base, tmp_path / 'first')
    import_all(import_args)
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    common = ['--members', str(members), '--suite', write('suite', base[1]),
              '--suite-sha256', base[2], '--exchange', str(args[3]),
              '--preview-sha256', args[4], '--export-sha256', args[5],
              '--returns', str(args[6]), '--declarations', write('declarations', args[7]),
              '--declaration-pins', write('pins', args[8]), '--confirm-local']
    closed = tmp_path / 'closed.json'
    assert closure.main(['close', *common, '--output', str(closed)]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ws.load_json(closed)['closed_exchange_sha256']
    _, next_import = exchange(base, tmp_path / 'second')
    import_all(next_import)
    assert closure.main(['verify', *common, '--closed', str(closed), '--closed-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
