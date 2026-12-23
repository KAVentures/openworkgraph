"""Explicit single-operator custody ledger for matched pilot exchanges.

A frozen preview does not reserve anything. This ledger verifies every
declared export, requires an independently verified closure before opening
another, and never modifies a workspace or calls a provider. Ledger updates
are new immutable declarations, not a distributed lock or trusted timeline.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_closure as closure
from . import task_context_pilot_batch_history as history
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.task-context-exchange-ledger.v1'
FORMAT = 'openworkgraph.task-context-exchange-ledger-audit.v1'
ROW_FIELDS = ('exchange_id', 'batch_planner_preview_sha256', 'planner_export_sha256',
              'closed_exchange_sha256')
ENTRY_FIELDS = ('exchange', 'returns', 'declarations', 'declaration_pins', 'closed')
STATES = ('missing', 'completed', 'failed', 'timeout', 'interrupted')
TERMINAL = ('completed', 'failed', 'timeout')
MAX_EXCHANGES = history.MAX_EXCHANGES
require = ab.require


def specification(suite_pin, rows):
    """Build the exact ordered declaration; only its final row may be open."""
    require(ab.pin(suite_pin) and isinstance(rows, list) and len(rows) <= MAX_EXCHANGES,
            'Invalid exchange ledger population')
    ids, exports, closures = set(), set(), set()
    for i, row in enumerate(rows):
        gate.exact(row, ROW_FIELDS, 'original exchange ledger reference')
        eid = row['exchange_id']
        ep, cp = row['planner_export_sha256'], row['closed_exchange_sha256']
        require(ws.safe_case_id(eid) and eid.casefold() not in ids
                and ab.pin(row['batch_planner_preview_sha256']) and ab.pin(ep)
                and ep not in exports, 'Invalid or duplicate ledger exchange identity')
        require((cp is None and i == len(rows) - 1) or
                (ab.pin(cp) and cp not in closures), 'Only the final exchange may remain open')
        ids.add(eid.casefold())
        exports.add(ep)
        if cp is not None:
            closures.add(cp)
    return {'format': SPEC, 'suite_sha256': suite_pin, 'exchanges': rows}


def _validate(roots, pin, ledger, ledger_pin, entries):
    gate.exact(ledger, ('format', 'suite_sha256', 'exchanges'), 'exchange ledger')
    require(ab.pin(ledger_pin) and ab.digest(ledger) == ledger_pin
            and ws.same_json(ledger, specification(pin, ledger['exchanges'])),
            'Original ledger or independent digest changed')
    require(isinstance(entries, dict) and set(entries) ==
            {r['exchange_id'] for r in ledger['exchanges']},
            'Every declared exchange needs exact custody and no undeclared exchanges')
    paths = list(roots.values())
    for row in ledger['exchanges']:
        entry = entries[row['exchange_id']]
        gate.exact(entry, ENTRY_FIELDS, 'original exchange custody')
        directory = ws.private_dir(entry['exchange'])
        output.disjoint_outputs([directory], paths)
        paths.append(directory)
        if row['closed_exchange_sha256'] is None:
            require(all(entry[k] is None for k in ENTRY_FIELDS[1:]),
                    'Open exchange cannot claim unverified closure artifacts')
        else:
            require(all(entry[k] is not None for k in ENTRY_FIELDS[1:]),
                    'Closed exchange requires every original closure artifact')
            returns = ws.private_dir(entry['returns'])
            output.disjoint_outputs([returns], paths)
            paths.append(returns)


def _baseline_member(root, workspace_pin, frozen, pin):
    """Immutable export verification, retaining every original baseline receipt."""
    artifacts, slots, raw, current = batch._verify_plan(root, workspace_pin, frozen, pin)
    old = history._receipt_map(frozen['baseline_inventory']['receipts'])
    now = history._receipt_map(current['receipts'])
    require(all(now.get(sid) == digest for sid, digest in old.items()),
            'Original export baseline receipt is missing or changed')
    return artifacts, slots, raw, current


def _statuses(roots, frozen):
    return {m['member_id']: ws.status(roots[m['member_id']], m['workspace_sha256'])
            for m in frozen['members']}


def _open_state(plan, current, statuses):
    result, conflict = [], False
    for member in plan['members']:
        mid, b = member['member_id'], member['batch']
        before = b['baseline_inventory']
        baseline = history._receipt_map(before['receipts'])
        now = history._receipt_map(current[mid]['receipts'])
        selected = {r['slot_id'] for r in b['slots']}
        indexed = {r['slot_id']: r for r in statuses[mid]['slots']}
        require(selected <= set(indexed), 'Unknown original selected slot')
        counts = dict.fromkeys(STATES, 0)
        rows = []
        for slot in b['slots']:
            sid = slot['slot_id']
            state = indexed[sid]['status']
            require(state in STATES, 'Unknown original slot disposition')
            counts[state] += 1
            rows.append({'slot_id': sid, 'case_id': slot['case_id'],
                         'arm': slot['arm'], 'replicate': slot['replicate'],
                         'status': state})
        outside = sorted(set(now) - set(baseline) - selected)
        new_interruptions = sorted(set(current[mid]['interrupted']) -
                                   set(before['interrupted_slot_ids']))
        resolved_interruptions = sorted(set(before['interrupted_slot_ids']) -
                                        set(current[mid]['interrupted']))
        live_conflict = bool(outside or new_interruptions or resolved_interruptions)
        conflict |= live_conflict
        result.append({'member_id': mid, 'selected_slot_count': len(selected),
                       'dispositions': counts, 'selected_slots': rows,
                       'unrelated_new_terminal_slot_ids': outside,
                       'new_interrupted_slot_ids': new_interruptions,
                       'absent_original_interrupted_slot_ids': resolved_interruptions,
                       'original_live_baseline_conflict': live_conflict})
    all_counts = {k: sum(m['dispositions'][k] for m in result) for k in STATES}
    terminal = sum(all_counts[k] for k in TERMINAL)
    state = ('live_baseline_conflict_requires_review' if conflict else
             'interrupted_requires_review' if all_counts['interrupted'] else
             'terminal_awaiting_independent_closure' if not all_counts['missing'] else
             'partially_returned' if terminal else 'outstanding_no_local_receipts')
    return result, all_counts, state


@replay.unchanged_sources
def audit(roots, frozen, pin, ledger, ledger_pin, entries, *,
          source_inputs=None, options=None, confirmed=False):
    """Read-only exact export/closure custody and current outstanding status."""
    require(confirmed is True, 'Explicit private exchange ledger inspection required')
    _validate(roots, pin, ledger, ledger_pin, entries)
    opts = {'source_inputs': source_inputs, 'options': options}
    suite.verify(roots, frozen, pin, **opts)
    before = _statuses(roots, frozen)
    current = history._current(roots, frozen)
    require(all(ab.digest(current[mid]) == s['external_inventory_sha256']
                for mid, s in before.items()), 'Original receipt inventory changed during inspection')
    known = {mid: {} for mid in roots}
    selected_history = {mid: set() for mid in roots}
    rows, outstanding = [], None
    for ref in ledger['exchanges']:
        eid = ref['exchange_id']
        entry = entries[eid]
        closed_pin = ref['closed_exchange_sha256']
        pp, ep = ref['batch_planner_preview_sha256'], ref['planner_export_sha256']
        if closed_pin is not None:
            verified = closure.verify(
                roots, frozen, pin, entry['exchange'], pp, ep, entry['returns'],
                entry['declarations'], entry['declaration_pins'], entry['closed'],
                closed_pin, confirmed=True, **opts)
        else:
            verified = planner._verify_export(
                roots, frozen, pin, entry['exchange'], pp, ep,
                member_verifier=_baseline_member, confirmed=True, **opts)
        plan = planner._load(Path(entry['exchange']) / 'suite-batch.json')
        require(plan['suite_batch_sha256'] == verified['suite_batch_sha256'],
                'Original exchange and verified plan differ')
        for member in plan['members']:
            mid, b = member['member_id'], member['batch']
            baseline = history._receipt_map(b['baseline_inventory']['receipts'])
            selected = {r['slot_id'] for r in b['slots']}
            require(all(baseline.get(sid) == digest for sid, digest in known[mid].items()),
                    'Declared exchange order does not preserve prior closed terminal receipts')
            require(not selected.intersection(selected_history[mid]),
                    'Selected slot reused across declared exchanges')
            selected_history[mid].update(selected)
            if closed_pin is not None:
                saved = next(m for m in verified['members'] if m['member_id'] == mid)
                known[mid].update(baseline)
                known[mid].update(history._receipt_map(saved['selected_receipts']))
        row = {'exchange_id': eid, 'suite_batch_sha256': plan['suite_batch_sha256'],
               'planner_export_sha256': ep, 'closed_exchange_sha256': closed_pin,
               'selected_provider_slot_count': plan['planned_provider_slot_count']}
        if closed_pin is None:
            members, counts, state = _open_state(plan, current, before)
            outstanding = {**row, 'state': state, 'members': members,
                           'selected_dispositions': counts}
            row['state'] = state
        else:
            row['state'] = 'independently_closed'
        rows.append(row)
    require(_statuses(roots, frozen) == before and history._current(roots, frozen) == current
            and ab.digest(ledger) == ledger_pin, 'Attempt inventory or ledger changed during audit')
    suite.verify(roots, frozen, pin, **opts)
    body = {
        'format': FORMAT, 'suite_sha256': pin, 'exchange_ledger_sha256': ledger_pin,
        'declared_exchange_count': len(rows), 'exchanges': rows,
        'closed_exchange_count': sum(r['state'] == 'independently_closed' for r in rows),
        'outstanding_exchange': outstanding,
        'member_inventory_digests': {mid: s['external_inventory_sha256'] for mid, s in before.items()},
        'next_export_permitted_under_declared_ledger': outstanding is None and len(rows) < MAX_EXCHANGES,
        'declared_history_complete_verified': False, 'distributed_reservation_created': False,
        'provider_transmission_verified': False, 'trusted_chronology_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Single declared local ledger only. Missing local receipts do not prove '
                          'requests were unsent. An open exchange must be independently closed before '
                          'another export through this workflow. No automatic retry or cleanup.',
    }
    result = {**body, 'exchange_ledger_audit_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _new_id(ledger, exchange_id):
    require(ws.safe_case_id(exchange_id) and exchange_id.casefold() not in
            {r['exchange_id'].casefold() for r in ledger['exchanges']},
            'Use a distinct new exchange identifier')


def export_next(roots, frozen, pin, ledger, ledger_pin, entries, audit_pin,
                exchange_id, preview, preview_pin, destination, *,
                source_inputs=None, options=None, confirmed=False):
    """Export a new exchange only after the exact approved ledger audit."""
    require(confirmed is True and ab.pin(audit_pin), 'Explicit approved ledger audit required')
    opts = {'source_inputs': source_inputs, 'options': options}
    checked = audit(roots, frozen, pin, ledger, ledger_pin, entries, confirmed=True, **opts)
    require(checked['exchange_ledger_audit_sha256'] == audit_pin,
            'Current ledger audit differs from independently retained approval')
    require(checked['next_export_permitted_under_declared_ledger'],
            'Close the outstanding exchange before exporting another')
    _new_id(ledger, exchange_id)
    protected = [v for e in entries.values() for v in (e['exchange'], e['returns']) if v is not None]
    output.disjoint_outputs([destination], protected)
    # The original planner verifies the current preview and exact requests.
    exported = planner.export(roots, frozen, pin, preview, preview_pin, destination,
                              confirmed=True, **opts)
    row = {'exchange_id': exchange_id, 'batch_planner_preview_sha256': preview_pin,
           'planner_export_sha256': exported['planner_export_sha256'], 'closed_exchange_sha256': None}
    updated = specification(pin, [*ledger['exchanges'], row])
    updated_entries = {**entries, exchange_id: {'exchange': Path(destination),
                                               **dict.fromkeys(ENTRY_FIELDS[1:])}}
    result = audit(roots, frozen, pin, updated, ab.digest(updated), updated_entries,
                   confirmed=True, **opts)
    require(result['outstanding_exchange']['exchange_id'] == exchange_id
            and result['outstanding_exchange']['state'] == 'outstanding_no_local_receipts',
            'Original new export inventory changed during ledger update')
    return updated, updated_entries, result


def record_closure(roots, frozen, pin, ledger, ledger_pin, entries, closure_entry, closed_pin, *,
                   source_inputs=None, options=None, confirmed=False):
    """Record an independently verified original closure; never create one."""
    require(confirmed is True and ab.pin(closed_pin), 'Explicit independent closure approval required')
    opts = {'source_inputs': source_inputs, 'options': options}
    checked = audit(roots, frozen, pin, ledger, ledger_pin, entries, confirmed=True, **opts)
    outstanding = checked['outstanding_exchange']
    require(outstanding is not None, 'No outstanding exchange to close')
    gate.exact(closure_entry, ENTRY_FIELDS, 'complete original closure custody')
    eid = outstanding['exchange_id']
    require(Path(closure_entry['exchange']).resolve() == Path(entries[eid]['exchange']).resolve(),
            'Closure must refer to the original exchange directory')
    row = {**ledger['exchanges'][-1], 'closed_exchange_sha256': closed_pin}
    updated = specification(pin, [*ledger['exchanges'][:-1], row])
    updated_entries = {**entries, eid: closure_entry}
    result = audit(roots, frozen, pin, updated, ab.digest(updated), updated_entries,
                   confirmed=True, **opts)
    require(result['outstanding_exchange'] is None, 'Original closure did not close the ledger exchange')
    return updated, updated_entries, result


def _entry(raw):
    gate.exact(raw, ENTRY_FIELDS, 'private ledger index entry')
    require(raw['exchange'] is not None, 'Original exchange path required')
    return {k: (None if v is None else Path(v) if k in ('exchange', 'returns') else planner._load(v))
            for k, v in raw.items()}


def _load_index(path):
    raw = planner._load(path)
    require(isinstance(raw, dict), 'Private ledger index object required')
    paths = [path, *(Path(v) for row in raw.values() for v in row.values() if v is not None)]
    return raw, {eid: _entry(row) for eid, row in raw.items()}, paths


def _save_new(path, value):
    path = Path(path)
    ws.private_dir(path.parent)
    require(not path.exists() and not path.is_symlink(), 'Use a new exclusive ledger artifact')
    collector.save(path, ws.json_bytes(value))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('initialize', 'audit', 'export-next', 'record-closure'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--suite-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'initialize':
            for flag in ('ledger', 'index'):
                p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--ledger-sha256', required=True)
        if name == 'audit':
            p.add_argument('--review-ready', action='store_true')
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
        else:
            p.add_argument('--next-ledger', type=Path, required=True)
            p.add_argument('--next-index', type=Path, required=True)
        if name == 'export-next':
            p.add_argument('--audit-sha256', required=True)
            p.add_argument('--exchange-id', required=True)
            p.add_argument('--preview', type=Path, required=True)
            p.add_argument('--preview-sha256', required=True)
            p.add_argument('--exchange', type=Path, required=True)
        elif name == 'record-closure':
            p.add_argument('--closure-entry', type=Path, required=True)
            p.add_argument('--closed-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        frozen = planner._load(a.suite)
        roots, _, sources = suite._load_members(frozen['specification'], a.members,
                                                reviewing=getattr(a, 'review_ready', False))
        if sources is not None:
            sources = {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
                       for mid, row in sources.items()}
        options, _ = source._local_checkers() if sources is not None else (None, None)
        opts = {'source_inputs': sources, 'options': options, 'confirmed': True}
        base = roots, frozen, a.suite_sha256
        protected = [a.members, a.suite]
        if a.command == 'initialize':
            updated = specification(a.suite_sha256, [])
            updated_index = {}
            # Initialization does not attest that no external export exists.
            audit(*base, updated, ab.digest(updated), {}, **opts)
        else:
            ledger = planner._load(a.ledger)
            index, entries, paths = _load_index(a.index)
            protected.extend([a.ledger, *paths])
            args = (*base, ledger, a.ledger_sha256, entries)
            if a.command == 'audit':
                target = a.output or a.verify_report
                output.disjoint_outputs([target], protected)
                result = audit(*args, **opts)
                if a.output:
                    _save_new(target, result)
                else:
                    require(batch._private_bytes(target, ws.MAX_JSON) == ws.json_bytes(result),
                            'Saved ledger audit differs from exact current recomputation')
                print(result['exchange_ledger_audit_sha256'])
                return 0
            elif a.command == 'export-next':
                protected.append(a.preview)
                output.disjoint_outputs([a.exchange], protected)
                output.disjoint_outputs([a.next_ledger, a.next_index], [*protected, a.exchange])
                output.disjoint_outputs([a.next_ledger], [a.next_index])
                for path in (a.next_ledger, a.next_index):
                    ws.private_dir(path.parent)
                    require(not path.exists() and not path.is_symlink(), 'Use new ledger revision files')
                updated, _, _ = export_next(*args, a.audit_sha256, a.exchange_id,
                                            planner._load(a.preview), a.preview_sha256,
                                            a.exchange, **opts)
                updated_index = {**index, a.exchange_id: {'exchange': str(a.exchange.resolve()),
                                                          **dict.fromkeys(ENTRY_FIELDS[1:])}}
            else:
                raw = planner._load(a.closure_entry)
                protected.extend([a.closure_entry, *(Path(v) for v in raw.values() if v is not None)])
                updated, _, _ = record_closure(*args, _entry(raw), a.closed_sha256, **opts)
                updated_index = {**index, updated['exchanges'][-1]['exchange_id']: raw}
        output.disjoint_outputs([a.next_ledger, a.next_index], protected)
        output.disjoint_outputs([a.next_ledger], [a.next_index])
        for path in (a.next_ledger, a.next_index):
            ws.private_dir(path.parent)
            require(not path.exists() and not path.is_symlink(), 'Use new ledger revision files')
        _save_new(a.next_ledger, updated)
        _save_new(a.next_index, updated_index)
        print(ab.digest(updated))
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Exchange ledger refused or interrupted; inspect original custody before proceeding.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
