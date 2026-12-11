"""Managed exchange store refuses stale heads and retains interrupted intents."""
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch_planner as planner
from evals import task_context_pilot_exchange_ledger as ledger
from evals import task_context_pilot_exchange_store as store
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_batch_planner import start, spec
from test_task_context_pilot_exchange_ledger import returns
from test_task_context_pilot_batch_history import external_attempt
from test_task_context_pilot_provider_suite import study, make_workspace, spec_for, joint_setup


def initialize(base, tmp_path, **opts):
    root = tmp_path / 'managed'
    head = store.initialize(*base, root, confirmed=True, **opts)
    return root, head


def inspect(base, root, head, **opts):
    return store.inspect(*base, root, head['revision_sha256'], confirmed=True, **opts)


def proposal(base, root, head, destination, eid='first', **opts):
    status = inspect(base, root, head, **opts)
    preview = planner.preview(*base, spec(base, blocks=1), confirmed=True, **opts)
    return (*base, root, head['revision_sha256'],
            status['ledger_audit']['exchange_ledger_audit_sha256'], eid, preview,
            preview['batch_planner_preview_sha256'], destination)


def entries(head):
    return {eid: ledger._entry(row) for eid, row in head['index'].items()}


def closure_entry(head, base, path, **opts):
    entry = returns(base, head['ledger'], entries(head), path, **opts)
    folder = path.parent
    raw = {}
    for key, value in entry.items():
        if key in ('exchange', 'returns'):
            raw[key] = str(value.resolve())
        else:
            target = folder / (path.name + '-' + key + '.json')
            collector.save(target, ws.json_bytes(value))
            raw[key] = str(target.resolve())
    return raw, entry['closed']['closed_exchange_sha256']


def test_managed_sequence_rejects_stale_heads_and_preserves_original_revisions(study, tmp_path):
    base = start(study)
    root, genesis = initialize(base, tmp_path)
    assert inspect(base, root, genesis)['next_export_permitted_under_managed_store']
    args = proposal(base, root, genesis, tmp_path / 'first')
    head = store.export_next(*args, confirmed=True)
    assert head['sequence'] == 1 and head['parent_revision_sha256'] == genesis['revision_sha256']
    assert head['transition'] == 'export'
    assert ws.load_json(root / 'revisions' / '000000.json') == genesis
    intent = ws.load_json(root / 'intents' / '000001.json')
    assert intent['intent_sha256'] == head['intent_sha256']
    assert not inspect(base, root, head)['next_export_permitted_under_managed_store']
    with pytest.raises(ValueError, match='Stale'):
        store.export_next(*args[:-1], tmp_path / 'duplicate', confirmed=True)
    assert not (tmp_path / 'duplicate').exists()
    assert not (root / 'lock').exists()
    raw, pin = closure_entry(head, base, tmp_path / 'first-returns')
    closed = store.record_closure(*base, root, head['revision_sha256'], raw, pin, confirmed=True)
    assert closed['sequence'] == 2 and closed['transition'] == 'record_closure'
    assert inspect(base, root, closed)['next_export_permitted_under_managed_store']
    second = store.export_next(*proposal(base, root, closed, tmp_path / 'second', 'second'),
                               confirmed=True)
    assert second['sequence'] == 3
    assert len(second['ledger']['exchanges']) == 2
    assert ws.load_json(root / 'revisions' / '000001.json') == head
    assert inspect(base, root, second)['ledger_audit']['closed_exchange_count'] == 1


