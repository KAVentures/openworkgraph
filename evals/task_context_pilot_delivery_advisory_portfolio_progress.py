"""Immutable operator progress updates on an independently pinned portfolio.

Retain the old index and artifacts. A registered review may advance only
to another verified review of the same packet. A changed declaration must
retain a chain from the prior declaration, including any previous chain.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_declaration_chain as chain
from . import task_context_pilot_delivery_advisory_declaration_revision as revision
from . import task_context_pilot_delivery_advisory_packet_plan as planner
from . import task_context_pilot_delivery_advisory_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from . import task_context_pilot_delivery_advisory_registration as registration
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

PATCH = 'openworkgraph.delivery-advisory-portfolio-progress-patch.v1'
FORMAT = 'openworkgraph.delivery-advisory-portfolio-progress.v1'
PIN = 'advisory_portfolio_progress_sha256'
FILES = ('index.json', 'progress-receipt.json')
MAX_PATCH = 256 * 1024
require = ab.require


def _base(args, index, index_pin, target=None):
    original = reconciliation._original(*args[:4], target=target)
    plan, partitions = planner._load_plan(*args, target=target)
    raw, rows = portfolio._read_index(index, index_pin, plan)
    packets, observations, retained = [], [], []
    protected = [args[2], args[4], index]
    for header, part, row in zip(plan['packets'], partitions, rows):
        packet, selected, historical, paths = portfolio._packet(
            original, args[3], header, part, row, target)
        output.disjoint_outputs([index, args[4]], paths)
        packets.append(packet)
        observations.extend(selected)
        retained.extend(historical)
        protected.extend(paths)
    report = portfolio._project(original, plan, index_pin, packets, observations, retained)
    if target is not None:
        output.disjoint_outputs([target], protected)
    return original, plan, partitions, raw, rows, report, protected


def _numbers(numbers, total):
    require(isinstance(numbers, (tuple, list)) and 1 <= len(numbers) <= total
            and all(type(n) is int and 1 <= n <= total for n in numbers)
            and len(set(numbers)) == len(numbers), 'Explicit unique planned packet numbers required')
    return sorted(numbers)


def patch_template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private portfolio update required')
    base_args, index, pin, numbers, target = args[:-4], args[-4], args[-3], args[-2], Path(args[-1])
    _, plan, _, _, rows, _, protected = _base(base_args, index, pin, target)
    selected = _numbers(numbers, len(rows))
    value = {'format': PATCH, 'plan_sha256': plan[planner.PIN],
             'base_index_bytes_sha256': pin,
             'changes': [{'packet_number': n, 'expected_row_sha256': ab.digest(rows[n - 1]),
                          'replacement': None} for n in selected]}
    raw = ws.json_bytes(value)
    registration._save(target, raw, protected, MAX_PATCH)
    return value


def _read_patch(path, pin, plan_pin, base_pin):
    require(ab.pin(pin), 'Independent progress patch byte digest required')
    raw = batch._private_bytes(path, MAX_PATCH)
    require(collector.sha(raw) == pin, 'Original progress patch bytes changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Progress patch must be canonical')
    gate.exact(value, ('format', 'plan_sha256', 'base_index_bytes_sha256', 'changes'),
               'portfolio progress patch')
    require(value['format'] == PATCH and value['plan_sha256'] == plan_pin
            and value['base_index_bytes_sha256'] == base_pin,
            'Progress patch refers to another original index')
    return raw, value


def _chain_rows(declared, review):
    _, rows = chain._index(comparison._path(declared['index']), declared['index_sha256'],
                           review['human_template_sha256'], declared['initial_declaration_sha256'])
    return rows


@replay.unchanged_sources
def _review(row, source_pin):
    return registration.read_descriptor(comparison._path(row['review_descriptor']),
                                        row['review_descriptor_sha256'], source_pin)['packet_review']


def _advance(before, after, source_pin):
    require(before != after, 'A progress update must change the declared packet')
    previous, current = before['state'], after['state']
    require(portfolio.PACKET_STATES.index(current) >= portfolio.PACKET_STATES.index(previous),
            'Packet progress cannot discard retained exported or reviewed custody')
    if previous != portfolio.PACKET_STATES[0]:
        require(before['packet_dir'] == after['packet_dir'],
                'Previously retained packet custody directory cannot be replaced')
    if previous != portfolio.PACKET_STATES[2]:
        return
    old, new = _review(before, source_pin), _review(after, source_pin)
    # A new reviewer declaration is allowed; the exact advisory history and
    # template used for the previous one must not silently change.
    stable = ('packet_id', 'ordinals', 'packet_dir', 'custody_sha256',
              'history_index', 'history_index_sha256', 'history_bundle', 'history_bundle_sha256',
              'human_template', 'human_template_sha256')
    require(all(old[k] == new[k] for k in stable),
            'A progress revision cannot silently replace original advisory history or template')
    old_chain, new_chain = before['revision_chain'], after['revision_chain']
    changed = old['human_declaration_sha256'] != new['human_declaration_sha256']
    if old_chain is None and not changed:
        return
    require(new_chain is not None, 'Retain the declared human revision chain')
    new_rows = _chain_rows(new_chain, new)
    if old_chain is None:
        require(new_chain['initial_declaration_sha256'] == old['human_declaration_sha256']
                and batch._private_bytes(new_chain['initial_declaration'], ws.MAX_JSON)
                == batch._private_bytes(old['human_declaration'], ws.MAX_JSON),
                'New chain must start from exact previous reviewed declaration')
        return
    old_rows = _chain_rows(old_chain, old)
    require(all(new_chain[k] == old_chain[k] for k in portfolio.CHAIN_FIELDS[:2])
            and new_rows[:len(old_rows)] == old_rows
            and len(new_rows) >= len(old_rows) + int(changed),
            'New chain must preserve the complete previously declared chain prefix')


def _apply(base_rows, patch, plan, source_pin):
    changes = patch['changes']
    require(isinstance(changes, list) and 1 <= len(changes) <= len(base_rows),
            'Explicit nonempty packet progress update required')
    for change in changes:
        gate.exact(change, ('packet_number', 'expected_row_sha256', 'replacement'),
                   'portfolio progress change')
    ids = [row['packet_number'] for row in changes]
    require(ids == _numbers(ids, len(base_rows)), 'Changes must be in original planned packet order')
    result = {'format': portfolio.INDEX, 'plan_sha256': plan[planner.PIN],
              'packets': [dict(row) for row in base_rows]}
    for change in changes:
        n = change['packet_number']
        previous = base_rows[n - 1]
        replacement = change['replacement']
        require(ab.pin(change['expected_row_sha256'])
                and change['expected_row_sha256'] == ab.digest(previous)
                and isinstance(replacement, dict)
                and type(replacement.get('packet_number')) is int
                and replacement['packet_number'] == n,
                'Stale or incomplete original packet progress change')
        result['packets'][n - 1] = replacement
    portfolio._validate_index(result, plan)
    for n in ids:
        _advance(base_rows[n - 1], result['packets'][n - 1], source_pin)
    return result, ids


def _values(args, index, index_pin, patch_path, patch_pin, target=None):
    base = _base(args, index, index_pin, target)
    original, plan, partitions, base_raw, rows, before, protected = base
    output.disjoint_outputs([patch_path], protected)
    patch_raw, patch = _read_patch(patch_path, patch_pin, plan[planner.PIN], index_pin)
    result, changed = _apply(rows, patch, plan, args[3])
    raw = ws.json_bytes(result)
    require(len(raw) <= portfolio.MAX_INDEX, 'Revised portfolio index exceeds byte budget')
    new_pin = collector.sha(raw)
    packets, observations, retained = [], [], []
    new_protected = []
    for header, part, row in zip(plan['packets'], partitions, result['packets']):
        packet, selected, historical, paths = portfolio._packet(
            original, args[3], header, part, row, target)
        output.disjoint_outputs([index, args[4], patch_path], paths)
        new_protected.extend(paths)
        packets.append(packet)
        observations.extend(selected)
        retained.extend(historical)
    after = portfolio._project(original, plan, new_pin, packets, observations, retained)
    if target is not None:
        output.disjoint_outputs([target], [*protected, *new_protected, patch_path])
    transitions = [{
        'packet_number': n, 'previous_row_sha256': ab.digest(rows[n - 1]),
        'new_row_sha256': ab.digest(result['packets'][n - 1]),
        'previous_state': rows[n - 1]['state'], 'new_state': result['packets'][n - 1]['state'],
        'previous_chain_state': before['packets'][n - 1]['chain_state'],
        'new_chain_state': after['packets'][n - 1]['chain_state'],
        'previous_review_descriptor_sha256': rows[n - 1]['review_descriptor_sha256'],
        'new_review_descriptor_sha256': result['packets'][n - 1]['review_descriptor_sha256'],
    } for n in changed]
    receipt = queue._digest({
        'format': FORMAT, 'plan_sha256': plan[planner.PIN],
        'base_index_bytes_sha256': index_pin, 'patch_bytes_sha256': patch_pin,
        'revised_index_bytes_sha256': new_pin,
        'previous_action_state_counts': before['action_state_counts'],
        'current_action_state_counts': after['action_state_counts'],
        'previous_portfolio_sha256': before['advisory_portfolio_sha256'],
        'current_portfolio_sha256': after['advisory_portfolio_sha256'],
        'changed_packet_count': len(changed), 'transitions': transitions,
        'retained_base_required': True, 'historical_completeness_verified': False,
        'execution_authorized': False, 'resolved_original_action_count': 0,
    }, PIN)
    require(_base(args, index, index_pin, target)[:6] == base[:6]
            and _read_patch(patch_path, patch_pin, plan[planner.PIN], index_pin) == (patch_raw, patch)
            and _apply(rows, patch, plan, args[3]) == (result, changed),
            'Original portfolio update inputs changed during inspection')
    for header, part, row, packet in zip(plan['packets'], partitions, result['packets'], packets):
        require(portfolio._packet(original, args[3], header, part, row, target)[0] == packet,
                'Revised retained packet changed during inspection')
    return (raw, ws.json_bytes(receipt)), receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private portfolio update required')
    return _values(args[:-4], *args[-4:])[1]


def _bundle(args, target, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent progress preview digest required')
    target = Path(target)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(),
                'Use a new exclusive portfolio progress directory')
    values, receipt = _values(args[:-4], *args[-4:], target=target)
    require(receipt[PIN] == expected, 'Original progress preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved progress differs from recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('patch-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'index'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'patch-template':
            p.add_argument('--packet-number', type=int, action='append', required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--patch', type=Path, required=True)
            p.add_argument('--patch-sha256', required=True)
            if name != 'preview':
                p.add_argument('--bundle', type=Path, required=True)
                p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
              a.plan, a.plan_sha256, a.index, a.index_sha256)
    try:
        if a.command == 'patch-template':
            value = patch_template(*common, a.packet_number, a.output, confirmed=True)
            print(collector.sha(ws.json_bytes(value)))
        else:
            args = (*common, a.patch, a.patch_sha256)
            if a.command == 'preview':
                result = preview(*args, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*args, a.bundle, a.bundle_sha256, confirmed=True)
            print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Portfolio progress refused; inspect base, exact patch and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
