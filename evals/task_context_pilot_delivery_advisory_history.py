"""Retain exact changes in declared advisory comparisons for a fixed packet.

No semantic adjudication, provider ranking, identity verification or original
action resolution is performed. Earlier adverse observations remain visible.
"""
import argparse
from collections import Counter
from html import escape
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-history-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-history.v1'
BUNDLE = 'openworkgraph.delivery-advisory-history-bundle.v1'
PIN = 'advisory_history_bundle_sha256'
FILES = ('history.json', 'history.html', 'history-receipt.json')
MAX_ROUNDS = 8
MAX_HISTORY_INDEX = 128 * 1024
TRANSITIONS = ('unchanged', 'return_received', 'return_no_longer_declared',
               'return_replaced', 'nonreturn_state_changed')
require = ab.require


def _index(path, pin, packet_pin):
    require(ab.pin(pin), 'Independent history index byte pin required')
    raw = batch._private_bytes(path, MAX_HISTORY_INDEX)
    require(collector.sha(raw) == pin, 'History declaration changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'History declaration must be canonical')
    gate.exact(value, ('format', 'packet_sha256', 'rounds'), 'advisory history index')
    require(value['format'] == INDEX and value['packet_sha256'] == packet_pin
            and ab.pin(packet_pin), 'History packet differs')
    rounds = value['rounds']
    require(isinstance(rounds, list) and 2 <= len(rounds) <= MAX_ROUNDS,
            'Explicitly declare two to eight retained rounds')
    ids, paths, bundles, pins = set(), set(), set(), set()
    for row in rounds:
        gate.exact(row, ('round_id', 'index_path', 'index_sha256',
                         'bundle_path', 'bundle_sha256'), 'retained advisory round')
        rid = row['round_id']
        require(comparison._member_id(rid) and rid.casefold() not in ids,
                'Invalid or duplicate round identifier')
        ip, bp = comparison._path(row['index_path']), comparison._path(row['bundle_path'])
        require(ip not in paths and bp not in bundles
                and ab.pin(row['index_sha256']) and ab.pin(row['bundle_sha256'])
                and row['bundle_sha256'] not in pins,
                'Each round requires independent distinct original comparison custody')
        ids.add(rid.casefold())
        paths.add(ip)
        bundles.add(bp)
        pins.add(row['bundle_sha256'])
    return raw, rounds


def _load_round(packet, packet_pin, row):
    ip, target = comparison._path(row['index_path']), comparison._path(row['bundle_path'])
    ws.private_dir(target)
    values, receipt = comparison._values(packet, packet_pin, ip, row['index_sha256'], target)
    require(receipt[comparison.PIN] == row['bundle_sha256'], 'Retained comparison pin differs')
    ws.exact_names(target, comparison.FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(comparison.FILES, values)), 'Retained comparison bytes differ')
    _, members = comparison._load_index(ip, row['index_sha256'], packet_pin)
    protected = [ip, target, *(comparison._path(m['response_path']) for m in members
                               if m['state'] == 'returned')]
    return collector.decode(values[0]), protected


def _transition(before, after):
    a, b = before['state'], after['state']
    if a == b == 'returned':
        return 'unchanged' if (before['response_bytes_sha256'] == after['response_bytes_sha256']
                               and before['canonical_response_sha256']
                               == after['canonical_response_sha256']) else 'return_replaced'
    if a == b:
        return 'unchanged'
    if a == 'returned':
        return 'return_no_longer_declared'
    if b == 'returned':
        return 'return_received'
    return 'nonreturn_state_changed'


