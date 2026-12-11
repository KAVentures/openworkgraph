"""Private comparison of declared external AI advisory returns for one packet.

Only exact structural differences and missingness are computed. Agreement
does not establish truth, independence, authorization, or review completion.
"""
import argparse
from collections import Counter
from html import escape
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-comparison-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-comparison.v1'
BUNDLE = 'openworkgraph.delivery-advisory-comparison-bundle.v1'
PIN = 'advisory_comparison_bundle_sha256'
FILES = ('comparison.json', 'comparison.html', 'comparison-receipt.json')
STATES = ('not_received', 'declared_failed', 'returned')
DISPOSITIONS = ('no_returned_advice', 'single_return_only', 'returned_advice_disagrees',
                'returned_advice_agrees_incomplete_population', 'all_declared_returns_agree')
MAX_MEMBERS = 8
MAX_INDEX = 128 * 1024
require = ab.require


def _member_id(value):
    return ws.safe_case_id(value) and len(value) <= 64


def _path(value):
    require(isinstance(value, str) and 0 < len(value) <= 4096,
            'Explicit canonical local response path required')
    p = Path(value)
    require(p.is_absolute() and str(p.resolve()) == value,
            'Use a canonical absolute response path')
    return p


def _validate_index(index, packet_pin):
    gate.exact(index, ('format', 'packet_sha256', 'members'), 'advisory comparison index')
    require(index['format'] == INDEX and ab.pin(packet_pin)
            and index['packet_sha256'] == packet_pin, 'Original comparison packet differs')
    members = index['members']
    require(isinstance(members, list) and 2 <= len(members) <= MAX_MEMBERS,
            'Declare two to eight planned members, including missing members')
    ids, paths = set(), set()
    for member in members:
        gate.exact(member, ('member_id', 'state', 'response_path', 'response_bytes_sha256'),
                   'declared comparison member')
        mid, state = member['member_id'], member['state']
        require(_member_id(mid) and mid.casefold() not in ids and state in STATES,
                'Invalid or duplicate declared member')
        ids.add(mid.casefold())
        if state == 'returned':
            p = _path(member['response_path'])
            require(p not in paths and ab.pin(member['response_bytes_sha256']),
                    'Returned members require distinct paths and independent exact response pins')
            paths.add(p)
        else:
            require(member['response_path'] is None and member['response_bytes_sha256'] is None,
                    'Missing or failed members may not contain synthetic response evidence')
    return members


def _load_index(path, pin, packet_pin):
    require(ab.pin(pin), 'Independent exact comparison index digest required')
    raw = batch._private_bytes(path, MAX_INDEX)
    require(collector.sha(raw) == pin, 'Original comparison index bytes changed')
    index = collector.decode(raw)
    require(ws.json_bytes(index) == raw, 'Comparison index must be canonical')
    return raw, _validate_index(index, packet_pin)


def template(packet_path, packet_pin, member_ids, target, *, confirmed=False):
    require(confirmed is True and isinstance(member_ids, list),
            'Explicit planned comparison members required')
    exchange.read_packet(packet_path, packet_pin)
    index = {'format': INDEX, 'packet_sha256': packet_pin,
             'members': [{'member_id': mid, 'state': 'not_received',
                          'response_path': None, 'response_bytes_sha256': None}
                         for mid in member_ids]}
    _validate_index(index, packet_pin)
    target = Path(target)
    output.disjoint_outputs([target], [packet_path])
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive comparison declaration')
    raw = ws.json_bytes(index)
    require(len(raw) <= MAX_INDEX, 'Comparison index exceeds budget')
    collector.save(target, raw)
    require(batch._private_bytes(target, MAX_INDEX) == raw, 'Saved declaration differs')
    return collector.sha(raw)


def _members(packet, packet_pin, declarations):
    inventory, returns = [], {}
    for member in declarations:
        mid, state = member['member_id'], member['state']
        header = {'member_id': mid, 'state': state, 'canonical_response_sha256': None,
                  'response_bytes_sha256': member['response_bytes_sha256']}
        if state == 'returned':
            path = _path(member['response_path'])
            raw = batch._private_bytes(path, advisory.MAX_RETURN)
            require(collector.sha(raw) == member['response_bytes_sha256'],
                    'Original declared response bytes changed')
            response = collector.decode(raw)
            pin = ab.digest(response)
            returns[mid] = advisory.validate_response(packet, packet_pin, response, pin)
            header['canonical_response_sha256'] = pin
        inventory.append(header)
    return inventory, returns


