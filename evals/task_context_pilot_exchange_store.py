"""Managed local exchange ledger with immutable revisions and export intents.

An exclusive local directory lock guards cooperating mutations. An intent is
retained before exporting requests, so an interrupted export fails closed.
No distributed lock, trusted timestamp, provider transmission or deployment
authority is claimed. Never delete or overwrite a revision.
"""
import argparse
from contextlib import contextmanager
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_exchange_ledger as ledger
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

REVISION = 'openworkgraph.task-context-exchange-store-revision.v1'
INTENT = 'openworkgraph.task-context-exchange-store-intent.v1'
STATUS = 'openworkgraph.task-context-exchange-store-status.v1'
MAX_REVISIONS = 512
MAX_STORE_BYTES = 64 * 1024 * 1024
TRANSITIONS = ('initialize', 'export', 'record_closure', 'abandon_unwritten_export')
REVISION_FIELDS = ('format', 'suite_sha256', 'sequence', 'parent_revision_sha256',
                   'transition', 'ledger', 'index', 'intent_sha256', 'revision_sha256')
INTENT_FIELDS = ('format', 'suite_sha256', 'sequence', 'parent_revision_sha256',
                 'exchange_id', 'destination', 'preview_sha256', 'audit_sha256',
                 'intent_sha256')
require = ab.require


def _name(sequence):
    return f'{sequence:06d}.json'


def _canonical_path(value):
    require(isinstance(value, str) and 0 < len(value) <= 4096,
            'Invalid retained custody path')
    path = Path(value)
    require(path.is_absolute() and str(path.resolve()) == value,
            'Retain canonical absolute custody paths')
    return path


def _with_digest(body, field):
    result = {**body, field: ab.digest(body)}
    ws.json_bytes(result)
    return result


def _check_digest(value, fields, field, label):
    gate.exact(value, fields, label)
    require(ab.pin(value[field]) and ab.digest({k: v for k, v in value.items() if k != field})
            == value[field], label + ' digest changed')


def _read(path):
    raw = batch._private_bytes(path, ws.MAX_JSON)
    value = collector.decode(raw)
    require(raw == ws.json_bytes(value), 'Managed record differs from canonical bytes')
    return value, len(raw)


def _paths(index):
    require(isinstance(index, dict), 'Invalid original custody index')
    paths = []
    for row in index.values():
        gate.exact(row, ledger.ENTRY_FIELDS, 'original custody index entry')
        for value in row.values():
            if value is not None:
                paths.append(_canonical_path(value))
    return paths


def _index_shape(value):
    rows = value['ledger']['exchanges']
    index = value['index']
    _paths(index)
    require(set(index) == {row['exchange_id'] for row in rows},
            'Managed index and ledger exchange population differ')
    for row in rows:
        item = index[row['exchange_id']]
        require(item['exchange'] is not None, 'Original exchange path required')
        closed = row['closed_exchange_sha256'] is not None
        require(all((item[k] is not None) == closed for k in ledger.ENTRY_FIELDS[1:]),
                'Managed index must preserve original closure custody')


def _revision(pin, sequence, parent, transition, declared, index, intent=None):
    return _with_digest({
        'format': REVISION, 'suite_sha256': pin, 'sequence': sequence,
        'parent_revision_sha256': parent, 'transition': transition,
        'ledger': declared, 'index': index, 'intent_sha256': intent,
    }, 'revision_sha256')


def _intent(pin, previous, eid, destination, preview_pin, audit_pin):
    return _with_digest({
        'format': INTENT, 'suite_sha256': pin, 'sequence': previous['sequence'] + 1,
        'parent_revision_sha256': previous['revision_sha256'], 'exchange_id': eid,
        'destination': str(Path(destination).resolve()), 'preview_sha256': preview_pin,
        'audit_sha256': audit_pin,
    }, 'intent_sha256')