def test_interrupted_before_export_requires_explicit_abandonment(study, tmp_path, monkeypatch):
    base = start(study)
    root, genesis = initialize(base, tmp_path)
    destination = tmp_path / 'first'
    args = proposal(base, root, genesis, destination)
    def interrupted(*a, **k):
        raise OSError('synthetic interruption before writing')
    with monkeypatch.context() as m:
        m.setattr(ledger, 'export_next', interrupted)
        with pytest.raises(OSError):
            store.export_next(*args, confirmed=True)
    status = inspect(base, root, genesis)
    pending = status['pending_export_intent']
    assert pending['destination'] == str(destination)
    assert not status['pending_destination_present']
    assert not status['next_export_permitted_under_managed_store']
    with pytest.raises(ValueError, match='Unfinished'):
        store.export_next(*args, confirmed=True)
    with pytest.raises(ValueError):
        store.abandon_unwritten(*base, root, genesis['revision_sha256'], '0'*64, confirmed=True)
    abandoned = store.abandon_unwritten(*base, root, genesis['revision_sha256'],
                                        pending['intent_sha256'], confirmed=True)
    assert abandoned['transition'] == 'abandon_unwritten_export'
    assert abandoned['ledger'] == genesis['ledger']
    assert inspect(base, root, abandoned)['pending_export_intent'] is None
    assert (root / 'intents' / '000001.json').is_file()
    new = store.export_next(*proposal(base, root, abandoned, destination), confirmed=True)
    assert new['sequence'] == 2


def test_exact_completed_export_can_be_adopted_after_interrupted_revision(study, tmp_path, monkeypatch):
    base = start(study)
    root, genesis = initialize(base, tmp_path)
    destination = tmp_path / 'exchange'
    args = proposal(base, root, genesis, destination)
    def interrupted(*a, **k):
        raise OSError('synthetic interruption before revision')
    with monkeypatch.context() as m:
        m.setattr(store, '_append', interrupted)
        with pytest.raises(OSError):
            store.export_next(*args, confirmed=True)
    status = inspect(base, root, genesis)
    assert status['pending_destination_present']
    pending = status['pending_export_intent']
    ep = ws.load_json(destination / 'planner-export.json')['planner_export_sha256']
    with pytest.raises(ValueError, match='cannot abandon'):
        store.abandon_unwritten(*base, root, genesis['revision_sha256'],
                                pending['intent_sha256'], confirmed=True)
    with pytest.raises(ValueError):
        store.recover_export(*base, root, genesis['revision_sha256'],
                             pending['intent_sha256'], '0'*64, confirmed=True)
    recovered = store.recover_export(*base, root, genesis['revision_sha256'],
                                      pending['intent_sha256'], ep, confirmed=True)
    assert recovered['transition'] == 'export'
    assert recovered['intent_sha256'] == pending['intent_sha256']
    assert recovered['ledger']['exchanges'][0]['planner_export_sha256'] == ep
    assert inspect(base, root, recovered)['ledger_audit']['outstanding_exchange']['state'] == 'outstanding_no_local_receipts'


def test_partial_artifacts_fail_closed_and_are_not_deleted(study, tmp_path, monkeypatch):
    base = start(study)
    root, genesis = initialize(base, tmp_path)
    destination = tmp_path / 'exchange'
    args = proposal(base, root, genesis, destination)
    def interrupted(*a, **k):
        destination.mkdir(mode=0o700)
        collector.save(destination / 'partial.json', b'{}')
        raise OSError('synthetic interruption during export')
    with monkeypatch.context() as m:
        m.setattr(ledger, 'export_next', interrupted)
        with pytest.raises(OSError):
            store.export_next(*args, confirmed=True)
    pending = inspect(base, root, genesis)['pending_export_intent']
    with pytest.raises((ValueError, OSError)):
        store.recover_export(*base, root, genesis['revision_sha256'],
                             pending['intent_sha256'], '0'*64, confirmed=True)
    with pytest.raises(ValueError):
        store.abandon_unwritten(*base, root, genesis['revision_sha256'],
                                pending['intent_sha256'], confirmed=True)
    with pytest.raises(ValueError):
        store.export_next(*args, confirmed=True)
    assert (destination / 'partial.json').read_bytes() == b'{}'
    assert (root / 'intents' / '000001.json').is_file()


def test_changed_inventory_prevents_abandonment(study, tmp_path, monkeypatch):
    base = start(study)
    root, genesis = initialize(base, tmp_path)
    args = proposal(base, root, genesis, tmp_path / 'exchange')
    def interrupted(*a, **k):
        raise OSError('synthetic interruption')
    with monkeypatch.context() as m:
        m.setattr(ledger, 'export_next', interrupted)
        with pytest.raises(OSError):
            store.export_next(*args, confirmed=True)
    pending = inspect(base, root, genesis)['pending_export_intent']
    external_attempt(base, 'provider_a')
    with pytest.raises(ValueError, match='approved audit changed'):
        store.abandon_unwritten(*base, root, genesis['revision_sha256'],
                                pending['intent_sha256'], confirmed=True)


