"""Locate original local custody for an exact verified evidence-page row.

A page pin is an integrity reference, not a credential. The caller must
still supply the original private timeline, workbench and independent pins.
Local paths are opt-in and must never be treated as external AI context.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_evidence_projection as projection
from . import task_context_pilot_delivery_advisory_evidence_query as evidence
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_delivery_advisory_workbench as workbench
from . import task_context_pilot_delivery_advisory_workbench_status as status
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_workspace as ws

FORMAT = 'openworkgraph.delivery-advisory-evidence-location.v1'
PIN = 'advisory_evidence_location_sha256'
require = ab.require


def _entry(role, path, digest, kind, number, include_paths):
    require(ab.pin(digest) and kind in ('exact_bytes', 'logical_artifact'),
            'Independent source artifact reference required')
    result = {
        'role': role, 'digest_kind': kind, 'sha256': digest,
        'snapshot_number': number,
    }
    if include_paths:
        result['private_local_path'] = str(Path(path).resolve())
    return result


def _base_entries(row, report, number, include_paths):
    require(row['bundle_sha256'] == report['status_bundle_sha256'],
            'Status bundle reference differs')
    return [
        _entry('status_bundle', row['bundle'], row['bundle_sha256'],
               'logical_artifact', number, include_paths),
        _entry('status_report', Path(row['bundle']) / status.FILES[0],
               report['status_report_sha256'], 'logical_artifact', number, include_paths),
        _entry('status_index', row['status_index'], row['status_index_sha256'],
               'exact_bytes', number, include_paths),
        _entry('portfolio_index', row['portfolio_index'], row['portfolio_index_sha256'],
               'exact_bytes', number, include_paths),
    ]


def _selected_header(receipt, packet_number, selected):
    matching = [row for row in receipt['packets'] if row['packet_number'] == packet_number]
    require(len(matching) == (1 if selected else 0), 'Original selected packet scope differs')
    return matching[0] if selected else None


def _packet_entries(common, header, include_paths):
    if header is None:
        return []
    _, source, _, desk, _ = common
    packet = Path(source) / header['original_relative_directory'] / advisory.FILES[0]
    roster = Path(desk) / header['workbench_relative_directory'] / workbench.ROSTER
    return [
        _entry('original_packet', packet, header['packet_sha256'],
               'logical_artifact', None, include_paths),
        _entry('fixed_roster', roster, header['roster_bytes_sha256'],
               'exact_bytes', None, include_paths),
    ]


def _round_entries(common, source_row, receipt, projected, include_paths):
    _, rows = status._index(source_row['status_index'],
                            source_row['status_index_sha256'], common[-1], receipt)
    matches = [row for row in rows if row['packet_number'] == projected['packet_number']]
    require(len(matches) == 1, 'Original retained round packet differs')
    ordinal = projected['round_number']
    rounds = matches[0]['rounds']
    require(type(ordinal) is int and 1 <= ordinal <= len(rounds),
            'Original retained round ordinal differs')
    row = rounds[ordinal - 1]
    require(row['intake_bundle_sha256'] == projected['intake_bundle_sha256'],
            'Original retained round digest differs')
    number = projected['snapshot_number']
    return [
        _entry('round_declaration', row['declaration_path'], row['declaration_sha256'],
               'exact_bytes', number, include_paths),
        _entry('round_intake_bundle', row['intake_bundle'], row['intake_bundle_sha256'],
               'logical_artifact', number, include_paths),
    ]


def _project(common, index, index_pin, report, page, ordinal, include_paths):
    require(type(ordinal) is int and 1 <= ordinal <= len(page['rows']),
            'Explicit one-based row number within the verified page required')
    projected = page['rows'][ordinal - 1]
    kind = page['query']['kind']
    index_raw, rows = timeline._index(index, index_pin, common[-1])
    require(len(rows) == report['snapshot_count'], 'Original snapshot population differs')
    args, source, source_pin, desk, desk_pin = common
    receipt, spec = status._read_workbench(args, source, source_pin, desk, desk_pin)
    header = _selected_header(receipt, projected['packet_number'],
                              projected['workbench_selected'])
    artifacts = _packet_entries(common, header, include_paths)
    if kind == 'transition':
        numbers = [projected['before_snapshot_number'], projected['after_snapshot_number']]
        require(numbers[1] == numbers[0] + 1, 'Original adjacent transition differs')
        for side, number in zip(('before', 'after'), numbers):
            source_report = report['snapshots'][number - 1]
            require(source_report['status_bundle_sha256']
                    == projected[side + '_status_bundle_sha256']
                    and source_report['status_report_sha256']
                    == projected[side + '_status_report_sha256'],
                    'Original transition source digest differs')
            artifacts.extend(_base_entries(rows[number - 1], source_report, number,
                                           include_paths))
    else:
        number = projected['snapshot_number']
        numbers = [number]
        source_report = report['snapshots'][number - 1]
        require(source_report['status_bundle_sha256'] == projected['status_bundle_sha256']
                and source_report['status_report_sha256'] == projected['status_report_sha256'],
                'Original packet source digest differs')
        artifacts.extend(_base_entries(rows[number - 1], source_report, number, include_paths))
        if kind == 'round':
            require(header is not None, 'Retained round requires a selected original packet')
            artifacts.extend(_round_entries(common, rows[number - 1], receipt, projected,
                                            include_paths))
    require(timeline._index(index, index_pin, common[-1])[0] == index_raw
            and status._read_workbench(args, source, source_pin, desk, desk_pin)
            == (receipt, spec), 'Original location references changed')
    return queue._digest({
        'format': FORMAT,
        'timeline_bundle_sha256': page['timeline_bundle_sha256'],
        'timeline_report_sha256': page['timeline_report_sha256'],
        'query_sha256': page['query_sha256'],
        'page_sha256': page[projection.PIN],
        'page_row_number': ordinal,
        'matching_row_number': page['coverage']['rows_before_page'] + ordinal,
        'row_sha256': projection.digest(projected),
        'kind': kind,
        'packet_number': projected['packet_number'],
        'snapshot_numbers': numbers,
        'round_number': projected.get('round_number'),
        'source_artifacts': artifacts,
        'private_local_paths_included': include_paths,
        'source_contents_exported': False,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False,
        'semantic_advice_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': (
            'Exact private source references for one verified categorical row. '
            'Logical artifact digests are not raw file byte digests. Local paths '
            'are for operator inspection only; no source content or authorization is exported.'),
    }, PIN)


def locate(common, index, index_pin, bundle, bundle_pin, query, cursor, page_pin,
           row_number, *, confirmed=False, include_private_paths=False):
    """Recompute the page and locate its original retained source references."""
    require(confirmed is True and ab.pin(page_pin),
            'Explicit local inspection and independently retained page pin required')
    require(type(include_private_paths) is bool, 'Explicit private path mode required')
    projection._query(query)
    report, reports, receipt = evidence._open(common, index, index_pin, bundle, bundle_pin)
    page = projection.page(report, reports, receipt[timeline.PIN],
                           receipt[timeline.REPORT_PIN], query, cursor)
    require(page[projection.PIN] == page_pin, 'Original evidence page pin differs')
    result = _project(common, index, index_pin, report, page, row_number,
                      include_private_paths)
    # Check source custody again after resolving the original path references.
    require(evidence.read(common, index, index_pin, bundle, bundle_pin,
                          query, cursor, confirmed=True) == page,
            'Original verified evidence page changed during location')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--descriptor', type=Path, action='append', required=True)
    parser.add_argument('--descriptor-sha256', action='append', required=True)
    for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index', 'timeline-bundle'):
        parser.add_argument('--' + flag, type=Path, required=True)
        parser.add_argument('--' + flag + '-sha256', required=True)
    parser.add_argument('--kind', choices=projection.KINDS, required=True)
    parser.add_argument('--packet-number', action='append', type=int, default=[])
    parser.add_argument('--first-snapshot', type=int)
    parser.add_argument('--last-snapshot', type=int)
    parser.add_argument('--selection', choices=projection.SELECTIONS, default='all')
    parser.add_argument('--change', choices=projection.CHANGES, default='all')
    parser.add_argument('--max-rows', type=int, default=20)
    parser.add_argument('--max-bytes', type=int, default=16384)
    parser.add_argument('--cursor-json')
    parser.add_argument('--page-sha256', required=True)
    parser.add_argument('--row-number', type=int, required=True)
    parser.add_argument('--confirm-local', action='store_true', required=True)
    parser.add_argument('--show-private-json', action='store_true')
    parser.add_argument('--include-private-paths', action='store_true')
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    try:
        require(not a.include_private_paths or a.show_private_json,
                'Private path output requires explicit JSON display')
        query = projection.query(a.kind, packet_numbers=a.packet_number,
                                 first_snapshot=a.first_snapshot, last_snapshot=a.last_snapshot,
                                 selection=a.selection, change=a.change, max_rows=a.max_rows,
                                 max_bytes=a.max_bytes)
        cursor = evidence._decode_cursor(a.cursor_json) if a.cursor_json is not None else None
        result = locate(common, a.timeline_index, a.timeline_index_sha256,
                        a.timeline_bundle, a.timeline_bundle_sha256, query, cursor,
                        a.page_sha256, a.row_number, confirmed=True,
                        include_private_paths=a.include_private_paths)
        if a.show_private_json:
            print(ws.json_bytes(result).decode('utf-8'), end='')
        else:
            print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Evidence location refused; inspect exact source, page pin and row.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
