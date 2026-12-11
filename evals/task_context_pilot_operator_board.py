"""Private read-only progress board for the original managed matched pilot.

Reconcile actual current receipt custody, planned slots and original matched
block readiness. The static HTML board contains only bounded counts and
ordinal labels; the accompanying private JSON retains exact review IDs.
This tool makes no provider calls and never executes or approves a task.
"""
import argparse
from html import escape
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_exchange_store as store
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.task-context-managed-operator-board.v1'
BUNDLE = 'openworkgraph.task-context-managed-operator-board-bundle.v1'
FILES = ('board.json', 'board.html', 'board-receipt.json')
FOLDS = ('development', 'holdout')
TERMINAL = ('completed', 'failed', 'timeout')
CUSTODY = ('closed_terminal', 'open_terminal', 'untracked_terminal',
           'open_missing', 'open_interrupted', 'untracked_interrupted', 'unexported_missing')
ACTIONS = {
    'investigate_pending_export_intent': 'Investigate the retained export intent before any further export.',
    'investigate_live_baseline_conflict': 'Investigate the original live baseline conflict; do not retry requests.',
    'await_actual_returns': 'Reconcile actual returned responses with the original open exchange.',
    'prepare_independent_closure': 'Prepare and independently approve the exact terminal exchange closure.',
    'investigate_untracked_terminal_receipts': 'Reconcile terminal receipts outside the declared exchange custody.',
    'investigate_untracked_interruptions': 'Investigate interruptions outside the open exchange.',
    'investigate_mixed_blocks': 'Review mixed matched blocks; do not automatically fill missing slots.',
    'review_historical_interruption_declarations': 'Review any selected slot previously declared interrupted.',
    'preview_next_complete_block': 'Inspect a new original planner preview for the explicitly selected fold.',
    'review_original_suite': 'Complete the original independent quality, safety, cost and source review.',
    'review_store_capacity': 'Review retained store or ledger capacity before any further export.',
}
require = ab.require


def _counts(rows):
    states = dict.fromkeys(planner.STATES, 0)
    custody = dict.fromkeys(CUSTODY, 0)
    for row in rows:
        states[row['status']] += 1
        custody[row['custody']] += 1
    require(sum(states.values()) == sum(custody.values()) == len(rows),
            'Original planned and custody populations do not reconcile')
    return {'planned': len(rows), 'dispositions': states, 'custody': custody}


def _block_counts(rows):
    values = dict.fromkeys(planner.BLOCKS, 0)
    for row in rows:
        values[row['state']] += 1
    require(sum(values.values()) == len(rows), 'Original block states do not reconcile')
    return {'planned_blocks': len(rows), 'states': values}


def _custody(roots, frozen, pin, directory, head, *, source_inputs, options):
    """Use only the already reverified original ledger's exact batch populations."""
    mids = [m['member_id'] for m in frozen['members']]
    closed = {mid: {} for mid in mids}
    outstanding = {mid: set() for mid in mids}
    historical = {mid: set() for mid in mids}
    reselected = {mid: set() for mid in mids}
    for ref in head['ledger']['exchanges']:
        eid = ref['exchange_id']
        entry = head['index'][eid]
        plan = planner._load(Path(entry['exchange']) / 'suite-batch.json')
        require([m['member_id'] for m in plan['members']] == mids,
                'Original managed member order changed')
        report = None if ref['closed_exchange_sha256'] is None else planner._load(entry['closed'])
        for member in plan['members']:
            mid, original = member['member_id'], member['batch']
            ids = {r['slot_id'] for r in original['slots']}
            require(len(ids) == len(original['slots']) and not ids.intersection(closed[mid])
                    and not ids.intersection(outstanding[mid]), 'Managed exchange slot population overlaps')
            reselected[mid].update(ids.intersection(historical[mid]))
            historical[mid].update(original['baseline_inventory']['interrupted_slot_ids'])
            if report is None:
                outstanding[mid].update(ids)
            else:
                saved = next(m for m in report['members'] if m['member_id'] == mid)
                pins = {r['slot_id']: r['receipt_sha256'] for r in saved['selected_receipts']}
                require(set(pins) == ids, 'Original closed receipt population differs from selected slots')
                closed[mid].update(pins)
    return closed, outstanding, historical, reselected