def _verify_intent(value, pin, previous):
    _check_digest(value, INTENT_FIELDS, 'intent_sha256', 'Original export intent')
    require(value['format'] == INTENT and value['suite_sha256'] == pin
            and type(value['sequence']) is int and value['sequence'] == previous['sequence'] + 1
            and value['parent_revision_sha256'] == previous['revision_sha256']
            and ab.pin(value['preview_sha256']) and ab.pin(value['audit_sha256']),
            'Original intent does not bind the preceding revision')
    ledger._new_id(previous['ledger'], value['exchange_id'])
    _canonical_path(value['destination'])
    require(not previous['ledger']['exchanges'] or
            previous['ledger']['exchanges'][-1]['closed_exchange_sha256'] is not None,
            'Original intent cannot coexist with an open exchange')


def _verify_revision(value, pin, sequence, previous, intent):
    _check_digest(value, REVISION_FIELDS, 'revision_sha256', 'Managed revision')
    transition = value['transition']
    require(value['format'] == REVISION and value['suite_sha256'] == pin
            and type(value['sequence']) is int and value['sequence'] == sequence
            and transition in TRANSITIONS
            and ws.same_json(value['ledger'], ledger.specification(pin, value['ledger']['exchanges'])),
            'Managed revision identity or original ledger changed')
    _index_shape(value)
    if previous is None:
        require(sequence == 0 and transition == 'initialize'
                and value['parent_revision_sha256'] is None and value['intent_sha256'] is None
                and value['ledger']['exchanges'] == [] and value['index'] == {} and intent is None,
                'Invalid managed genesis revision')
        return
    require(value['parent_revision_sha256'] == previous['revision_sha256']
            and transition != 'initialize', 'Managed revision chain is discontinuous')
    old, new = previous['ledger']['exchanges'], value['ledger']['exchanges']
    old_index, new_index = previous['index'], value['index']
    if transition in ('export', 'abandon_unwritten_export'):
        require(intent is not None and value['intent_sha256'] == intent['intent_sha256'],
                'Managed export transition needs its original intent')
        _verify_intent(intent, pin, previous)
        if transition == 'abandon_unwritten_export':
            require(ws.same_json(old, new) and ws.same_json(old_index, new_index),
                    'Abandonment cannot change original exchange custody')
            return
        eid = intent['exchange_id']
        require(len(new) == len(old) + 1 and ws.same_json(new[:-1], old)
                and new[-1]['exchange_id'] == eid
                and new[-1]['batch_planner_preview_sha256'] == intent['preview_sha256']
                and new[-1]['closed_exchange_sha256'] is None
                and ws.same_json(new_index, {**old_index, eid: {
                    'exchange': intent['destination'], **dict.fromkeys(ledger.ENTRY_FIELDS[1:])}}),
                'Managed export revision differs from approved intent')
    else:
        require(intent is None and value['intent_sha256'] is None and bool(old)
                and len(new) == len(old) and ws.same_json(new[:-1], old[:-1])
                and old[-1]['closed_exchange_sha256'] is None
                and ab.pin(new[-1]['closed_exchange_sha256'])
                and ws.same_json({**new[-1], 'closed_exchange_sha256': None}, old[-1]),
                'Managed closure must close only the original final open exchange')
        eid = old[-1]['exchange_id']
        require(new_index[eid]['exchange'] == old_index[eid]['exchange']
                and ws.same_json({k: v for k, v in new_index.items() if k != eid},
                                 {k: v for k, v in old_index.items() if k != eid}),
                'Managed closure changed unrelated custody')


def _files(directory, limit):
    rows = {}
    for path in directory.iterdir():
        name = path.name
        require(len(name) == 11 and name.endswith('.json') and name[:6].isascii()
                and name[:6].isdigit(), 'Unexpected managed record path')
        sequence = int(name[:6])
        require(sequence < MAX_REVISIONS and sequence not in rows and len(rows) < limit,
                'Managed record population exceeds limit')
        rows[sequence] = path
    return rows


