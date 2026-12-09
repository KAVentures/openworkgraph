"""Author a new status declaration by explicitly appending verified local rounds.

The original snapshot is independently verified. Prior declarations are kept
byte-for-byte in the canonical projection and never edited in place.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_history as history
from . import task_context_pilot_delivery_advisory_index_authoring as author
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_status_continuity as continuity
from . import task_context_pilot_delivery_advisory_workbench as workbench
from . import task_context_pilot_delivery_advisory_workbench_status as status
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.delivery-advisory-status-append.v1'
PIN = 'advisory_status_append_sha256'
MAX_ADDITIONS = 24
ROUND_KEYS = ('round_id', 'declaration_path', 'declaration_sha256',
              'intake_bundle', 'intake_bundle_sha256')
require = ab.require


def addition(packet_number, identifier, declaration, declaration_pin, bundle, bundle_pin):
    """Describe one retained round for one explicitly selected packet."""
    require(type(packet_number) is int and packet_number >= 1,
            'Explicit original packet number required')
    return {'packet_number': packet_number,
            'round': author.round_entry(identifier, declaration, declaration_pin,
                                        bundle, bundle_pin)}


def _additions(rows, selected):
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_ADDITIONS,
            'Explicit bounded nonempty round additions required')
    groups = {}
    seen = set()
    for item in rows:
        gate.exact(item, ('packet_number', 'round'), 'status round addition')
        number = item['packet_number']
        require(type(number) is int and number in selected,
                'Addition packet must be selected in the original workbench')
        row = item['round']
        gate.exact(row, ROUND_KEYS, 'retained round addition')
        identifier = row['round_id']
        require(comparison._member_id(identifier), 'Explicit retained round identifier required')
        key = (number, identifier.casefold())
        require(key not in seen, 'Duplicate addition identifier for packet')
        seen.add(key)
        groups.setdefault(number, []).append(row)
    return groups


def _merge(base, additions):
    """Return a new index without mutating existing rows or reordering packets."""
    selected = {row['packet_number'] for row in base}
    groups = _additions(additions, selected)
    result = []
    seen_paths, seen_pins = set(), set()
    for row in base:
        number = row['packet_number']
        retained = list(row['rounds']) + groups.get(number, [])
        if retained:
            author._population(retained, history.MAX_ROUNDS, 1, 'round_id',
                               ('declaration_path', 'intake_bundle'),
                               ('declaration_sha256', 'intake_bundle_sha256'),
                               ('intake_bundle_sha256',))
        for entry in retained:
            paths = {comparison._path(entry[k]) for k in ('declaration_path', 'intake_bundle')}
            digest = entry['intake_bundle_sha256']
            require(not paths.intersection(seen_paths) and digest not in seen_pins,
                    'A retained round cannot be assigned to multiple workbench packets')
            seen_paths.update(paths)
            seen_pins.add(digest)
        result.append({'packet_number': number, 'rounds': retained})
    all_paths = sorted(seen_paths)
    for position, path in enumerate(all_paths):
        output.disjoint_outputs([path], all_paths[position + 1:])
    require(sum(len(r['rounds']) for r in result)
            == sum(len(r['rounds']) for r in base) + len(additions),
            'Appended declaration population differs')
    return result


def _read_base(common, snapshot, target):
    require(len(common) == 5 and len(snapshot) == 6 and ab.pin(common[-1]),
            'Original workbench and exact status snapshot required')
    args, source, source_pin, desk, desk_pin = common
    portfolio, portfolio_pin, index, index_pin, bundle, bundle_pin = snapshot
    report = continuity._read(common, snapshot)
    desk_receipt, spec = status._read_workbench(args, source, source_pin, desk, desk_pin)
    raw, rows = status._index(index, index_pin, desk_pin, desk_receipt)
    require(report['status_index_bytes_sha256'] == index_pin
            and report['workbench_sha256'] == desk_pin,
            'Original verified status differs from retained declarations')
    if target is not None:
        status._values(*common, portfolio, portfolio_pin, index, index_pin, target=target)
        output.disjoint_outputs([target], [bundle, index, portfolio])
    return report, desk_receipt, raw, rows


def _verify_population(common, receipt, rows, target):
    args, source, source_pin, desk, desk_pin = common
    protected = [source, desk, args[2], args[4], *args[0]]
    observations = []
    require(len(receipt['packets']) == len(rows), 'Selected packet population differs')
    for header, row in zip(receipt['packets'], rows):
        require(header['packet_number'] == row['packet_number'],
                'Selected packet order differs')
        packet = Path(source) / header['original_relative_directory'] / advisory.FILES[0]
        roster = Path(desk) / header['workbench_relative_directory'] / workbench.ROSTER
        packet_args = (packet, header['packet_sha256'], roster, header['roster_bytes_sha256'])
        rounds, paths = status._rounds(packet_args, row['rounds'], target)
        observations.append(rounds)
        protected.extend(paths)
    if target is not None:
        output.disjoint_outputs([target], protected)
    return observations, protected


def _preview(common, snapshot, additions, target=None):
    original_report, desk_receipt, base_raw, base = _read_base(common, snapshot, target)
    rows = _merge(base, additions)
    rounds, protected = _verify_population(common, desk_receipt, rows, target)
    original_by_packet = {row['packet_number']: row
                          for row in original_report['packets']}
    headers = []
    for before, after, observations in zip(base, rows, rounds):
        number = before['packet_number']
        old = original_by_packet[number]
        count = len(before['rounds'])
        require(after['rounds'][:count] == before['rounds']
                and observations[:count] == old['retained_rounds'],
                'Original retained round prefix differs')
        headers.append({
            'packet_number': number,
            'before_retained_round_count': count,
            'after_retained_round_count': len(observations),
            'appended_round_count': len(observations) - count,
            'appended_intake_bundle_sha256': [
                row['intake_bundle_sha256'] for row in observations[count:]],
        })
    value = {'format': status.SPEC, 'workbench_sha256': common[-1], 'packets': rows}
    raw = ws.json_bytes(value)
    require(len(raw) <= status.MAX_INDEX, 'Authored status index exceeds private byte budget')
    result = queue._digest({
        'format': FORMAT,
        'workbench_sha256': common[-1],
        'original_status_bundle_sha256': snapshot[-1],
        'original_status_index_bytes_sha256': snapshot[3],
        'authored_status_index_bytes_sha256': collector.sha(raw),
        'selected_packet_count': len(rows),
        'appended_round_count': len(additions),
        'changed_packet_count': sum(r['appended_round_count'] > 0 for r in headers),
        'packets': headers,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False,
        'semantic_advice_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Authoring an append-only local declaration does not '
                           'register a review, advance the portfolio or establish '
                           'a provider attempt or complete history.'),
    }, PIN)
    require(sum(row['appended_round_count'] for row in headers) == len(additions),
            'Authored round count differs')
    require(_read_base(common, snapshot, target)
            == (original_report, desk_receipt, base_raw, base)
            and _verify_population(common, desk_receipt, rows, target)[0] == rounds,
            'Original retained inputs changed during authoring')
    protected.extend([snapshot[0], snapshot[2], snapshot[4]])
    return raw, result, protected


def preview(common, snapshot, additions, *, confirmed=False):
    require(confirmed is True, 'Explicit private status append required')
    return _preview(common, snapshot, additions)[1]


def export(common, snapshot, additions, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent status append preview required')
    raw, result, protected = _preview(common, snapshot, additions, target)
    require(result[PIN] == expected, 'Original status append preview changed')
    digest = intake._save(target, raw, protected, status.MAX_INDEX)
    require(digest == result['authored_status_index_bytes_sha256'],
            'Authored status index digest differs')
    # Revalidate the exact serialized declaration with the consuming parser.
    args, source, source_pin, desk, desk_pin = common
    receipt, _ = status._read_workbench(args, source, source_pin, desk, desk_pin)
    require(status._index(target, digest, desk_pin, receipt)[0] == raw,
            'Authored index cannot be consumed by the status command')
    return result


def verify(common, snapshot, additions, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent status append pin required')
    raw, result, _ = _preview(common, snapshot, additions, target)
    require(result[PIN] == expected and batch._private_bytes(target, status.MAX_INDEX) == raw,
            'Saved status index differs from original append recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'portfolio-index',
                     'status-index', 'status-bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--append-round', nargs=6, action='append', required=True,
                       help='Packet number, round ID, declaration path/pin, intake bundle path/pin')
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--append-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    snapshot = (a.portfolio_index, a.portfolio_index_sha256,
                a.status_index, a.status_index_sha256,
                a.status_bundle, a.status_bundle_sha256)
    try:
        additions = [addition(int(entry[0]), *entry[1:]) for entry in a.append_round]
        if a.command == 'preview':
            result = preview(common, snapshot, additions, confirmed=True)
            print(result[PIN])
        else:
            operation = export if a.command == 'export' else verify
            result = operation(common, snapshot, additions, a.output,
                               a.append_sha256, confirmed=True)
            print(result['authored_status_index_bytes_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Status append refused; inspect original snapshot and retained round pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
