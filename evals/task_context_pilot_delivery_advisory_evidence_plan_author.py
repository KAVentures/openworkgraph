"""Author a bounded local context plan from explicit operator filters.

A plan is a declaration of query scope, not authorization or evidence of
provider consumption. Verify each requested query against original custody
before creating its canonical private file.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_evidence_query as query
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws

require = ab.require


def selection(kinds, *, packet_numbers=(), first_snapshot=None, last_snapshot=None,
              selection='all', transition_change='all', max_rows=20, max_bytes=16384,
              max_pages=12, max_total_bytes=128 * 1024):
    """Build explicit first-page queries in the requested kind order."""
    require(isinstance(kinds, (tuple, list)) and 1 <= len(kinds) <= len(evidence.KINDS)
            and all(kind in evidence.KINDS for kind in kinds)
            and len(set(kinds)) == len(kinds), 'Distinct explicit query kinds required')
    require(transition_change == 'all' or 'transition' in kinds,
            'Transition filter requires an explicit transition query')
    rows = [packing.entry(evidence.query(
        kind, packet_numbers=packet_numbers, first_snapshot=first_snapshot,
        last_snapshot=last_snapshot, selection=selection,
        change=transition_change if kind == 'transition' else 'all',
        max_rows=max_rows, max_bytes=max_bytes)) for kind in kinds]
    return packing.plan(rows, max_pages=max_pages, max_total_bytes=max_total_bytes)


def _values(common, index, index_pin, bundle, bundle_pin, value, target=None):
    packing.validate(value)
    require(all(row['start_cursor'] is None for row in value['queries']),
            'Use verified context resume authoring for continuation plans')
    source, reports, receipt = query._open(common, index, index_pin, bundle, bundle_pin, target)
    raw = evidence.canonical(value)
    # Use the same budget and coverage projection as the consuming command,
    # including empty populations and budgets that cannot contain the receipt.
    files, projected = packing.build(source, reports, receipt[timeline.PIN],
                                      receipt[timeline.REPORT_PIN], value)
    require(projected['plan_sha256'] == collector.sha(raw),
            'Context plan digest differs from its consumer')
    return raw, projected


def preview(common, index, index_pin, bundle, bundle_pin, value, *, confirmed=False):
    require(confirmed is True, 'Explicit private plan authoring required')
    raw, receipt = _values(common, index, index_pin, bundle, bundle_pin, value)
    return {'plan_bytes_sha256': collector.sha(raw), 'projected_bundle': receipt}


def export(common, index, index_pin, bundle, bundle_pin, value, target, expected,
           *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent plan preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive context plan path')
    raw, receipt = _values(common, index, index_pin, bundle, bundle_pin, value, target)
    require(collector.sha(raw) == expected, 'Original context plan preview changed')
    collector.save(target, raw)
    require(batch._private_bytes(target, packing.MAX_PLAN_BYTES) == raw,
            'Saved context plan differs from original declaration')
    return expected


def verify(common, index, index_pin, bundle, bundle_pin, value, target, expected,
           *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent plan digest required')
    raw, receipt = _values(common, index, index_pin, bundle, bundle_pin, value, target)
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, packing.MAX_PLAN_BYTES) == raw,
            'Saved context plan differs from original declaration')
    return expected


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index', 'timeline-bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--kind', choices=evidence.KINDS, action='append', required=True)
        p.add_argument('--packet-number', action='append', type=int, default=[])
        p.add_argument('--first-snapshot', type=int)
        p.add_argument('--last-snapshot', type=int)
        p.add_argument('--selection', choices=evidence.SELECTIONS, default='all')
        p.add_argument('--transition-change', choices=evidence.CHANGES, default='all')
        p.add_argument('--max-rows', type=int, default=20)
        p.add_argument('--max-bytes', type=int, default=16384)
        p.add_argument('--max-pages', type=int, default=12)
        p.add_argument('--max-total-bytes', type=int, default=128 * 1024)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--context-plan-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    args = (common, a.timeline_index, a.timeline_index_sha256,
            a.timeline_bundle, a.timeline_bundle_sha256)
    try:
        value = selection(a.kind, packet_numbers=a.packet_number,
                          first_snapshot=a.first_snapshot, last_snapshot=a.last_snapshot,
                          selection=a.selection, transition_change=a.transition_change,
                          max_rows=a.max_rows, max_bytes=a.max_bytes,
                          max_pages=a.max_pages, max_total_bytes=a.max_total_bytes)
        if a.command == 'preview':
            result = preview(*args, value, confirmed=True)
            if a.show_private_json:
                print(evidence.canonical(result).decode('ascii'))
                return 0
            digest = result['plan_bytes_sha256']
        else:
            operation = export if a.command == 'export' else verify
            digest = operation(*args, value, a.output, a.context_plan_sha256, confirmed=True)
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Context plan refused; inspect exact source, scope and budget.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