def _snapshot(store, pin, *, locked=False, expected=None):
    store = ws.private_dir(store)
    names = ['revisions', 'intents'] + (['lock'] if locked else [])
    ws.exact_names(store, names)
    if locked:
        ws.exact_names(ws.private_dir(store / 'lock'), [])
    revisions = _files(ws.private_dir(store / 'revisions'), MAX_REVISIONS)
    intents = _files(ws.private_dir(store / 'intents'), MAX_REVISIONS - 1)
    require(bool(revisions) and sorted(revisions) == list(range(len(revisions)))
            and set(intents) <= set(range(1, len(revisions) + 1)),
            'Managed revision or intent population is discontinuous')
    previous, total = None, 0
    for sequence in range(len(revisions)):
        current, size = _read(revisions[sequence])
        total += size
        intent = None
        if sequence in intents:
            intent, size = _read(intents[sequence])
            total += size
        require(total <= MAX_STORE_BYTES, 'Managed retained record byte budget exceeded')
        _verify_revision(current, pin, sequence, previous, intent)
        previous = current
    pending = None
    if len(revisions) in intents:
        pending, size = _read(intents[len(revisions)])
        total += size
        require(total <= MAX_STORE_BYTES, 'Managed retained intent byte budget exceeded')
        _verify_intent(pending, pin, previous)
    if expected is not None:
        require(ab.pin(expected) and previous['revision_sha256'] == expected,
                'Stale or changed managed head; inspect the current revision')
    ws.exact_names(store, names)
    return previous, pending, total


@contextmanager
def _lock(store):
    store = ws.private_dir(store)
    lock = store / 'lock'
    # Exclusive mkdir is the only lock. A killed process may leave it
    # behind; no automatic removal or stale-lock timeout is permitted.
    lock.mkdir(mode=0o700)
    try:
        yield store
    finally:
        lock.rmdir()


def _entries(index):
    return {eid: ledger._entry(value) for eid, value in index.items()}


@replay.unchanged_sources
def _audit(roots, frozen, pin, store, head, *, source_inputs, options):
    output.disjoint_outputs([store], [*roots.values(), *_paths(head['index'])])
    return ledger.audit(roots, frozen, pin, head['ledger'], ab.digest(head['ledger']),
                        _entries(head['index']), source_inputs=source_inputs,
                        options=options, confirmed=True)


def _append(store, pin, previous, pending, total, value):
    require(previous['sequence'] + 1 < MAX_REVISIONS, 'Managed revision limit reached')
    _verify_revision(value, pin, previous['sequence'] + 1, previous, pending)
    raw = ws.json_bytes(value)
    require(total + len(raw) <= MAX_STORE_BYTES, 'Managed retained record budget exceeded')
    collector.save(store / 'revisions' / _name(value['sequence']), raw)
    actual, unfinished, _ = _snapshot(store, pin, locked=True, expected=value['revision_sha256'])
    require(ws.same_json(actual, value) and unfinished is None, 'Managed revision did not reproduce')
    return actual


def initialize(roots, frozen, pin, store, *, source_inputs=None, options=None, confirmed=False):
    require(confirmed is True, 'Explicit private managed ledger initialization required')
    store = Path(store)
    ws.private_dir(store.parent)
    output.disjoint_outputs([store], list(roots.values()))
    require(not store.exists() and not store.is_symlink(), 'Use a new exclusive managed store')
    declared = ledger.specification(pin, [])
    ledger.audit(roots, frozen, pin, declared, ab.digest(declared), {},
                 source_inputs=source_inputs, options=options, confirmed=True)
    value = _revision(pin, 0, None, 'initialize', declared, {})
    store.mkdir(mode=0o700)
    (store / 'revisions').mkdir(mode=0o700)
    (store / 'intents').mkdir(mode=0o700)
    collector.save(store / 'revisions' / _name(0), ws.json_bytes(value))
    require(_snapshot(store, pin)[0] == value, 'Managed genesis did not reproduce')
    return value