@pytest.mark.parametrize('which', ['lock', 'changed-revision', 'extra-file', 'stale-pin',
                                  'empty-preview', 'byte-budget'])
def test_invalid_store_or_proposal_does_not_create_exchange(study, tmp_path, monkeypatch, which):
    base = start(study)
    root, genesis = initialize(base, tmp_path)
    destination = tmp_path / 'exchange'
    args = list(proposal(base, root, genesis, destination))
    if which == 'lock':
        (root / 'lock').mkdir(mode=0o700)
    elif which == 'changed-revision':
        path = root / 'revisions' / '000000.json'
        path.write_bytes(path.read_bytes() + b'\n')
    elif which == 'extra-file':
        collector.save(root / 'unexpected', b'{}')
    elif which == 'stale-pin':
        args[4] = '0'*64
    elif which == 'empty-preview':
        preview = planner.preview(*base, spec(base, size=1), confirmed=True)
        args[7], args[8] = preview, preview['batch_planner_preview_sha256']
    else:
        monkeypatch.setattr(store, 'MAX_STORE_BYTES', len(ws.json_bytes(genesis)) + 100)
    with pytest.raises((ValueError, OSError)):
        store.export_next(*args, confirmed=True)
    assert not destination.exists()
    assert not list((root / 'intents').iterdir())
    if which == 'lock':
        assert (root / 'lock').is_dir()


def test_joint_required_scope_not_bypassed(study, tmp_path):
    checks, _, sources = joint_setup(study, tmp_path)
    opts = {'source_inputs': sources, 'options': checks.options}
    base = start(study, **opts)
    with pytest.raises(ValueError):
        initialize(base, tmp_path)
    root, head = initialize(base, tmp_path, **opts)
    head = store.export_next(*proposal(base, root, head, tmp_path / 'exchange', **opts),
                             confirmed=True, **opts)
    raw, pin = closure_entry(head, base, tmp_path / 'returns', **opts)
    head = store.record_closure(*base, root, head['revision_sha256'], raw, pin, confirmed=True, **opts)
    assert inspect(base, root, head, **opts)['ledger_audit']['closed_exchange_count'] == 1


def test_cli_initialize_inspect_export_and_record_closure(tmp_path, capsys):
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
    root = tmp_path / 'managed'
    common = ['--members', str(members), '--suite', write('suite', base[1]),
              '--suite-sha256', base[2], '--store', str(root), '--confirm-local']
    assert store.main(['initialize', *common]) == 0
    pin = capsys.readouterr().out.strip()
    flags = ['--head-sha256', pin]
    report = tmp_path / 'status.json'
    assert store.main(['inspect', *common, *flags, '--output', str(report)]) == 0
    digest = capsys.readouterr().out.strip()
    assert store.main(['inspect', *common, *flags, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == digest
    preview = planner.preview(*base, spec(base, blocks=1), confirmed=True)
    assert store.main(['export-next', *common, *flags, '--exchange-id', 'first',
                       '--preview', write('preview', preview), '--preview-sha256',
                       preview['batch_planner_preview_sha256'], '--exchange', str(tmp_path / 'exchange'),
                       '--audit-sha256', ws.load_json(report)['ledger_audit']['exchange_ledger_audit_sha256']]) == 0
    pin = capsys.readouterr().out.strip()
    head = ws.load_json(root / 'revisions' / '000001.json')
    assert head['revision_sha256'] == pin
    raw, closed = closure_entry(head, base, tmp_path / 'returns')
    assert store.main(['record-closure', *common, '--head-sha256', pin,
                       '--closure-entry', write('closure-entry', raw), '--closed-sha256', closed]) == 0
    pin = capsys.readouterr().out.strip()
    head = ws.load_json(root / 'revisions' / '000002.json')
    assert head['revision_sha256'] == pin
    assert inspect(base, root, head)['ledger_audit']['closed_exchange_count'] == 1
