"""Read bounded item changes between two independently verified timelines."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_incremental_projection as delta
from . import task_context_pilot_delivery_advisory_item_projection as items
from . import task_context_pilot_delivery_advisory_item_query as source
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

require = ab.require


def _values(common, before, after, value, cursor, target=None):
    delta.validate(value)
    require(len(before) == len(after) == 4, 'Independent original and extended timeline custody required')
    output.disjoint_outputs([before[0], before[2]], [after[0], after[2]])
    if target is not None:
        output.disjoint_outputs([target], [before[0], before[2], after[0], after[2]])
    old = source._load(common, *before, target=target)
    new = source._load(common, *after, target=target)
    _, old_rows = timeline._index(before[0], before[1], common[-1])
    _, new_rows = timeline._index(after[0], after[1], common[-1])
    require(len(new_rows) > len(old_rows) and new_rows[:len(old_rows)] == old_rows,
            'Extended timeline index must preserve the exact original retained prefix')
    page = delta.page(old[:4], new[:4], old[-1][timeline.PIN], new[-1][timeline.PIN],
                      old[-1][timeline.REPORT_PIN], new[-1][timeline.REPORT_PIN], value, cursor)
    require(source._load(common, *before, target=target) == old
            and source._load(common, *after, target=target) == new,
            'Original or extended item evidence changed during inspection')
    return page


def read(common, before, after, value, cursor=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private incremental item inspection required')
    return _values(common, before, after, value, cursor)


def export(common, before, after, value, cursor, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent incremental page preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive incremental item page path')
    page = _values(common, before, after, value, cursor, target)
    require(page[delta.PIN] == expected, 'Original incremental page preview changed')
    raw = evidence.canonical(page)
    collector.save(target, raw)
    require(batch._private_bytes(target, value['item_filter']['max_bytes']) == raw,
            'Saved incremental page differs')
    return page


def verify(common, before, after, value, cursor, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent incremental page digest required')
    page = _values(common, before, after, value, cursor, Path(target))
    require(page[delta.PIN] == expected
            and batch._private_bytes(target, value['item_filter']['max_bytes']) == evidence.canonical(page),
            'Saved incremental page differs from original recomputation')
    return page


def _cursor(raw):
    if raw is None:
        return None
    require(len(raw.encode('utf-8')) <= 2048, 'Incremental cursor exceeds byte budget')
    value = collector.decode(raw.encode('utf-8'))
    evidence._exact(value, delta.CURSOR_KEYS, 'Unexpected incremental cursor fields')
    return value


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = commands.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'original-index',
                     'original-bundle', 'extended-index', 'extended-bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--packet-number', action='append', type=int, default=[])
        p.add_argument('--item', action='append', default=[])
        p.add_argument('--require-flag', choices=items.FLAGS, action='append', default=[])
        p.add_argument('--flag-match', choices=('all', 'any'), default='all')
        p.add_argument('--change', choices=delta.CHANGES, default='all')
        p.add_argument('--max-rows', type=int, default=20)
        p.add_argument('--max-bytes', type=int, default=32768)
        p.add_argument('--cursor-json')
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
               a.plan, a.plan_sha256), a.batch, a.batch_sha256, a.workbench, a.workbench_sha256)
    before = (a.original_index, a.original_index_sha256, a.original_bundle, a.original_bundle_sha256)
    after = (a.extended_index, a.extended_index_sha256, a.extended_bundle, a.extended_bundle_sha256)
    try:
        value = delta.query(packet_numbers=a.packet_number,
                            item_selectors=[source._selector(x) for x in a.item],
                            required_flags=a.require_flag, flag_match=a.flag_match,
                            change=a.change, max_rows=a.max_rows, max_bytes=a.max_bytes)
        cursor = _cursor(a.cursor_json)
        if a.command == 'preview':
            page = read(common, before, after, value, cursor, confirmed=True)
            if a.show_private_json:
                print(evidence.canonical(page).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            page = operation(common, before, after, value, cursor, a.output,
                             a.page_sha256, confirmed=True)
        print(page[delta.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Incremental item evidence refused; inspect exact source and extension pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
