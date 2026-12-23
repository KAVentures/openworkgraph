"""Managed open-exchange return preflight and approved receipt import.

The original matched batch importer remains authoritative. The managed
head and local cooperative lock prevent use of stale or unrelated exchanges
through this wrapper. No request is sent, retried, or automatically closed.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_exchange_ledger as ledger
from . import task_context_pilot_exchange_store as store
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_suite_batch as sb
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

PREFLIGHT = 'openworkgraph.task-context-managed-return-preflight.v1'
RESULT = 'openworkgraph.task-context-managed-return-import.v1'
require = ab.require


@replay.unchanged_sources
def _open(roots, frozen, pin, directory, head_pin, *, locked, source_inputs, options):
    head, pending, total = store._snapshot(directory, pin, locked=locked, expected=head_pin)
    require(pending is None, 'Unfinished export intent requires independent recovery')
    audit = store._audit(roots, frozen, pin, directory, head,
                         source_inputs=source_inputs, options=options)
    outstanding = audit['outstanding_exchange']
    require(outstanding is not None, 'No original open exchange in current managed head')
    require(outstanding['state'] in ('outstanding_no_local_receipts', 'partially_returned',
                                     'terminal_awaiting_independent_closure'),
            'Original live exchange baseline conflict requires manual review')
    ref = head['ledger']['exchanges'][-1]
    require(ref['exchange_id'] == outstanding['exchange_id']
            and ref['closed_exchange_sha256'] is None, 'Original open exchange identity changed')
    exchange = ws.private_dir(head['index'][ref['exchange_id']]['exchange'])
    plan = planner._load(exchange / 'suite-batch.json')
    require(plan['suite_batch_sha256'] == outstanding['suite_batch_sha256'],
            'Original open exchange plan changed')
    planner.verify_export(roots, frozen, pin, exchange,
                          ref['batch_planner_preview_sha256'], ref['planner_export_sha256'],
                          source_inputs=source_inputs, options=options, confirmed=True)
    require(store._snapshot(directory, pin, locked=locked, expected=head_pin) == (head, pending, total),
            'Managed store changed during return inspection')
    return head, audit, ref, exchange, plan


def _derive(roots, frozen, pin, directory, head_pin, returns, declarations, declaration_pins, *,
            locked, source_inputs, options):
    original = _open(roots, frozen, pin, directory, head_pin, locked=locked,
                     source_inputs=source_inputs, options=options)
    head, audit, ref, exchange, plan = original
    returns = ws.private_dir(returns)
    output.disjoint_outputs([returns], [directory, *roots.values(), *store._paths(head['index'])])
    opts = {'source_inputs': source_inputs, 'options': options, 'confirmed': True}
    args = (roots, frozen, pin, plan, plan['suite_batch_sha256'], exchange / 'requests',
            returns, declarations, declaration_pins)
    preflight = sb.preflight(*args, **opts)
    require(preflight['suite_batch_sha256'] == plan['suite_batch_sha256']
            and {r['member_id']: r['preflight']['workspace_inventory_sha256']
                 for r in preflight['member_preflights']} == audit['member_inventory_digests'],
            'Original return preflight and ledger inventory differ')
    counts = preflight['provider_slot_counts']
    require(sum(counts.values()) == plan['planned_provider_slot_count'],
            'Original open exchange return population changed')
    require(_open(roots, frozen, pin, directory, head_pin, locked=locked,
                  source_inputs=source_inputs, options=options) == original,
            'Original managed open exchange changed during preflight')
    body = {
        'format': PREFLIGHT, 'suite_sha256': pin, 'managed_revision_sha256': head_pin,
        'exchange_id': ref['exchange_id'], 'planner_export_sha256': ref['planner_export_sha256'],
        'suite_batch_sha256': plan['suite_batch_sha256'],
        'exchange_ledger_audit_sha256': audit['exchange_ledger_audit_sha256'],
        'member_inventory_digests': audit['member_inventory_digests'],
        'return_declaration_pins': dict(declaration_pins),
        'original_suite_preflight': preflight, 'provider_slot_counts': counts,
        'selected_provider_slot_count': plan['planned_provider_slot_count'],
        'import_would_add_receipts': counts['ready_for_import'] > 0,
        'all_declared_returns_already_imported': counts['ready_for_import'] == 0,
        'independent_closure_still_required': True,
        'provider_transmission_verified': False, 'execution_authorized': False,
        'interpretation': 'Original live return preflight under the exact managed head. '
                          'Pending slots remain pending; this does not authorize resending requests.',
    }
    result = store._with_digest(body, 'managed_return_preflight_sha256')
    return result, args


def preflight(roots, frozen, pin, directory, head_pin, returns, declarations, declaration_pins, *,
              source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and ab.pin(head_pin),
            'Explicit private managed return inspection and current head digest required')
    result, _ = _derive(roots, frozen, pin, directory, head_pin, returns, declarations,
                        declaration_pins, locked=False, source_inputs=source_inputs, options=options)
    return result


def import_approved(roots, frozen, pin, directory, head_pin, returns, declarations, declaration_pins,
                    preflight_pin, *, source_inputs=None, options=None, confirmed=False):
    """Import only exact original returned attempts after independent preflight."""
    require(confirmed is True and ab.pin(head_pin) and ab.pin(preflight_pin),
            'Explicit managed import and independent preflight digest required')
    opts = {'source_inputs': source_inputs, 'options': options, 'confirmed': True}
    with store._lock(directory) as root:
        before, args = _derive(roots, frozen, pin, root, head_pin, returns, declarations,
                               declaration_pins, locked=True, source_inputs=source_inputs,
                               options=options)
        require(before['managed_return_preflight_sha256'] == preflight_pin,
                'Managed return preflight changed; inspect current original returns again')
        original = sb.import_returns(*args, before['original_suite_preflight']['suite_preflight_sha256'],
                                     **opts)
        after, _ = _derive(roots, frozen, pin, root, head_pin, returns, declarations,
                           declaration_pins, locked=True, source_inputs=source_inputs, options=options)
        require(original['final_suite_preflight_sha256']
                == after['original_suite_preflight']['suite_preflight_sha256']
                and original['final_provider_slot_counts'] == after['provider_slot_counts']
                and after['provider_slot_counts']['ready_for_import'] == 0,
                'Original managed import and final preflight differ')
        counts = before['provider_slot_counts']
        final = after['provider_slot_counts']
        require(final['already_imported_exactly'] == counts['already_imported_exactly'] + counts['ready_for_import']
                and final['pending'] == counts['pending']
                and before['return_declaration_pins'] == after['return_declaration_pins'],
                'Original imported and pending receipt populations changed')
        body = {
            'format': RESULT, 'suite_sha256': pin, 'managed_revision_sha256': head_pin,
            'exchange_id': before['exchange_id'], 'suite_batch_sha256': before['suite_batch_sha256'],
            'approved_managed_preflight_sha256': preflight_pin,
            'final_managed_preflight_sha256': after['managed_return_preflight_sha256'],
            'original_suite_import_receipt': original,
            'newly_imported_provider_slot_count': counts['ready_for_import'],
            'final_provider_slot_counts': final, 'return_declaration_pins': after['return_declaration_pins'],
            'member_inventory_digests': after['member_inventory_digests'],
            'independent_closure_still_required': True,
            'all_selected_slots_terminal': final['pending'] == 0,
            'atomic_import_verified': False, 'provider_transmission_verified': False,
            'business_outcomes_verified': False, 'execution_authorized': False,
            'interpretation': 'Exact original returned receipt import only. The managed head remains open. '
                              'A partial filesystem failure requires a new preflight and manual '
                              'interruption review, never automatic retry.',
        }
        return store._with_digest(body, 'managed_return_import_sha256')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preflight', 'import-approved'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite', 'store', 'returns', 'declarations', 'declaration-pins'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('suite', 'head'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'preflight':
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
        else:
            p.add_argument('--preflight-sha256', required=True)
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        frozen = planner._load(a.suite)
        roots, _, sources = suite._load_members(frozen['specification'], a.members)
        options, _ = source._local_checkers() if sources is not None else (None, None)
        opts = {'source_inputs': sources, 'options': options, 'confirmed': True}
        protected = [a.members, a.suite, a.returns, a.declarations, a.declaration_pins]
        output.disjoint_outputs([a.store], protected)
        head, pending, _ = store._snapshot(a.store, a.suite_sha256, expected=a.head_sha256)
        require(pending is None, 'Unfinished export intent requires independent recovery')
        target = a.output or getattr(a, 'verify_report', None)
        output.disjoint_outputs([target], [*protected, a.store, *store._paths(head['index'])])
        # Refuse an unavailable output path before any original receipt import.
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive return report')
        args = (roots, frozen, a.suite_sha256, a.store, a.head_sha256, a.returns,
                planner._load(a.declarations), planner._load(a.declaration_pins))
        if a.command == 'preflight':
            result = preflight(*args, **opts)
            digest = result['managed_return_preflight_sha256']
        else:
            result = import_approved(*args, a.preflight_sha256, **opts)
            digest = result['managed_return_import_sha256']
        if a.output:
            ledger._save_new(target, result)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == ws.json_bytes(result),
                    'Saved managed return preflight differs from exact current recomputation')
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Managed return refused or interrupted; inspect original receipts before proceeding.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
