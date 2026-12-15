"""Retrieve exact deduplicated item observations from verified private custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_compact_projection as compact
from . import task_context_pilot_delivery_advisory_item_query as items
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws

require = ab.require


def _page(common, index, index_pin, bundle, bundle_pin, value, cursor, target=None):
    compact.validate(value)
    source, reports, originals, rounds, receipt = items._load(
        common, index, index_pin, bundle, bundle_pin, target)
    return compact.page(source, reports, originals, rounds, receipt[timeline.PIN],
                        receipt[timeline.REPORT_PIN], value, cursor)


def read(common, index, index_pin, bundle, bundle_pin, value, cursor=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private compact item inspection required')
    return _page(common, index, index_pin, bundle, bundle_pin, value, cursor)


def export(common, index, index_pin, bundle, bundle_pin, value, cursor,
           target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent compact page preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive compact evidence page path')
    page = _page(common, index, index_pin, bundle, bundle_pin, value, cursor, target)
    require(page[compact.PIN] == expected, 'Original compact page preview changed')
    raw = evidence.canonical(page)
    collector.save(target, raw)
    require(batch._private_bytes(target, value['item_query']['max_bytes']) == raw,
            'Saved compact page differs')
    return page


def verify(common, index, index_pin, bundle, bundle_pin, value, cursor,
           target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent compact page digest required')
    page = _page(common, index, index_pin, bundle, bundle_pin, value, cursor, Path(target))
    require(page[compact.PIN] == expected
            and batch._private_bytes(target, value['item_query']['max_bytes']) == evidence.canonical(page),
            'Saved compact page differs from original recomputation')
    return page


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        items._scope_flags(p)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--page-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        # Compact cursors use the same exact keys but a distinct format and
        # query digest. The compact projection independently verifies both.
        args, base, cursor = items._args(a)
        value = compact.query(base)
        if a.command == 'preview':
            page = read(*args, value, cursor, confirmed=True)
            if a.show_private_json:
                print(evidence.canonical(page).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            page = operation(*args, value, cursor, a.output, a.page_sha256, confirmed=True)
        print(page[compact.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Compact item evidence refused; inspect exact source, query and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
