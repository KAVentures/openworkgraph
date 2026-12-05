"""Reconcile independently retained closed matched exchanges and current receipts.

The ordered closure history is a declaration, not a trusted timeline. Each
original exchange is independently reverified from retained bytes and receipt
subsets. Missing coverage remains explicit; no attempts or sources are changed.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_closure as closure
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-closed-exchange-history-spec.v1'
FORMAT = 'openworkgraph.task-context-closed-exchange-history.v1'
MAX_EXCHANGES = 128
ENTRY_FIELDS = ('exchange', 'returns', 'declarations', 'declaration_pins', 'closed')
ROW_FIELDS = ('exchange_id', 'closed_exchange_sha256', 'batch_planner_preview_sha256',
              'planner_export_sha256')
require = ab.require


def specification(suite_pin, rows):
    """Construct an explicit ordered history of independently retained closures."""
    require(ab.pin(suite_pin) and isinstance(rows, list) and 1 <= len(rows) <= MAX_EXCHANGES,
            'Invalid complete declared closure history')
    ids, pins = set(), set()
    for row in rows:
        gate.exact(row, ROW_FIELDS, 'original history closure reference')
        eid = row['exchange_id']
        require(ws.safe_case_id(eid) and eid.casefold() not in ids
                and all(ab.pin(row[k]) for k in ROW_FIELDS if k != 'exchange_id')
                and row['closed_exchange_sha256'] not in pins,
                'Invalid or duplicate original closure reference')
        ids.add(eid.casefold())
        pins.add(row['closed_exchange_sha256'])
    return {'format': SPEC, 'suite_sha256': suite_pin, 'exchanges': rows}


def _validate(pin, spec, spec_pin, entries, roots):
    gate.exact(spec, ('format', 'suite_sha256', 'exchanges'), 'closure history specification')
    require(ab.pin(spec_pin) and ab.digest(spec) == spec_pin
            and ws.same_json(spec, specification(pin, spec['exchanges'])),
            'Original history specification or independent digest changed')
    ids = {row['exchange_id'] for row in spec['exchanges']}
    require(isinstance(entries, dict) and set(entries) == ids,
            'Provide every declared closure and no undeclared exchanges')
    paths = []
    for row in spec['exchanges']:
        entry = entries[row['exchange_id']]
        gate.exact(entry, ENTRY_FIELDS, 'original closure custody')
        for field in ('exchange', 'returns'):
            path = ws.private_dir(entry[field])
            output.disjoint_outputs([path], [*roots.values(), *paths])
            paths.append(path)


def _current(roots, frozen):
    result = {}
    for member in frozen['members']:
        mid, wp = member['member_id'], member['workspace_sha256']
        _, _, _, inventory = batch._context(roots[mid], wp)
        result[mid] = inventory
    return result


def _receipt_map(rows):
    result = {}
    for row in rows:
        sid, pin = row['slot_id'], row['receipt_sha256']
        require(ab.pin(sid) and ab.pin(pin) and sid not in result,
                'Invalid exact terminal receipt inventory')
        result[sid] = pin
    return result


def _pair_rows(values):
    return [{'slot_id': sid, 'receipt_sha256': pin} for sid, pin in sorted(values.items())]


def _verify_entries(roots, frozen, pin, spec, entries, *, source_inputs, options):
    results = []
    for row in spec['exchanges']:
        eid = row['exchange_id']
        entry = entries[eid]
        closed = closure.verify(
            roots, frozen, pin, entry['exchange'], row['batch_planner_preview_sha256'],
            row['planner_export_sha256'], entry['returns'], entry['declarations'],
            entry['declaration_pins'], entry['closed'], row['closed_exchange_sha256'],
            source_inputs=source_inputs, options=options, confirmed=True)
        plan = planner._load(Path(entry['exchange']) / 'suite-batch.json')
        require(plan['suite_batch_sha256'] == closed['suite_batch_sha256'],
                'Closure and original batch plan differ')
        results.append((eid, closed, plan))
    return results


def _history(frozen, original, current):
    mids = [m['member_id'] for m in frozen['members']]
    require(bool(original) and set(current) == set(mids), 'Original history member population changed')
    known = {mid: {} for mid in mids}
    covered = {mid: {} for mid in mids}
    prior_interruptions = {mid: set() for mid in mids}
    initial = {mid: {} for mid in mids}
    between = {mid: {} for mid in mids}
    later_selected = {mid: set() for mid in mids}
    rows = []
    for index, (eid, closed, plan) in enumerate(original):
        require([m['member_id'] for m in closed['members']] == mids
                and [m['member_id'] for m in plan['members']] == mids,
                'Closed exchange member population or order changed')
        per_member = []
        for saved, planned in zip(closed['members'], plan['members']):
            mid, original_batch = saved['member_id'], planned['batch']
            baseline = _receipt_map(original_batch['baseline_inventory']['receipts'])
            selected = _receipt_map(saved['selected_receipts'])
            interrupted = set(original_batch['baseline_inventory']['interrupted_slot_ids'])
            require(not (set(baseline) & set(selected))
                    and not (set(baseline) & interrupted)
                    and not (set(selected) & interrupted),
                    'Original baseline, selected and interrupted slots overlap')
            require(all(baseline.get(sid) == receipt for sid, receipt in known[mid].items()),
                    'Declared history order does not preserve prior terminal receipts')
            require(not set(selected).intersection(covered[mid]),
                    'Selected slot appears in more than one closed exchange')
            new = {sid: value for sid, value in baseline.items() if sid not in known[mid]}
            if index == 0:
                initial[mid].update(new)
            else:
                between[mid].update(new)
            # Do not silently hide that an earlier declaration listed a
            # slot as interrupted before a later selected terminal attempt.
            reselected = prior_interruptions[mid].intersection(selected)
            later_selected[mid].update(reselected)
            prior_interruptions[mid].update(interrupted)
            known[mid].update(baseline)
            known[mid].update(selected)
            covered[mid].update(selected)
            per_member.append({
                'member_id': mid, 'baseline_terminal_receipts': len(baseline),
                'new_untracked_baseline_receipts': _pair_rows(new),
                'selected_terminal_receipts': len(selected),
                'baseline_declared_interrupted_slot_ids': sorted(interrupted),
                'previously_declared_interrupted_selected_now': sorted(reselected),
            })
        rows.append({
            'exchange_id': eid, 'closed_exchange_sha256': closed['closed_exchange_sha256'],
            'suite_batch_sha256': closed['suite_batch_sha256'],
            'terminal_provider_slot_count': closed['terminal_provider_slot_count'],
            'members': per_member,
        })
    members = []
    for mid in mids:
        actual = _receipt_map(current[mid]['receipts'])
        require(all(actual.get(sid) == receipt for sid, receipt in known[mid].items()),
                'Original declared receipt disappeared from current inventory')
        untracked_after = {sid: receipt for sid, receipt in actual.items() if sid not in known[mid]}
        uncovered = set(actual) - set(covered[mid])
        require(uncovered == set(initial[mid]) | set(between[mid]) | set(untracked_after),
                'Terminal receipt coverage accounting does not reconcile')
        require(len(actual) == len(covered[mid]) + len(uncovered), 'Invalid current receipt population')
        members.append({
            'member_id': mid,
            'current_inventory_sha256': ab.digest(current[mid]),
            'current_terminal_receipt_count': len(actual),
            'covered_terminal_receipt_count': len(covered[mid]),
            'uncovered_terminal_receipt_count': len(uncovered),
            'initial_baseline_untracked_receipts': _pair_rows(initial[mid]),
            'between_exchanges_untracked_receipts': _pair_rows(between[mid]),
            'after_last_exchange_untracked_receipts': _pair_rows(untracked_after),
            'current_interrupted_slot_ids': list(current[mid]['interrupted']),
            'ever_declared_interrupted_slot_ids': sorted(prior_interruptions[mid]),
            'previously_declared_interrupted_selected_later': sorted(later_selected[mid]),
        })
    return rows, members


def audit(roots, frozen, pin, spec, spec_pin, entries, *,
          source_inputs=None, options=None, confirmed=False):
    """Reconcile exact independently retained closures without changing attempts."""
    require(confirmed is True, 'Explicit private multi-exchange history inspection required')
    _validate(pin, spec, spec_pin, entries, roots)
    suite.verify(roots, frozen, pin, source_inputs=source_inputs, options=options)
    before = _current(roots, frozen)
    verified = _verify_entries(roots, frozen, pin, spec, entries,
                               source_inputs=source_inputs, options=options)
    rows, members = _history(frozen, verified, before)
    total = sum(m['current_terminal_receipt_count'] for m in members)
    covered = sum(m['covered_terminal_receipt_count'] for m in members)
    missing = sum(m['uncovered_terminal_receipt_count'] for m in members)
    require(total == covered + missing
            and covered == sum(r['terminal_provider_slot_count'] for r in rows),
            'Closure history population does not reconcile')
    interrupted = sum(len(m['current_interrupted_slot_ids']) for m in members)
    previously_interrupted = sum(len(m['previously_declared_interrupted_selected_later']) for m in members)
    require(_current(roots, frozen) == before
            and ab.digest(spec) == spec_pin, 'Original inventory or history declaration changed during audit')
    suite.verify(roots, frozen, pin, source_inputs=source_inputs, options=options)
    body = {
        'format': FORMAT, 'suite_sha256': pin, 'history_specification_sha256': spec_pin,
        'declared_exchange_count': len(rows), 'exchanges': rows, 'members': members,
        'current_terminal_provider_slots': total,
        'covered_terminal_provider_slots': covered, 'uncovered_terminal_provider_slots': missing,
        'current_interrupted_provider_slots': interrupted,
        'previously_declared_interrupted_selected_later': previously_interrupted,
        'all_current_terminal_receipts_covered': missing == 0,
        'decision': ('additional_evidence_required' if missing or interrupted or previously_interrupted
                     else 'closed_exchange_coverage_review_required'),
        'declared_order_receipt_continuity_verified': True,
        'trusted_chronology_verified': False, 'historical_interruption_attested': False,
        'complete_planned_attempt_population_verified': False,
        'provider_transmission_verified': False, 'business_outcomes_verified': False,
        'execution_authorized': False,
        'interpretation': 'Coverage is over current terminal local receipts, not all planned slots. '
                          'Declared order must preserve prior receipts but is not a trusted timeline. '
                          'Untracked receipts remain visible; historical interruptions are declarations. '
                          'No receipt coverage result establishes task success or authority.',
    }
    result = {**body, 'closed_exchange_history_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _load_entries(path, spec):
    index = planner._load(path)
    require(isinstance(index, dict) and set(index) == {r['exchange_id'] for r in spec['exchanges']},
            'Exact private closure index required')
    entries, protected = {}, [path]
    for eid, row in index.items():
        gate.exact(row, ENTRY_FIELDS, 'private closure index entry')
        protected.extend(Path(v) for v in row.values())
        entries[eid] = {k: Path(v) if k in ('exchange', 'returns') else planner._load(v)
                        for k, v in row.items()}
    return entries, protected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('members', 'suite', 'specification', 'index'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('suite', 'specification'):
        parser.add_argument('--' + name + '-sha256', required=True)
    parser.add_argument('--review-ready', action='store_true')
    parser.add_argument('--confirm-local', action='store_true', required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--output', type=Path)
    group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        frozen, spec = planner._load(a.suite), planner._load(a.specification)
        roots, _, sources = suite._load_members(frozen['specification'], a.members, reviewing=a.review_ready)
        if sources is not None:
            sources = {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
                       for mid, row in sources.items()}
        options, _ = source._local_checkers() if sources is not None else (None, None)
        entries, protected = _load_entries(a.index, spec)
        target = a.output or a.verify_report
        output.disjoint_outputs([target], [a.members, a.suite, a.specification, *protected])
        result = audit(roots, frozen, a.suite_sha256, spec, a.specification_sha256, entries,
                       source_inputs=sources, options=options, confirmed=True)
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive history report')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved history differs from exact current recomputation')
        print(result['closed_exchange_history_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Closure history refused; inspect original closures, declared order and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