def _slot_rows(frozen, matrix, folds, mids, closed, outstanding):
    rows, seen = [], set()
    for original in matrix:
        cid, arm, replicate = original['case_id'], original['arm'], original['replicate']
        require(cid in folds and arm in ab.ARMS
                and [m['member_id'] for m in original['members']] == mids,
                'Original matched matrix changed')
        for member in original['members']:
            mid, sid, state = member['member_id'], member['slot_id'], member['status']
            require(ab.pin(sid) and (mid, sid) not in seen and state in planner.STATES,
                    'Invalid original slot population')
            seen.add((mid, sid))
            if sid in closed[mid]:
                require(state in TERMINAL, 'Original closed slot is no longer terminal')
                custody = 'closed_terminal'
            elif sid in outstanding[mid]:
                custody = ('open_terminal' if state in TERMINAL else
                           'open_interrupted' if state == 'interrupted' else 'open_missing')
            else:
                custody = ('untracked_terminal' if state in TERMINAL else
                           'untracked_interrupted' if state == 'interrupted' else 'unexported_missing')
            rows.append({'member_id': mid, 'slot_id': sid, 'case_id': cid,
                         'fold': folds[cid], 'arm': arm, 'replicate': replicate,
                         'status': state, 'custody': custody})
    require(len(rows) == frozen['planned_provider_slots']
            and all((mid, sid) in seen for mid in mids for sid in
                    set(closed[mid]) | outstanding[mid]), 'Original planned slots or custody incomplete')
    return rows


def _actions(current, totals, block_counts, reselected):
    actions = []
    audit = current['ledger_audit']
    active = audit['outstanding_exchange']
    pending = current['pending_export_intent']
    counts = totals['custody']
    states = block_counts['states']
    if pending is not None:
        actions.append('investigate_pending_export_intent')
    if active is not None:
        status = active['state']
        if status in ('live_baseline_conflict_requires_review', 'interrupted_requires_review'):
            actions.append('investigate_live_baseline_conflict')
        elif status == 'terminal_awaiting_independent_closure':
            actions.append('prepare_independent_closure')
        else:
            require(status in ('partially_returned', 'outstanding_no_local_receipts'),
                    'Unknown outstanding exchange state')
            actions.append('await_actual_returns')
    if counts['untracked_terminal']:
        actions.append('investigate_untracked_terminal_receipts')
    if counts['untracked_interrupted']:
        actions.append('investigate_untracked_interruptions')
    if reselected:
        actions.append('review_historical_interruption_declarations')
    if pending is None and active is None:
        if states['mixed_requires_review'] or states['interrupted_requires_review']:
            actions.append('investigate_mixed_blocks')
        if states['eligible']:
            actions.append('preview_next_complete_block' if
                           current['next_export_permitted_under_managed_store'] else
                           'review_store_capacity')
        if not states['eligible'] and not states['mixed_requires_review'] and not states['interrupted_requires_review']:
            actions.append('review_original_suite')
    require(bool(actions) and len(set(actions)) == len(actions), 'Incomplete operator action population')
    return actions