def inspect(roots, frozen, pin, store, head_pin, *, source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and ab.pin(head_pin), 'Explicit current head inspection required')
    head, pending, total = _snapshot(store, pin, expected=head_pin)
    audit = _audit(roots, frozen, pin, store, head, source_inputs=source_inputs, options=options)
    require(_snapshot(store, pin, expected=head_pin) == (head, pending, total),
            'Managed store changed during inspection')
    body = {
        'format': STATUS, 'suite_sha256': pin, 'revision_sha256': head_pin,
        'revision_sequence': head['sequence'], 'ledger_audit': audit,
        'pending_export_intent': pending,
        'pending_destination_present': None if pending is None else (
            Path(pending['destination']).exists() or Path(pending['destination']).is_symlink()),
        'next_export_permitted_under_managed_store': pending is None
        and head['sequence'] + 1 < MAX_REVISIONS
        and audit['next_export_permitted_under_declared_ledger'],
        'local_mutation_lock_only': True, 'distributed_reservation_created': False,
        'provider_transmission_verified': False, 'trusted_chronology_verified': False,
        'execution_authorized': False,
    }
    return _with_digest(body, 'store_status_sha256')


def _pending_export(roots, frozen, pin, store, head, pending, export_pin, *,
                    source_inputs, options):
    """Adopt only an independently pinned exact completed original export."""
    audit = _audit(roots, frozen, pin, store, head, source_inputs=source_inputs, options=options)
    require(audit['exchange_ledger_audit_sha256'] == pending['audit_sha256']
            and audit['next_export_permitted_under_declared_ledger'],
            'Original approved audit changed before recovering export')
    destination = Path(pending['destination'])
    output.disjoint_outputs([destination], [store, *roots.values(), *_paths(head['index'])])
    preview = planner._load(destination / 'preview.json')
    planner._verify_preview(roots, frozen, pin, preview, pending['preview_sha256'],
                            source_inputs=source_inputs, options=options)
    planner.verify_export(roots, frozen, pin, destination, pending['preview_sha256'], export_pin,
                          source_inputs=source_inputs, options=options, confirmed=True)
    eid = pending['exchange_id']
    declared = ledger.specification(pin, [*head['ledger']['exchanges'], {
        'exchange_id': eid, 'batch_planner_preview_sha256': pending['preview_sha256'],
        'planner_export_sha256': export_pin, 'closed_exchange_sha256': None}])
    index = {**head['index'], eid: {'exchange': pending['destination'],
                                  **dict.fromkeys(ledger.ENTRY_FIELDS[1:])}}
    checked = ledger.audit(roots, frozen, pin, declared, ab.digest(declared), _entries(index),
                           source_inputs=source_inputs, options=options, confirmed=True)
    require(checked['outstanding_exchange']['state'] == 'outstanding_no_local_receipts',
            'Original export no longer has the approved pristine selected inventory')
    return declared, index


