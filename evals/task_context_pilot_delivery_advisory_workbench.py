"""Prepare an operator workbench from an independently verified advisory batch.

Every selected packet receives its own prompt, response template and fixed
comparison roster. The workbench is an immutable local preparation, not a
provider request, review or permission to transmit anything.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_batch as prepared
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-workbench-selection.v1'
FORMAT = 'openworkgraph.delivery-advisory-workbench.v1'
PIN = 'advisory_workbench_sha256'
SPEC_FILE = 'selection.json'
RECEIPT = 'workbench-receipt.json'
PACKETS = 'packets'
ROSTER = 'roster.json'
PROMPT = 'prompt'
MAX_SPEC = 128 * 1024
require = ab.require


def _numbers(numbers, total):
    require(isinstance(numbers, list) and 1 <= len(numbers) <= total
            and all(type(n) is int and 1 <= n <= total for n in numbers)
            and len(set(numbers)) == len(numbers), 'Explicit unique original packet numbers required')
    return numbers


def _roster(packet_pin, member_ids):
    value = {'format': comparison.INDEX, 'packet_sha256': packet_pin,
             'members': [{'member_id': m, 'state': 'not_received',
                          'response_path': None, 'response_bytes_sha256': None}
                         for m in member_ids]}
    comparison._validate_index(value, packet_pin)
    return value


def _validate(spec, total):
    gate.exact(spec, ('format', 'mode', 'packet_numbers', 'member_ids'), 'workbench selection')
    require(spec['format'] == SPEC and spec['mode'] in ('all', 'explicit')
            and isinstance(spec['member_ids'], list), 'Explicit workbench mode and roster required')
    _roster('0'*64, spec['member_ids'])
    if spec['mode'] == 'all':
        require(spec['packet_numbers'] == [], 'All-packet mode cannot name individual packets')
    else:
        _numbers(spec['packet_numbers'], total)
    return spec


def selection(member_ids, packet_numbers=None, *, all_packets=False):
    require(type(all_packets) is bool and not (all_packets and packet_numbers is not None),
            'All-packet and explicit modes are exclusive')
    return _validate({'format': SPEC, 'mode': 'all' if all_packets else 'explicit',
                      'packet_numbers': [] if packet_numbers is None else list(packet_numbers),
                      'member_ids': list(member_ids)}, 12)


def _values(args, source, source_pin, spec, target=None):
    require(ab.pin(source_pin), 'Independent prepared batch digest required')
    source = ws.private_dir(source)
    if target is not None:
        output.disjoint_outputs([target], [source, args[2], args[4]])
    receipt = prepared.verify(*args, source, source_pin, confirmed=True)
    total = receipt['packet_count']
    _validate(spec, total)
    numbers = list(range(1, total + 1)) if spec['mode'] == 'all' else spec['packet_numbers']
    files, headers = {}, []
    spec_raw = ws.json_bytes(spec)
    require(len(spec_raw) <= MAX_SPEC, 'Workbench selection exceeds byte budget')
    files[SPEC_FILE] = spec_raw
    for number in numbers:
        header = receipt['packets'][number - 1]
        directory = prepared._directory(number)
        prefix = PACKETS + '/' + directory
        packet = source / header['relative_directory'] / advisory.FILES[0]
        packet_pin = header['packet_sha256']
        prompt_values, prompt_receipt = exchange._prompt_values(packet, packet_pin)
        roster_raw = ws.json_bytes(_roster(packet_pin, spec['member_ids']))
        files[prefix + '/' + ROSTER] = roster_raw
        for name, raw in zip(exchange.PROMPT_FILES, prompt_values):
            files[prefix + '/' + PROMPT + '/' + name] = raw
        headers.append({
            'packet_number': number, 'item_count': header['item_count'],
            'packet_sha256': packet_pin, 'custody_sha256': header['custody_sha256'],
            'original_relative_directory': header['relative_directory'],
            'workbench_relative_directory': prefix,
            'prompt_bundle_sha256': prompt_receipt[exchange.PROMPT_PIN],
            'prompt_bytes': len(prompt_values[0]), 'roster_bytes_sha256': collector.sha(roster_raw),
            'member_count': len(spec['member_ids']),
        })
    selected = sum(h['item_count'] for h in headers)
    omitted = receipt['selected']['action_count'] - selected
    require(omitted >= 0 and len(headers) == len(numbers),
            'Workbench selected packet population differs')
    value = queue._digest({
        'format': FORMAT, 'prepared_batch_sha256': source_pin,
        'packet_plan_sha256': receipt['packet_plan_sha256'],
        'selection_sha256': ab.digest(spec), 'original_packet_count': total,
        'selected_packet_count': len(headers), 'omitted_packet_count': total - len(headers),
        'selected_action_count': selected, 'omitted_prepared_action_count': omitted,
        'original_outside_plan_action_count': receipt['omitted']['action_count'],
        'total_prompt_bytes': sum(h['prompt_bytes'] for h in headers),
        'packets': headers, 'files': {k: collector.sha(v) for k, v in files.items()},
        'provider_delivery_verified': False, 'external_distribution_authorized': False,
        'execution_authorized': False,
        'interpretation': 'Private preparation only. Do not send the workbench, roster, receipt or '
                          'custody. Only consider separately authorized minimized prompt content.',
    }, PIN)
    require(prepared.verify(*args, source, source_pin, confirmed=True) == receipt,
            'Original prepared batch changed during workbench preparation')
    files[RECEIPT] = ws.json_bytes(value)
    return files, value


def _target(target, verify):
    path = Path(target)
    require(not path.is_symlink(), 'Workbench destination cannot be a symbolic link')
    ws.private_dir(path if verify else path.parent)
    if not verify:
        require(not path.exists(), 'Use a new exclusive workbench directory')
    return path


def _expected_dirs(files):
    result = {}
    for key in files:
        p = Path(key)
        for parent, child in zip(reversed(p.parents), reversed([*p.parents[:-1], p])):
            # The root and each ancestor must have exactly the declared children.
            result.setdefault(parent, set()).add(child.name)
    return result


def _check(target, files):
    for path, names in _expected_dirs(files).items():
        directory = ws.private_dir(target / path)
        ws.exact_names(directory, names)
    for name, raw in files.items():
        limit = max(ws.MAX_JSON, advisory.MAX_PACKET + 4096)
        require(batch._private_bytes(target / name, limit) == raw,
                'Saved workbench artifact differs from original recomputation')


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private workbench preparation required')
    return _values(args[:-3], *args[-3:])[1]


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent workbench preview digest required')
    target = _target(destination, verify)
    files, value = _values(args[:-3], *args[-3:], target=target)
    require(value[PIN] == expected, 'Original workbench preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in files.items():
            path = target / name
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            collector.save(path, raw)
    _check(target, files)
    return value


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def packet_args(args, source, source_pin, spec, target, target_pin, number, *, confirmed=False):
    """Return exact packet/roster inputs for an existing intake operation."""
    require(confirmed is True and type(number) is int, 'Explicit packet selection required')
    value = verify(*args, source, source_pin, spec, target, target_pin, confirmed=True)
    rows = [r for r in value['packets'] if r['packet_number'] == number]
    require(len(rows) == 1, 'Packet was not selected in the workbench')
    row = rows[0]
    packet = Path(source) / row['original_relative_directory'] / advisory.FILES[0]
    roster = Path(target) / row['workbench_relative_directory'] / ROSTER
    return packet, row['packet_sha256'], roster, row['roster_bytes_sha256']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--member', action='append', required=True)
        group = p.add_mutually_exclusive_group(required=True)
        group.add_argument('--packet-number', type=int, action='append')
        group.add_argument('--all-packets', action='store_true')
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--bundle', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        spec = selection(a.member, a.packet_number, all_packets=a.all_packets)
        args = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
                a.plan, a.plan_sha256, a.batch, a.batch_sha256, spec)
        if a.command == 'preview':
            result = preview(*args, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*args, a.bundle, a.bundle_sha256, confirmed=True)
        print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory workbench refused; inspect original batch, selection and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
