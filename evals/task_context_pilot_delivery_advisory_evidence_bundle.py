"""Retain a bounded multi-query context bundle from exact local custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from . import task_context_pilot_delivery_advisory_evidence_projection as projection
from . import task_context_pilot_delivery_advisory_evidence_query as evidence
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

require = ab.require


def _plan(path, pin):
    require(ab.pin(pin), 'Independent exact context plan byte digest required')
    raw = batch._private_bytes(path, packing.MAX_PLAN_BYTES)
    require(collector.sha(raw) == pin, 'Original context plan bytes changed')
    value = collector.decode(raw)
    packing.validate(value)
    require(projection.canonical(value) == raw, 'Context plan must use canonical compact JSON')
    return raw, value


def _values(common, index, index_pin, bundle, bundle_pin, plan, plan_pin, target=None):
    raw, value = _plan(plan, plan_pin)
    if target is not None:
        output.disjoint_outputs([target], [plan, index, bundle])
    # The plan is operator input, not a source of new authority.
    source, reports, receipt = evidence._open(common, index, index_pin, bundle, bundle_pin, target)
    files, packed = packing.build(source, reports, receipt[timeline.PIN],
                                  receipt[timeline.REPORT_PIN], value)
    require(packed['plan_sha256'] == plan_pin and _plan(plan, plan_pin)[0] == raw,
            'Context plan changed during bundle preparation')
    return files, packed


def preview(common, index, index_pin, bundle, bundle_pin, plan, plan_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private context preparation required')
    return _values(common, index, index_pin, bundle, bundle_pin, plan, plan_pin)[1]


def _bundle(common, index, index_pin, bundle, bundle_pin, plan, plan_pin,
            destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent context bundle preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Context directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive context directory')
    files, receipt = _values(common, index, index_pin, bundle, bundle_pin,
                             plan, plan_pin, target)
    require(receipt[packing.PIN] == expected, 'Original context bundle preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in files.items():
            collector.save(target / name, raw)
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, packing.MAX_TOTAL_BYTES) == raw
                for name, raw in files.items()),
            'Saved context bundle differs from original recomputation')
    return receipt


def export(common, index, index_pin, bundle, bundle_pin, plan, plan_pin,
           destination, expected, *, confirmed=False):
    return _bundle(common, index, index_pin, bundle, bundle_pin, plan, plan_pin,
                   destination, expected, False, confirmed)


def verify(common, index, index_pin, bundle, bundle_pin, plan, plan_pin,
           destination, expected, *, confirmed=False):
    return _bundle(common, index, index_pin, bundle, bundle_pin, plan, plan_pin,
                   destination, expected, True, confirmed)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = commands.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index',
                     'timeline-bundle', 'context-plan'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    args = (common, a.timeline_index, a.timeline_index_sha256,
            a.timeline_bundle, a.timeline_bundle_sha256,
            a.context_plan, a.context_plan_sha256)
    try:
        if a.command == 'preview':
            receipt = preview(*args, confirmed=True)
            if a.show_private_json:
                print(projection.canonical(receipt).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            receipt = operation(*args, a.output, a.bundle_sha256, confirmed=True)
        print(receipt[packing.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Context bundle refused; inspect exact source, plan and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
