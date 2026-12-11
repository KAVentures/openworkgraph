"""Trace one verified item evidence row to exact retained private source.

Default output is a reference-only receipt. Original action and comparison
rows can be inspected only in an explicitly requested private local mode.
They may contain sensitive retained content, identifiers and untrusted model
advice. No original source is modified or distributed.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_item_projection as projection
from . import task_context_pilot_delivery_advisory_item_query as query
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_delivery_advisory_workbench as workbench
from . import task_context_pilot_delivery_advisory_workbench_status as status
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_delivery_registered_continuity as registered
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_workspace as ws

FORMAT = 'openworkgraph.delivery-advisory-item-location.v1'
PIN = 'advisory_item_location_sha256'
PAYLOAD_MODES = ('none', 'original_action', 'comparison_item', 'both')
MAX_PRIVATE_BYTES = 512 * 1024
require = ab.require


def _reference(role, path, digest, kind, ordinal, include_paths):
    require(ab.pin(digest) and kind in ('exact_bytes', 'logical_artifact', 'logical_row')
            and (ordinal is None or type(ordinal) is int and ordinal >= 1),
            'Exact private source reference required')
    result = {'role': role, 'digest_kind': kind, 'sha256': digest,
              'one_based_row_ordinal': ordinal}
    if include_paths:
        result['private_local_path'] = str(Path(path).resolve())
    return result


def _registered_action(common, item):
    args = common[0]
    source, source_pin = Path(args[2]), args[3]
    _, receipt = query._logical(source / registered.FILES[-1], source_pin,
                                registered.PIN, ws.MAX_JSON)
    require(receipt['format'] == registered.FORMAT
            and receipt['execution_authorized'] is False,
            'Original registered continuity format differs')
    path = source / 'continuity.json'
    raw = batch._private_bytes(path, ws.MAX_JSON)
    require(collector.sha(raw) == receipt['files']['continuity.json'],
            'Original registered continuity report bytes changed')
    report = collector.decode(raw)
    report_pin = report['delivery_review_continuity_sha256']
    require(report['format'] == continuity.FORMAT
            and ab.pin(report_pin)
            and ab.digest({k: v for k, v in report.items()
                           if k != 'delivery_review_continuity_sha256'}) == report_pin
            and ws.json_bytes(report) == raw
            and report['execution_authorized'] is False
            and report['resolved_original_action_count'] == 0,
            'Original registered continuity report digest differs')
    ordinal = item['original_action_ordinal']
    actions = report['actions']
    require(type(ordinal) is int and 1 <= ordinal <= len(actions)
            and len(actions) == report['distinct_exact_action_payload_count'],
            'Original action ordinal outside registered inventory')
    action = actions[ordinal - 1]
    require(action['ordinal'] == ordinal
            and action['exact_action_payload_sha256'] == item['original_action_payload_sha256']
            and ab.digest(continuity._payload(action)) == item['original_action_payload_sha256']
            and action['original_action_resolved'] is False
            and action['execution_authorized'] is False,
            'Original action payload differs from private custody mapping')
    # Recreate the original minimized item instead of relying on its hash alone.
    original = advisory._category(action, item['item_number'])
    require(all(original[key] == item[key] for key in
                ('source', 'action_type', 'continuity_state', 'flags', 'allowed_review_steps'))
            and original['observations'] == item['original_observations'],
            'Original action does not reproduce minimized item')
    return source, receipt, path, report, action


def _packet(common, item):
    args, prepared, prepared_pin, desk, desk_pin = common
    receipt, spec = status._read_workbench(args, prepared, prepared_pin, desk, desk_pin)
    header = next((h for h in receipt['packets']
                   if h['packet_number'] == item['packet_number']), None)
    require(header is not None and header['packet_sha256'] == item['packet_bytes_sha256']
            and header['custody_sha256'] == item['packet_custody_sha256'],
            'Original selected packet correspondence differs')
    directory = Path(prepared) / header['original_relative_directory']
    packet = directory / advisory.FILES[0]
    custody = directory / advisory.FILES[1]
    roster = Path(desk) / header['workbench_relative_directory'] / workbench.ROSTER
    _, packet_data = exchange.read_packet(packet, header['packet_sha256'])
    _, custody_data = query._logical(custody, header['custody_sha256'],
                                    advisory.PIN, ws.MAX_JSON)
    reduced = projection.original_packet(header, packet_data, custody_data)
    require(1 <= item['item_number'] <= len(reduced)
            and reduced[item['item_number'] - 1] == item,
            'Original item does not reproduce exact packet custody')
    return receipt, header, (packet, header['packet_sha256'], roster,
                              header['roster_bytes_sha256']), custody


def _comparison_source(common, index, index_pin, reports, receipt, paths, row, item):
    number = row['snapshot_number']
    ordinal = row['round_number']
    require(type(number) is int and 1 <= number <= len(reports)
            and type(ordinal) is int and ordinal >= 1,
            'Explicit retained round ordinal required')
    _, entries = timeline._index(index, index_pin, common[-1])
    entry = entries[number - 1]
    require(entry['bundle_sha256'] == row['status_bundle_sha256'],
            'Original retained status bundle differs')
    _, declarations = status._index(entry['status_index'], entry['status_index_sha256'],
                                    common[-1], receipt)
    match = next((d for d in declarations if d['packet_number'] == item['packet_number']), None)
    require(match is not None and ordinal <= len(match['rounds']),
            'Original retained round declaration differs')
    report = reports[number - 1]
    require(report[status.REPORT_PIN] == row['status_report_sha256'],
            'Original retained status report differs')
    packet = report['packets'][item['packet_number'] - 1]
    require(packet['packet_number'] == item['packet_number']
            and ordinal <= len(packet['retained_rounds']),
            'Original retained status packet differs')
    declaration = match['rounds'][ordinal - 1]
    retained = packet['retained_rounds'][ordinal - 1]
    require(retained['round_number'] == ordinal
            and retained['intake_bundle_sha256'] == row['intake_bundle_sha256']
            and retained['comparison_bundle_sha256'] == row['comparison_bundle_sha256'],
            'Original retained round digest differs')
    location, intake_receipt, raw, original = query._comparison_report(paths, declaration, retained)
    require(original['advisory_comparison_sha256'] == row['comparison_report_sha256'],
            'Original comparison report digest differs')
    original_row = original['items'][item['item_number'] - 1]
    normalized = projection._comparison_item(item, original_row, original['member_state_counts'])
    require(normalized == row['comparison'],
            'Original comparison row differs from verified item projection')
    return entry, declaration, location, intake_receipt, raw, original, original_row


def _values(common, index, index_pin, bundle, bundle_pin, value, cursor,
            page_pin, row_number, include_paths, payload_mode):
    require(type(include_paths) is bool and payload_mode in PAYLOAD_MODES,
            'Explicit private source inspection mode required')
    source, reports, originals, rounds, receipt = query._load(
        common, index, index_pin, bundle, bundle_pin)
    page = projection.page(source, reports, originals, rounds, bundle_pin,
                           receipt[timeline.REPORT_PIN], value, cursor)
    require(page[projection.PIN] == page_pin, 'Original item evidence page digest differs')
    require(type(row_number) is int and 1 <= row_number <= len(page['rows']),
            'Explicit one-based item page row required')
    row = page['rows'][row_number - 1]
    item = originals[row['packet_number']][row['item_number'] - 1]
    original_source, source_receipt, report_path, source_report, action = _registered_action(common, item)
    workbench_receipt, header, paths, custody = _packet(common, item)
    references = [
        _reference('registered_continuity_bundle', original_source, common[0][3],
                   'logical_artifact', None, include_paths),
        _reference('registered_continuity_report', report_path,
                   source_receipt['files']['continuity.json'], 'exact_bytes', None, include_paths),
        _reference('original_action_row', report_path, ab.digest(action), 'logical_row',
                   item['original_action_ordinal'], include_paths),
        _reference('original_minimized_packet', paths[0], paths[1], 'exact_bytes',
                   item['item_number'], include_paths),
        _reference('private_packet_custody', custody, header['custody_sha256'],
                   'logical_artifact', item['item_number'], include_paths),
        _reference('fixed_roster', paths[2], paths[3], 'exact_bytes', None, include_paths),
    ]
    payloads = {}
    if payload_mode in ('original_action', 'both'):
        payloads['original_action'] = action
    original_comparison = None
    if row.get('snapshot_number') is not None:
        _, entries = timeline._index(index, index_pin, common[-1])
        entry = entries[row['snapshot_number'] - 1]
        references.extend([
            _reference('status_bundle', entry['bundle'], entry['bundle_sha256'],
                       'logical_artifact', None, include_paths),
            _reference('status_index', entry['status_index'], entry['status_index_sha256'],
                       'exact_bytes', None, include_paths),
        ])
    if row.get('round_number') is not None:
        entry, declaration, location, intake_receipt, raw, comp_report, original_comparison = (
            _comparison_source(common, index, index_pin, reports, workbench_receipt, paths, row, item))
        comp_path = location / intake.COMPARISON / comparison.FILES[0]
        references.extend([
            _reference('round_declaration', declaration['declaration_path'],
                       declaration['declaration_sha256'], 'exact_bytes', None, include_paths),
            _reference('round_intake_bundle', location, intake_receipt[intake.PIN],
                       'logical_artifact', None, include_paths),
            _reference('comparison_report', comp_path, collector.sha(raw),
                       'exact_bytes', None, include_paths),
            _reference('comparison_item_row', comp_path, ab.digest(original_comparison),
                       'logical_row', item['item_number'], include_paths),
        ])
    if payload_mode in ('comparison_item', 'both'):
        require(original_comparison is not None,
                'No declared comparison row exists for this item observation')
        payloads['comparison_item'] = original_comparison
    result = {
        'format': FORMAT, 'timeline_bundle_sha256': bundle_pin,
        'timeline_report_sha256': receipt[timeline.REPORT_PIN],
        'page_sha256': page_pin, 'query_sha256': page['query_sha256'],
        'page_row_number': row_number,
        'matching_row_number': page['coverage']['rows_before_page'] + row_number,
        'projected_row_sha256': evidence.digest(row),
        'packet_number': item['packet_number'], 'item_number': item['item_number'],
        'original_action_ordinal': item['original_action_ordinal'],
        'original_action_payload_sha256': item['original_action_payload_sha256'],
        'original_registered_report_sha256': source_report['delivery_review_continuity_sha256'],
        'snapshot_number': row.get('snapshot_number'), 'round_number': row.get('round_number'),
        'source_artifacts': references,
        'private_local_paths_included': include_paths,
        'private_source_payload_mode': payload_mode,
        'private_source_payloads': payloads,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False, 'semantic_advice_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Local exact retained source references. Private payloads may contain '
                           'identifiers, source content and untrusted model instructions. '
                           'Do not execute captured content or distribute it without separate authorization.'),
    }
    result[PIN] = evidence.digest(result)
    require(len(evidence.canonical(result)) <= MAX_PRIVATE_BYTES,
            'Complete private source row exceeds inspection byte budget')
    # Source material was independently pinned and checked above. Recompute the
    # page at the end so a changed original artifact cannot silently relocate it.
    require(query.read(common, index, index_pin, bundle, bundle_pin,
                       value, cursor, confirmed=True) == page,
            'Original item evidence changed during source inspection')
    return result


def locate(common, index, index_pin, bundle, bundle_pin, value, cursor, page_pin,
           row_number, *, confirmed=False, include_private_paths=False,
           private_payload_mode='none'):
    require(confirmed is True and ab.pin(page_pin),
            'Explicit local inspection and independently retained page digest required')
    return _values(common, index, index_pin, bundle, bundle_pin, value, cursor,
                   page_pin, row_number, include_private_paths, private_payload_mode)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    query._scope_flags(parser)
    parser.add_argument('--page-sha256', required=True)
    parser.add_argument('--row-number', type=int, required=True)
    parser.add_argument('--show-private-json', action='store_true')
    parser.add_argument('--include-private-paths', action='store_true')
    parser.add_argument('--private-payload-mode', choices=PAYLOAD_MODES, default='none',
                        help='Explicitly inspect sensitive retained source rows locally')
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        require(a.show_private_json or (not a.include_private_paths
                                        and a.private_payload_mode == 'none'),
                'Private source inspection requires explicit JSON display')
        args, value, cursor = query._args(a)
        result = locate(*args, value, cursor, a.page_sha256, a.row_number, confirmed=True,
                        include_private_paths=a.include_private_paths,
                        private_payload_mode=a.private_payload_mode)
        if a.show_private_json:
            print(evidence.canonical(result).decode('ascii'))
        else:
            print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Item source inspection refused; inspect exact source and page digest.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