def inspect(roots, frozen, pin, directory, head_pin, *, source_inputs=None,
            options=None, confirmed=False):
    """Exact current read-only status, not a decision or execution authorization."""
    require(confirmed is True and ab.pin(head_pin), 'Explicit private board inspection and current head required')
    opts = {'source_inputs': source_inputs, 'options': options}
    head, pending, total = store._snapshot(directory, pin, expected=head_pin)
    current = store.inspect(roots, frozen, pin, directory, head_pin, confirmed=True, **opts)
    status, blocks, mids = planner._inventory(roots, frozen, pin, **opts)
    states = {m['member_id']: ws.status(roots[m['member_id']], m['workspace_sha256'])
              for m in frozen['members']}
    require({mid: row['external_inventory_sha256'] for mid, row in states.items()}
            == current['ledger_audit']['member_inventory_digests']
            and {r['member_id']: r['status_sha256'] for r in status['members']}
            == {mid: row['status_sha256'] for mid, row in states.items()},
            'Original matched and managed receipt inventories differ')
    folds = {r['case_id']: r['fold'] for r in blocks}
    closed, outstanding, historical, reselected = _custody(
        roots, frozen, pin, directory, head, **opts)
    rows = _slot_rows(frozen, status['matrix'], folds, mids, closed, outstanding)
    members = []
    for mid in mids:
        member_rows = [r for r in rows if r['member_id'] == mid]
        counts = _counts(member_rows)
        require(counts['dispositions'] == states[mid]['dispositions'],
                'Original member planned dispositions changed')
        members.append({
            'member_id': mid, **counts,
            'by_fold_and_arm': {fold: {arm: _counts([r for r in member_rows
                                                    if r['fold'] == fold and r['arm'] == arm])
                                      for arm in ab.ARMS} for fold in FOLDS},
            'previously_declared_interrupted_slot_ids': sorted(historical[mid]),
            'previously_declared_interrupted_selected_later': sorted(reselected[mid]),
        })
    totals = _counts(rows)
    block_counts = _block_counts(blocks)
    require(sum(b['provider_slots'] for b in blocks) == totals['planned'],
            'Original matched blocks do not cover exact planned slot population')
    require(totals['custody']['closed_terminal'] == sum(
        r['selected_provider_slot_count'] for r in current['ledger_audit']['exchanges']
        if r['state'] == 'independently_closed'), 'Original closed receipt count changed')
    actions = _actions(current, totals, block_counts, sum(map(len, reselected.values())))
    selected = set((mid, sid) for mid in mids for sid in outstanding[mid])
    original_blocks = []
    grouped = {}
    for row in rows:
        grouped.setdefault((row['case_id'], row['replicate']), []).append(row)
    for block in blocks:
        group = grouped[(block['case_id'], block['replicate'])]
        count = sum((r['member_id'], r['slot_id']) in selected for r in group)
        require(count in (0, len(group)) and len(group) == block['provider_slots'],
                'Original managed exchange does not preserve complete matched blocks')
        original_blocks.append({'case_id': block['case_id'], 'fold': block['fold'],
                                'replicate': block['replicate'], 'state': block['state'],
                                'open_exchange_selected': bool(count),
                                'counts': _counts(group), 'request_bytes': block['request_bytes']})
    require(store.inspect(roots, frozen, pin, directory, head_pin, confirmed=True, **opts) == current
            and store._snapshot(directory, pin, expected=head_pin) == (head, pending, total)
            and all(ws.status(roots[m['member_id']], m['workspace_sha256']) == states[m['member_id']]
                    for m in frozen['members']), 'Current managed board changed during inspection')
    body = {
        'format': FORMAT, 'suite_sha256': pin, 'managed_revision_sha256': head_pin,
        'managed_revision_sequence': head['sequence'],
        'store_status_sha256': current['store_status_sha256'],
        'matched_status_sha256': status['status_sha256'],
        'evidence_scope': frozen['specification']['evidence_scope'],
        'review_mode': frozen['specification']['review_mode'],
        'provider_count': len(mids), 'unique_holdout_cases': len(frozen['holdout_case_ids']),
        'totals': totals, 'by_fold': {fold: {'slots': _counts([r for r in rows if r['fold'] == fold]),
                                             'blocks': _block_counts([b for b in blocks if b['fold'] == fold])}
                                     for fold in FOLDS},
        'block_totals': block_counts, 'members': members, 'blocks': original_blocks,
        'unresolved_slot_rows': [r for r in rows if r['custody'] in (
            'open_missing', 'open_interrupted', 'untracked_interrupted', 'untracked_terminal')],
        'declared_exchange_count': current['ledger_audit']['declared_exchange_count'],
        'closed_exchange_count': current['ledger_audit']['closed_exchange_count'],
        'open_exchange_state': None if current['ledger_audit']['outstanding_exchange'] is None
            else current['ledger_audit']['outstanding_exchange']['state'],
        'pending_export_intent_present': pending is not None,
        'pending_destination_present': current['pending_destination_present'],
        'next_export_permitted_under_managed_store': current['next_export_permitted_under_managed_store'],
        'recommended_review_actions': actions,
        'all_planned_slots_terminal': sum(totals['dispositions'][k] for k in TERMINAL) == totals['planned'],
        'all_planned_slots_independently_closed': totals['custody']['closed_terminal'] == totals['planned'],
        'original_suite_review_recomputed': False, 'provider_transmission_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Private retained receipt progress only. A terminal receipt is not a successful '
                          'task. The original independent suite and required delivery reviews remain necessary.',
    }
    return store._with_digest(body, 'operator_board_sha256')