def _item(item, inventory, returns):
    members, suggestions, orders = [], Counter(), []
    for member in inventory:
        mid = member['member_id']
        result = returns[mid][item['item']] if mid in returns else None
        members.append({'member_id': mid, 'declared_state': member['state'],
                        'untrusted_advice': result})
        if result is not None:
            suggestions[(result['state'], result['suggested_step'])] += 1
            orders.append(result['review_order'])
    count = len(orders)
    if count == 0:
        state = DISPOSITIONS[0]
    elif count == 1:
        state = DISPOSITIONS[1]
    elif len(suggestions) > 1:
        state = DISPOSITIONS[2]
    elif count < len(inventory):
        state = DISPOSITIONS[3]
    else:
        state = DISPOSITIONS[4]
    # Stable categorical order, not a recommendation or provider ranking.
    keys = [('insufficient_context', None)] + [
        ('suggest_review_step', s) for s in item['allowed_review_steps']]
    return {
        'item': item['item'], 'source': item['source'], 'action_type': item['action_type'],
        'continuity_state': item['continuity_state'], 'flags': dict(item['flags']),
        'allowed_review_steps': list(item['allowed_review_steps']),
        'comparison_state': state, 'returned_count': count,
        'declared_count': len(inventory), 'missing_or_failed_count': len(inventory) - count,
        'categorical_advice_counts': [
            {'state': key[0], 'suggested_step': key[1], 'count': suggestions[key]}
            for key in keys],
        'declared_review_order_range': [min(orders), max(orders)] if orders else None,
        'members': members, 'original_action_resolved': False, 'execution_authorized': False,
    }


def _project(packet, packet_pin, index_pin, inventory, returns):
    rows = [_item(item, inventory, returns) for item in packet['items']]
    counts = dict.fromkeys(DISPOSITIONS, 0)
    counts.update(Counter(row['comparison_state'] for row in rows))
    states = dict.fromkeys(STATES, 0)
    states.update(Counter(member['state'] for member in inventory))
    require(sum(counts.values()) == len(rows) and sum(states.values()) == len(inventory),
            'Original declared populations do not reconcile')
    return queue._digest({
        'format': FORMAT, 'packet_sha256': packet_pin, 'index_bytes_sha256': index_pin,
        'members': inventory, 'declared_member_count': len(inventory),
        'member_state_counts': states, 'selected_item_count': len(rows),
        'comparison_state_counts': counts, 'items': rows,
        'all_declared_members_returned': states['returned'] == len(inventory),
        'semantic_advice_verified': False, 'independent_provider_identity_verified': False,
        'representative_selection_verified': False, 'source_provenance_verified': False,
        'original_decisions_overridden': False, 'resolved_original_action_count': 0,
        'execution_authorized': False,
        'interpretation': 'Categorical agreement is not truth or consensus evidence. Missing '
                          'and failed declarations remain in the population. No provider '
                          'ranking, assignment, approval, or gate closure is implied.',
    }, 'advisory_comparison_sha256')


def _html(report):
    """Minimized offline view; never render free-form model rationale or local paths."""
    def table(headers, rows):
        def cells(tag, values):
            return ''.join('<' + tag + '>' + escape(str(v)) + '</' + tag + '>' for v in values)
        return ('<table><thead><tr>' + cells('th', headers) + '</tr></thead><tbody>'
                + ''.join('<tr>' + cells('td', r) + '</tr>' for r in rows) + '</tbody></table>')
    def label(value):
        return value.replace('_', ' ')
    summary = table(('Declared member state', 'Count'),
                    [(label(k), v) for k, v in report['member_state_counts'].items()])
    counts = table(('Comparison state', 'Selected actions'),
                   [(label(k), v) for k, v in report['comparison_state_counts'].items()])
    details = []
    for row in report['items']:
        advice = '; '.join(
            label(c['suggested_step'] or c['state']) + ': ' + str(c['count'])
            for c in row['categorical_advice_counts'] if c['count'])
        rank = row['declared_review_order_range']
        details.append((row['item'], label(row['action_type']), label(row['comparison_state']),
                        row['returned_count'], row['missing_or_failed_count'], advice or 'None',
                        '–' if rank is None else str(rank[0]) + '–' + str(rank[1])))
    html = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
        '<title>Private advisory comparison</title><style>'
        'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
        'table{border-collapse:collapse;width:100%;margin-bottom:1.2rem}'
        'td,th{text-align:left;padding:.45rem;border-bottom:1px solid #c5cdd3;vertical-align:top}'
        'th{background:#edf1f4}.scroll{overflow-x:auto}</style></head><body><main>'
        '<h1>Private advisory comparison</h1><p>These are selected categorical advisory returns, '
        'not findings or approval. Agreement is not truth. No original action is closed.</p>'
        '<h2>Declared response coverage</h2>' + summary + '<h2>Selected action comparisons</h2>'
        + counts + '<div class="scroll">' + table(
            ('Item', 'Review type', 'Comparison', 'Returned', 'Missing/failed',
             'Categorical advice counts', 'Declared order range'), details)
        + '</div><p>Private counts and categories are not anonymous. '
        'Do not distribute without separate authorization.</p></main></body></html>\n'
    ).encode()
    require(len(html) <= ws.MAX_JSON, 'Comparison HTML exceeds budget')
    return html


