"""Private board reports exact receipt custody without inferring execution."""
import shutil

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_exchange_ledger as ledger
from evals import task_context_pilot_exchange_store as store
from evals import task_context_pilot_operator_board as board
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_batch_planner import start
from test_task_context_pilot_exchange_store import initialize, proposal, closure_entry
from test_task_context_pilot_exchange_return import prepare, preflight, import_approved
from test_task_context_pilot_batch_history import external_attempt
from test_task_context_pilot_provider_suite import study, make_workspace, spec_for, joint_setup


def inspect(base, root, head, **opts):
    return board.inspect(*base, root, head['revision_sha256'], confirmed=True, **opts)


def export(base, root, head, target, **opts):
    return board.export(*base, root, head['revision_sha256'], target, confirmed=True, **opts)


def verify(base, root, head, target, receipt, **opts):
    return board.verify(*base, root, head['revision_sha256'], target,
                        receipt['operator_board_bundle_sha256'], confirmed=True, **opts)


def test_progress_from_genesis_to_independent_closure(study, tmp_path):
    base = start(study)
    root, head = initialize(base, tmp_path)
    initial = inspect(base, root, head)
    assert initial['totals']['planned'] == 36
    assert initial['totals']['custody']['unexported_missing'] == 36
    assert initial['block_totals']['states']['eligible'] == 6
    assert initial['recommended_review_actions'] == ['preview_next_complete_block']
    assert not initial['all_planned_slots_terminal']
    assert not initial['all_planned_slots_independently_closed']
    head = store.export_next(*proposal(base, root, head, tmp_path / 'exchange'), confirmed=True)
    opened = inspect(base, root, head)
    assert opened['totals']['custody']['open_missing'] == 6
    assert opened['totals']['custody']['unexported_missing'] == 30
    assert opened['recommended_review_actions'] == ['await_actual_returns']
    assert sum(b['open_exchange_selected'] for b in opened['blocks']) == 1
    partial = prepare(base, root, head, tmp_path / 'partial', partial=True)
    import_approved(partial, preflight(partial))
    mixed = inspect(base, root, head)
    assert mixed['totals']['custody']['open_terminal'] == 2
    assert mixed['totals']['custody']['open_missing'] == 4
    assert mixed['block_totals']['states']['mixed_requires_review'] == 1
    assert mixed['recommended_review_actions'] == ['await_actual_returns']
    full = prepare(base, root, head, tmp_path / 'full')
    import_approved(full, preflight(full))
    terminal = inspect(base, root, head)
    assert terminal['totals']['custody']['open_terminal'] == 6
    assert terminal['recommended_review_actions'] == ['prepare_independent_closure']
    # The fixture's original complete declaration is exactly the same.
    entry, pin = closure_entry(head, base, tmp_path / 'closed-returns')
    closed = store.record_closure(*base, root, head['revision_sha256'], entry, pin, confirmed=True)
    result = inspect(base, root, closed)
    assert result['totals']['custody']['closed_terminal'] == 6
    assert result['totals']['custody']['open_terminal'] == 0
    assert result['totals']['dispositions']['timeout'] == 2
    assert result['recommended_review_actions'] == ['preview_next_complete_block']
    assert result['closed_exchange_count'] == 1
    assert result['by_fold']['holdout']['slots']['custody']['closed_terminal'] == 6
    assert result['by_fold']['development']['slots']['custody']['closed_terminal'] == 0
    assert all(m['planned'] == 18 for m in result['members'])
    assert not result['original_suite_review_recomputed']
    assert not result['business_outcomes_verified'] and not result['execution_authorized']


def test_untracked_receipts_and_interruptions_remain_actionable(study, tmp_path):
    base = start(study)
    root, head = initialize(base, tmp_path)
    first = external_attempt(base, 'provider_a')
    second = external_attempt(base, 'provider_b', interrupted=True)
    result = inspect(base, root, head)
    assert result['totals']['custody']['untracked_terminal'] == 1
    assert result['totals']['custody']['untracked_interrupted'] == 1
    indexed = {r['slot_id']: r for r in result['unresolved_slot_rows']}
    assert indexed[first]['custody'] == 'untracked_terminal'
    assert indexed[second]['custody'] == 'untracked_interrupted'
    assert 'investigate_untracked_terminal_receipts' in result['recommended_review_actions']
    assert 'investigate_untracked_interruptions' in result['recommended_review_actions']
    assert 'investigate_mixed_blocks' in result['recommended_review_actions']
    assert not result['all_planned_slots_independently_closed']