def _table(headers, rows):
    def cells(tag, items):
        return ''.join(f'<{tag}>{escape(str(v))}</{tag}>' for v in items)
    return ('<table><thead><tr>' + cells('th', headers) + '</tr></thead><tbody>'
            + ''.join('<tr>' + cells('td', r) + '</tr>' for r in rows) + '</tbody></table>')


def _label(value):
    return value.replace('_', ' ')


def render_html(report):
    """Static no-script, no-network view; use ordinal labels, not original IDs."""
    totals = report['totals']
    summary = _table(('State', 'Provider slots'),
                     [(_label(k), v) for k, v in totals['custody'].items()])
    folds = _table(('Fold', 'Planned slots', 'Terminal', 'Closed', 'Missing', 'Interrupted'),
                   [(fold, value['slots']['planned'],
                     sum(value['slots']['dispositions'][k] for k in TERMINAL),
                     value['slots']['custody']['closed_terminal'],
                     value['slots']['dispositions']['missing'],
                     value['slots']['dispositions']['interrupted'])
                    for fold, value in report['by_fold'].items()])
    members = _table(('Provider', 'Planned', 'Completed', 'Failed', 'Timeout', 'Missing', 'Interrupted', 'Closed'),
                     [(i, m['planned'], *(m['dispositions'][k] for k in
                                         ('completed', 'failed', 'timeout', 'missing', 'interrupted')),
                       m['custody']['closed_terminal']) for i, m in enumerate(report['members'], 1)])
    blocks = _table(('Block', 'Fold', 'Replicate', 'State', 'Open exchange', 'Terminal slots', 'Closed slots'),
                    [(i, b['fold'], b['replicate'], _label(b['state']),
                      'Yes' if b['open_exchange_selected'] else 'No',
                      sum(b['counts']['dispositions'][k] for k in TERMINAL),
                      b['counts']['custody']['closed_terminal'])
                     for i, b in enumerate(report['blocks'], 1)])
    actions = ''.join('<li>' + escape(ACTIONS[a]) + '</li>' for a in report['recommended_review_actions'])
    open_state = _label(report['open_exchange_state'] or 'none')
    pending = 'Yes' if report['pending_export_intent_present'] else 'No'
    html = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>Managed pilot progress</title><style>'
            'body{font:16px/1.5 system-ui,sans-serif;margin:2rem auto;max-width:76rem;padding:0 1rem;color:#17212a}'
            'h1,h2{line-height:1.2}table{border-collapse:collapse;width:100%;margin-bottom:1.5rem}'
            'th,td{text-align:left;padding:.45rem;border-bottom:1px solid #c5cdd3;vertical-align:top}'
            'th{background:#edf1f4}section{margin:2rem 0}.scroll{overflow-x:auto}'
            '.note{border-left:4px solid #718096;padding:.5rem 1rem;background:#f4f6f7}'
            '@media print{body{margin:0}tr{break-inside:avoid}h2{break-after:avoid}}'
            '</style></head><body><main><h1>Managed pilot progress</h1>'
            '<p class="note">Private local receipt progress. Terminal receipts are not verified successful '
            'business tasks. Original independent quality, safety, cost and source reviews remain required.</p>'
            f'<p>Managed revision {report["managed_revision_sequence"]}; '
            f'{report["provider_count"]} providers; {report["unique_holdout_cases"]} unique holdout cases.</p>'
            f'<p>Closed exchanges: {report["closed_exchange_count"]} of {report["declared_exchange_count"]}. '
            f'Open exchange: {escape(open_state)}. Pending export intent: {pending}.</p>'
            '<section><h2>Next review actions</h2><ul>' + actions + '</ul></section>'
            '<section><h2>Receipt custody</h2><div class="scroll">' + summary + '</div></section>'
            '<section><h2>Fold progress</h2><div class="scroll">' + folds + '</div></section>'
            '<section><h2>Provider progress</h2><div class="scroll">' + members + '</div></section>'
            '<section><h2>Matched blocks</h2><div class="scroll">' + blocks + '</div></section>'
            '<p>No provider request, retry, source action, or deployment is authorized by this report. '
            'Use the private JSON for exact slot review references.</p></main></body></html>\n')
    raw = html.encode('utf-8')
    require(len(raw) <= ws.MAX_JSON, 'Static board exceeds retained byte budget')
    return raw


