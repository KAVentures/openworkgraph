"""Retrieve bounded original advisory items from independently verified custody.

The original timeline is recomputed before reading its pinned item and
comparison materials. Comparison bodies are reduced to allowlisted
categorical fields; response prose and provider identities stay private.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_evidence_query as query
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_item_projection as projection
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_delivery_advisory_workbench as workbench
from . import task_context_pilot_delivery_advisory_workbench_status as status
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_workspace as ws

require = ab.require


def _logical(path, expected, field, limit):
    """Read canonical exact content whose logical digest is independently pinned."""
    require(ab.pin(expected), 'Independent logical artifact digest required')
    raw = batch._private_bytes(path, limit)
    value = collector.decode(raw)
    require(isinstance(value, dict) and value.get(field) == expected
            and ab.digest({k: v for k, v in value.items() if k != field}) == expected
            and ws.json_bytes(value) == raw, 'Original logical artifact digest differs')
    return raw, value


def _originals(common, receipt):
    _, source, _, desk, _ = common
    originals, paths = {}, {}
    for header in receipt['packets']:
        number = header['packet_number']
        directory = Path(source) / header['original_relative_directory']
        packet_path = directory / advisory.FILES[0]
        custody_path = directory / advisory.FILES[1]
        _, packet = exchange.read_packet(packet_path, header['packet_sha256'])
        _, custody = _logical(custody_path, header['custody_sha256'], advisory.PIN, ws.MAX_JSON)
        require(custody['format'] == advisory.CUSTODY
                and custody['execution_authorized'] is False
                and custody['external_distribution_authorized'] is False,
                'Original packet custody format differs')
        originals[number] = projection.original_packet(header, packet, custody)
        paths[number] = (packet_path, header['packet_sha256'],
                         Path(desk) / header['workbench_relative_directory'] / workbench.ROSTER,
                         header['roster_bytes_sha256'])
    require(sum(map(len, originals.values())) == receipt['selected_action_count'],
            'Original selected packet population differs')
    return originals, paths


def _comparison_report(paths, row, retained):
    expected = row['intake_bundle_sha256']
    require(expected == retained['intake_bundle_sha256'], 'Retained round identity differs')
    location = comparison._path(row['intake_bundle'])
    ws.private_dir(location)
    _, receipt = _logical(location / intake.RECEIPT, expected, intake.PIN, ws.MAX_JSON)
    require(receipt['format'] == intake.FORMAT
            and receipt['packet_sha256'] == paths[1]
            and receipt['roster_bytes_sha256'] == paths[3]
            and receipt['round_id'] == row['round_id']
            and receipt['declaration_bytes_sha256'] == row['declaration_sha256']
            and receipt['comparison_bundle_sha256'] == retained['comparison_bundle_sha256']
            and receipt['member_state_counts'] == retained['member_state_counts'],
            'Retained round receipt correspondence differs')
    comp_dir = location / intake.COMPARISON
    ws.private_dir(comp_dir)
    name = comparison.FILES[0]
    raw = batch._private_bytes(comp_dir / name, ws.MAX_JSON)
    require(collector.sha(raw) == receipt['files'][intake.COMPARISON + '/' + name],
            'Retained comparison report bytes changed')
    report = collector.decode(raw)
    report_pin = report['advisory_comparison_sha256']
    require(report['format'] == comparison.FORMAT
            and ab.pin(report_pin)
            and ab.digest({k: v for k, v in report.items()
                           if k != 'advisory_comparison_sha256'}) == report_pin
            and ws.json_bytes(report) == raw
            and report['index_bytes_sha256'] == receipt['comparison_index_bytes_sha256'],
            'Retained comparison report digest differs')
    return location, receipt, raw, report


def _comparison(original, paths, row, retained):
    _, receipt, _, report = _comparison_report(paths, row, retained)
    return projection.comparison_round(original, report, receipt[intake.PIN],
                                       receipt['comparison_bundle_sha256'])


def _load(common, index, index_pin, bundle, bundle_pin, target=None):
    source, reports, timeline_receipt = query._open(
        common, index, index_pin, bundle, bundle_pin, target)
    args, prepared, prepared_pin, desk, desk_pin = common
    receipt, spec = status._read_workbench(args, prepared, prepared_pin, desk, desk_pin)
    originals, paths = _originals(common, receipt)
    index_raw, snapshots = timeline._index(index, index_pin, desk_pin)
    rounds = {}
    require(len(snapshots) == len(reports), 'Original snapshot population differs')
    for entry, report in zip(snapshots, reports):
        _, declarations = status._index(entry['status_index'], entry['status_index_sha256'],
                                        desk_pin, receipt)
        by_number = {packet['packet_number']: packet for packet in report['packets']}
        for declared in declarations:
            number = declared['packet_number']
            retained = by_number[number]['retained_rounds']
            require(len(declared['rounds']) == len(retained), 'Original round population differs')
            for row, observation in zip(declared['rounds'], retained):
                pin = row['intake_bundle_sha256']
                # Repeated observations of an identical verified intake pin are
                # not new provider attempts. The original timeline verifies
                # each occurrence; the reduced comparison is reused by digest.
                require(pin == observation['intake_bundle_sha256'], 'Retained round order differs')
                if pin not in rounds:
                    rounds[pin] = _comparison(originals[number], paths[number], row, observation)
                else:
                    require(rounds[pin]['packet_number'] == number
                            and rounds[pin]['comparison_bundle_sha256']
                            == observation['comparison_bundle_sha256'],
                            'Reused round pin has different original custody')
    require(timeline._index(index, index_pin, desk_pin)[0] == index_raw
            and status._read_workbench(args, prepared, prepared_pin, desk, desk_pin)
            == (receipt, spec), 'Original item source changed during inspection')
    return source, reports, originals, rounds, timeline_receipt


def _page(common, index, index_pin, bundle, bundle_pin, value, cursor, target=None):
    projection.validate(value)
    source, reports, originals, rounds, receipt = _load(
        common, index, index_pin, bundle, bundle_pin, target)
    return projection.page(source, reports, originals, rounds, receipt[timeline.PIN],
                           receipt[timeline.REPORT_PIN], value, cursor)


def read(common, index, index_pin, bundle, bundle_pin, value, cursor=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private item evidence inspection required')
    return _page(common, index, index_pin, bundle, bundle_pin, value, cursor)


def export(common, index, index_pin, bundle, bundle_pin, value, cursor,
           target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent item page preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive item evidence page path')
    page = _page(common, index, index_pin, bundle, bundle_pin, value, cursor, target)
    require(page[projection.PIN] == expected, 'Original item page preview changed')
    raw = evidence.canonical(page)
    collector.save(target, raw)
    require(batch._private_bytes(target, value['max_bytes']) == raw,
            'Saved item evidence page differs')
    return page


def verify(common, index, index_pin, bundle, bundle_pin, value, cursor,
           target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent item page digest required')
    page = _page(common, index, index_pin, bundle, bundle_pin, value, cursor, Path(target))
    require(page[projection.PIN] == expected
            and batch._private_bytes(target, value['max_bytes']) == evidence.canonical(page),
            'Saved item evidence page differs from original recomputation')
    return page


def _selector(raw):
    parts = raw.split(':')
    require(len(parts) == 2 and all(part.isascii() and part.isdecimal() for part in parts),
            'Item selector must be PACKET:ITEM')
    return tuple(int(part) for part in parts)


def _cursor(raw):
    if raw is None:
        return None
    require(len(raw.encode('utf-8')) <= query.MAX_CURSOR, 'Item cursor exceeds byte budget')
    value = collector.decode(raw.encode('utf-8'))
    evidence._exact(value, projection.CURSOR_KEYS, 'Unexpected item cursor fields')
    return value


def _scope_flags(p):
    p.add_argument('--descriptor', type=Path, action='append', required=True)
    p.add_argument('--descriptor-sha256', action='append', required=True)
    for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index', 'timeline-bundle'):
        p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--' + flag + '-sha256', required=True)
    p.add_argument('--kind', choices=projection.KINDS, required=True)
    p.add_argument('--packet-number', action='append', type=int, default=[])
    p.add_argument('--item', action='append', default=[], help='Exact PACKET:ITEM selector')
    p.add_argument('--require-flag', choices=projection.FLAGS, action='append', default=[])
    p.add_argument('--flag-match', choices=('all', 'any'), default='all')
    p.add_argument('--comparison-state', choices=projection.FILTERS, default='all')
    p.add_argument('--first-snapshot', type=int)
    p.add_argument('--last-snapshot', type=int)
    p.add_argument('--max-rows', type=int, default=20)
    p.add_argument('--max-bytes', type=int, default=16384)
    p.add_argument('--cursor-json')
    p.add_argument('--confirm-local', action='store_true', required=True)


def _args(a):
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    args = (common, a.timeline_index, a.timeline_index_sha256,
            a.timeline_bundle, a.timeline_bundle_sha256)
    value = projection.query(
        a.kind, packet_numbers=a.packet_number, item_selectors=[_selector(x) for x in a.item],
        required_flags=a.require_flag, flag_match=a.flag_match,
        comparison_state=a.comparison_state, first_snapshot=a.first_snapshot,
        last_snapshot=a.last_snapshot, max_rows=a.max_rows, max_bytes=a.max_bytes)
    return args, value, _cursor(a.cursor_json)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = commands.add_parser(name)
        _scope_flags(p)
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
        args, value, cursor = _args(a)
        if a.command == 'preview':
            result = read(*args, value, cursor, confirmed=True)
            if a.show_private_json:
                print(evidence.canonical(result).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*args, value, cursor, a.output, a.page_sha256, confirmed=True)
        print(result[projection.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Item evidence refused; inspect exact source, query and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
