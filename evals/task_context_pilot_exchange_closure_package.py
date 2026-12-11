"""Prepare and independently approve a managed exchange closure package.

The original live closing report and return declarations are retained as
canonical private artifacts. Actual response files remain at their original
location. Recording is explicit, under the managed cooperative lock. Later
verification reuses the original historical verifier without reopening import.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_closure as closure
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_exchange_return as returns_tool
from . import task_context_pilot_exchange_store as store
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.task-context-managed-closure-package.v1'
FILES = ('declarations.json', 'declaration-pins.json', 'closed.json',
         'closure-entry.json', 'closure-package.json')
require = ab.require


def _entry(bundle, exchange, returns):
    return {'exchange': str(Path(exchange).resolve()), 'returns': str(Path(returns).resolve()),
            'declarations': str((bundle / FILES[0]).resolve()),
            'declaration_pins': str((bundle / FILES[1]).resolve()),
            'closed': str((bundle / FILES[2]).resolve())}


def _receipt(head, ref, report, pins, entry):
    return store._with_digest({
        'format': FORMAT, 'suite_sha256': head['suite_sha256'],
        'managed_parent_revision_sha256': head['revision_sha256'],
        'managed_parent_sequence': head['sequence'],
        'exchange_id': ref['exchange_id'],
        'planner_export_sha256': ref['planner_export_sha256'],
        'batch_planner_preview_sha256': ref['batch_planner_preview_sha256'],
        'suite_batch_sha256': report['suite_batch_sha256'],
        'original_closed_exchange_sha256': report['closed_exchange_sha256'],
        'original_closing_preflight_sha256': report['closing_suite_preflight_sha256'],
        'return_declaration_pins': dict(pins),
        'closure_entry_sha256': ab.digest(entry),
        'terminal_provider_slot_count': report['terminal_provider_slot_count'],
        'retained_response_bytes': report['retained_response_bytes'],
        'original_terminal_receipt_population_reconciled': True,
        'provider_transmission_verified': False, 'trusted_chronology_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Private exact receipt closure package only. Independent approval '
                          'and a managed revision are separate from preparing this package. '
                          'No task quality, reviewer identity, permission or deployment is attested.',
    }, 'managed_closure_package_sha256')


def _derive(roots, frozen, pin, directory, head_pin, returns, declarations, declaration_pins, bundle, *,
            locked, source_inputs, options):
    opts = {'source_inputs': source_inputs, 'options': options}
    head, audit, ref, exchange, plan = returns_tool._open(
        roots, frozen, pin, directory, head_pin, locked=locked, **opts)
    require(audit['outstanding_exchange']['state'] == 'terminal_awaiting_independent_closure',
            'Original open exchange must have every selected terminal receipt')
    returns = ws.private_dir(returns)
    protected = [directory, *roots.values(), *store._paths(head['index'])]
    output.disjoint_outputs([returns], protected)
    output.disjoint_outputs([bundle], [*protected, returns])
    preflight, _ = returns_tool._derive(roots, frozen, pin, directory, head_pin,
                                       returns, declarations, declaration_pins, locked=locked, **opts)
    require(preflight['provider_slot_counts'] == {
        'already_imported_exactly': plan['planned_provider_slot_count'],
        'ready_for_import': 0, 'pending': 0}, 'Every original declared return must be imported exactly')
    report = closure.close(roots, frozen, pin, exchange, ref['batch_planner_preview_sha256'],
                           ref['planner_export_sha256'], returns, declarations,
                           declaration_pins, confirmed=True, **opts)
    require(report['closing_suite_preflight_sha256']
            == preflight['original_suite_preflight']['suite_preflight_sha256']
            and report['terminal_provider_slot_count'] == plan['planned_provider_slot_count'],
            'Original live closure and managed preflight differ')
    entry = _entry(bundle, exchange, returns)
    receipt = _receipt(head, ref, report, declaration_pins, entry)
    require(returns_tool._open(roots, frozen, pin, directory, head_pin, locked=locked, **opts)
            == (head, audit, ref, exchange, plan), 'Original managed exchange changed during closure')
    return declarations, declaration_pins, report, entry, receipt


def _read_bundle(bundle):
    bundle = ws.private_dir(bundle)
    ws.exact_names(bundle, FILES)
    values = tuple(store._read(bundle / name)[0] for name in FILES)
    return bundle, values


def _check_saved(saved, expected, package_pin):
    require(ab.pin(package_pin)
            and expected[-1]['managed_closure_package_sha256'] == package_pin
            and all(ws.same_json(a, b) for a, b in zip(saved, expected)),
            'Original closure package or independently retained digest changed')


def prepare(roots, frozen, pin, directory, head_pin, returns, declarations, declaration_pins, bundle, *,
            source_inputs=None, options=None, confirmed=False):
    """Retain the complete original closure without recording a revision."""
    require(confirmed is True and ab.pin(head_pin),
            'Explicit private closure inspection and current head digest required')
    bundle = Path(bundle)
    ws.private_dir(bundle.parent)
    require(not bundle.exists() and not bundle.is_symlink(),
            'Use a new exclusive closure package directory')
    opts = {'source_inputs': source_inputs, 'options': options}
    values = _derive(roots, frozen, pin, directory, head_pin, returns, declarations,
                     declaration_pins, bundle, locked=False, **opts)
    bundle.mkdir(mode=0o700)
    for name, value in zip(FILES, values):
        collector.save(bundle / name, ws.json_bytes(value))
    verify_open(roots, frozen, pin, directory, head_pin, bundle,
                values[-1]['managed_closure_package_sha256'], confirmed=True, **opts)
    return values[-1]


def _verify_open(roots, frozen, pin, directory, head_pin, bundle, package_pin, *,
                 locked, source_inputs, options):
    bundle, saved = _read_bundle(bundle)
    declarations, pins, _, entry, _ = saved
    expected = _derive(roots, frozen, pin, directory, head_pin, entry['returns'], declarations,
                       pins, bundle, locked=locked, source_inputs=source_inputs, options=options)
    _check_saved(saved, expected, package_pin)
    return expected


def verify_open(roots, frozen, pin, directory, head_pin, bundle, package_pin, *,
                source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and ab.pin(head_pin) and ab.pin(package_pin),
            'Explicit independent closure package and current head digests required')
    return _verify_open(roots, frozen, pin, directory, head_pin, bundle, package_pin,
                        locked=False, source_inputs=source_inputs, options=options)[-1]


def record_approved(roots, frozen, pin, directory, head_pin, bundle, package_pin, *,
                    source_inputs=None, options=None, confirmed=False):
    """Record only a separately approved exact live closure package."""
    require(confirmed is True and ab.pin(head_pin) and ab.pin(package_pin),
            'Explicit independent closure approval and current head required')
    opts = {'source_inputs': source_inputs, 'options': options}
    with store._lock(directory) as root:
        _, _, report, entry, receipt = _verify_open(
            roots, frozen, pin, root, head_pin, bundle, package_pin, locked=True, **opts)
        result = store._record_closure_locked(
            roots, frozen, pin, root, head_pin, entry, report['closed_exchange_sha256'], **opts)
        require(result['parent_revision_sha256'] == head_pin
                and result['transition'] == 'record_closure'
                and result['index'][receipt['exchange_id']] == entry,
                'Original managed closure revision differs from approved package')
        return result


def verify_recorded(roots, frozen, pin, directory, current_head_pin, bundle, package_pin, *,
                    source_inputs=None, options=None, confirmed=False):
    """Verify exact original recorded closure against a later managed head.

    The retained package binds its original parent revision. This path does
    not call the live importer or allow another closure to be recorded.
    """
    require(confirmed is True and ab.pin(current_head_pin) and ab.pin(package_pin),
            'Explicit current head and historical package digests required')
    directory = ws.private_dir(directory)
    head, pending, total = store._snapshot(directory, pin, expected=current_head_pin)
    bundle, saved = _read_bundle(bundle)
    declarations, pins, report, entry, receipt = saved
    sequence = receipt['managed_parent_sequence']
    require(type(sequence) is int and 0 <= sequence < head['sequence'],
            'Package must have a subsequent recorded managed revision')
    parent = store._read(directory / 'revisions' / store._name(sequence))[0]
    recorded = store._read(directory / 'revisions' / store._name(sequence + 1))[0]
    require(parent['revision_sha256'] == receipt['managed_parent_revision_sha256']
            and recorded['parent_revision_sha256'] == parent['revision_sha256']
            and recorded['transition'] == 'record_closure'
            and bool(parent['ledger']['exchanges']), 'Original closure revision chain changed')
    ref = parent['ledger']['exchanges'][-1]
    eid = ref['exchange_id']
    require(ref['closed_exchange_sha256'] is None
            and recorded['ledger']['exchanges'][-1]['exchange_id'] == eid
            and recorded['ledger']['exchanges'][-1]['closed_exchange_sha256']
            == report['closed_exchange_sha256']
            and recorded['index'][eid] == head['index'][eid] == entry,
            'Managed revision does not retain the exact approved closure package')
    expected_entry = _entry(bundle, parent['index'][eid]['exchange'], entry['returns'])
    require(ws.same_json(entry, expected_entry), 'Retained closure package custody path changed')
    output.disjoint_outputs([bundle], [directory, *roots.values(),
                                       parent['index'][eid]['exchange'], entry['returns']])
    opts = {'source_inputs': source_inputs, 'options': options}
    audit = store._audit(roots, frozen, pin, directory, head, **opts)
    verified = closure.verify(roots, frozen, pin, entry['exchange'],
                              ref['batch_planner_preview_sha256'], ref['planner_export_sha256'],
                              entry['returns'], declarations, pins, report,
                              report['closed_exchange_sha256'], confirmed=True, **opts)
    expected = (declarations, pins, verified, expected_entry,
                _receipt(parent, ref, verified, pins, expected_entry))
    _check_saved(saved, expected, package_pin)
    require(store._snapshot(directory, pin, expected=current_head_pin) == (head, pending, total)
            and store._audit(roots, frozen, pin, directory, head, **opts) == audit,
            'Current managed inventory or revision changed during historical verification')
    return expected[-1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('prepare', 'verify-open', 'record-approved', 'verify-recorded'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite', 'store', 'bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('suite', 'head'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'prepare':
            for flag in ('returns', 'declarations', 'declaration-pins'):
                p.add_argument('--' + flag, type=Path, required=True)
        else:
            p.add_argument('--package-sha256', required=True)
        if name == 'verify-recorded':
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
        opts = {'source_inputs': sources, 'options': options, 'confirmed': True}
        base = roots, frozen, a.suite_sha256, a.store, a.head_sha256
        output.disjoint_outputs([a.store], [a.members, a.suite])
        output.disjoint_outputs([a.bundle], [a.members, a.suite, a.store])
        if a.command == 'prepare':
            output.disjoint_outputs([a.bundle], [a.returns, a.declarations, a.declaration_pins])
            result = prepare(*base, a.returns, planner._load(a.declarations),
                             planner._load(a.declaration_pins), a.bundle, **opts)
        else:
            action = {'verify-open': verify_open, 'record-approved': record_approved,
                      'verify-recorded': verify_recorded}[a.command]
            result = action(*base, a.bundle, a.package_sha256, **opts)
        print(result['revision_sha256'] if a.command == 'record-approved'
              else result['managed_closure_package_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Managed closure package refused; inspect original terminal receipts, custody and pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