def _bundle_values(report):
    html = render_html(report)
    raw = ws.json_bytes(report)
    receipt = store._with_digest({
        'format': BUNDLE, 'operator_board_sha256': report['operator_board_sha256'],
        'board_json_sha256': collector.sha(raw), 'board_html_sha256': collector.sha(html),
        'managed_revision_sha256': report['managed_revision_sha256'],
        'execution_authorized': False,
    }, 'operator_board_bundle_sha256')
    return raw, html, ws.json_bytes(receipt), receipt


def _protected(roots, directory, head, pending):
    return [directory, *roots.values(), *store._paths(head['index']),
            *([] if pending is None else [Path(pending['destination'])])]


def export(roots, frozen, pin, directory, head_pin, destination, *,
           source_inputs=None, options=None, confirmed=False):
    require(confirmed is True, 'Explicit private board export required')
    head, pending, _ = store._snapshot(directory, pin, expected=head_pin)
    destination = Path(destination)
    ws.private_dir(destination.parent)
    output.disjoint_outputs([destination], _protected(roots, directory, head, pending))
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive board directory')
    opts = {'source_inputs': source_inputs, 'options': options, 'confirmed': True}
    values = _bundle_values(inspect(roots, frozen, pin, directory, head_pin, **opts))
    destination.mkdir(mode=0o700)
    for name, raw in zip(FILES, values[:3]):
        collector.save(destination / name, raw)
    require(verify(roots, frozen, pin, directory, head_pin, destination,
                   values[-1]['operator_board_bundle_sha256'], **opts) == values[-1],
            'Original board bundle did not reproduce')
    return values[-1]


def verify(roots, frozen, pin, directory, head_pin, destination, bundle_pin, *,
           source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and ab.pin(bundle_pin), 'Explicit independent board bundle digest required')
    head, pending, _ = store._snapshot(directory, pin, expected=head_pin)
    destination = ws.private_dir(destination)
    output.disjoint_outputs([destination], _protected(roots, directory, head, pending))
    ws.exact_names(destination, FILES)
    values = _bundle_values(inspect(roots, frozen, pin, directory, head_pin,
                                    source_inputs=source_inputs, options=options, confirmed=True))
    require(values[-1]['operator_board_bundle_sha256'] == bundle_pin,
            'Original board differs from independently retained digest')
    for name, raw in zip(FILES, values[:3]):
        require(batch._private_bytes(destination / name, ws.MAX_JSON) == raw,
                'Saved board artifact differs from exact current recomputation')
    return values[-1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('export', 'verify'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite', 'store', 'bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('suite', 'head'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--review-ready', action='store_true')
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'verify':
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        frozen = planner._load(a.suite)
        roots, _, sources = suite._load_members(frozen['specification'], a.members,
                                                reviewing=a.review_ready)
        if sources is not None:
            sources = {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
                       for mid, row in sources.items()}
        options, _ = source._local_checkers() if sources is not None else (None, None)
        opts = {'source_inputs': sources, 'options': options, 'confirmed': True}
        output.disjoint_outputs([a.store], [a.members, a.suite])
        output.disjoint_outputs([a.bundle], [a.members, a.suite, a.store])
        args = roots, frozen, a.suite_sha256, a.store, a.head_sha256, a.bundle
        result = export(*args, **opts) if a.command == 'export' else verify(*args, a.bundle_sha256, **opts)
        print(result['operator_board_bundle_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Managed operator board refused; inspect exact current head and original custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
