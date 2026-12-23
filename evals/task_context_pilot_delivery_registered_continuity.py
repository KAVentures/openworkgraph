"""Verify registered worklist custody and produce a single private continuity bundle.

Every descriptor, original worklist bundle and original review is checked.
The result is a reproducible local review aid, never approval or execution.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_delivery_review_registration as registration
from . import task_context_pilot_delivery_review_worklist as worklist
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_replay as replay
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.task-context-registered-continuity.v1'
FILES = ('snapshot-index.json', 'continuity-spec.json', *continuity.FILES,
         'registered-continuity-receipt.json')
PIN = 'registered_continuity_bundle_sha256'
require = ab.require


def _descriptors(paths, pins):
    require(isinstance(paths, (tuple, list)) and isinstance(pins, (tuple, list))
            and len(paths) == len(pins) and 2 <= len(paths) <= continuity.MAX_SNAPSHOTS
            and all(ab.pin(pin) for pin in pins),
            'Explicit ordered descriptor paths and independent pins required')
    paths = [Path(p) for p in paths]
    require(len({p.resolve() for p in paths}) == len(paths),
            'Duplicate descriptor path')
    values = [registration.read_descriptor(p, pin) for p, pin in zip(paths, pins)]
    index = registration._index(list(zip(values, pins)))
    return paths, values, index


def _original_bundle(row, descriptor, report):
    """Check all saved worklist bytes using the already recomputed original report."""
    target = ws.private_dir(Path(descriptor['worklist_bundle_dir']))
    output.disjoint_outputs([target], worklist._protected(
        row['args'], row['queue_options'], row['mode'], row['basis']))
    ws.exact_names(target, worklist.FILES)
    values = worklist._values(report)
    receipt = values[-1]
    require(receipt['execution_authorized'] is False
            and receipt['delivery_review_worklist_bundle_sha256']
            == descriptor['worklist_bundle_sha256']
            and receipt['delivery_review_worklist_sha256'] == row['worklist_pin']
            and all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                    for name, raw in zip(worklist.FILES, values[:3])),
            'Retained original worklist bundle differs from exact recomputation')
    return receipt


def _resolve(paths, pins):
    paths, descriptors, index = _descriptors(paths, pins)
    original_paths = [p for d in descriptors for p in registration._paths(d)]
    snapshots, loaded_paths = continuity._load_index_value(
        index, protected=[*paths, *original_paths])
    protected = [*loaded_paths, *continuity._protected(snapshots)]
    spec = continuity.specification(snapshots)
    spec_pin = ab.digest(spec)
    require(all(d['suite_sha256'] == spec['suite_sha256'] for d in descriptors),
            'Registered suite differs from recomputed frozen suite')
    return paths, descriptors, index, snapshots, spec, spec_pin, protected


@replay.unchanged_sources
def _compute(paths, pins, target=None):
    paths, descriptors, index, snapshots, spec, spec_pin, protected = _resolve(paths, pins)
    if target is not None:
        output.disjoint_outputs([target], protected)
    before = continuity._statuses(snapshots)
    reports, receipts = [], []
    for row, descriptor in zip(snapshots, descriptors):
        report = worklist.review(
            *row['args'], queue_options=row['queue_options'], queue_pin=row['queue_pin'],
            mode=row['mode'], basis=row['basis'], basis_pin=row['basis_pin'], confirmed=True)
        require(report['delivery_review_worklist_sha256'] == row['worklist_pin'],
                'Original worklist differs from independent digest')
        receipts.append(_original_bundle(row, descriptor, report))
        reports.append(report)
    require(continuity._statuses(snapshots) == before,
            'Original attempt inventory changed during continuity review')
    continuity._verify_spec(snapshots, spec, spec_pin)
    require([registration.read_descriptor(p, pin) for p, pin in zip(paths, pins)]
            == descriptors, 'Original descriptor changed during review')
    # Recheck retained bundle bytes after all original worklists have been reviewed.
    for row, descriptor, report in zip(snapshots, descriptors, reports):
        _original_bundle(row, descriptor, report)
    members = {m['member_id'] for m in snapshots[0]['args'][1]['members']}
    report = continuity._project(spec, spec_pin, reports, members)
    values = continuity._values(report)
    payloads = (ws.json_bytes(index), ws.json_bytes(spec), *values[:3])
    require(all(len(raw) <= ws.MAX_JSON for raw in payloads),
            'Registered continuity file exceeds private byte budget')
    receipt = queue._digest({
        'format': FORMAT,
        'suite_sha256': spec['suite_sha256'],
        'descriptor_sha256s': list(pins),
        'original_worklist_bundle_sha256s': [
            r['delivery_review_worklist_bundle_sha256'] for r in receipts],
        'continuity_specification_sha256': spec_pin,
        'continuity_bundle_sha256': values[-1]['delivery_review_continuity_bundle_sha256'],
        'files': {name: collector.sha(raw) for name, raw in zip(FILES[:-1], payloads)},
        'execution_authorized': False,
        'historical_completeness_verified': False,
        'trusted_chronology_verified': False,
    }, PIN)
    return (*payloads, ws.json_bytes(receipt)), receipt


def preview(paths, pins, *, confirmed=False):
    """Read-only recomputation; retain the resulting digest independently."""
    require(confirmed is True, 'Explicit private review required')
    return _compute(paths, pins)[1]


def _verify_files(target, payloads):
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, payloads)),
            'Saved registered continuity differs from exact recomputation')


def export(paths, pins, destination, expected_pin, *, confirmed=False):
    """Require the independently retained preview before any output is written."""
    require(confirmed is True and ab.pin(expected_pin),
            'Explicit private export and independent preview digest required')
    target = Path(destination)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive registered continuity directory')
    payloads, receipt = _compute(paths, pins, target)
    require(receipt[PIN] == expected_pin, 'Registered continuity preview changed')
    target.mkdir(mode=0o700)
    for name, raw in zip(FILES, payloads):
        collector.save(target / name, raw)
    _verify_files(target, payloads)
    return receipt


def verify(paths, pins, destination, expected_pin, *, confirmed=False):
    require(confirmed is True and ab.pin(expected_pin),
            'Explicit private verification and independent bundle digest required')
    target = ws.private_dir(destination)
    payloads, receipt = _compute(paths, pins, target)
    require(receipt[PIN] == expected_pin, 'Registered continuity bundle digest changed')
    _verify_files(target, payloads)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--bundle', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == 'preview':
            result = preview(a.descriptor, a.descriptor_sha256, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(a.descriptor, a.descriptor_sha256, a.bundle,
                               a.bundle_sha256, confirmed=True)
        print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Registered continuity refused; inspect original artifacts and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
