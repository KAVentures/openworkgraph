"""Verify the complete explicitly retained human declaration revision chain.

A current pending declaration never erases a prior review. Each successive
revision must reproduce its exact base declaration and all retained notes.
The chain is local and declared, not a trusted chronology or authorization.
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
from . import task_context_pilot_delivery_advisory_declaration_revision as revision
from . import task_context_pilot_delivery_advisory_human_review as human
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-declaration-revision-chain-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-declaration-revision-chain.v1'
BUNDLE = 'openworkgraph.delivery-advisory-declaration-revision-chain-bundle.v1'
PIN = 'advisory_declaration_revision_chain_sha256'
FILES = ('chain.json', 'chain.html', 'chain-receipt.json')
MAX_REVISIONS = 8
MAX_INDEX = 128 * 1024
MAX_RETAINED_NOTES = 8 * 1024 * 1024
require = ab.require


def _index(path, pin, template_pin, initial_pin):
    require(all(ab.pin(p) for p in (pin, template_pin, initial_pin)),
            'Independent chain index, template and initial declaration pins required')
    raw = batch._private_bytes(path, MAX_INDEX)
    require(collector.sha(raw) == pin, 'Original revision chain index bytes changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Revision chain index must be canonical')
    gate.exact(value, ('format', 'template_sha256', 'initial_declaration_bytes_sha256',
                       'revisions'), 'revision chain declaration')
    require(value['format'] == INDEX and value['template_sha256'] == template_pin
            and value['initial_declaration_bytes_sha256'] == initial_pin,
            'Revision chain refers to another original declaration')
    rows = value['revisions']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_REVISIONS,
            'Explicitly declare one to eight retained revisions')
    ids, patches, bundles, pins = set(), set(), set(), set()
    for row in rows:
        gate.exact(row, ('revision_id', 'patch_path', 'patch_bytes_sha256',
                         'bundle_path', 'bundle_sha256'), 'retained revision')
        rid = row['revision_id']
        require(comparison._member_id(rid) and rid.casefold() not in ids,
                'Invalid or duplicate retained revision identifier')
        patch, bundle = comparison._path(row['patch_path']), comparison._path(row['bundle_path'])
        require(patch not in patches and bundle not in bundles
                and ab.pin(row['patch_bytes_sha256']) and ab.pin(row['bundle_sha256'])
                and row['bundle_sha256'] not in pins,
                'Each revision requires distinct original patch and bundle custody')
        ids.add(rid.casefold())
        patches.add(patch)
        bundles.add(bundle)
        pins.add(row['bundle_sha256'])
    require(len(patches | bundles) == len(patches) + len(bundles),
            'Revision patch and bundle paths overlap')
    return raw, rows


def _snapshot(declaration, pin):
    require(declaration['format'] == human.DECLARATION and ab.pin(pin),
            'Expected original human review declaration')
    return {'declaration_bytes_sha256': pin,
            'states': [r['state'] for r in declaration['items']],
            'row_sha256s': [ab.digest(r) for r in declaration['items']]}


def _retained_note(path, digest, size, seen_paths, seen_pins, total):
    require(path not in seen_paths and digest not in seen_pins
            and ab.pin(digest) and type(size) is int and 0 < size <= human.MAX_NOTE,
            'Retained note custody cannot be reused across revisions')
    seen_paths.add(path)
    seen_pins.add(digest)
    total += size
    require(total <= MAX_RETAINED_NOTES, 'Complete retained note population exceeds budget')
    return total


def _load_revision(base_args, row, target):
    patch, bundle = comparison._path(row['patch_path']), comparison._path(row['bundle_path'])
    ws.private_dir(bundle)
    values, receipt = revision._values(base_args, patch, row['patch_bytes_sha256'], target=bundle)
    require(receipt[revision.PIN] == row['bundle_sha256']
            and receipt['base_declaration_bytes_sha256'] == base_args[-1]
            and receipt['resolved_original_action_count'] == 0
            and receipt['execution_authorized'] is False,
            'Retained revision does not reproduce exact original base and bundle')
    ws.exact_names(bundle, revision.FILES)
    require(all(batch._private_bytes(bundle / name, ws.MAX_JSON) == raw
                for name, raw in zip(revision.FILES, values)),
            'Retained revision bundle bytes differ')
    template, _, _, _, _, protected = revision._base(*base_args, target=target)
    _, patch_value = revision._read_patch(patch, row['patch_bytes_sha256'], template, base_args[-1])
    notes = []
    for change, transition in zip(patch_value['changes'], receipt['transitions']):
        note, size = revision._note(change)
        require(change['item'] == transition['item']
                and change['note_bytes_sha256'] == transition['revision_note_bytes_sha256']
                and size == transition['revision_note_bytes'],
                'Revision note correspondence differs')
        notes.append((note, change['note_bytes_sha256'], size))
    if target is not None:
        output.disjoint_outputs([target], [patch, bundle, *protected, *(n[0] for n in notes)])
    return collector.decode(values[0]), receipt, notes, [patch, bundle, *protected, *(n[0] for n in notes)]


def _walk(base_args, rows, target=None):
    template, initial, _, reviewed, notes, protected = revision._base(*base_args, target=target)
    seen_paths, seen_pins, total = set(), set(), 0
    note_by_path = {Path(row['note_path']): row for row in initial['items'] if row['note_path']}
    reviewed_by_item = {r['item']: r for r in reviewed}
    for path in notes:
        row = note_by_path[path]
        total = _retained_note(path, row['note_bytes_sha256'],
                               reviewed_by_item[row['item']]['note_bytes'],
                               seen_paths, seen_pins, total)
    snapshots = [_snapshot(initial, base_args[-1])]
    receipts, declarations = [], [initial]
    current_args = base_args
    retained = list(protected)
    for row in rows:
        current, receipt, new_notes, inputs = _load_revision(current_args, row, target)
        for note, digest, size in new_notes:
            total = _retained_note(note, digest, size, seen_paths, seen_pins, total)
        pin = receipt['revised_declaration_bytes_sha256']
        require(collector.sha(ws.json_bytes(current)) == pin,
                'Retained revised declaration digest differs')
        receipts.append(receipt)
        declarations.append(current)
        snapshots.append(_snapshot(current, pin))
        retained.extend(inputs)
        current_args = (*base_args[:-2],
                        comparison._path(row['bundle_path']) / revision.FILES[0], pin)
    return template, declarations, receipts, snapshots, total, len(seen_pins), retained


def _item_history(item, declarations, receipts, rows):
    values = [d['items'][item - 1] for d in declarations]
    require(all(v['item'] == item for v in values), 'Original selected item correspondence differs')
    changes = []
    for i, receipt in enumerate(receipts):
        matching = [r for r in receipt['transitions'] if r['item'] == item]
        require(len(matching) <= 1, 'Duplicate original item transition')
        before, after = values[i], values[i + 1]
        if matching:
            transition = matching[0]
            require(transition['previous_row_sha256'] == ab.digest(before)
                    and transition['new_row_sha256'] == ab.digest(after),
                    'Original item revision correspondence differs')
            changes.append({'revision_id': rows[i]['revision_id'], **transition})
        else:
            require(before == after, 'An undeclared item changed across revisions')
    declared = [v for v in values if v['state'] != 'pending']
    dispositions = {(v['state'], v['selected_step']) for v in declared}
    withdrawals = sum(t['operation'] == 'withdraw' for t in changes)
    reversals = sum(t['declared_date_reversal_present'] for t in changes)
    return {
        'item': item, 'initial_state': values[0]['state'], 'current_state': values[-1]['state'],
        'state_history': [v['state'] for v in values],
        'ever_declared_review': bool(declared),
        'prior_review_no_longer_current': bool(declared) and values[-1]['state'] == 'pending',
        'retained_declared_disposition_change': len(dispositions) > 1,
        'retained_withdrawal_count': withdrawals, 'retained_date_reversal_count': reversals,
        'transitions': changes, 'original_action_resolved': False, 'execution_authorized': False,
    }


def _project(template, declarations, receipts, snapshots, rows, index_pin, total, notes):
    require(len(declarations) == len(snapshots) == len(rows) + 1
            and len(receipts) == len(rows), 'Retained chain population differs')
    items = [_item_history(i, declarations, receipts, rows)
             for i in range(1, len(template['items']) + 1)]
    counts = dict.fromkeys(human.STATES, 0)
    counts.update(Counter(row['current_state'] for row in items))
    require(sum(counts.values()) == len(template['items'])
            and sum(r['retained_withdrawal_count'] for r in items)
            == sum(r['explicit_withdrawal_count'] for r in receipts)
            and sum(r['retained_date_reversal_count'] for r in items)
            == sum(r['declared_date_reversal_count'] for r in receipts),
            'Retained item change totals differ')
    return queue._digest({
        'format': FORMAT, 'template_sha256': template[human.TEMPLATE_PIN],
        'index_bytes_sha256': index_pin,
        'initial_declaration_bytes_sha256': snapshots[0]['declaration_bytes_sha256'],
        'current_declaration_bytes_sha256': snapshots[-1]['declaration_bytes_sha256'],
        'revision_count': len(rows), 'selected_item_count': len(items),
        'retained_note_count': notes, 'retained_note_bytes': total,
        'current_state_counts': counts,
        'prior_review_no_longer_current_count': sum(r['prior_review_no_longer_current'] for r in items),
        'retained_disposition_change_count': sum(r['retained_declared_disposition_change'] for r in items),
        'retained_withdrawal_count': sum(r['retained_withdrawal_count'] for r in items),
        'retained_date_reversal_count': sum(r['retained_date_reversal_count'] for r in items),
        'revisions': [{'revision_id': row['revision_id'], 'revision_sha256': receipt[revision.PIN],
                       'base_declaration_bytes_sha256': receipt['base_declaration_bytes_sha256'],
                       'revised_declaration_bytes_sha256': receipt['revised_declaration_bytes_sha256'],
                       'changed_item_count': receipt['changed_item_count']}
                      for row, receipt in zip(rows, receipts)],
        'snapshots': snapshots, 'items': items,
        'historical_completeness_verified': False, 'trusted_chronology_verified': False,
        'reviewer_identity_verified': False, 'semantic_advice_verified': False,
        'original_decisions_overridden': False, 'resolved_original_action_count': 0,
        'execution_authorized': False,
    }, 'advisory_declaration_revision_chain_report_sha256')


def _html(report):
    """Private ordinal-only projection; no model text, note content or reviewer identifiers."""
    def label(value):
        return escape(value.replace('_', ' '))
    rows = []
    for row in report['items']:
        cells = (str(row['item']), label(row['initial_state']), label(row['current_state']),
                 str(len(row['transitions'])), str(row['retained_withdrawal_count']),
                 str(row['retained_date_reversal_count']),
                 'Yes' if row['prior_review_no_longer_current'] else 'No')
        rows.append('<tr>' + ''.join('<td>' + c + '</td>' for c in cells) + '</tr>')
    counts = ''.join('<li>' + label(k) + ': ' + str(v) + '</li>'
                     for k, v in report['current_state_counts'].items())
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
        '<title>Private human review revision chain</title><style>'
        'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
        'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
        'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
        '</style></head><body><main><h1>Private human review revision chain</h1>'
        '<p>Declared revisions only. Earlier review is retained, not erased by withdrawal. '
        'No original action is closed.</p><h2>Current declared states</h2><ul>' + counts
        + '</ul><div class="scroll"><table><thead><tr><th>Item</th><th>Initial state</th>'
        '<th>Current state</th><th>Changes</th><th>Withdrawals</th><th>Date reversals</th>'
        '<th>Prior review no longer current</th></tr></thead><tbody>'
        + ''.join(rows) + '</tbody></table></div><p>Private categories are not anonymous. '
        'No distribution or execution authorization.</p></main></body></html>\n').encode()


def _values(base_args, index, index_pin, target=None):
    raw, rows = _index(index, index_pin, base_args[7], base_args[9])
    walked = _walk(base_args, rows, target)
    template, declarations, receipts, snapshots, total, notes, protected = walked
    output.disjoint_outputs([index], protected)
    if target is not None:
        output.disjoint_outputs([target], [index, *protected])
    report = _project(template, declarations, receipts, snapshots, rows, index_pin, total, notes)
    json_raw, html = ws.json_bytes(report), _html(report)
    require(len(html) <= ws.MAX_JSON, 'Revision chain HTML exceeds private byte budget')
    receipt = queue._digest({
        'format': BUNDLE, 'template_sha256': template[human.TEMPLATE_PIN],
        'initial_declaration_bytes_sha256': base_args[-1], 'index_bytes_sha256': index_pin,
        'current_declaration_bytes_sha256': report['current_declaration_bytes_sha256'],
        'advisory_declaration_revision_chain_report_sha256':
            report['advisory_declaration_revision_chain_report_sha256'],
        'files': {FILES[0]: collector.sha(json_raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(_index(index, index_pin, base_args[7], base_args[9])[0] == raw
            and _walk(base_args, rows, target)[:6] == walked[:6],
            'Original retained chain inputs changed during inspection')
    return (json_raw, html, ws.json_bytes(receipt)), receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private revision chain review required')
    return _values(args[:-2], args[-2], args[-1])[1]


def _bundle(args, target, expected, *, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent chain preview digest required')
    target = Path(target)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(),
                'Use a new exclusive chain directory')
    values, receipt = _values(args[:-2], args[-2], args[-1], target)
    require(receipt[PIN] == expected, 'Original revision chain preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved chain differs from recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], verify=False, confirmed=confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], verify=True, confirmed=confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        for flag in ('packet', 'index', 'source', 'template', 'base', 'chain-index'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--bundle', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.packet, a.packet_sha256, a.index, a.index_sha256, a.source, a.source_sha256,
              a.template, a.template_sha256, a.base, a.base_sha256,
              a.chain_index, a.chain_index_sha256)
    try:
        if a.command == 'preview':
            result = preview(*common, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*common, a.bundle, a.bundle_sha256, confirmed=True)
        print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory declaration chain refused; inspect exact linked revisions and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
