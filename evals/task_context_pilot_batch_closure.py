"""Close fully returned matched exchanges and verify their retained history.

The original live importer still refuses unrelated attempts. Historical
verification is read-only and reconstructs the closed inventory subset
from independently pinned artifacts. No timestamp, historical interruption,
provider transmission, business outcome, or permission is attested.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_suite_batch as sb
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.task-context-closed-matched-exchange.v1'
require = ab.require


def _historical_member(root, workspace_pin, frozen, pin):
    """Verify immutable original plan and the surviving baseline receipt subset."""
    artifacts, slots, raw, current = batch._verify_plan(root, workspace_pin, frozen, pin)
    baseline = frozen['baseline_inventory']
    old = {r['slot_id']: r['receipt_sha256'] for r in baseline['receipts']}
    now = {r['slot_id']: r['receipt_sha256'] for r in current['receipts']}
    require(all(now.get(sid) == receipt for sid, receipt in old.items()),
            'Original baseline receipt missing or changed')
    require(set(raw) <= set(now) and not set(raw).intersection(current['interrupted']),
            'Closed exchange requires every selected terminal receipt')
    return artifacts, slots, raw, current


def _snapshot(current, original_batch):
    """Project the exact closing inventory, not unrelated subsequent attempts.

    The original interrupted IDs are retained declarations from the frozen
    baseline. Their past presence cannot be re-observed from a later store.
    """
    baseline = original_batch['baseline_inventory']
    old_ids = {row['slot_id'] for row in baseline['receipts']}
    selected_ids = {row['slot_id'] for row in original_batch['slots']}
    ids = old_ids | selected_ids
    return {
        'rows': [r for r in current['rows'] if r['slot_id'] in ids],
        'interrupted': list(baseline['interrupted_slot_ids']),
        'snapshots': [r for r in current['snapshots'] if r['slot_id'] in ids],
        'receipts': [r for r in current['receipts'] if r['slot_id'] in ids],
    }


def _inventory(roots, frozen, pin, exchange, preview_pin, export_pin, returns,
               declarations, declaration_pins, *, source_inputs, options, historical):
    exchange, returns = ws.private_dir(exchange), ws.private_dir(returns)
    output.disjoint_outputs([exchange, returns], list(roots.values()))
    output.disjoint_outputs([exchange], [returns])
    verifier = _historical_member if historical else batch._verify
    exported = planner._verify_export(
        roots, frozen, pin, exchange, preview_pin, export_pin,
        member_verifier=verifier, source_inputs=source_inputs, options=options, confirmed=True)
    plan = planner._load(exchange / 'suite-batch.json')
    pp = exported['suite_batch_sha256']
    members = sb._verify_plan(roots, frozen, pin, plan, pp, member_verifier=verifier,
                              source_inputs=source_inputs, options=options)
    require(isinstance(declarations, dict) and set(declarations) == set(members)
            and isinstance(declaration_pins, dict) and set(declaration_pins) == set(members)
            and all(ab.pin(v) for v in declaration_pins.values()),
            'Complete independently pinned return declarations required')
    ws.exact_names(returns, members)
    reports, member_results, total = [], [], 0
    for mid, row in members.items():
        b, wp = row['batch'], row['workspace_sha256']
        artifacts, slots, raw, current = verifier(roots[mid], wp, b, b['batch_sha256'])
        batch._request_inventory(exchange / 'requests' / mid, raw)
        indexed, responses, expected = batch._read_returns(
            b, b['batch_sha256'], declarations[mid], declaration_pins[mid],
            returns / mid, artifacts, raw)
        require(set(expected) == set(raw), 'Cannot close an exchange with pending returns')
        actual = {r['slot_id']: r for r in current['receipts'] if r['slot_id'] in raw}
        require(set(actual) == set(expected)
                and all(ws.same_json(actual[sid], receipt) for sid, receipt in expected.items()),
                'Closed exchange return differs from retained terminal receipt')
        total += sum(len(v) for v in responses.values() if v is not None)
        require(total <= sb.MAX_TOTAL_RETURN_BYTES, 'Closed suite response budget exceeded')
        snapshot = _snapshot(current, b)
        if not historical:
            require(ws.same_json(current, snapshot),
                    'Closing inventory differs from original live exchange baseline')
        final = batch._projection(b, b['batch_sha256'], declaration_pins[mid],
                                  indexed, expected, actual, snapshot)
        require(final['counts'] == {'already_imported_exactly': len(slots),
                                    'ready_for_import': 0, 'pending': 0},
                'Every selected slot must have a matching terminal receipt')
        reports.append({'member_id': mid, 'preflight': final})
        member_results.append({
            'member_id': mid, 'workspace_sha256': wp, 'batch_sha256': b['batch_sha256'],
            'returns_sha256': declaration_pins[mid],
            'baseline_inventory_sha256': b['baseline_inventory_sha256'],
            'closing_inventory_sha256': final['workspace_inventory_sha256'],
            'closing_preflight_sha256': final['preflight_sha256'],
            'selected_receipts': [{'slot_id': s['slot_id'],
                                   'status': expected[s['slot_id']]['status'],
                                   'receipt_sha256': expected[s['slot_id']]['receipt_sha256']}
                                  for s in slots],
            'baseline_interrupted_slot_ids': b['baseline_inventory']['interrupted_slot_ids'],
        })
        require(verifier(roots[mid], wp, b, b['batch_sha256'])[3] == current
                and batch._read_returns(b, b['batch_sha256'], declarations[mid], declaration_pins[mid],
                                        returns / mid, artifacts, raw) == (indexed, responses, expected),
                'Retained exchange changed during inspection')
        batch._request_inventory(exchange / 'requests' / mid, raw)
    final = sb._result(plan, pp, reports)
    if not historical:
        live = sb.preflight(roots, frozen, pin, plan, pp, exchange / 'requests', returns,
                            declarations, declaration_pins, source_inputs=source_inputs,
                            options=options, confirmed=True)
        require(ws.same_json(final, live), 'Closing projection differs from original live preflight')
    return plan, final, member_results, total


def _derive(roots, frozen, pin, exchange, preview_pin, export_pin, returns,
            declarations, declaration_pins, *, source_inputs, options, historical):
    plan, final, members, total = _inventory(
        roots, frozen, pin, exchange, preview_pin, export_pin, returns, declarations,
        declaration_pins, source_inputs=source_inputs, options=options, historical=historical)
    body = {
        'format': FORMAT, 'suite_sha256': pin, 'batch_planner_preview_sha256': preview_pin,
        'planner_export_sha256': export_pin, 'suite_batch_sha256': plan['suite_batch_sha256'],
        'closing_suite_preflight_sha256': final['suite_preflight_sha256'],
        'selected_tuple_count': plan['matched_tuple_count'],
        'terminal_provider_slot_count': final['provider_slot_counts']['already_imported_exactly'],
        'retained_response_bytes': total, 'members': members,
        'all_selected_terminal_receipts_match': True,
        'historical_interruption_attested': False, 'trusted_closing_time_verified': False,
        'provider_transmission_verified': False, 'execution_order_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Closed selected receipt population only. Later unrelated attempts do not '
                          'change this independently retained record. Baseline interrupted IDs are '
                          'original declarations, not re-observed historical facts. Terminal receipts '
                          'are not independently graded task outcomes.',
    }
    result = {**body, 'closed_exchange_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def close(roots, frozen, pin, exchange, preview_pin, export_pin, returns, declarations,
          declaration_pins, *, source_inputs=None, options=None, confirmed=False):
    """Create a closure only while the original live exchange is consistent."""
    require(confirmed is True, 'Explicit private closure inspection required')
    args = (roots, frozen, pin, exchange, preview_pin, export_pin, returns, declarations, declaration_pins)
    opts = {'source_inputs': source_inputs, 'options': options}
    result = _derive(*args, historical=False, **opts)
    require(_derive(*args, historical=True, **opts) == result,
            'Closing receipt history does not reproduce')
    return result


@replay.unchanged_sources
def verify(roots, frozen, pin, exchange, preview_pin, export_pin, returns, declarations,
           declaration_pins, closed, closed_pin, *, source_inputs=None, options=None, confirmed=False):
    """Recompute a previously closed exchange against retained historical artifacts."""
    require(confirmed is True and isinstance(closed, dict) and ab.pin(closed_pin)
            and closed.get('closed_exchange_sha256') == closed_pin
            and ab.digest({k: v for k, v in closed.items() if k != 'closed_exchange_sha256'}) == closed_pin,
            'Explicit historical inspection and independent closure digest required')
    args = (roots, frozen, pin, exchange, preview_pin, export_pin, returns, declarations, declaration_pins)
    opts = {'source_inputs': source_inputs, 'options': options, 'historical': True}
    result = _derive(*args, **opts)
    require(ws.same_json(result, closed) and _derive(*args, **opts) == result,
            'Original closed exchange no longer reproduces')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('close', 'verify'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite', 'exchange', 'returns', 'declarations', 'declaration-pins'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('suite', 'preview', 'export'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'close':
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--closed', type=Path, required=True)
            p.add_argument('--closed-sha256', required=True)
            p.add_argument('--review-ready', action='store_true')
    a = parser.parse_args(argv)
    try:
        frozen = planner._load(a.suite)
        roots, _, sources = suite._load_members(frozen['specification'], a.members,
                                                reviewing=getattr(a, 'review_ready', False))
        if sources is not None:
            sources = {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
                       for mid, row in sources.items()}
        options, _ = source._local_checkers() if sources is not None else (None, None)
        args = (roots, frozen, a.suite_sha256, a.exchange, a.preview_sha256,
                a.export_sha256, a.returns, planner._load(a.declarations),
                planner._load(a.declaration_pins))
        opts = {'source_inputs': sources, 'options': options, 'confirmed': True}
        protected = [a.members, a.suite, a.exchange, a.returns, a.declarations, a.declaration_pins]
        if a.command == 'close':
            output.disjoint_outputs([a.output], protected)
            ws.private_dir(a.output.parent)
            require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive closure')
            result = close(*args, **opts)
            collector.save(a.output, ws.json_bytes(result))
        else:
            output.disjoint_outputs([a.closed], protected)
            result = verify(*args, planner._load(a.closed), a.closed_sha256, **opts)
            require(batch._private_bytes(a.closed, ws.MAX_JSON) == ws.json_bytes(result),
                    'Saved closure differs from exact canonical report')
        print(result['closed_exchange_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Matched closure refused; inspect exact original export, returns and receipts.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