def test_pending_intent_suppresses_export_action(study, tmp_path, monkeypatch):
    base = start(study)
    root, head = initialize(base, tmp_path)
    args = proposal(base, root, head, tmp_path / 'exchange')
    def interrupted(*a, **k):
        raise OSError('synthetic interruption')
    with monkeypatch.context() as m:
        m.setattr(ledger, 'export_next', interrupted)
        with pytest.raises(OSError):
            store.export_next(*args, confirmed=True)
    result = inspect(base, root, head)
    assert result['pending_export_intent_present']
    assert result['pending_destination_present'] is False
    assert not result['next_export_permitted_under_managed_store']
    assert result['recommended_review_actions'] == ['investigate_pending_export_intent']


def test_open_baseline_conflict_never_suggests_retry(study, tmp_path):
    base = start(study)
    root, head = initialize(base, tmp_path)
    head = store.export_next(*proposal(base, root, head, tmp_path / 'exchange'), confirmed=True)
    external_attempt(base, 'provider_a')
    result = inspect(base, root, head)
    assert result['open_exchange_state'] == 'live_baseline_conflict_requires_review'
    assert result['recommended_review_actions'][0] == 'investigate_live_baseline_conflict'
    assert 'preview_next_complete_block' not in result['recommended_review_actions']
    assert not result['next_export_permitted_under_managed_store']


def test_static_html_contains_no_exact_case_slot_or_provider_ids(study, tmp_path):
    base = start(study)
    root, head = initialize(base, tmp_path)
    head = store.export_next(*proposal(base, root, head, tmp_path / 'exchange'), confirmed=True)
    args = prepare(base, root, head, tmp_path / 'returns', partial=True)
    import_approved(args, preflight(args))
    target = tmp_path / 'board'
    receipt = export(base, root, head, target)
    assert set(p.name for p in target.iterdir()) == set(board.FILES)
    report = ws.load_json(target / 'board.json')
    html = (target / 'board.html').read_text()
    assert '<script' not in html and 'http://' not in html and 'https://' not in html
    assert 'Content-Security-Policy' in html
    assert 'Managed pilot progress' in html
    assert 'Next review actions' in html and 'Fold progress' in html
    assert 'Terminal receipts are not verified successful' in html
    for member in report['members']:
        assert member['member_id'] not in html
    for row in report['unresolved_slot_rows']:
        assert row['slot_id'] not in html and row['case_id'] not in html
    assert 'retained response' not in html and str(tmp_path) not in html
    assert verify(base, root, head, target, receipt) == receipt


@pytest.mark.parametrize('which', ['pin', 'html', 'json', 'receipt', 'extra-file', 'changed-inventory', 'stale-head'])
def test_exact_board_bundle_reproduction(study, tmp_path, which):
    base = start(study)
    root, head = initialize(base, tmp_path)
    target = tmp_path / 'board'
    receipt = export(base, root, head, target)
    if which == 'pin':
        receipt['operator_board_bundle_sha256'] = '0'*64
    elif which == 'extra-file':
        collector.save(target / 'unexpected.json', b'{}')
    elif which == 'changed-inventory':
        external_attempt(base, 'provider_a')
    elif which == 'stale-head':
        store.export_next(*proposal(base, root, head, tmp_path / 'exchange'), confirmed=True)
    else:
        name = {'html': 'board.html', 'json': 'board.json', 'receipt': 'board-receipt.json'}[which]
        (target / name).write_bytes(b'changed')
    with pytest.raises((ValueError, KeyError, OSError)):
        verify(base, root, head, target, receipt)


def test_joint_required_scope_not_bypassed(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    opts = {'source_inputs': sources, 'options': checks.options}
    base = start(study, **opts)
    root, head = initialize(base, tmp_path, **opts)
    with pytest.raises(ValueError):
        inspect(base, root, head)
    target = tmp_path / 'board'
    receipt = export(base, root, head, target, **opts)
    assert verify(base, root, head, target, receipt, **opts) == receipt
    assert ws.load_json(target / 'board.json')['evidence_scope'] == 'joint_required'


def test_cli_export_and_verify(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    base = start((roots, pins, spec_for(roots, pins)))
    root, head = initialize(base, tmp_path)
    suite_path = tmp_path / 'suite.json'
    collector.save(suite_path, ws.json_bytes(base[1]))
    target = tmp_path / 'board'
    common = ['--members', str(members), '--suite', str(suite_path),
              '--suite-sha256', base[2], '--store', str(root),
              '--head-sha256', head['revision_sha256'], '--bundle', str(target), '--confirm-local']
    assert board.main(['export', *common]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ws.load_json(target / 'board-receipt.json')['operator_board_bundle_sha256']
    assert board.main(['verify', *common, '--bundle-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