def export_next(roots, frozen, pin, store, head_pin, audit_pin, eid, preview, preview_pin,
                destination, *, source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and ab.pin(head_pin) and ab.pin(audit_pin),
            'Explicit managed export approval and independent digests required')
    destination = Path(destination)
    with _lock(store) as root:
        head, pending, total = _snapshot(root, pin, locked=True, expected=head_pin)
        require(pending is None, 'Unfinished export intent requires independent recovery')
        require(head['sequence'] + 1 < MAX_REVISIONS, 'Managed revision limit reached')
        output.disjoint_outputs([destination], [root, *roots.values(), *_paths(head['index'])])
        ws.private_dir(destination.parent)
        require(not destination.exists() and not destination.is_symlink(),
                'Use an exclusive new exchange directory')
        audit = _audit(roots, frozen, pin, root, head, source_inputs=source_inputs, options=options)
        require(audit['exchange_ledger_audit_sha256'] == audit_pin
                and audit['next_export_permitted_under_declared_ledger'],
                'Approved current ledger audit changed or exchange remains open')
        ledger._new_id(head['ledger'], eid)
        planner._verify_preview(roots, frozen, pin, preview, preview_pin,
                                source_inputs=source_inputs, options=options)
        require(preview['original_batch_specification'] is not None, 'No eligible proposed block to export')
        pending = _intent(pin, head, eid, destination, preview_pin, audit_pin)
        _verify_intent(pending, pin, head)
        raw = ws.json_bytes(pending)
        # Reserve enough record capacity for the eventual revision before
        # creating external request artifacts. Digest widths are fixed.
        expected = ledger.specification(pin, [*head['ledger']['exchanges'], {
            'exchange_id': eid, 'batch_planner_preview_sha256': preview_pin,
            'planner_export_sha256': '0'*64, 'closed_exchange_sha256': None}])
        expected_index = {**head['index'], eid: {'exchange': pending['destination'],
                                              **dict.fromkeys(ledger.ENTRY_FIELDS[1:])}}
        estimate = _revision(pin, pending['sequence'], head_pin, 'export', expected,
                             expected_index, pending['intent_sha256'])
        require(total + len(raw) + len(ws.json_bytes(estimate)) <= MAX_STORE_BYTES,
                'Managed intent and revision byte budget exceeded')
        # Retain this intent before original planner performs any export.
        collector.save(root / 'intents' / _name(pending['sequence']), raw)
        total += len(raw)
        declared, _, result = ledger.export_next(
            roots, frozen, pin, head['ledger'], ab.digest(head['ledger']), _entries(head['index']),
            audit_pin, eid, preview, preview_pin, destination, source_inputs=source_inputs,
            options=options, confirmed=True)
        index = {**head['index'], eid: {'exchange': pending['destination'],
                                      **dict.fromkeys(ledger.ENTRY_FIELDS[1:])}}
        require(result['outstanding_exchange']['exchange_id'] == eid,
                'Original export and managed intent differ')
        value = _revision(pin, pending['sequence'], head_pin, 'export', declared, index,
                          pending['intent_sha256'])
        return _append(root, pin, head, pending, total, value)


def recover_export(roots, frozen, pin, store, head_pin, intent_pin, export_pin, *,
                   source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and all(ab.pin(v) for v in (head_pin, intent_pin, export_pin)),
            'Explicit independent intent and completed export digests required')
    with _lock(store) as root:
        head, pending, total = _snapshot(root, pin, locked=True, expected=head_pin)
        require(pending is not None and pending['intent_sha256'] == intent_pin,
                'Original pending export intent differs')
        declared, index = _pending_export(roots, frozen, pin, root, head, pending, export_pin,
                                          source_inputs=source_inputs, options=options)
        value = _revision(pin, pending['sequence'], head_pin, 'export', declared, index, intent_pin)
        return _append(root, pin, head, pending, total, value)


def abandon_unwritten(roots, frozen, pin, store, head_pin, intent_pin, *,
                      source_inputs=None, options=None, confirmed=False):
    """Record operator-reviewed abandonment only with absent output and unchanged inventory."""
    require(confirmed is True and ab.pin(head_pin) and ab.pin(intent_pin),
            'Explicit operator review of absent export and independent intent required')
    with _lock(store) as root:
        head, pending, total = _snapshot(root, pin, locked=True, expected=head_pin)
        require(pending is not None and pending['intent_sha256'] == intent_pin,
                'Original pending export intent differs')
        destination = Path(pending['destination'])
        require(not destination.exists() and not destination.is_symlink(),
                'Retain partial or complete export artifacts; cannot abandon them')
        audit = _audit(roots, frozen, pin, root, head, source_inputs=source_inputs, options=options)
        require(audit['exchange_ledger_audit_sha256'] == pending['audit_sha256'],
                'Original approved audit changed; cannot abandon unwritten export')
        value = _revision(pin, pending['sequence'], head_pin, 'abandon_unwritten_export',
                          head['ledger'], head['index'], intent_pin)
        return _append(root, pin, head, pending, total, value)