def _values(packet_path, packet_pin, index_path, index_pin, destination=None):
    raw, packet = exchange.read_packet(packet_path, packet_pin)
    index_raw, declarations = _load_index(index_path, index_pin, packet_pin)
    paths = [packet_path, index_path, *(_path(m['response_path']) for m in declarations
                                       if m['state'] == 'returned')]
    require(len({Path(p).resolve() for p in paths}) == len(paths), 'Original input paths overlap')
    if destination is not None:
        output.disjoint_outputs([destination], paths)
    inventory, returns = _members(packet, packet_pin, declarations)
    values, receipt = _render_values(packet, packet_pin, index_pin, inventory, returns)
    require(exchange.read_packet(packet_path, packet_pin)[0] == raw
            and _load_index(index_path, index_pin, packet_pin)[0] == index_raw
            and _members(packet, packet_pin, declarations) == (inventory, returns),
            'Original comparison inputs changed while reviewing')
    return values, receipt


def _render_values(packet, packet_pin, index_pin, inventory, returns):
    report = _project(packet, packet_pin, index_pin, inventory, returns)
    json_raw, html = ws.json_bytes(report), _html(report)
    receipt = queue._digest({
        'format': BUNDLE, 'packet_sha256': packet_pin, 'index_bytes_sha256': index_pin,
        'advisory_comparison_sha256': report['advisory_comparison_sha256'],
        'files': {FILES[0]: collector.sha(json_raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    return (json_raw, html, ws.json_bytes(receipt)), receipt


def preview(packet_path, packet_pin, index_path, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private comparison required')
    return _values(packet_path, packet_pin, index_path, index_pin)[1]


def _bundle(packet_path, packet_pin, index_path, index_pin, target, expected,
            *, verify=False, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Explicit operation and independent preview pin required')
    target = Path(target)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(),
                'Use a new exclusive comparison directory')
    values, receipt = _values(packet_path, packet_pin, index_path, index_pin, target)
    require(receipt[PIN] == expected, 'Original comparison preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved comparison differs from recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(*args, confirmed=confirmed)


def verify(*args, confirmed=False):
    return _bundle(*args, verify=True, confirmed=confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'index-digest', 'preview', 'export', 'verify'):
        p = commands.add_parser(name)
        p.add_argument('--packet', type=Path, required=True)
        p.add_argument('--packet-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'template':
            p.add_argument('--member', action='append', required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--index', type=Path, required=True)
            if name != 'index-digest':
                p.add_argument('--index-sha256', required=True)
            if name in ('export', 'verify'):
                p.add_argument('--bundle', type=Path, required=True)
                p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.packet, a.packet_sha256)
    try:
        if a.command == 'template':
            pin = template(*common, a.member, a.output, confirmed=True)
        elif a.command == 'index-digest':
            exchange.read_packet(*common)
            raw = batch._private_bytes(a.index, MAX_INDEX)
            pin = collector.sha(raw)
            _load_index(a.index, pin, a.packet_sha256)
        elif a.command == 'preview':
            pin = preview(*common, a.index, a.index_sha256, confirmed=True)[PIN]
        else:
            op = export if a.command == 'export' else verify
            pin = op(*common, a.index, a.index_sha256, a.bundle, a.bundle_sha256,
                     confirmed=True)[PIN]
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory comparison refused; inspect original packet and declared response pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
