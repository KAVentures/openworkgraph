"""Managed closure history projects into the exact original acceptance contract."""
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_exchange_history_bundle as bundle
from evals import task_context_pilot_exchange_store as store
from evals import task_context_pilot_batch_history as history
from evals import task_context_pilot_history_acceptance as acceptance
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_batch_planner import start
from test_task_context_pilot_exchange_store import initialize, proposal, closure_entry
from test_task_context_pilot_batch_history import external_attempt
from test_task_context_pilot_history_acceptance import policy, review_args
from test_task_context_pilot_provider_suite import study, make_workspace, spec_for, joint_setup


def close_next(base, root, head, tmp_path, eid='first', **opts):
    head = store.export_next(*proposal(base, root, head, tmp_path / (eid + '-exchange'), eid, **opts),
                             confirmed=True, **opts)
    raw, pin = closure_entry(head, base, tmp_path / (eid + '-returns'), **opts)
    return store.record_closure(*base, root, head['revision_sha256'], raw, pin,
                                confirmed=True, **opts)


def prepare(base, tmp_path, **opts):
    root, head = initialize(base, tmp_path, **opts)
    head = close_next(base, root, head, tmp_path, **opts)
    return root, head


def export(base, root, head, destination, **opts):
    return bundle.export(*base, root, head['revision_sha256'], destination, confirmed=True, **opts)


def verify(base, root, head, destination, report, **opts):
    return bundle.verify(*base, root, head['revision_sha256'], destination,
                         report['managed_history_bundle_sha256'], confirmed=True, **opts)


def test_closed_bundle_is_exact_input_to_original_history_acceptance(study, tmp_path):
    base = start(study)
    pol = policy(base, 'all_planned')
    root, head = prepare(base, tmp_path)
    target = tmp_path / 'history'
    report = export(base, root, head, target)
    assert set(p.name for p in target.iterdir()) == set(bundle.FILES)
    assert report['declared_exchange_count'] == 1
    assert report['covered_terminal_provider_slots'] == 6
    assert report['all_current_terminal_receipts_covered']
    assert not report['complete_planned_attempt_population_verified']
    assert not report['execution_authorized']
    assert verify(base, root, head, target, report) == report
    spec = ws.load_json(target / 'history-specification.json')
    assert ab.digest(spec) == report['history_specification_sha256']
    entries, _ = history._load_entries(target / 'closure-index.json', spec)
    args, original, original_suite = review_args(base, pol, spec, entries)
    assert original == ws.load_json(target / 'history-review.json')
    result = acceptance.review(*args, confirmed=True)
    assert result['decision'] != 'declared_criteria_met_review_required'
    assert result['required_counts']['covered_terminal'] == 6
    assert result['required_counts']['missing'] == 30
    assert result['original_suite_decision'] == original_suite['decision']


def test_untracked_receipts_and_interruptions_remain_visible(study, tmp_path):
    base = start(study)
    root, head = prepare(base, tmp_path)
    external_attempt(base, 'provider_a')
    external_attempt(base, 'provider_b', interrupted=True)
    target = tmp_path / 'history'
    report = export(base, root, head, target)
    assert report['current_terminal_provider_slots'] == 7
    assert report['uncovered_terminal_provider_slots'] == 1
    assert report['current_interrupted_provider_slots'] == 1
    assert report['original_history_decision'] == 'additional_evidence_required'
    assert verify(base, root, head, target, report) == report


@pytest.mark.parametrize('which', ['empty', 'open', 'pending'])
def test_unclosed_or_unfinished_store_cannot_export_history(study, tmp_path, monkeypatch, which):
    base = start(study)
    root, head = initialize(base, tmp_path)
    if which == 'open':
        head = store.export_next(*proposal(base, root, head, tmp_path / 'exchange'), confirmed=True)
    elif which == 'pending':
        def interrupted(*a, **k):
            raise OSError('synthetic interruption')
        with monkeypatch.context() as m:
            from evals import task_context_pilot_exchange_ledger as ledger
            m.setattr(ledger, 'export_next', interrupted)
            with pytest.raises(OSError):
                store.export_next(*proposal(base, root, head, tmp_path / 'exchange'), confirmed=True)
    target = tmp_path / 'history'
    with pytest.raises(ValueError):
        export(base, root, head, target)
    assert not target.exists()


@pytest.mark.parametrize('which', ['spec', 'index', 'report', 'receipt', 'extra-file', 'wrong-pin',
                                  'changed-inventory', 'stale-head', 'changed-return'])
def test_exact_current_bundle_reproduction(study, tmp_path, which):
    base = start(study)
    root, head = prepare(base, tmp_path)
    target = tmp_path / 'history'
    report = export(base, root, head, target)
    if which == 'extra-file':
        collector.save(target / 'unexpected.json', b'{}')
    elif which == 'wrong-pin':
        report['managed_history_bundle_sha256'] = '0'*64
    elif which == 'changed-inventory':
        external_attempt(base, 'provider_a')
    elif which == 'stale-head':
        close_next(base, root, head, tmp_path, 'second')
    elif which == 'changed-return':
        next((tmp_path / 'first-returns').glob('*/*.response')).write_bytes(b'changed')
    else:
        name = {'spec': 'history-specification.json', 'index': 'closure-index.json',
                'report': 'history-review.json', 'receipt': 'history-bundle.json'}[which]
        (target / name).write_bytes(b'{}')
    with pytest.raises((ValueError, KeyError, OSError)):
        verify(base, root, head, target, report)


def test_joint_required_scope_not_bypassed(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    opts = {'source_inputs': sources, 'options': checks.options}
    base = start(study, **opts)
    root, head = prepare(base, tmp_path, **opts)
    target = tmp_path / 'history'
    with pytest.raises(ValueError):
        export(base, root, head, target)
    report = export(base, root, head, target, **opts)
    assert verify(base, root, head, target, report, **opts) == report


def test_cli_export_and_verify(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    base = start((roots, pins, spec_for(roots, pins)))
    root, head = prepare(base, tmp_path)
    suite_path = tmp_path / 'suite.json'
    collector.save(suite_path, ws.json_bytes(base[1]))
    target = tmp_path / 'history'
    common = ['--members', str(members), '--suite', str(suite_path),
              '--suite-sha256', base[2], '--store', str(root),
              '--head-sha256', head['revision_sha256'], '--bundle', str(target), '--confirm-local']
    assert bundle.main(['export', *common]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ws.load_json(target / 'history-bundle.json')['managed_history_bundle_sha256']
    assert bundle.main(['verify', *common, '--bundle-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