def _item_history(item, reports):
    rows = [r['items'][item - 1] for r in reports]
    require(all(r['item'] == item and r['original_action_resolved'] is False
                and r['execution_authorized'] is False for r in rows),
            'Retained original action differs')
    first = rows[0]
    for row in rows[1:]:
        require(all(row[k] == first[k] for k in ('source', 'action_type', 'continuity_state',
                                                'flags', 'allowed_review_steps')),
                'Retained original packet categories differ')
    observed = [r['comparison_state'] for r in rows]
    disagree = comparison.DISPOSITIONS[2] in observed
    incomplete = any(r['missing_or_failed_count'] > 0 for r in rows)
    # Exact same member ordering is verified once by the caller.
    members = []
    for i, member in enumerate(first['members']):
        snapshots = [r['members'][i] for r in rows]
        choices = [None if s['untrusted_advice'] is None else
                   (s['untrusted_advice']['state'], s['untrusted_advice']['suggested_step'])
                   for s in snapshots]
        known = [c for c in choices if c is not None]
        members.append({
            'member_id': member['member_id'],
            'categorical_advice_changed': len(set(known)) > 1,
            'earlier_advice_no_longer_declared': bool(known) and choices[-1] is None,
            'rounds': snapshots,
        })
    return {
        'item': item, 'source': first['source'], 'action_type': first['action_type'],
        'continuity_state': first['continuity_state'], 'flags': first['flags'],
        'comparison_states': observed, 'current_comparison_state': observed[-1],
        'retained_disagreement_present': disagree,
        'retained_incomplete_population_present': incomplete,
        'earlier_disagreement_not_current': disagree and observed[-1] != comparison.DISPOSITIONS[2],
        'members': members,
        'original_action_resolved': False, 'execution_authorized': False,
    }


def _project(packet_pin, index_pin, rounds, reports):
    require(len(rounds) == len(reports) and 2 <= len(reports) <= MAX_ROUNDS,
            'Incomplete original comparison population')
    first = reports[0]
    member_ids = [m['member_id'] for m in first['members']]
    for report in reports:
        require(report['packet_sha256'] == packet_pin
                and report['format'] == comparison.FORMAT
                and [m['member_id'] for m in report['members']] == member_ids
                and report['selected_item_count'] == first['selected_item_count']
                and report['resolved_original_action_count'] == 0
                and report['execution_authorized'] is False,
                'Retained comparison member or selected item population differs')
    members = []
    counts = dict.fromkeys(TRANSITIONS, 0)
    for i, mid in enumerate(member_ids):
        snapshots = [r['members'][i] for r in reports]
        transitions = [_transition(a, b) for a, b in zip(snapshots, snapshots[1:])]
        for transition in transitions:
            counts[transition] += 1
        members.append({
            'member_id': mid, 'rounds': snapshots, 'transitions': transitions,
            'retained_failure_present': any(m['state'] == 'declared_failed' for m in snapshots),
            'retained_missing_present': any(m['state'] == 'not_received' for m in snapshots),
            'retained_return_withdrawal_present': 'return_no_longer_declared' in transitions,
            'retained_return_replacement_present': 'return_replaced' in transitions,
        })
    require(sum(counts.values()) == len(member_ids) * (len(rounds) - 1),
            'Original transition population differs')
    items = [_item_history(i, reports) for i in range(1, first['selected_item_count'] + 1)]
    return queue._digest({
        'format': FORMAT, 'packet_sha256': packet_pin, 'history_index_sha256': index_pin,
        'rounds': [{'round_id': r['round_id'], 'comparison_bundle_sha256': r['bundle_sha256'],
                    'member_state_counts': report['member_state_counts']}
                   for r, report in zip(rounds, reports)],
        'member_count': len(members), 'selected_item_count': len(items),
        'member_transition_counts': counts, 'members': members, 'items': items,
        'retained_disagreement_item_count': sum(r['retained_disagreement_present'] for r in items),
        'earlier_disagreement_not_current_count': sum(r['earlier_disagreement_not_current'] for r in items),
        'retained_incomplete_item_count': sum(r['retained_incomplete_population_present'] for r in items),
        'trusted_chronology_verified': False, 'historical_completeness_verified': False,
        'semantic_advice_verified': False, 'source_provenance_verified': False,
        'independent_provider_identity_verified': False, 'original_decisions_overridden': False,
        'resolved_original_action_count': 0, 'execution_authorized': False,
    }, 'advisory_history_sha256')