def _record_closure_locked(roots, frozen, pin, root, head_pin, raw_entry, closed_pin, *,
                           source_inputs, options):
    head, pending, total = _snapshot(root, pin, locked=True, expected=head_pin)
    require(pending is None, 'Unfinished export intent requires independent recovery')
    output.disjoint_outputs([root], _paths({'entry': raw_entry}))
    declared, _, _ = ledger.record_closure(
        roots, frozen, pin, head['ledger'], ab.digest(head['ledger']), _entries(head['index']),
        ledger._entry(raw_entry), closed_pin, source_inputs=source_inputs,
        options=options, confirmed=True)
    eid = declared['exchanges'][-1]['exchange_id']
    index = {**head['index'], eid: raw_entry}
    value = _revision(pin, head['sequence'] + 1, head_pin, 'record_closure', declared, index)
    return _append(root, pin, head, None, total, value)


def record_closure(roots, frozen, pin, store, head_pin, raw_entry, closed_pin, *,
                   source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and ab.pin(head_pin) and ab.pin(closed_pin),
            'Explicit independent closure and current head digests required')
    with _lock(store) as root:
        return _record_closure_locked(roots, frozen, pin, root, head_pin, raw_entry, closed_pin,
                                      source_inputs=source_inputs, options=options)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('initialize', 'inspect', 'export-next', 'recover-export',
                 'abandon-unwritten', 'record-closure'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite', 'store'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--suite-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'initialize':
            p.add_argument('--head-sha256', required=True)
        if name == 'inspect':
            p.add_argument('--review-ready', action='store_true')
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
        elif name == 'export-next':
            p.add_argument('--audit-sha256', required=True)
            p.add_argument('--exchange-id', required=True)
            p.add_argument('--preview', type=Path, required=True)
            p.add_argument('--preview-sha256', required=True)
            p.add_argument('--exchange', type=Path, required=True)
        elif name in ('recover-export', 'abandon-unwritten'):
            p.add_argument('--intent-sha256', required=True)
            if name == 'recover-export':
                p.add_argument('--export-sha256', required=True)
        elif name == 'record-closure':
            p.add_argument('--closure-entry', type=Path, required=True)
            p.add_argument('--closed-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        frozen = planner._load(a.suite)
        roots, _, sources = suite._load_members(frozen['specification'], a.members,
                                                reviewing=getattr(a, 'review_ready', False))
        if sources is not None:
            sources = {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
                       for mid, row in sources.items()}
        options, _ = source._local_checkers() if sources is not None else (None, None)
        opts = {'source_inputs': sources, 'options': options, 'confirmed': True}
        base = roots, frozen, a.suite_sha256, a.store
        protected = [a.members, a.suite]
        output.disjoint_outputs([a.store], protected)
        if a.command == 'initialize':
            result = initialize(*base, **opts)
        elif a.command == 'inspect':
            target = a.output or a.verify_report
            head, pending, _ = _snapshot(a.store, a.suite_sha256, expected=a.head_sha256)
            extra = [] if pending is None else [Path(pending['destination'])]
            output.disjoint_outputs([target], [*protected, a.store, *_paths(head['index']), *extra])
            result = inspect(*base, a.head_sha256, **opts)
            if a.output:
                ledger._save_new(target, result)
            else:
                require(batch._private_bytes(target, ws.MAX_JSON) == ws.json_bytes(result),
                        'Saved managed status differs from current recomputation')
            print(result['store_status_sha256'])
            return 0
        elif a.command == 'export-next':
            output.disjoint_outputs([a.exchange], [*protected, a.store, a.preview])
            output.disjoint_outputs([a.store], [a.preview])
            result = export_next(*base, a.head_sha256, a.audit_sha256, a.exchange_id,
                                 planner._load(a.preview), a.preview_sha256, a.exchange, **opts)
        elif a.command == 'recover-export':
            result = recover_export(*base, a.head_sha256, a.intent_sha256, a.export_sha256, **opts)
        elif a.command == 'abandon-unwritten':
            result = abandon_unwritten(*base, a.head_sha256, a.intent_sha256, **opts)
        else:
            output.disjoint_outputs([a.store], [a.closure_entry])
            result = record_closure(*base, a.head_sha256, planner._load(a.closure_entry),
                                    a.closed_sha256, **opts)
        print(result['revision_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Managed exchange store refused or interrupted; preserve original records and inspect.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
