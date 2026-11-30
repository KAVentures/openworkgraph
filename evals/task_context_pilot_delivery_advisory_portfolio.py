"""Operator portfolio for an exact planned advisory population.

Join original action inventory, planned packet custody, verified review
descriptors and optional retained human declaration chains. Missing packets
are explicit declarations, not inferred failures. No external provider is
contacted and no original action or permission is changed.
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
from . import task_context_pilot_delivery_advisory_declaration_chain as chain
from . import task_context_pilot_delivery_advisory_declaration_revision as revision
from . import task_context_pilot_delivery_advisory_packet_plan as planner
from . import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from . import task_context_pilot_delivery_advisory_registration as registration
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-portfolio-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-portfolio.v1'
BUNDLE = 'openworkgraph.delivery-advisory-portfolio-bundle.v1'
PIN = 'advisory_portfolio_bundle_sha256'
FILES = ('portfolio.json', 'portfolio.html', 'portfolio-receipt.json')
MAX_INDEX = 256 * 1024
PACKET_STATES = ('not_exported_declared', 'exported', 'review_registered')
ACTION_STATES = ('outside_plan', 'planned_not_exported', 'packet_exported',
                 'review_pending', 'human_review_declared')
CHAIN_STATES = ('not_applicable', 'not_declared', 'verified_declared_chain')
CHAIN_FIELDS = ('initial_declaration', 'initial_declaration_sha256', 'index',
                'index_sha256', 'bundle', 'bundle_sha256')
require = ab.require


def _counts(values, allowed):
    result = dict.fromkeys(allowed, 0)
    require(all(v in result for v in values), 'Unknown declared state')
    result.update(Counter(values))
    return result


def _read_index(path, pin, plan):
    require(ab.pin(pin), 'Independent portfolio declaration byte digest required')
    raw = batch._private_bytes(path, MAX_INDEX)
    require(collector.sha(raw) == pin, 'Portfolio declaration bytes changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Portfolio declaration must be canonical')
    return raw, _validate_index(value, plan)


def _validate_index(value, plan):
    gate.exact(value, ('format', 'plan_sha256', 'packets'), 'portfolio declaration')
    require(value['format'] == INDEX and value['plan_sha256'] == plan[planner.PIN],
            'Portfolio declaration refers to another plan')
    rows = value['packets']
    require(isinstance(rows, list) and len(rows) == plan['packet_count'],
            'Every planned packet requires one explicit declaration')
    dirs, descriptors, chain_bundles = set(), set(), set()
    for i, row in enumerate(rows, 1):
        gate.exact(row, ('packet_number', 'state', 'packet_dir', 'review_descriptor',
                         'review_descriptor_sha256', 'revision_chain'), 'portfolio packet')
        require(type(row['packet_number']) is int and row['packet_number'] == i
                and row['state'] in PACKET_STATES, 'Original planned packet order differs')
        state = row['state']
        if state == PACKET_STATES[0]:
            require(all(row[k] is None for k in ('packet_dir', 'review_descriptor',
                        'review_descriptor_sha256', 'revision_chain')),
                    'Unexported packet cannot carry retained review artifacts')
            continue
        directory = comparison._path(row['packet_dir'])
        require(directory not in dirs, 'Distinct packet custody directories required')
        dirs.add(directory)
        if state == PACKET_STATES[1]:
            require(all(row[k] is None for k in ('review_descriptor',
                        'review_descriptor_sha256', 'revision_chain')),
                    'Exported-only packet cannot carry a registered review')
            continue
        descriptor = comparison._path(row['review_descriptor'])
        require(descriptor not in descriptors and ab.pin(row['review_descriptor_sha256']),
                'Distinct independently pinned review descriptor required')
        descriptors.add(descriptor)
        declared_chain = row['revision_chain']
        if declared_chain is not None:
            gate.exact(declared_chain, CHAIN_FIELDS, 'declared retained revision chain')
            initial, index, bundle = [comparison._path(declared_chain[k])
                                      for k in CHAIN_FIELDS[::2]]
            require(len({initial, index, bundle}) == 3 and bundle not in chain_bundles
                    and all(ab.pin(declared_chain[k]) for k in CHAIN_FIELDS[1::2]),
                    'Distinct independently pinned revision chain required')
            chain_bundles.add(bundle)
    return rows


def declaration(plan):
    """Provide an explicitly unexported declaration, never an inferred status."""
    require(isinstance(plan, dict) and plan['format'] == planner.PLAN
            and ab.pin(plan[planner.PIN])
            and ab.digest({k: v for k, v in plan.items() if k != planner.PIN}) == plan[planner.PIN]
            and type(plan['packet_count']) is int and 1 <= plan['packet_count'] <= reconciliation.MAX_PACKETS
            and len(plan['packets']) == plan['packet_count'],
            'Expected exact independently verified packet plan')
    return {'format': INDEX, 'plan_sha256': plan[planner.PIN],
            'packets': [{'packet_number': i, 'state': PACKET_STATES[0], 'packet_dir': None,
                         'review_descriptor': None, 'review_descriptor_sha256': None,
                         'revision_chain': None} for i in range(1, plan['packet_count'] + 1)]}


def _chain(row, custody, review_row, observations, target):
    declared = row['revision_chain']
    if declared is None:
        return None, []
    packet = comparison._path(row['packet_dir']) / advisory.FILES[0]
    base_args = (packet, custody['packet_sha256'],
                 comparison._path(review_row['history_index']), review_row['history_index_sha256'],
                 comparison._path(review_row['history_bundle']), review_row['history_bundle_sha256'],
                 comparison._path(review_row['human_template']), review_row['human_template_sha256'],
                 comparison._path(declared['initial_declaration']), declared['initial_declaration_sha256'])
    index = comparison._path(declared['index'])
    bundle = ws.private_dir(comparison._path(declared['bundle']))
    raw, receipt = chain._values(base_args, index, declared['index_sha256'], target=bundle)
    require(receipt[chain.PIN] == declared['bundle_sha256']
            and receipt['current_declaration_bytes_sha256'] == review_row['human_declaration_sha256'],
            'Declared revision chain must end at the exact registered current declaration')
    ws.exact_names(bundle, chain.FILES)
    require(all(batch._private_bytes(bundle / name, ws.MAX_JSON) == value
                for name, value in zip(chain.FILES, raw)), 'Retained revision chain bytes differ')
    report = collector.decode(raw[0])
    _, rows = chain._index(index, declared['index_sha256'], base_args[7], base_args[9])
    latest = comparison._path(rows[-1]['bundle_path']) / revision.FILES[0]
    require(batch._private_bytes(latest, ws.MAX_JSON)
            == batch._private_bytes(review_row['human_declaration'], ws.MAX_JSON),
            'Current declaration bytes differ from retained chain tip')
    require(len(report['items']) == len(observations)
            and report['execution_authorized'] is False
            and report['resolved_original_action_count'] == 0,
            'Retained chain item population differs')
    for item, observed in zip(report['items'], observations):
        require(item['item'] == observed['packet_item']
                and item['current_state'] == observed['human_review']['state']
                and item['original_action_resolved'] is False,
                'Retained revision chain current state differs from review')
    # Include every original note and revision input in the protected set.
    walked = chain._walk(base_args, rows, target)
    protected = [index, bundle, *walked[-1]]
    if target is not None:
        output.disjoint_outputs([target], protected)
    return report, protected


def _packet(original, source_pin, header, partition, row, target):
    ordinals, payloads, custody = partition
    require(header['original_ordinals'] == ordinals
            and header['custody_sha256'] == custody[advisory.PIN]
            and header['packet_sha256'] == custody['packet_sha256'],
            'Planned packet correspondence differs')
    result = {'packet_number': row['packet_number'], 'state': row['state'],
              'item_count': len(ordinals), 'packet_sha256': header['packet_sha256'],
              'custody_sha256': header['custody_sha256'],
              'chain_state': CHAIN_STATES[0], 'declared_review_count': 0,
              'retained_withdrawal_count': None, 'retained_date_reversal_count': None,
              'retained_disposition_change_count': None}
    if row['state'] == PACKET_STATES[0]:
        return result, [], [], []
    directory = ws.private_dir(comparison._path(row['packet_dir']))
    advisory._saved(directory, payloads)
    protected = [directory]
    if row['state'] == PACKET_STATES[1]:
        return result, [], [], protected
    descriptor_path = comparison._path(row['review_descriptor'])
    descriptor = registration.read_descriptor(descriptor_path, row['review_descriptor_sha256'], source_pin)
    review_row = descriptor['packet_review']
    require(review_row['ordinals'] == ordinals
            and review_row['custody_sha256'] == custody[advisory.PIN]
            and comparison._path(review_row['packet_dir']) == directory
            and descriptor['packet_sha256'] == custody['packet_sha256'],
            'Registered review does not belong to this exact planned packet')
    observations, inputs = reconciliation._review_packet(original, source_pin, review_row, target)
    output.disjoint_outputs([descriptor_path], inputs)
    protected.extend([descriptor_path, *inputs])
    result['declared_review_count'] = sum(o['human_review']['state'] != 'pending' for o in observations)
    history, chain_inputs = _chain(row, custody, review_row, observations, target)
    protected.extend(chain_inputs)
    if history is None:
        result['chain_state'] = CHAIN_STATES[1]
        return result, observations, [], protected
    result.update(chain_state=CHAIN_STATES[2],
                  retained_withdrawal_count=history['retained_withdrawal_count'],
                  retained_date_reversal_count=history['retained_date_reversal_count'],
                  retained_disposition_change_count=history['retained_disposition_change_count'])
    retained = [{
        'original_ordinal': mapping['original_ordinal'], 'packet_item': item['item'],
        'prior_review_no_longer_current': item['prior_review_no_longer_current'],
        'retained_declared_disposition_change': item['retained_declared_disposition_change'],
        'retained_withdrawal_count': item['retained_withdrawal_count'],
        'retained_date_reversal_count': item['retained_date_reversal_count'],
    } for mapping, item in zip(custody['mapping'], history['items'])]
    return result, observations, retained, protected


def _project(original, plan, index_pin, packets, observations, retained):
    planned = {ordinal: packet for header, packet in zip(plan['packets'], packets)
               for ordinal in header['original_ordinals']}
    observed = {o['original_ordinal']: o for o in observations}
    chains = {r['original_ordinal']: r for r in retained}
    require(len(planned) == plan['selected']['action_count']
            and len(observed) == len(observations) and len(chains) == len(retained)
            and set(chains).issubset(observed) and set(observed).issubset(planned),
            'Portfolio original action population differs')
    rows = []
    for original_row in original['actions']:
        ordinal = original_row['ordinal']
        packet = planned.get(ordinal)
        obs, historical = observed.get(ordinal), chains.get(ordinal)
        if packet is None:
            state = ACTION_STATES[0]
        elif packet['state'] == PACKET_STATES[0]:
            state = ACTION_STATES[1]
        elif packet['state'] == PACKET_STATES[1]:
            state = ACTION_STATES[2]
        else:
            require(obs is not None, 'Registered packet must account for every selected item')
            state = ACTION_STATES[3] if obs['human_review']['state'] == 'pending' else ACTION_STATES[4]
        require((obs is not None) == (state in ACTION_STATES[3:]),
                'Unexpected review for unregistered action')
        chain_state = packet['chain_state'] if packet else CHAIN_STATES[0]
        require((historical is not None) == (chain_state == CHAIN_STATES[2]),
                'Verified chain must account for every selected item')
        rows.append({
            'ordinal': ordinal, 'source': original_row['source'],
            'action_type': original_row['original_action']['action'],
            'continuity_state': original_row['continuity_state'],
            'retained_original_failure_present': original_row['retained_original_failure_present'],
            'retained_adverse_feedback_present': original_row['retained_adverse_feedback_present'],
            'original_review_steps': original_row['continuity_review_actions'],
            'packet_number': packet['packet_number'] if packet else None,
            'state': state, 'chain_state': chain_state,
            'human_review_state': obs['human_review']['state'] if obs else None,
            'selected_step': obs['human_review']['selected_step'] if obs else None,
            'retained_advisory_concerns': obs['retained_concerns'] if obs else [],
            'prior_review_no_longer_current': historical['prior_review_no_longer_current'] if historical else None,
            'retained_declared_disposition_change': historical['retained_declared_disposition_change'] if historical else None,
            'retained_withdrawal_count': historical['retained_withdrawal_count'] if historical else None,
            'retained_date_reversal_count': historical['retained_date_reversal_count'] if historical else None,
            'original_action_resolved': False, 'execution_authorized': False,
        })
    counts = _counts([r['state'] for r in rows], ACTION_STATES)
    require(counts[ACTION_STATES[0]] == plan['omitted']['action_count']
            and sum(counts.values()) == len(original['actions'])
            and counts[ACTION_STATES[4]] == sum(p['declared_review_count'] for p in packets)
            and sum(p['item_count'] for p in packets) == len(planned),
            'Portfolio declared coverage totals differ')
    for packet in packets:
        own = [r for r in rows if r['packet_number'] == packet['packet_number']]
        require(len(own) == packet['item_count'], 'Packet action count differs')
    return queue._digest({
        'format': FORMAT, 'packet_plan_sha256': plan[planner.PIN],
        'registered_continuity_bundle_sha256': plan['registered_continuity_bundle_sha256'],
        'index_bytes_sha256': index_pin, 'original_action_count': len(rows),
        'packet_count': len(packets), 'action_state_counts': counts,
        'packet_state_counts': _counts([p['state'] for p in packets], PACKET_STATES),
        'packet_chain_state_counts': _counts([p['chain_state'] for p in packets], CHAIN_STATES),
        'original_failure_without_current_review_count': sum(r['retained_original_failure_present']
                    and r['state'] != ACTION_STATES[4] for r in rows),
        'verified_chain_action_count': len(chains),
        'retained_withdrawal_count_in_declared_chains': sum(r['retained_withdrawal_count'] for r in retained),
        'prior_review_no_longer_current_count_in_declared_chains': sum(
            r['prior_review_no_longer_current'] for r in retained),
        'packets': packets, 'actions': rows, 'historical_completeness_verified': False,
        'external_distribution_authorized': False, 'semantic_advice_verified': False,
        'execution_authorized': False, 'resolved_original_action_count': 0,
        'interpretation': 'Absent chain information is unknown, not zero. Declared packet status '
                          'does not establish provider delivery. No original action is resolved.',
    }, 'advisory_portfolio_sha256')


def _html(report):
    """Offline ordinal-only operator view. All original actions remain visible."""
    def label(value):
        return escape(value.replace('_', ' ')) if value is not None else 'Not declared'
    def table(headers, rows):
        return ('<div class="scroll"><table><thead><tr>'
                + ''.join('<th scope="col">' + escape(h) + '</th>' for h in headers)
                + '</tr></thead><tbody>'
                + ''.join('<tr>' + ''.join('<td>' + c + '</td>' for c in r) + '</tr>' for r in rows)
                + '</tbody></table></div>')
    packet_rows = [(str(p['packet_number']), label(p['state']), str(p['item_count']),
                    str(p['declared_review_count']), label(p['chain_state']))
                   for p in report['packets']]
    action_rows = [(str(r['ordinal']), label(r['action_type']), label(r['state']),
                    str(r['packet_number']) if r['packet_number'] else 'Outside plan',
                    'Yes' if r['retained_original_failure_present'] else 'No',
                    label(r['human_review_state']), label(r['chain_state']),
                    str(r['retained_withdrawal_count']) if r['retained_withdrawal_count'] is not None else 'Unknown')
                   for r in report['actions']]
    counts = ''.join('<li>' + label(k) + ': ' + str(v) + '</li>'
                     for k, v in report['action_state_counts'].items())
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>Private advisory portfolio</title><style>'
            'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
            'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
            'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
            '</style></head><body><main><h1>Private advisory portfolio</h1>'
            '<p>Declared progress only. Unknown history is not zero. Review is not approval.</p>'
            '<h2>Original action coverage</h2><ul>' + counts + '</ul><h2>Planned packets</h2>'
            + table(('Packet', 'Declared state', 'Items', 'Declared reviews', 'Revision chain'), packet_rows)
            + '<h2>All original actions</h2>'
            + table(('Ordinal', 'Review type', 'State', 'Packet', 'Original failure',
                     'Human review', 'Revision chain', 'Retained withdrawals'), action_rows)
            + '<p>No original action resolved. Private categories are not anonymous.</p></main></body></html>\n').encode()


def _values(args, index, index_pin, target=None):
    original = reconciliation._original(*args[:4], target=target)
    plan, partitions = planner._load_plan(*args, target=target)
    raw, rows = _read_index(index, index_pin, plan)
    protected = [args[2], args[4], index]
    packets, observations, retained = [], [], []
    for header, partition, row in zip(plan['packets'], partitions, rows):
        packet, selected, historical, inputs = _packet(original, args[3], header, partition, row, target)
        output.disjoint_outputs([index, args[4]], inputs)
        packets.append(packet)
        observations.extend(selected)
        retained.extend(historical)
        protected.extend(inputs)
    if target is not None:
        output.disjoint_outputs([target], protected)
    report = _project(original, plan, index_pin, packets, observations, retained)
    json_raw, html = ws.json_bytes(report), _html(report)
    require(len(html) <= ws.MAX_JSON, 'Portfolio HTML exceeds private byte budget')
    receipt = queue._digest({
        'format': BUNDLE, 'packet_plan_sha256': plan[planner.PIN],
        'index_bytes_sha256': index_pin, 'advisory_portfolio_sha256': report['advisory_portfolio_sha256'],
        'files': {FILES[0]: collector.sha(json_raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(_read_index(index, index_pin, plan)[0] == raw
            and planner._load_plan(*args, target=target)[0] == plan
            and reconciliation._original(*args[:4], target=target) == original,
            'Original portfolio inputs changed during inspection')
    for header, partition, row, expected in zip(plan['packets'], partitions, rows, packets):
        require(_packet(original, args[3], header, partition, row, target)[0] == expected,
                'Retained packet progress changed during inspection')
    return (json_raw, html, ws.json_bytes(receipt)), receipt


def prepare_index(*args, confirmed=False):
    require(confirmed is True, 'Explicit private portfolio preparation required')
    target = Path(args[-1])
    plan, _ = planner._load_plan(*args[:-1], target=target)
    value = declaration(plan)
    raw = ws.json_bytes(value)
    registration._save(target, raw, [args[2], args[4]], MAX_INDEX)
    return collector.sha(raw)


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private portfolio review required')
    return _values(args[:-2], args[-2], args[-1])[1]


def _bundle(args, target, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent portfolio preview digest required')
    target = Path(target)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(), 'Use a new exclusive portfolio directory')
    values, receipt = _values(args[:-2], args[-2], args[-1], target)
    require(receipt[PIN] == expected, 'Original portfolio preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved portfolio differs from recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('prepare-index', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'prepare-index':
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--index', type=Path, required=True)
            p.add_argument('--index-sha256', required=True)
            if name != 'preview':
                p.add_argument('--bundle', type=Path, required=True)
                p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256, a.plan, a.plan_sha256)
    try:
        if a.command == 'prepare-index':
            pin = prepare_index(*common, a.output, confirmed=True)
        else:
            args = (*common, a.index, a.index_sha256)
            if a.command == 'preview':
                result = preview(*args, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*args, a.bundle, a.bundle_sha256, confirmed=True)
            pin = result[PIN]
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory portfolio refused; inspect exact plan, declared custody and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
