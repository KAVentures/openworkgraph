"""Read a verified advisory timeline and query bounded categorical evidence.

The command never invokes a provider. Exact local source custody is checked
before any projection. Private JSON output requires explicit confirmation;
a local result does not authorize distribution or execution.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_projection as projection
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

require = ab.require
MAX_CURSOR = 2048


def _open(common, index, index_pin, bundle, bundle_pin, target=None):
    """Reuse the verified timeline material instead of a separate source scan."""
    require(len(common) == 5 and ab.pin(index_pin) and ab.pin(bundle_pin),
            'Independent timeline index and bundle pins required')
    source = Path(bundle)
    require(not source.is_symlink(), 'Timeline bundle cannot be a symbolic link')
    ws.private_dir(source)
    if target is not None:
        output.disjoint_outputs([target], [source, index])
    candidates = output.OutputTargets(source, *((target,) if target is not None else ()))
    values, receipt, report, reports = timeline._verified_values(
        common, index, index_pin, candidates)
    require(receipt[timeline.PIN] == bundle_pin, 'Original timeline preview changed')
    ws.exact_names(source, timeline.FILES)
    require(all(batch._private_bytes(source / name, ws.MAX_JSON) == raw
                for name, raw in zip(timeline.FILES, values)),
            'Saved timeline bundle differs from original recomputation')
    require(report[timeline.REPORT_PIN] == receipt[timeline.REPORT_PIN],
            'Original timeline report digest differs')
    return report, reports, receipt


def read(common, index, index_pin, bundle, bundle_pin, query, cursor=None,
         *, confirmed=False):
    """Return one private page; no writes, network or filesystem cache."""
    require(confirmed is True, 'Explicit private evidence inspection required')
    projection._query(query)
    report, reports, receipt = _open(common, index, index_pin, bundle, bundle_pin)
    return projection.page(report, reports, receipt[timeline.PIN],
                           receipt[timeline.REPORT_PIN], query, cursor)


def export(common, index, index_pin, bundle, bundle_pin, query, cursor,
           target, expected, *, confirmed=False):
    """Write an exclusive private canonical page using an independent page pin."""
    require(confirmed is True and ab.pin(expected), 'Independent private evidence page pin required')
    projection._query(query)
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive evidence page path')
    report, reports, receipt = _open(common, index, index_pin, bundle, bundle_pin, target)
    page = projection.page(report, reports, receipt[timeline.PIN],
                           receipt[timeline.REPORT_PIN], query, cursor)
    require(page[projection.PIN] == expected, 'Original evidence page preview changed')
    raw = projection.canonical(page)
    collector.save(target, raw)
    require(batch._private_bytes(target, query['max_bytes']) == raw,
            'Saved evidence page differs from original projection')
    return page


def verify(common, index, index_pin, bundle, bundle_pin, query, cursor,
           target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent private evidence page pin required')
    projection._query(query)
    target = Path(target)
    report, reports, receipt = _open(common, index, index_pin, bundle, bundle_pin, target)
    page = projection.page(report, reports, receipt[timeline.PIN],
                           receipt[timeline.REPORT_PIN], query, cursor)
    require(page[projection.PIN] == expected
            and batch._private_bytes(target, query['max_bytes']) == projection.canonical(page),
            'Saved evidence page differs from original projection')
    return page


def _decode_cursor(raw):
    require(isinstance(raw, str) and len(raw.encode('utf-8')) <= MAX_CURSOR,
            'Evidence cursor exceeds byte budget')
    cursor = collector.decode(raw.encode('utf-8'))
    projection._exact(cursor, projection.CURSOR_KEYS, 'Unexpected evidence cursor fields')
    return cursor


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
        p.add_argument('--kind', choices=projection.KINDS, required=True)
        p.add_argument('--packet-number', action='append', type=int, default=[])
        p.add_argument('--first-snapshot', type=int)
        p.add_argument('--last-snapshot', type=int)
        p.add_argument('--selection', choices=projection.SELECTIONS, default='all')
        p.add_argument('--change', choices=projection.CHANGES, default='all')
        p.add_argument('--max-rows', type=int, default=20)
        p.add_argument('--max-bytes', type=int, default=16384)
        p.add_argument('--cursor-json', help='Exact next_cursor from a previous page of this query')
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--page-sha256', required=True)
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
        query = projection.query(a.kind, packet_numbers=a.packet_number,
                                 first_snapshot=a.first_snapshot, last_snapshot=a.last_snapshot,
                                 selection=a.selection, change=a.change, max_rows=a.max_rows,
                                 max_bytes=a.max_bytes)
        cursor = _decode_cursor(a.cursor_json) if a.cursor_json is not None else None
        if a.command == 'preview':
            page = read(*args, query, cursor, confirmed=True)
            if a.show_private_json:
                print(projection.canonical(page).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            page = operation(*args, query, cursor, a.output, a.page_sha256, confirmed=True)
        print(page[projection.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Evidence query refused; inspect original timeline, query and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
