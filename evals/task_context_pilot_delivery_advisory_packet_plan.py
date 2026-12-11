"""Plan bounded external advisory packets from verified original continuity.

Explicit original action selections are partitioned without loss or automatic
semantic grouping. Identical minimized packets can describe different original
actions; private custody remains distinct and independence is never inferred.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-packet-selection.v1'
PLAN = 'openworkgraph.delivery-advisory-packet-plan.v1'
PIN = 'advisory_packet_plan_sha256'
MAX_SELECTION = reconciliation.MAX_PACKETS * advisory.MAX_SELECTED
MAX_PLAN = 2 * 1024 * 1024
MIN_PACKET_BYTES = 4096
DEFAULT_PACKET_BYTES = 64 * 1024
DEFAULT_PACKET_ITEMS = 25
FLAGS = ('retained_original_failure_present', 'retained_adverse_feedback_present',
         'retained_blocked_feedback_present', 'retained_withdrawal_present',
         'retained_date_reversal_present')
require = ab.require


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _selection(value):
    gate.exact(value, ('format', 'mode', 'ordinals', 'max_items', 'max_packet_bytes',
                       'max_packets'), 'advisory packet selection')
    require(value['format'] == SPEC and value['mode'] in ('explicit', 'all')
            and _integer(value['max_items'], 1, advisory.MAX_SELECTED)
            and _integer(value['max_packet_bytes'], MIN_PACKET_BYTES, advisory.MAX_PACKET)
            and _integer(value['max_packets'], 1, reconciliation.MAX_PACKETS),
            'Invalid packet planning limits')
    ordinals = value['ordinals']
    require(isinstance(ordinals, list), 'Explicit ordered selection required')
    if value['mode'] == 'all':
        require(not ordinals, 'All-action mode may not supply individual ordinals')
    else:
        require(1 <= len(ordinals) <= MAX_SELECTION
                and all(_integer(i, 1, reconciliation.MAX_ORIGINAL_ACTIONS) for i in ordinals)
                and len(set(ordinals)) == len(ordinals),
                'Explicit selection requires unique valid original action ordinals')
    return value


def selection(ordinals=None, *, all_actions=False, max_items=DEFAULT_PACKET_ITEMS,
              max_packet_bytes=DEFAULT_PACKET_BYTES, max_packets=reconciliation.MAX_PACKETS):
    require(type(all_actions) is bool, 'Explicit selection mode required')
    require(not all_actions or ordinals is None, 'All-action mode is exclusive')
    value = {'format': SPEC, 'mode': 'all' if all_actions else 'explicit',
             'ordinals': [] if ordinals is None else list(ordinals),
             'max_items': max_items, 'max_packet_bytes': max_packet_bytes,
             'max_packets': max_packets}
    return _selection(value)


def _rows(report, spec):
    require(report['format'] == continuity.FORMAT
            and report['execution_authorized'] is False
            and report['original_decisions_overridden'] is False
            and report['resolved_original_action_count'] == 0,
            'Original unresolved continuity report required')
    actions = report['actions']
    require(isinstance(actions, list)
            and 1 <= len(actions) == report['distinct_exact_action_payload_count']
            <= reconciliation.MAX_ORIGINAL_ACTIONS,
            'Original action population differs')
    fingerprints = set()
    for i, row in enumerate(actions, 1):
        require(row['ordinal'] == i and type(row['ordinal']) is int
                and ab.pin(row['exact_action_payload_sha256'])
                and row['exact_action_payload_sha256'] not in fingerprints
                and row['original_action_resolved'] is False
                and row['execution_authorized'] is False
                and row['continuity_state'] in continuity.STATES
                and all(type(row[k]) is bool for k in FLAGS),
                'Invalid or duplicate original action row')
        fingerprints.add(row['exact_action_payload_sha256'])
    ordinals = list(range(1, len(actions) + 1)) if spec['mode'] == 'all' else spec['ordinals']
    require(len(ordinals) <= MAX_SELECTION
            and len(ordinals) <= spec['max_items'] * spec['max_packets']
            and max(ordinals) <= len(actions),
            'Selection exceeds declared packet capacity or original action population')
    selected = set(ordinals)
    return ordinals, [actions[i - 1] for i in ordinals], [
        row for row in actions if row['ordinal'] not in selected]


def _counts(rows):
    states = dict.fromkeys(continuity.STATES, 0)
    states.update(Counter(row['continuity_state'] for row in rows))
    return {'action_count': len(rows), 'continuity_state_counts': states,
            'retained_flag_counts': {flag: sum(row[flag] for row in rows) for flag in FLAGS}}


def _partition(report, source_pin, ordinals, spec):
    """Grow packets deterministically; the exact serialized byte ceiling wins.

    The canonical advisory format remains unchanged. This intentionally does
    not collapse equal categories into one action or transfer a response.
    """
    partitions = []
    current = []
    current_value = None
    for ordinal in ordinals:
        trial = current + [ordinal]
        if len(trial) <= spec['max_items']:
            payloads, custody = advisory._project(report, source_pin, trial)
            fits = len(payloads[0]) <= spec['max_packet_bytes']
        else:
            fits = False
        if not fits:
            require(bool(current), 'A single selected action exceeds the packet byte budget')
            partitions.append((current, *current_value))
            require(len(partitions) < spec['max_packets'], 'Selection exceeds the declared packet count')
            trial = [ordinal]
            payloads, custody = advisory._project(report, source_pin, trial)
            require(len(payloads[0]) <= spec['max_packet_bytes'],
                    'A single selected action exceeds the packet byte budget')
        current = trial
        current_value = (payloads, custody)
    if current:
        partitions.append((current, *current_value))
    require(1 <= len(partitions) <= spec['max_packets']
            and [i for ords, _, _ in partitions for i in ords] == ordinals,
            'Packet planning changed original selection')
    return partitions


def _plan(report, source_pin, spec):
    require(ab.pin(source_pin), 'Independent original continuity digest required')
    _selection(spec)
    ordinals, selected, omitted = _rows(report, spec)
    partitions = _partition(report, source_pin, ordinals, spec)
    pins = Counter(custody['packet_sha256'] for _, _, custody in partitions)
    custody_pins = [custody[advisory.PIN] for _, _, custody in partitions]
    require(len(set(custody_pins)) == len(custody_pins), 'Distinct packet custody required')
    headers = []
    for i, (ords, payloads, custody) in enumerate(partitions, 1):
        headers.append({
            'packet_number': i, 'original_ordinals': ords, 'item_count': len(ords),
            'packet_bytes': len(payloads[0]), 'packet_sha256': custody['packet_sha256'],
            'custody_sha256': custody[advisory.PIN],
            'custody_bytes_sha256': collector.sha(payloads[1]),
            'identical_minimized_bytes_in_plan': pins[custody['packet_sha256']] > 1,
        })
    original, matched, missing = _counts(report['actions']), _counts(selected), _counts(omitted)
    require(original['action_count'] == matched['action_count'] + missing['action_count']
            and sum(h['item_count'] for h in headers) == matched['action_count'],
            'Packet coverage does not reconcile')
    for key in ('continuity_state_counts', 'retained_flag_counts'):
        require(all(original[key][k] == matched[key][k] + missing[key][k] for k in original[key]),
                'Packet coverage category counts differ')
    plan = queue._digest({
        'format': PLAN, 'registered_continuity_bundle_sha256': source_pin,
        'selection': spec, 'selection_sha256': ab.digest(spec),
        'original': original, 'selected': matched, 'omitted': missing,
        'packet_count': len(headers), 'packets': headers,
        'total_minimized_packet_bytes': sum(h['packet_bytes'] for h in headers),
        'identical_packet_groups': sum(v > 1 for v in pins.values()),
        'representative_selection_verified': False, 'semantic_equivalence_inferred': False,
        'independent_provider_observations_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'interpretation': 'Original selection order is preserved. Omitted actions remain open. '
                          'Identical minimized bytes may refer to different original actions; '
                          'never transfer or count a response as independent solely from this plan.',
    }, PIN)
    require(len(ws.json_bytes(plan)) <= MAX_PLAN, 'Packet plan exceeds private byte budget')
    return plan, partitions


def _source(paths, pins, source, source_pin, target=None):
    return reconciliation._original(paths, pins, source, source_pin, target)


def preview(paths, pins, source, source_pin, spec, *, confirmed=False):
    require(confirmed is True, 'Explicit private packet planning required')
    return _plan(_source(paths, pins, source, source_pin), source_pin, spec)[0]


def _save(target, raw, protected):
    target = Path(target)
    output.disjoint_outputs([target], protected)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive packet plan file')
    collector.save(target, raw)
    require(batch._private_bytes(target, MAX_PLAN) == raw, 'Saved packet plan differs')


def export_plan(paths, pins, source, source_pin, spec, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent preview digest required')
    target = Path(target)
    report = _source(paths, pins, source, source_pin, target)
    plan, _ = _plan(report, source_pin, spec)
    require(plan[PIN] == expected, 'Original packet preview changed')
    _save(target, ws.json_bytes(plan), [source])
    return plan


def _load_plan(paths, pins, source, source_pin, plan_path, plan_pin, target=None):
    require(ab.pin(plan_pin), 'Independent packet plan digest required')
    output.disjoint_outputs([plan_path], [source])
    raw = batch._private_bytes(plan_path, MAX_PLAN)
    value = collector.decode(raw)
    require(value['format'] == PLAN and value[PIN] == plan_pin
            and value['registered_continuity_bundle_sha256'] == source_pin
            and ws.json_bytes(value) == raw
            and ab.digest({k: v for k, v in value.items() if k != PIN}) == plan_pin,
            'Original pinned packet plan differs')
    report = _source(paths, pins, source, source_pin, target)
    plan, partitions = _plan(report, source_pin, value['selection'])
    require(plan[PIN] == plan_pin and ws.json_bytes(plan) == raw,
            'Retained packet plan differs from fresh original recomputation')
    require(batch._private_bytes(plan_path, MAX_PLAN) == raw,
            'Retained packet plan changed during recomputation')
    return plan, partitions


def _packet(args, packet_number, target, *, verify, confirmed):
    require(confirmed is True, 'Explicit private packet operation required')
    source, plan_path = args[2], args[4]
    target = Path(target)
    output.disjoint_outputs([target], [source, plan_path])
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(), 'Use a new exclusive packet directory')
    plan, partitions = _load_plan(*args, target=target)
    require(_integer(packet_number, 1, len(partitions)), 'Packet number outside pinned plan')
    ordinals, payloads, custody = partitions[packet_number - 1]
    header = plan['packets'][packet_number - 1]
    require(header['original_ordinals'] == ordinals and header['custody_sha256'] == custody[advisory.PIN]
            and header['packet_sha256'] == collector.sha(payloads[0])
            and header['custody_bytes_sha256'] == collector.sha(payloads[1]),
            'Packet bytes differ from pinned plan')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(advisory.FILES, payloads):
            collector.save(target / name, raw)
    advisory._saved(target, payloads)
    exchange.read_packet(target / advisory.FILES[0], header['packet_sha256'])
    return custody


def export_packet(*args, confirmed=False):
    return _packet(args[:-2], args[-2], args[-1], verify=False, confirmed=confirmed)


def verify_packet(*args, confirmed=False):
    return _packet(args[:-2], args[-2], args[-1], verify=True, confirmed=confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export-plan', 'export-packet', 'verify-packet'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        p.add_argument('--source', type=Path, required=True)
        p.add_argument('--source-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name in ('preview', 'export-plan'):
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--ordinal', type=int, action='append')
            group.add_argument('--all-actions', action='store_true')
            p.add_argument('--max-items', type=int, default=DEFAULT_PACKET_ITEMS)
            p.add_argument('--max-packet-bytes', type=int, default=DEFAULT_PACKET_BYTES)
            p.add_argument('--max-packets', type=int, default=reconciliation.MAX_PACKETS)
            if name == 'export-plan':
                p.add_argument('--plan-sha256', required=True)
                p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--plan', type=Path, required=True)
            p.add_argument('--plan-sha256', required=True)
            p.add_argument('--packet-number', type=int, required=True)
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256)
    try:
        if a.command in ('preview', 'export-plan'):
            spec = selection(a.ordinal, all_actions=a.all_actions, max_items=a.max_items,
                             max_packet_bytes=a.max_packet_bytes, max_packets=a.max_packets)
            if a.command == 'preview':
                result = preview(*common, spec, confirmed=True)
            else:
                result = export_plan(*common, spec, a.output, a.plan_sha256, confirmed=True)
            print(result[PIN])
        else:
            operation = export_packet if a.command == 'export-packet' else verify_packet
            result = operation(*common, a.plan, a.plan_sha256, a.packet_number,
                               a.output, confirmed=True)
            print(result[advisory.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory packet plan refused; inspect exact source, selection and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
