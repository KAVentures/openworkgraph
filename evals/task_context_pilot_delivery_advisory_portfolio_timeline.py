"""Verify the explicitly retained sequence of immutable portfolio progress updates.

Every transition is reproduced from its exact original base, patch and
retained review artifacts. This is declared history, not a trusted timeline,
provider delivery receipt, semantic judgment or authority to execute.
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
from . import task_context_pilot_delivery_advisory_packet_plan as planner
from . import task_context_pilot_delivery_advisory_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_portfolio_progress as progress
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-portfolio-timeline-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-portfolio-timeline.v1'
BUNDLE = 'openworkgraph.delivery-advisory-portfolio-timeline-bundle.v1'
PIN = 'advisory_portfolio_timeline_bundle_sha256'
REPORT_PIN = 'advisory_portfolio_timeline_sha256'
FILES = ('timeline.json', 'timeline.html', 'timeline-receipt.json')
MAX_INDEX = 256 * 1024
MAX_UPDATES = 12
STABLE_ACTION_FIELDS = ('ordinal', 'source', 'action_type', 'continuity_state',
                        'retained_original_failure_present', 'retained_adverse_feedback_present',
                        'original_review_steps', 'packet_number')
CHANGE_FIELDS = ('state', 'chain_state', 'human_review_state', 'selected_step',
                 'retained_advisory_concerns', 'prior_review_no_longer_current',
                 'retained_declared_disposition_change', 'retained_withdrawal_count',
                 'retained_date_reversal_count')
require = ab.require


def _index(path, pin, plan_pin, initial_pin):
    require(all(ab.pin(p) for p in (pin, plan_pin, initial_pin)),
            'Independent timeline index, plan and initial index pins required')
    raw = batch._private_bytes(path, MAX_INDEX)
    require(collector.sha(raw) == pin, 'Timeline declaration bytes changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Timeline declaration must be canonical')
    gate.exact(value, ('format', 'plan_sha256', 'initial_index_bytes_sha256', 'updates'),
               'portfolio timeline declaration')
    require(value['format'] == INDEX and value['plan_sha256'] == plan_pin
            and value['initial_index_bytes_sha256'] == initial_pin,
            'Timeline refers to another original plan or initial index')
    updates = value['updates']
    require(isinstance(updates, list) and 1 <= len(updates) <= MAX_UPDATES,
            'Explicitly declare one to twelve retained portfolio updates')
    ids, patches, bundles, pins = set(), set(), set(), set()
    for row in updates:
        gate.exact(row, ('update_id', 'patch_path', 'patch_bytes_sha256',
                         'bundle_path', 'bundle_sha256'), 'retained portfolio update')
        uid = row['update_id']
        require(comparison._member_id(uid) and uid.casefold() not in ids,
                'Invalid or duplicate timeline update identifier')
        patch, bundle = comparison._path(row['patch_path']), comparison._path(row['bundle_path'])
        require(patch not in patches and bundle not in bundles
                and all(ab.pin(row[k]) for k in ('patch_bytes_sha256', 'bundle_sha256'))
                and row['bundle_sha256'] not in pins,
                'Distinct retained progress patch and bundle custody required')
        ids.add(uid.casefold())
        patches.add(patch)
        bundles.add(bundle)
        pins.add(row['bundle_sha256'])
    require(len(patches | bundles) == len(patches) + len(bundles),
            'Timeline patch and bundle paths overlap')
    output.disjoint_outputs(list(patches), list(bundles))
    for bundle in bundles:
        output.disjoint_outputs([bundle], bundles - {bundle})
    return raw, updates


def _snapshot(base, index_pin):
    report = base[5]
    require(report['format'] == portfolio.FORMAT
            and report['index_bytes_sha256'] == index_pin
            and report['execution_authorized'] is False
            and report['resolved_original_action_count'] == 0,
            'Expected an unresolved original portfolio snapshot')
    return report


def _step(args, base_index, base_pin, row, target):
    patch, bundle = comparison._path(row['patch_path']), comparison._path(row['bundle_path'])
    ws.private_dir(bundle)
    values, receipt = progress._values(args, base_index, base_pin, patch,
                                       row['patch_bytes_sha256'], target=target)
    require(receipt[progress.PIN] == row['bundle_sha256']
            and receipt['base_index_bytes_sha256'] == base_pin
            and receipt['execution_authorized'] is False
            and receipt['resolved_original_action_count'] == 0,
            'Retained progress receipt does not match exact original base')
    ws.exact_names(bundle, progress.FILES)
    require(all(batch._private_bytes(bundle / name, ws.MAX_JSON) == raw
                for name, raw in zip(progress.FILES, values)), 'Retained progress bytes differ')
    current_index = bundle / progress.FILES[0]
    current_pin = receipt['revised_index_bytes_sha256']
    require(collector.sha(values[0]) == current_pin, 'Revised index byte digest differs')
    current = progress._base(args, current_index, current_pin, target)
    report = _snapshot(current, current_pin)
    require(report['advisory_portfolio_sha256'] == receipt['current_portfolio_sha256']
            and report['action_state_counts'] == receipt['current_action_state_counts'],
            'Revised portfolio does not reproduce retained receipt')
    protected = [patch, bundle, *current[-1]]
    if target is not None:
        output.disjoint_outputs([target], protected)
    return current_index, current_pin, report, receipt, protected


def _walk(args, initial_index, initial_pin, rows, target=None):
    base = progress._base(args, initial_index, initial_pin, target)
    initial = _snapshot(base, initial_pin)
    snapshots, receipts = [initial], []
    protected = [*base[-1]]
    current_index, current_pin = initial_index, initial_pin
    seen_pins = {initial_pin}
    for row in rows:
        path, pin, current, receipt, inputs = _step(args, current_index, current_pin, row, target)
        previous = snapshots[-1]
        require(receipt['previous_portfolio_sha256'] == previous['advisory_portfolio_sha256']
                and receipt['previous_action_state_counts'] == previous['action_state_counts'],
                'Progress transition does not reproduce the preceding portfolio')
        require(pin not in seen_pins, 'Repeated portfolio index cannot establish a new transition')
        seen_pins.add(pin)
        snapshots.append(current)
        receipts.append(receipt)
        protected.extend(inputs)
        current_index, current_pin = path, pin
    return snapshots, receipts, protected


def _changes(before, after):
    require(all(ws.same_json(before[k], after[k]) for k in STABLE_ACTION_FIELDS),
            'Original action or planned custody changed across portfolio snapshots')
    require(before['execution_authorized'] is False and after['execution_authorized'] is False
            and before['original_action_resolved'] is False and after['original_action_resolved'] is False,
            'Portfolio update may not resolve or authorize an original action')
    return [k for k in CHANGE_FIELDS if not ws.same_json(before[k], after[k])]


def _action_history(ordinal, snapshots, receipts, updates):
    rows = [report['actions'][ordinal - 1] for report in snapshots]
    require(all(type(row['ordinal']) is int and row['ordinal'] == ordinal for row in rows),
            'Original action ordinal population differs')
    changes = []
    for i, receipt in enumerate(receipts):
        before, after = rows[i:i + 2]
        fields = _changes(before, after)
        if not fields:
            continue
        require(before['packet_number'] is not None
                and any(t['packet_number'] == before['packet_number'] for t in receipt['transitions']),
                'Unchanged planned packet acquired a different action projection')
        changes.append({
            'update_number': i + 1, 'changed_fields': fields,
            'previous_state': before['state'], 'new_state': after['state'],
            'previous_human_review_state': before['human_review_state'],
            'new_human_review_state': after['human_review_state'],
            'previous_chain_state': before['chain_state'], 'new_chain_state': after['chain_state'],
        })
    current = rows[-1]
    ever_reviewed = any(row['state'] == 'human_review_declared' for row in rows)
    # A verified declared chain can retain a review from before the first
    # portfolio snapshot. Preserve this independent historical observation.
    retained_prior = current['prior_review_no_longer_current']
    return {
        **{k: current[k] for k in STABLE_ACTION_FIELDS},
        'initial_state': rows[0]['state'], 'current_state': current['state'],
        'state_history': [row['state'] for row in rows],
        'current_human_review_state': current['human_review_state'],
        'current_selected_step': current['selected_step'],
        'current_chain_state': current['chain_state'],
        'retained_advisory_concerns': current['retained_advisory_concerns'],
        'ever_reviewed_in_declared_snapshots': ever_reviewed,
        'review_no_longer_current_in_snapshots': ever_reviewed and current['state'] != 'human_review_declared',
        'prior_review_no_longer_current_in_chain': retained_prior,
        'retained_declared_disposition_change': current['retained_declared_disposition_change'],
        'retained_withdrawal_count': current['retained_withdrawal_count'],
        'retained_date_reversal_count': current['retained_date_reversal_count'],
        'changes': changes, 'original_action_resolved': False, 'execution_authorized': False,
    }


def _packet_history(number, snapshots, receipts):
    rows = [report['packets'][number - 1] for report in snapshots]
    first = rows[0]
    require(all(type(row['packet_number']) is int and row['packet_number'] == number
                and all(row[k] == first[k] for k in ('item_count', 'packet_sha256', 'custody_sha256'))
                for row in rows), 'Original planned packet population differs')
    transitions = []
    for i, receipt in enumerate(receipts):
        matches = [t for t in receipt['transitions'] if t['packet_number'] == number]
        require(len(matches) <= 1, 'Duplicate planned packet progress transition')
        before, after = rows[i:i + 2]
        if not matches:
            require(ws.same_json(before, after), 'Undeclared packet change')
            continue
        transition = matches[0]
        require(transition['previous_state'] == before['state']
                and transition['new_state'] == after['state']
                and transition['previous_chain_state'] == before['chain_state']
                and transition['new_chain_state'] == after['chain_state'],
                'Packet transition does not match verified snapshots')
        transitions.append({'update_number': i + 1,
                            'previous_state': before['state'], 'new_state': after['state'],
                            'previous_chain_state': before['chain_state'],
                            'new_chain_state': after['chain_state'],
                            'previous_declared_review_count': before['declared_review_count'],
                            'new_declared_review_count': after['declared_review_count']})
    return {
        'packet_number': number, 'item_count': first['item_count'],
        'initial_state': first['state'], 'current_state': rows[-1]['state'],
        'state_history': [row['state'] for row in rows],
        'current_chain_state': rows[-1]['chain_state'],
        'current_declared_review_count': rows[-1]['declared_review_count'],
        'transitions': transitions,
    }


def _project(snapshots, receipts, rows, index_pin):
    require(len(snapshots) == len(receipts) + 1 == len(rows) + 1,
            'Retained timeline population differs')
    initial, current = snapshots[0], snapshots[-1]
    stable = ('packet_plan_sha256', 'registered_continuity_bundle_sha256',
              'original_action_count', 'packet_count')
    require(all(all(ws.same_json(report[k], initial[k]) for k in stable)
                and len(report['actions']) == initial['original_action_count']
                and len(report['packets']) == initial['packet_count']
                for report in snapshots), 'Portfolio snapshots refer to different original populations')
    actions = [_action_history(i, snapshots, receipts, rows)
               for i in range(1, initial['original_action_count'] + 1)]
    packets = [_packet_history(i, snapshots, receipts)
               for i in range(1, initial['packet_count'] + 1)]
    counts = dict.fromkeys(portfolio.ACTION_STATES, 0)
    counts.update(Counter(row['current_state'] for row in actions))
    require(counts == current['action_state_counts']
            and sum(len(p['transitions']) for p in packets)
            == sum(r['changed_packet_count'] for r in receipts),
            'Retained timeline coverage or transition totals differ')
    return queue._digest({
        'format': FORMAT, 'packet_plan_sha256': initial['packet_plan_sha256'],
        'registered_continuity_bundle_sha256': initial['registered_continuity_bundle_sha256'],
        'timeline_index_bytes_sha256': index_pin,
        'initial_index_bytes_sha256': initial['index_bytes_sha256'],
        'current_index_bytes_sha256': current['index_bytes_sha256'],
        'current_portfolio_sha256': current['advisory_portfolio_sha256'],
        'update_count': len(rows), 'original_action_count': len(actions), 'packet_count': len(packets),
        'initial_action_state_counts': initial['action_state_counts'],
        'current_action_state_counts': current['action_state_counts'],
        'ever_reviewed_in_declared_snapshots_count': sum(r['ever_reviewed_in_declared_snapshots'] for r in actions),
        'review_no_longer_current_in_snapshots_count': sum(r['review_no_longer_current_in_snapshots'] for r in actions),
        'verified_chain_action_count': current['verified_chain_action_count'],
        'retained_withdrawal_count_in_declared_chains': current['retained_withdrawal_count_in_declared_chains'],
        'snapshots': [{
            'snapshot_number': i, 'index_bytes_sha256': report['index_bytes_sha256'],
            'portfolio_sha256': report['advisory_portfolio_sha256'],
            'action_state_counts': report['action_state_counts'],
            'packet_state_counts': report['packet_state_counts'],
            'verified_chain_action_count': report['verified_chain_action_count'],
        } for i, report in enumerate(snapshots)],
        'updates': [{
            'update_number': i, 'update_id': row['update_id'],
            'progress_sha256': receipt[progress.PIN],
            'base_index_bytes_sha256': receipt['base_index_bytes_sha256'],
            'revised_index_bytes_sha256': receipt['revised_index_bytes_sha256'],
            'changed_packet_count': receipt['changed_packet_count'],
        } for i, (row, receipt) in enumerate(zip(rows, receipts), 1)],
        'packets': packets, 'actions': actions,
        'historical_completeness_verified': False, 'trusted_chronology_verified': False,
        'semantic_advice_verified': False, 'external_distribution_authorized': False,
        'resolved_original_action_count': 0, 'execution_authorized': False,
    }, REPORT_PIN)


def _html(report):
    def label(value):
        return escape(value.replace('_', ' ')) if value is not None else 'Unknown'
    def table(headers, rows):
        def cells(tag, items):
            return ''.join('<' + tag + '>' + escape(str(item)) + '</' + tag + '>' for item in items)
        return ('<div class="scroll"><table><thead><tr>' + cells('th', headers)
                + '</tr></thead><tbody>'
                + ''.join('<tr>' + cells('td', r) + '</tr>' for r in rows) + '</tbody></table></div>')
    snapshots = table(('Snapshot', *[label(s) for s in portfolio.ACTION_STATES]),
                      [(s['snapshot_number'], *[s['action_state_counts'][k] for k in portfolio.ACTION_STATES])
                       for s in report['snapshots']])
    actions = table(('Original ordinal', 'Initial state', 'Current state', 'Changed snapshots',
                     'Prior review no longer current', 'Retained withdrawals'),
                    [(r['ordinal'], label(r['initial_state']), label(r['current_state']), len(r['changes']),
                      'Yes' if r['review_no_longer_current_in_snapshots'] else 'No',
                      r['retained_withdrawal_count'] if r['retained_withdrawal_count'] is not None else 'Unknown')
                     for r in report['actions']])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>Private portfolio timeline</title><style>'
            'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
            'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
            'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
            '</style></head><body><main><h1>Private portfolio timeline</h1>'
            '<p>Explicitly retained snapshots, not trusted chronology or proof of historical completeness. '
            'Unknown revision history is not zero. No original action is resolved.</p>'
            '<h2>Snapshot coverage</h2>' + snapshots + '<h2>Original actions</h2>' + actions
            + '</main></body></html>\n').encode()


def _values(args, initial_index, initial_pin, index, index_pin, target=None):
    raw, rows = _index(index, index_pin, args[5], initial_pin)
    snapshots, receipts, protected = _walk(args, initial_index, initial_pin, rows, target)
    output.disjoint_outputs([index], protected)
    if target is not None:
        output.disjoint_outputs([target], [index, *protected])
    report = _project(snapshots, receipts, rows, index_pin)
    json_raw, html = ws.json_bytes(report), _html(report)
    require(len(html) <= ws.MAX_JSON, 'Timeline HTML exceeds private byte budget')
    receipt = queue._digest({
        'format': BUNDLE, 'packet_plan_sha256': args[5], 'timeline_index_bytes_sha256': index_pin,
        'initial_index_bytes_sha256': initial_pin,
        'current_index_bytes_sha256': report['current_index_bytes_sha256'],
        REPORT_PIN: report[REPORT_PIN],
        'files': {FILES[0]: collector.sha(json_raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(_index(index, index_pin, args[5], initial_pin)[0] == raw
            and _walk(args, initial_index, initial_pin, rows, target)[:2] == (snapshots, receipts),
            'Retained timeline changed during verification')
    return (json_raw, html, ws.json_bytes(receipt)), receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private portfolio timeline required')
    return _values(args[:-4], *args[-4:])[1]


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent timeline preview digest required')
    target = Path(destination)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(), 'Use a new exclusive timeline directory')
    values, receipt = _values(args[:-4], *args[-4:], target=target)
    require(receipt[PIN] == expected, 'Original timeline preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved timeline differs from recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'initial-index', 'timeline-index'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--bundle', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256, a.plan, a.plan_sha256,
              a.initial_index, a.initial_index_sha256, a.timeline_index, a.timeline_index_sha256)
    try:
        if a.command == 'preview':
            result = preview(*common, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*common, a.bundle, a.bundle_sha256, confirmed=True)
        print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Portfolio timeline refused; inspect exact linked updates and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
