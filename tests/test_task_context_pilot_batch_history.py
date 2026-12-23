"""Closed history reconciles exact original receipts without inferring chronology."""
import copy
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch_history as history
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_batch_closure import exchange, import_all, close
from test_task_context_pilot_batch_planner import start
from test_task_context_pilot_provider_suite import study, make_workspace, spec_for


def completed(base, path, eid):
    args, import_args = exchange(base, path)
    import_all(import_args)
    closed = close(args)
    row = {'exchange_id': eid, 'closed_exchange_sha256': closed['closed_exchange_sha256'],
           'batch_planner_preview_sha256': args[4], 'planner_export_sha256': args[5]}
    entry = {'exchange': args[3], 'returns': args[6], 'declarations': args[7],
             'declaration_pins': args[8], 'closed': closed}
    return row, entry


def external_attempt(base, mid, *, interrupted=False):
    roots, frozen, _ = base
    member = next(m for m in frozen['members'] if m['member_id'] == mid)
    root, pin = roots[mid], member['workspace_sha256']
    row = next(r for r in ws.status(root, pin)['slots']
               if r['status'] == 'missing' and r['case_id'] not in frozen['holdout_case_ids'])
    if interrupted:
        (root / 'runs' / row['slot_id']).mkdir(mode=0o700)
    else:
        ws.import_attempt(root, pin, row['slot_id'], 'failed', confirmed=True)
    return row['slot_id']


def audit(base, rows, entries):
    spec = history.specification(base[2], rows)
    return history.audit(*base, spec, ab.digest(spec), entries, confirmed=True)


def two(base, tmp_path):
    a, ae = completed(base, tmp_path / 'first', 'first')
    b, be = completed(base, tmp_path / 'second', 'second')
    return [a, b], {'first': ae, 'second': be}


def test_complete_history_retains_exact_continuity(study, tmp_path):
    base = start(study)
    rows, entries = two(base, tmp_path)
    result = audit(base, rows, entries)
    assert result['decision'] == 'closed_exchange_coverage_review_required'
    assert result['current_terminal_provider_slots'] == result['covered_terminal_provider_slots'] == 12
    assert result['uncovered_terminal_provider_slots'] == 0
    assert result['all_current_terminal_receipts_covered']
    assert not result['complete_planned_attempt_population_verified']
    assert not result['trusted_chronology_verified'] and not result['execution_authorized']
    assert result == audit(base, rows, entries)
    assert all(m['current_terminal_receipt_count'] == 6 for m in result['members'])


def test_separate_preexisting_between_and_after_receipts(study, tmp_path):
    base = start(study)
    preexisting = external_attempt(base, 'provider_a')
    a, ae = completed(base, tmp_path / 'first', 'first')
    between = external_attempt(base, 'provider_a')
    b, be = completed(base, tmp_path / 'second', 'second')
    after = external_attempt(base, 'provider_a')
    interrupted = external_attempt(base, 'provider_b', interrupted=True)
    report = audit(base, [a, b], {'first': ae, 'second': be})
    assert report['decision'] == 'additional_evidence_required'
    assert report['uncovered_terminal_provider_slots'] == 3
    assert report['covered_terminal_provider_slots'] == 12
    assert report['current_terminal_provider_slots'] == 15
    a, b = report['members']
    assert [r['slot_id'] for r in a['initial_baseline_untracked_receipts']] == [preexisting]
    assert [r['slot_id'] for r in a['between_exchanges_untracked_receipts']] == [between]
    assert [r['slot_id'] for r in a['after_last_exchange_untracked_receipts']] == [after]
    assert b['current_interrupted_slot_ids'] == [interrupted]


@pytest.mark.parametrize('bad', ['reverse', 'duplicate', 'missing', 'extra', 'wrong-pin',
                                 'changed-return', 'shared-directory', 'wrong-spec-pin'])
def test_ordered_history_requires_every_exact_retained_closure(study, tmp_path, bad):
    base = start(study)
    rows, entries = two(base, tmp_path)
    if bad == 'reverse':
        rows.reverse()
    elif bad == 'duplicate':
        rows[1]['closed_exchange_sha256'] = rows[0]['closed_exchange_sha256']
    elif bad == 'missing':
        entries.pop('second')
    elif bad == 'extra':
        entries['other'] = entries['second']
    elif bad == 'wrong-pin':
        rows[1]['closed_exchange_sha256'] = '0'*64
    elif bad == 'changed-return':
        next(entries['first']['returns'].glob('*/*.response')).write_bytes(b'changed')
    elif bad == 'shared-directory':
        entries['second']['returns'] = entries['first']['returns']
    with pytest.raises((ValueError, KeyError, OSError)):
        if bad == 'wrong-spec-pin':
            spec = history.specification(base[2], rows)
            history.audit(*base, spec, '0'*64, entries, confirmed=True)
        else:
            audit(base, rows, entries)


def test_incomplete_declared_history_visible(study, tmp_path):
    base = start(study)
    rows, entries = two(base, tmp_path)
    report = audit(base, rows[:1], {'first': entries['first']})
    assert report['covered_terminal_provider_slots'] == 6
    assert report['uncovered_terminal_provider_slots'] == 6
    assert report['decision'] == 'additional_evidence_required'
    assert all(len(m['after_last_exchange_untracked_receipts']) == 3 for m in report['members'])


def test_cli_reproduces_exact_current_history(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    base = start((roots, pins, spec_for(roots, pins)))
    rows, entries = two(base, tmp_path)
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    index = {eid: {k: str(v) if k in ('exchange', 'returns') else write(eid + '-' + k, v)
                   for k, v in entry.items()} for eid, entry in entries.items()}
    spec = history.specification(base[2], rows)
    common = ['--members', str(members), '--suite', write('suite', base[1]),
              '--suite-sha256', base[2], '--specification', write('spec', spec),
              '--specification-sha256', ab.digest(spec), '--index', write('index', index),
              '--confirm-local']
    report = tmp_path / 'report.json'
    assert history.main([*common, '--output', str(report)]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ws.load_json(report)['closed_exchange_history_sha256']
    assert history.main([*common, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == pin
    external_attempt(base, 'provider_a')
    with pytest.raises(SystemExit) as exc:
        history.main([*common, '--verify-report', str(report)])
    assert exc.value.code == 2
