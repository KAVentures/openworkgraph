"""Prepare comparison rounds and compose a history from exact local intake.

The roster is pinned separately from returned advice. Missing and failed
members remain explicit. No network request, identity attestation, or
semantic judgment is performed.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_delivery_advisory_history as history
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-round-intake.v1'
FORMAT = 'openworkgraph.delivery-advisory-round-intake-bundle.v1'
PIN = 'advisory_round_intake_sha256'
HISTORY_SPEC = 'openworkgraph.delivery-advisory-history-intake.v1'
INDEX = 'comparison-index.json'
RECEIPT = 'intake-receipt.json'
COMPARISON = 'comparison'
MAX_SPEC = 128 * 1024
require = ab.require


def _canonical_file(path, pin, limit):
    require(ab.pin(pin), 'Independent exact local declaration digest required')
    raw = batch._private_bytes(path, limit)
    require(collector.sha(raw) == pin, 'Local declaration bytes changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Local declaration must be canonical')
    return raw, value


def _save(target, raw, protected, limit=MAX_SPEC):
    target = Path(target)
    output.disjoint_outputs([target], protected)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive intake artifact')
    require(len(raw) <= limit, 'Intake artifact exceeds byte budget')
    collector.save(target, raw)
    require(batch._private_bytes(target, limit) == raw, 'Saved intake artifact differs')
    return collector.sha(raw)


def _roster(packet, packet_pin, path, pin):
    packet_raw, value = exchange.read_packet(packet, packet_pin)
    roster_raw, members = comparison._load_index(path, pin, packet_pin)
    require(all(row['state'] == 'not_received' for row in members),
            'Use the original all-not-received roster template')
    output.disjoint_outputs([path], [packet])
    return packet_raw, value, roster_raw, members


def template(packet, packet_pin, roster, roster_pin, round_id, target, *, confirmed=False):
    require(confirmed is True and comparison._member_id(round_id),
            'Explicit private intake round identifier required')
    _, _, _, members = _roster(packet, packet_pin, roster, roster_pin)
    value = {'format': SPEC, 'packet_sha256': packet_pin, 'roster_bytes_sha256': roster_pin,
             'round_id': round_id, 'members': [dict(row) for row in members]}
    return _save(target, ws.json_bytes(value), [packet, roster])


def _declaration(path, pin, packet_pin, roster_pin, members):
    raw, value = _canonical_file(path, pin, MAX_SPEC)
    gate.exact(value, ('format', 'packet_sha256', 'roster_bytes_sha256', 'round_id', 'members'),
               'intake round declaration')
    require(value['format'] == SPEC and value['packet_sha256'] == packet_pin
            and value['roster_bytes_sha256'] == roster_pin
            and comparison._member_id(value['round_id']), 'Original packet or roster differs')
    index = {'format': comparison.INDEX, 'packet_sha256': packet_pin, 'members': value['members']}
    rows = comparison._validate_index(index, packet_pin)
    require([r['member_id'] for r in rows] == [r['member_id'] for r in members],
            'Original declared roster order and population cannot change')
    return raw, value, index


def _values(packet, packet_pin, roster, roster_pin, declaration, declaration_pin, target=None):
    original = _roster(packet, packet_pin, roster, roster_pin)
    packet_raw, value, roster_raw, members = original
    declared_raw, declared, index = _declaration(declaration, declaration_pin, packet_pin,
                                                 roster_pin, members)
    rows = index['members']
    responses = [comparison._path(r['response_path']) for r in rows if r['state'] == 'returned']
    protected = [packet, roster, declaration, *responses]
    require(len({Path(p).resolve() for p in protected}) == len(protected),
            'Intake sources must be distinct original paths')
    if target is not None:
        output.disjoint_outputs([target], protected)
    index_raw = ws.json_bytes(index)
    require(len(index_raw) <= comparison.MAX_INDEX, 'Comparison index exceeds byte budget')
    index_pin = collector.sha(index_raw)
    inventory, returns = comparison._members(value, packet_pin, rows)
    comp_values, comp_receipt = comparison._render_values(value, packet_pin, index_pin, inventory, returns)
    receipt = queue._digest({
        'format': FORMAT, 'packet_sha256': packet_pin, 'roster_bytes_sha256': roster_pin,
        'round_id': declared['round_id'], 'declaration_bytes_sha256': declaration_pin,
        'comparison_index_bytes_sha256': index_pin, 'comparison_bundle_sha256': comp_receipt[comparison.PIN],
        'member_count': len(rows),
        'member_state_counts': {state: sum(r['state'] == state for r in rows)
                                for state in comparison.STATES},
        'selected_item_count': len(value['items']),
        'files': {INDEX: collector.sha(index_raw),
                  **{COMPARISON + '/' + name: collector.sha(raw)
                     for name, raw in zip(comparison.FILES, comp_values)}},
        'provider_identity_verified': False, 'semantic_advice_verified': False,
        'source_provenance_verified': False, 'execution_authorized': False,
        'external_distribution_authorized': False,
    }, PIN)
    require(_roster(packet, packet_pin, roster, roster_pin) == original
            and _declaration(declaration, declaration_pin, packet_pin, roster_pin, members)
            == (declared_raw, declared, index)
            and comparison._members(value, packet_pin, rows) == (inventory, returns),
            'Original intake inputs changed during inspection')
    return index_raw, comp_values, ws.json_bytes(receipt), receipt, protected


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private intake review required')
    return _values(*args)[3]


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent intake preview digest required')
    target = Path(destination)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(), 'Use a new exclusive intake directory')
    index_raw, comp_values, receipt_raw, receipt, protected = _values(*args, target=target)
    require(receipt[PIN] == expected, 'Original intake preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        (target / COMPARISON).mkdir(mode=0o700)
        collector.save(target / INDEX, index_raw)
        for name, raw in zip(comparison.FILES, comp_values):
            collector.save(target / COMPARISON / name, raw)
        require(_values(*args, target=target)[:4] == (index_raw, comp_values, receipt_raw, receipt),
                'Original intake inputs changed during preparation')
        collector.save(target / RECEIPT, receipt_raw)
    ws.exact_names(target, (INDEX, COMPARISON, RECEIPT))
    require(batch._private_bytes(target / INDEX, comparison.MAX_INDEX) == index_raw
            and batch._private_bytes(target / RECEIPT, ws.MAX_JSON) == receipt_raw,
            'Saved intake metadata differs')
    comparison.verify(args[0], args[1], target / INDEX, receipt['comparison_index_bytes_sha256'],
                      target / COMPARISON, receipt['comparison_bundle_sha256'], confirmed=True)
    return receipt, protected


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)[0]


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)[0]


def _history_spec(path, pin, packet_pin, roster_pin):
    raw, value = _canonical_file(path, pin, MAX_SPEC)
    gate.exact(value, ('format', 'packet_sha256', 'roster_bytes_sha256', 'rounds'),
               'history intake declaration')
    require(value['format'] == HISTORY_SPEC and value['packet_sha256'] == packet_pin
            and value['roster_bytes_sha256'] == roster_pin, 'Original history intake roster differs')
    rows = value['rounds']
    require(isinstance(rows, list) and 2 <= len(rows) <= history.MAX_ROUNDS,
            'Explicitly declare two to eight retained intake rounds')
    ids, paths, bundles, pins = set(), set(), set(), set()
    for row in rows:
        gate.exact(row, ('round_id', 'declaration_path', 'declaration_sha256',
                         'intake_bundle', 'intake_bundle_sha256'), 'retained intake round')
        rid = row['round_id']
        declaration, bundle = comparison._path(row['declaration_path']), comparison._path(row['intake_bundle'])
        require(comparison._member_id(rid) and rid.casefold() not in ids
                and declaration not in paths and bundle not in bundles
                and ab.pin(row['declaration_sha256']) and ab.pin(row['intake_bundle_sha256'])
                and row['intake_bundle_sha256'] not in pins,
                'Distinct retained intake round custody required')
        ids.add(rid.casefold())
        paths.add(declaration)
        bundles.add(bundle)
        pins.add(row['intake_bundle_sha256'])
    require(len(paths | bundles) == len(paths) + len(bundles), 'Intake declaration paths overlap')
    return raw, rows


def _compose(packet, packet_pin, roster, roster_pin, spec, spec_pin, target=None):
    raw, rows = _history_spec(spec, spec_pin, packet_pin, roster_pin)
    protected = [packet, roster, spec]
    result = []
    receipts = []
    for row in rows:
        declared = comparison._path(row['declaration_path'])
        bundle = comparison._path(row['intake_bundle'])
        args = (packet, packet_pin, roster, roster_pin, declared, row['declaration_sha256'])
        receipt, paths = _bundle(args, bundle, row['intake_bundle_sha256'], True, True)
        require(receipt['round_id'] == row['round_id'], 'Retained intake round identifier differs')
        result.append({'round_id': row['round_id'], 'index_path': str(bundle / INDEX),
                       'index_sha256': receipt['comparison_index_bytes_sha256'],
                       'bundle_path': str(bundle / COMPARISON),
                       'bundle_sha256': receipt['comparison_bundle_sha256']})
        receipts.append(receipt)
        output.disjoint_outputs([spec], [bundle, *paths])
        protected.extend([bundle, *paths])
    require(len({r['bundle_sha256'] for r in result}) == len(result),
            'Identical comparison bundles cannot establish separate retained rounds')
    if target is not None:
        output.disjoint_outputs([target], protected)
    require(_history_spec(spec, spec_pin, packet_pin, roster_pin)[0] == raw,
            'Original intake history declaration changed')
    for row, receipt in zip(rows, receipts):
        args = (packet, packet_pin, roster, roster_pin, comparison._path(row['declaration_path']),
                row['declaration_sha256'])
        require(verify(*args, comparison._path(row['intake_bundle']),
                       row['intake_bundle_sha256'], confirmed=True) == receipt,
                'Retained intake changed during history composition')
    index_raw = ws.json_bytes({'format': history.INDEX, 'packet_sha256': packet_pin, 'rounds': result})
    require(len(index_raw) <= history.MAX_HISTORY_INDEX, 'History index exceeds byte budget')
    return index_raw, protected


def preview_history(*args, confirmed=False):
    require(confirmed is True, 'Explicit private history preparation required')
    return collector.sha(_compose(*args)[0])


def export_history(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent history preview digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _compose(*args[:-2], target=target)
    require(collector.sha(raw) == expected, 'Original intake history preview changed')
    return _save(target, raw, protected, history.MAX_HISTORY_INDEX)


def verify_history(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent history index digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _compose(*args[:-2], target=target)
    output.disjoint_outputs([target], protected)
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, history.MAX_HISTORY_INDEX) == raw,
            'Saved history index differs from original intake composition')
    return expected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'preview', 'export', 'verify',
                 'preview-history', 'export-history', 'verify-history'):
        p = sub.add_parser(name)
        for flag in ('packet', 'roster'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'template':
            p.add_argument('--round-id', required=True)
            p.add_argument('--output', type=Path, required=True)
        elif name.endswith('-history'):
            p.add_argument('--history-spec', type=Path, required=True)
            p.add_argument('--history-spec-sha256', required=True)
            if name != 'preview-history':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--index-sha256', required=True)
        else:
            p.add_argument('--declaration', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
            if name != 'preview':
                p.add_argument('--bundle', type=Path, required=True)
                p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.packet, a.packet_sha256, a.roster, a.roster_sha256)
    try:
        if a.command == 'template':
            pin = template(*common, a.round_id, a.output, confirmed=True)
        elif a.command.endswith('-history'):
            args = (*common, a.history_spec, a.history_spec_sha256)
            if a.command == 'preview-history':
                pin = preview_history(*args, confirmed=True)
            else:
                op = export_history if a.command == 'export-history' else verify_history
                pin = op(*args, a.output, a.index_sha256, confirmed=True)
        else:
            args = (*common, a.declaration, a.declaration_sha256)
            if a.command == 'preview':
                result = preview(*args, confirmed=True)
            else:
                op = export if a.command == 'export' else verify
                result = op(*args, a.bundle, a.bundle_sha256, confirmed=True)
            pin = result[PIN]
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory intake refused; inspect exact roster, responses and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
