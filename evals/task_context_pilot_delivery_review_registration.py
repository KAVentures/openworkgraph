"""Register a verified private worklist for delivery review continuity.

Capture the existing original CLI arguments and independently pinned
worklist bundle, then assemble explicit ordered descriptors into the
existing continuity index. Registration is not review or authorization.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_feedback as feedback
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_brief as brief
from . import task_context_pilot_delivery_feedback_history as history
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_delivery_feedback_intake as intake
from . import task_context_pilot_delivery_review_worklist as worklist
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.task-context-delivery-review-snapshot-descriptor.v1'
FIELDS = ('format', 'suite_sha256', 'snapshot', 'worklist_bundle_sha256',
          'worklist_bundle_dir', 'execution_authorized', 'descriptor_sha256')
require = ab.require


def _canonical(path):
    require(isinstance(path, (str, Path)), 'Original local path required')
    return str(Path(path).resolve())


def _local_row(a, mode, as_of, worklist_pin):
    """Use exactly the existing continuity index shape."""
    row = {k: _canonical(getattr(a, k)) for k in continuity.PATH_FIELDS}
    for key in continuity.PIN_FIELDS:
        row[key] = worklist_pin if key == 'worklist_sha256' else getattr(a, key)
    row.update(snapshot_id=a.snapshot_id, as_of=as_of, mode=mode,
               queue_as_of=a.queue_as_of, intake_index=None, intake_index_sha256=None,
               history_index=None, history_spec=None, history_spec_sha256=None)
    if mode == 'intake':
        row.update(intake_index=_canonical(a.intake_index),
                   intake_index_sha256=a.intake_index_sha256)
    else:
        row.update(history_index=_canonical(a.history_index),
                   history_spec=_canonical(a.history_spec),
                   history_spec_sha256=a.history_spec_sha256)
    gate.exact(row, continuity.LOCAL_FIELDS, 'registered local snapshot')
    return row


def _check_descriptor(value, pin):
    gate.exact(value, FIELDS, 'snapshot descriptor')
    feedback._check(value, 'descriptor_sha256', pin, FORMAT)
    require(ab.pin(value['suite_sha256']) and ab.pin(value['worklist_bundle_sha256'])
            and value['execution_authorized'] is False,
            'Invalid original snapshot descriptor')
    row = value['snapshot']
    gate.exact(row, continuity.LOCAL_FIELDS, 'registered local snapshot')
    require(ws.safe_case_id(row['snapshot_id']) and len(row['snapshot_id']) <= 80,
            'Invalid snapshot identifier')
    require(all(ab.pin(row[k]) for k in continuity.PIN_FIELDS),
            'Original independent snapshot pins required')
    require(handoff._date(row['as_of']) >= handoff._date(row['queue_as_of']),
            'Snapshot date predates original queue')
    for key in continuity.PATH_FIELDS:
        continuity._path(row[key])
    continuity._path(value['worklist_bundle_dir'])
    if row['mode'] == 'intake':
        continuity._path(row['intake_index'])
        require(ab.pin(row['intake_index_sha256'])
                and all(row[k] is None for k in (
                    'history_index', 'history_spec', 'history_spec_sha256')),
                'Invalid original intake descriptor')
    else:
        require(row['mode'] == 'history' and row['intake_index'] is None
                and row['intake_index_sha256'] is None
                and ab.pin(row['history_spec_sha256']), 'Invalid original history descriptor')
        continuity._path(row['history_index'])
        continuity._path(row['history_spec'])
    return row


def _basis(a):
    if a.intake_index is not None:
        require(a.as_of and ab.pin(a.intake_index_sha256)
                and not a.history_spec and not a.history_spec_sha256,
                'Supply only original intake arguments')
        spec = lineage._json(a.intake_index)
        return 'intake', {
            'specification': spec, 'specification_pin': a.intake_index_sha256,
            'as_of': a.as_of,
        }, a.as_of, [a.intake_index, *intake._index_paths(spec)]
    require(a.history_index and a.history_spec and ab.pin(a.history_spec_sha256)
            and not a.as_of and not a.intake_index_sha256,
            'Supply only original history arguments')
    snapshots, paths = history._load_index(a.history_index)
    spec = lineage._json(a.history_spec)
    return 'history', {'snapshots': snapshots, 'spec': spec,
                       'spec_pin': a.history_spec_sha256}, snapshots[-1]['as_of'], [a.history_spec, *paths]


def record(a):
    """Verify the original exact worklist bundle and retain a private descriptor.

    The argparse namespace uses the existing original review flags. It is
    intentionally local, with no external service or provider invocation.
    """
    require(a.confirm_local is True and ab.pin(a.worklist_bundle_sha256)
            and ws.safe_case_id(a.snapshot_id) and len(a.snapshot_id) <= 80,
            'Explicit local registration, snapshot ID and independent bundle digest required')
    args, opts, protected = feedback._cli_queue(a)
    mode, basis, date, paths = _basis(a)
    target = Path(a.output)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], [*protected, *paths, a.worklist_bundle])
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive snapshot descriptor')
    verified = worklist.verify(*args, queue_options=opts, queue_pin=a.queue_sha256,
                               mode=mode, basis=basis, basis_pin=a.feedback_basis_sha256,
                               destination=a.worklist_bundle,
                               bundle_pin=a.worklist_bundle_sha256, confirmed=True)
    require(verified['execution_authorized'] is False,
            'Original worklist may not authorize execution')
    row = _local_row(a, mode, date, verified['delivery_review_worklist_sha256'])
    descriptor = queue._digest({
        'format': FORMAT, 'suite_sha256': args[1]['suite_sha256'], 'snapshot': row,
        'worklist_bundle_sha256': a.worklist_bundle_sha256,
        'worklist_bundle_dir': _canonical(a.worklist_bundle),
        'execution_authorized': False,
    }, 'descriptor_sha256')
    _check_descriptor(descriptor, descriptor['descriptor_sha256'])
    raw = ws.json_bytes(descriptor)
    collector.save(target, raw)
    require(batch._private_bytes(target, ws.MAX_JSON) == raw,
            'Saved snapshot descriptor differs from verified bytes')
    return descriptor


def read_descriptor(path, pin):
    raw = batch._private_bytes(path, ws.MAX_JSON)
    value = collector.decode(raw)
    require(raw == ws.json_bytes(value), 'Snapshot descriptor must have canonical JSON bytes')
    _check_descriptor(value, pin)
    return value


def _index(descriptors):
    """Assemble exact registered snapshot rows without claiming recomputation."""
    require(isinstance(descriptors, list) and 2 <= len(descriptors) <= continuity.MAX_SNAPSHOTS,
            'Supply two to twelve independently retained snapshot descriptors')
    rows, seen, reviews, queues, worklists = [], set(), set(), set(), set()
    suite_pin = previous_date = None
    for value, pin in descriptors:
        row = _check_descriptor(value, pin)
        if suite_pin is None:
            suite_pin = value['suite_sha256']
        require(value['suite_sha256'] == suite_pin, 'Registered snapshots use different suites')
        date = handoff._date(row['as_of'])
        require(previous_date is None or date >= previous_date,
                'Declared snapshot dates cannot go backwards')
        previous_date = date
        sid = row['snapshot_id'].casefold()
        require(sid not in seen and row['delivery_review_sha256'] not in reviews
                and row['queue_sha256'] not in queues and row['worklist_sha256'] not in worklists,
                'Use distinct original review snapshots in explicit declared order')
        seen.add(sid)
        reviews.add(row['delivery_review_sha256'])
        queues.add(row['queue_sha256'])
        worklists.add(row['worklist_sha256'])
        rows.append(dict(row))
    return {'format': continuity.INDEX, 'snapshots': rows}


def _paths(descriptor):
    row = descriptor['snapshot']
    keys = ('intake_index',) if row['mode'] == 'intake' else ('history_index', 'history_spec')
    return [Path(row[k]) for k in (*continuity.PATH_FIELDS, *keys)] + [
        Path(descriptor['worklist_bundle_dir'])]


def assemble(paths, pins, destination, *, confirmed=False):
    """Assemble a private index from independently retained registration pins.

    This checks the exact descriptor files, but does not reopen original
    worklists. The original continuity specification and export do that.
    """
    require(confirmed is True and isinstance(paths, list) and isinstance(pins, list)
            and len(paths) == len(pins) and 2 <= len(paths) <= continuity.MAX_SNAPSHOTS
            and all(ab.pin(pin) for pin in pins),
            'Explicit ordered descriptor paths and independent pins required')
    require(len({_canonical(p) for p in paths}) == len(paths),
            'Duplicate retained descriptor path')
    target = Path(destination)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], paths)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive continuity index')
    values = [read_descriptor(path, pin) for path, pin in zip(paths, pins)]
    output.disjoint_outputs([target], [p for value in values for p in _paths(value)])
    index = _index(list(zip(values, pins)))
    require([read_descriptor(path, pin) for path, pin in zip(paths, pins)] == values,
            'Original snapshot descriptor changed during index assembly')
    raw = ws.json_bytes(index)
    collector.save(target, raw)
    require(batch._private_bytes(target, ws.MAX_JSON) == raw,
            'Saved continuity index differs from computed bytes')
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('record')
    brief.add_review_arguments(p)
    for flag in ('action-template', 'declarations', 'submissions', 'worklist-bundle', 'output'):
        p.add_argument('--' + flag, type=Path, required=True)
    for flag in ('action-template', 'declarations', 'queue', 'feedback-basis', 'worklist-bundle'):
        p.add_argument('--' + flag + '-sha256', required=True)
    p.add_argument('--queue-as-of', required=True)
    p.add_argument('--snapshot-id', required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--intake-index', type=Path)
    group.add_argument('--history-index', type=Path)
    p.add_argument('--intake-index-sha256')
    p.add_argument('--as-of')
    p.add_argument('--history-spec', type=Path)
    p.add_argument('--history-spec-sha256')
    p = sub.add_parser('assemble-index')
    p.add_argument('--descriptor', type=Path, action='append', required=True)
    p.add_argument('--descriptor-sha256', action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == 'record':
            result = record(a)
            pin = result['descriptor_sha256']
        else:
            result = assemble(a.descriptor, a.descriptor_sha256, a.output, confirmed=True)
            pin = ab.digest(result)
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Snapshot registration refused; inspect original worklist and independent descriptor pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
