"""Prepare all minimized advisory packets in a bounded verified local batch.

The manifest and initial exported portfolio index remain private. Only
individual minimized packet files can be considered for separate authorized
sharing; nothing is sent by this command.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_delivery_advisory_packet_plan as planner
from . import task_context_pilot_delivery_advisory_portfolio as portfolio
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.delivery-advisory-prepared-batch.v1'
PIN = 'advisory_prepared_batch_sha256'
INDEX = 'portfolio-index.json'
RECEIPT = 'batch-receipt.json'
PACKETS = 'packets'
require = ab.require


def _directory(number):
    require(type(number) is int and 1 <= number <= 12, 'Invalid packet number')
    return 'packet-' + str(number).zfill(2)


def _target(path, protected, verify=False):
    target = Path(path)
    require(not target.is_symlink(), 'Batch target cannot be a symbolic link')
    ws.private_dir(target if verify else target.parent)
    if not verify:
        require(not target.exists(), 'Use a new exclusive batch directory')
    output.disjoint_outputs([target], protected)
    return target.resolve()


def _values(args, target):
    plan, partitions = planner._load_plan(*args, target=target)
    index = portfolio.declaration(plan)
    headers = []
    directories = []
    for header, part, row in zip(plan['packets'], partitions, index['packets']):
        ordinals, payloads, custody = part
        number = header['packet_number']
        directory = _directory(number)
        path = target / PACKETS / directory
        row.update(state='exported', packet_dir=str(path))
        require(header['original_ordinals'] == ordinals
                and header['packet_sha256'] == collector.sha(payloads[0])
                and header['custody_bytes_sha256'] == collector.sha(payloads[1])
                and header['custody_sha256'] == custody[advisory.PIN],
                'Prepared packet differs from exact plan')
        headers.append({
            'packet_number': number, 'relative_directory': PACKETS + '/' + directory,
            'item_count': len(ordinals), 'packet_bytes': len(payloads[0]),
            'packet_sha256': header['packet_sha256'],
            'custody_sha256': custody[advisory.PIN],
            'files': {name: collector.sha(raw) for name, raw in zip(advisory.FILES, payloads)},
        })
        directories.append((path, payloads))
    portfolio._validate_index(index, plan)
    index_raw = ws.json_bytes(index)
    require(len(index_raw) <= portfolio.MAX_INDEX, 'Prepared portfolio index exceeds byte budget')
    receipt = queue._digest({
        'format': FORMAT, 'packet_plan_sha256': plan[planner.PIN],
        'registered_continuity_bundle_sha256': plan['registered_continuity_bundle_sha256'],
        'packet_count': len(headers), 'original': plan['original'],
        'selected': plan['selected'], 'omitted': plan['omitted'],
        'total_minimized_packet_bytes': sum(p['packet_bytes'] for p in headers),
        'portfolio_index_bytes_sha256': collector.sha(index_raw),
        'packets': headers, 'external_distribution_authorized': False,
        'provider_delivery_verified': False, 'execution_authorized': False,
        'interpretation': 'Private local export only. Do not send the batch or its index. '
                          'No returned advice, human review or original gate resolution is asserted.',
    }, PIN)
    return index_raw, ws.json_bytes(receipt), receipt, directories


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit local batch preparation required')
    source_args, destination = args[:-1], args[-1]
    target = _target(destination, [source_args[2], source_args[4]])
    return _values(source_args, target)[2]


def _check(target, values):
    index_raw, receipt_raw, receipt, directories = values
    ws.exact_names(target, (INDEX, RECEIPT, PACKETS))
    packets = ws.private_dir(target / PACKETS)
    ws.exact_names(packets, [p.name for p, _ in directories])
    require(batch._private_bytes(target / INDEX, portfolio.MAX_INDEX) == index_raw
            and batch._private_bytes(target / RECEIPT, ws.MAX_JSON) == receipt_raw,
            'Prepared batch metadata differs from recomputation')
    for (directory, payloads), header in zip(directories, receipt['packets']):
        ws.private_dir(directory)
        advisory._saved(directory, payloads)
        exchange.read_packet(directory / advisory.FILES[0], header['packet_sha256'])
    return receipt


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent batch preview digest required')
    source_args, destination, expected = args[:-2], args[-2], args[-1]
    target = _target(destination, [source_args[2], source_args[4]])
    values = _values(source_args, target)
    require(values[2][PIN] == expected, 'Original batch preview changed')
    target.mkdir(mode=0o700)
    (target / PACKETS).mkdir(mode=0o700)
    # A partial directory without its last-written receipt is never valid.
    # Do not silently delete partial evidence or retry over an existing path.
    for directory, payloads in values[3]:
        directory.mkdir(mode=0o700)
        for name, raw in zip(advisory.FILES, payloads):
            collector.save(directory / name, raw)
    collector.save(target / INDEX, values[0])
    require(_values(source_args, target) == values,
            'Original plan changed during batch preparation')
    collector.save(target / RECEIPT, values[1])
    return _check(target, values)


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent batch receipt digest required')
    source_args, destination, expected = args[:-2], args[-2], args[-1]
    target = _target(destination, [source_args[2], source_args[4]], verify=True)
    values = _values(source_args, target)
    require(values[2][PIN] == expected, 'Original batch receipt digest differs')
    return _check(target, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--bundle', type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
              a.plan, a.plan_sha256, a.bundle)
    try:
        if a.command == 'preview':
            result = preview(*common, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*common, a.bundle_sha256, confirmed=True)
        print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory batch refused; inspect exact plan and private destination.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