def _html(report):
    """Ordinal-only private report, without any model text or identifiers."""
    def label(value):
        return escape(value.replace('_', ' '))
    rows = []
    for row in report['items']:
        cells = (str(row['item']), label(row['action_type']),
                 label(row['current_comparison_state']),
                 'Yes' if row['retained_disagreement_present'] else 'No',
                 'Yes' if row['earlier_disagreement_not_current'] else 'No',
                 'Yes' if row['retained_incomplete_population_present'] else 'No')
        rows.append('<tr>' + ''.join('<td>' + c + '</td>' for c in cells) + '</tr>')
    transitions = ''.join('<li>' + label(k) + ': ' + str(v) + '</li>'
                          for k, v in report['member_transition_counts'].items())
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
        '<title>Private advisory history</title><style>'
        'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
        'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
        'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
        '</style></head><body><main><h1>Private advisory history</h1>'
        '<p>Declared order only. Agreement is not truth; disappearance of a return is not resolution. '
        'No original action is closed.</p><h2>Member transitions</h2><ul>' + transitions
        + '</ul><h2>Selected actions</h2><div class="scroll"><table><thead><tr>'
        '<th>Item</th><th>Review type</th><th>Current comparison</th><th>Retained disagreement</th>'
        '<th>Earlier disagreement not current</th><th>Retained incomplete population</th>'
        '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>'
        '<p>Private categories are not anonymous. No distribution or execution authorization.</p>'
        '</main></body></html>\n').encode()


def _values(packet, packet_pin, index, index_pin, target=None):
    original_packet, _ = exchange.read_packet(packet, packet_pin)
    original_index, rounds = _index(index, index_pin, packet_pin)
    reports, protected = [], [packet, index]
    for row in rounds:
        report, paths = _load_round(packet, packet_pin, row)
        reports.append(report)
        protected.extend(paths)
    if target is not None:
        output.disjoint_outputs([target], protected)
    report = _project(packet_pin, index_pin, rounds, reports)
    raw, html = ws.json_bytes(report), _html(report)
    require(len(raw) <= ws.MAX_JSON and len(html) <= ws.MAX_JSON, 'History exceeds private byte budget')
    receipt = queue._digest({
        'format': BUNDLE, 'packet_sha256': packet_pin, 'history_index_sha256': index_pin,
        'advisory_history_sha256': report['advisory_history_sha256'],
        'files': {FILES[0]: collector.sha(raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(exchange.read_packet(packet, packet_pin)[0] == original_packet
            and _index(index, index_pin, packet_pin)[0] == original_index,
            'Original packet or history declaration changed')
    for row, expected in zip(rounds, reports):
        require(_load_round(packet, packet_pin, row)[0] == expected,
                'Original retained comparison changed during history review')
    return (raw, html, ws.json_bytes(receipt)), receipt


def preview(packet, packet_pin, index, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private history review required')
    return _values(packet, packet_pin, index, index_pin)[1]


def _bundle(packet, packet_pin, index, index_pin, target, expected, *, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent history preview pin required')
    target = Path(target)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(),
                'Use a new exclusive history directory')
    values, receipt = _values(packet, packet_pin, index, index_pin, target)
    require(receipt[PIN] == expected, 'History preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved history differs from recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(*args, verify=False, confirmed=confirmed)


def verify(*args, confirmed=False):
    return _bundle(*args, verify=True, confirmed=confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--packet', type=Path, required=True)
        p.add_argument('--packet-sha256', required=True)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--bundle', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.packet, a.packet_sha256, a.index, a.index_sha256)
    try:
        if a.command == 'preview':
            result = preview(*common, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*common, a.bundle, a.bundle_sha256, confirmed=True)
        print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory history refused; inspect exact retained comparisons and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
