"""Author exact mixed context plans using explicit operator query selections.

No provider is contacted, no original action is modified and no sharing
permission is inferred. Preview uses the actual bounded context packer,
so zero-match and budget-limited queries remain explicit.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_bundle_projection as limits
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_projection as items
from . import task_context_pilot_delivery_advisory_item_compact_projection as compact
from . import task_context_pilot_delivery_advisory_item_query as source
from . import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws

KINDS = ('packet', 'transition', 'round', 'original_item', 'snapshot_item',
         'round_item', 'compact_snapshot_item', 'compact_round_item')
ITEM_KINDS = KINDS[3:]
SNAPSHOT_KINDS = ('snapshot_item', 'round_item', 'compact_snapshot_item', 'compact_round_item')
require = ab.require


def selection(kinds, *, packet_numbers=(), item_selectors=(), required_flags=(),
              flag_match='all', first_snapshot=None, last_snapshot=None,
              selection='all', transition_change='all', comparison_state='all',
              max_rows=20, max_bytes=16384, max_pages=12, max_total_bytes=131072):
    """Select views explicitly; reject irrelevant filters rather than silently ignore them.

    Packet and snapshot filters apply to all compatible views. Original-item
    views are static and therefore do not acquire a snapshot window. Item
    selectors and flags apply only to item views. A mixed plan may include
    both raw categorical and compact projections of the same observations;
    the resulting coverage populations may overlap.
    """
    require(isinstance(kinds, (tuple, list)) and 1 <= len(kinds) <= len(KINDS)
            and all(kind in KINDS for kind in kinds) and len(set(kinds)) == len(kinds),
            'Distinct explicit mixed view kinds required')
    has_items = any(kind in ITEM_KINDS for kind in kinds)
    has_packet = any(kind in evidence.KINDS for kind in kinds)
    has_snapshot_items = any(kind in SNAPSHOT_KINDS for kind in kinds)
    require(has_items or (not item_selectors and not required_flags and flag_match == 'all'),
            'Item filters require an item view')
    require(has_packet or selection == 'all', 'Selection filter requires a packet view')
    require('transition' in kinds or transition_change == 'all',
            'Transition change filter requires transition view')
    require(has_snapshot_items or comparison_state == 'all',
            'Comparison state filter requires a snapshot or round item view')
    require(first_snapshot is None and last_snapshot is None
            or any(kind != 'original_item' for kind in kinds),
            'Snapshot window requires a snapshot-dependent view')
    require(not (selection == 'outside_selection' and has_items),
            'Outside-workbench selection cannot be combined with selected-item views')
    if comparison_state == 'not_declared':
        require(not any(kind in ('round_item', 'compact_round_item') for kind in kinds),
                'Missing retained rounds require snapshot-item views, not round-item views')
    entries = []
    for kind in kinds:
        common = dict(packet_numbers=packet_numbers, max_rows=max_rows, max_bytes=max_bytes)
        if kind in evidence.KINDS:
            query = evidence.query(kind, **common, first_snapshot=first_snapshot,
                                   last_snapshot=last_snapshot, selection=selection,
                                   change=transition_change if kind == 'transition' else 'all')
        else:
            base_kind = kind.removeprefix('compact_')
            kwargs = dict(item_selectors=item_selectors, required_flags=required_flags,
                          flag_match=flag_match)
            if base_kind != 'original_item':
                kwargs.update(first_snapshot=first_snapshot, last_snapshot=last_snapshot,
                              comparison_state=comparison_state)
            query = items.query(base_kind, **common, **kwargs)
            if kind.startswith('compact_'):
                query = compact.query(query)
        entries.append(mixed.entry(query))
    return mixed.plan(entries, max_pages=max_pages, max_total_bytes=max_total_bytes)


def _values(common, index, index_pin, bundle, bundle_pin, value, target=None):
    mixed.validate(value)
    require(all(row['start_cursor'] is None for row in value['queries']),
            'Use verified mixed resume authoring for continuation plans')
    report, reports, originals, rounds, receipt = source._load(
        common, index, index_pin, bundle, bundle_pin, target)
    raw = evidence.canonical(value)
    files, projected = mixed.build((report, reports, originals, rounds),
                                   receipt[timeline.PIN], receipt[timeline.REPORT_PIN], value)
    require(projected['plan_sha256'] == collector.sha(raw),
            'Mixed plan digest differs from its consumer')
    return raw, projected, sum(map(len, files.values()))


def preview(common, index, index_pin, bundle, bundle_pin, value, *, confirmed=False):
    require(confirmed is True, 'Explicit private mixed plan authoring required')
    raw, receipt, size = _values(common, index, index_pin, bundle, bundle_pin, value)
    return {
        'plan_bytes_sha256': collector.sha(raw),
        'projected_bundle': receipt,
        'projected_total_serialized_bytes': size,
        'provider_token_usage_measured': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
    }


def export(common, index, index_pin, bundle, bundle_pin, value, target, expected,
           *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent mixed plan preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive mixed plan path')
    raw, _, _ = _values(common, index, index_pin, bundle, bundle_pin, value, target)
    require(collector.sha(raw) == expected, 'Original mixed plan preview changed')
    collector.save(target, raw)
    require(batch._private_bytes(target, limits.MAX_PLAN_BYTES) == raw,
            'Saved mixed plan differs from original declaration')
    return expected


def verify(common, index, index_pin, bundle, bundle_pin, value, target, expected,
           *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent mixed plan digest required')
    raw, _, _ = _values(common, index, index_pin, bundle, bundle_pin, value, Path(target))
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, limits.MAX_PLAN_BYTES) == raw,
            'Saved mixed plan differs from original declaration')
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
        p.add_argument('--kind', choices=KINDS, action='append', required=True)
        p.add_argument('--packet-number', action='append', type=int, default=[])
        p.add_argument('--item', action='append', default=[])
        p.add_argument('--require-flag', choices=items.FLAGS, action='append', default=[])
        p.add_argument('--flag-match', choices=('all', 'any'), default='all')
        p.add_argument('--first-snapshot', type=int)
        p.add_argument('--last-snapshot', type=int)
        p.add_argument('--selection', choices=evidence.SELECTIONS, default='all')
        p.add_argument('--transition-change', choices=evidence.CHANGES, default='all')
        p.add_argument('--comparison-state', choices=items.FILTERS, default='all')
        p.add_argument('--max-rows', type=int, default=20)
        p.add_argument('--max-bytes', type=int, default=16384)
        p.add_argument('--max-pages', type=int, default=12)
        p.add_argument('--max-total-bytes', type=int, default=131072)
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
               a.plan, a.plan_sha256), a.batch, a.batch_sha256, a.workbench, a.workbench_sha256)
    args = (common, a.timeline_index, a.timeline_index_sha256,
            a.timeline_bundle, a.timeline_bundle_sha256)
    try:
        value = selection(a.kind, packet_numbers=a.packet_number,
                          item_selectors=[source._selector(x) for x in a.item],
                          required_flags=a.require_flag, flag_match=a.flag_match,
                          first_snapshot=a.first_snapshot, last_snapshot=a.last_snapshot,
                          selection=a.selection, transition_change=a.transition_change,
                          comparison_state=a.comparison_state, max_rows=a.max_rows,
                          max_bytes=a.max_bytes, max_pages=a.max_pages,
                          max_total_bytes=a.max_total_bytes)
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
        parser.exit(2, 'Mixed plan refused; inspect exact source, query filters and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
