"""Project an exact closed managed exchange store into original history review.

No closure is synthesized. The original managed head and every independently
retained closure must reproduce. Uncovered receipts and interruptions remain
visible through the original history acceptance contract.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_history as history
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_exchange_store as store
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.task-context-managed-history-bundle.v1'
FILES = ('history-specification.json', 'closure-index.json', 'history-review.json',
         'history-bundle.json')
require = ab.require


def _derive(roots, frozen, pin, directory, head_pin, *, source_inputs, options):
    directory = ws.private_dir(directory)
    head, pending, _ = store._snapshot(directory, pin, expected=head_pin)
    require(pending is None and bool(head['ledger']['exchanges'])
            and all(row['closed_exchange_sha256'] is not None
                    for row in head['ledger']['exchanges']),
            'Every declared exchange must be independently closed with no pending intent')
    opts = {'source_inputs': source_inputs, 'options': options, 'confirmed': True}
    current = store.inspect(roots, frozen, pin, directory, head_pin, **opts)
    require(current['pending_export_intent'] is None
            and current['ledger_audit']['outstanding_exchange'] is None,
            'Managed store has unresolved export custody')
    specification = history.specification(pin, head['ledger']['exchanges'])
    index = head['index']
    entries = store._entries(index)
    report = history.audit(roots, frozen, pin, specification, ab.digest(specification),
                           entries, **opts)
    require({row['member_id']: row['current_inventory_sha256'] for row in report['members']}
            == current['ledger_audit']['member_inventory_digests'],
            'Original history and managed ledger use different receipt inventories')
    require(report['declared_exchange_count'] == len(specification['exchanges'])
            and [r['closed_exchange_sha256'] for r in report['exchanges']]
            == [r['closed_exchange_sha256'] for r in specification['exchanges']],
            'Original history does not preserve exact managed closure population')
    require(store.inspect(roots, frozen, pin, directory, head_pin, **opts) == current
            and store._snapshot(directory, pin, expected=head_pin)[0] == head,
            'Managed exchange store changed during history projection')
    body = {
        'format': FORMAT, 'suite_sha256': pin, 'managed_revision_sha256': head_pin,
        'managed_revision_sequence': head['sequence'],
        'exchange_ledger_sha256': ab.digest(head['ledger']),
        'managed_store_status_sha256': current['store_status_sha256'],
        'history_specification_sha256': ab.digest(specification),
        'closure_index_sha256': ab.digest(index),
        'closed_exchange_history_sha256': report['closed_exchange_history_sha256'],
        'declared_exchange_count': report['declared_exchange_count'],
        'current_terminal_provider_slots': report['current_terminal_provider_slots'],
        'covered_terminal_provider_slots': report['covered_terminal_provider_slots'],
        'uncovered_terminal_provider_slots': report['uncovered_terminal_provider_slots'],
        'current_interrupted_provider_slots': report['current_interrupted_provider_slots'],
        'previously_declared_interrupted_selected_later':
            report['previously_declared_interrupted_selected_later'],
        'original_history_decision': report['decision'],
        'all_current_terminal_receipts_covered': report['all_current_terminal_receipts_covered'],
        'complete_planned_attempt_population_verified': False,
        'trusted_chronology_verified': False, 'provider_transmission_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Original history projection only. Closed managed exchanges do not prove '
                          'that all planned attempts were collected or all external requests declared. '
                          'The original history and independent suite acceptance remain required.',
    }
    receipt = {**body, 'managed_history_bundle_sha256': ab.digest(body)}
    ws.json_bytes(receipt)
    return head, (specification, index, report, receipt)


def _protected(roots, directory, head):
    return [directory, *roots.values(), *store._paths(head['index'])]


def export(roots, frozen, pin, directory, head_pin, destination, *,
           source_inputs=None, options=None, confirmed=False):
    """Create exclusive private history inputs using the original closed head."""
    require(confirmed is True and ab.pin(head_pin),
            'Explicit private history projection and current head digest required')
    head, values = _derive(roots, frozen, pin, directory, head_pin,
                           source_inputs=source_inputs, options=options)
    destination = Path(destination)
    ws.private_dir(destination.parent)
    output.disjoint_outputs([destination], _protected(roots, directory, head))
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive history bundle directory')
    destination.mkdir(mode=0o700)
    for name, value in zip(FILES, values):
        collector.save(destination / name, ws.json_bytes(value))
    require(verify(roots, frozen, pin, directory, head_pin, destination,
                   values[-1]['managed_history_bundle_sha256'], source_inputs=source_inputs,
                   options=options, confirmed=True) == values[-1],
            'Managed history bundle did not reproduce')
    return values[-1]


def verify(roots, frozen, pin, directory, head_pin, bundle, bundle_pin, *,
           source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and ab.pin(head_pin) and ab.pin(bundle_pin),
            'Explicit independent managed history bundle and head digests required')
    head, values = _derive(roots, frozen, pin, directory, head_pin,
                           source_inputs=source_inputs, options=options)
    bundle = ws.private_dir(bundle)
    output.disjoint_outputs([bundle], _protected(roots, directory, head))
    ws.exact_names(bundle, FILES)
    require(values[-1]['managed_history_bundle_sha256'] == bundle_pin,
            'Original history bundle differs from independently retained digest')
    for name, value in zip(FILES, values):
        require(batch._private_bytes(bundle / name, ws.MAX_JSON) == ws.json_bytes(value),
                'Retained history bundle file differs from exact current recomputation')
    require(store._snapshot(directory, pin, expected=head_pin)[0] == head,
            'Managed store changed during bundle verification')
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
        result = export(*args, **opts) if a.command == 'export' else verify(
            *args, a.bundle_sha256, **opts)
        print(result['managed_history_bundle_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Managed history bundle refused; inspect exact current head and original closures.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
