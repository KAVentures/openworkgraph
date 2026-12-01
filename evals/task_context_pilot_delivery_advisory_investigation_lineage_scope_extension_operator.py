"""Adopt one independently verified new plan and amendment into an existing scope.

All old plans, amendment declarations, retained stage reports and artifact
bytes are verified. The new exact plan and adjacent amendment are
independently reproduced. New evidence and acceptance are explicitly
absent, and prior version records must remain unchanged.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage as lineage
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_operator as lineage_operator
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension as extension

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-scope-extension-bundle.v1'
PIN = 'advisory_investigation_lineage_scope_extension_bundle_sha256'
LINEAGE = 'lineage-report.json'
PROGRESS = 'progress-report.json'
SCOPE = 'updated-scope.json'
EXTENSION = 'scope-extension.json'
RECEIPT = 'extension-receipt.json'
FILES = (LINEAGE, PROGRESS, SCOPE, EXTENSION, RECEIPT)
MAX_BUNDLE_BYTES = lineage.MAX_REPORT_BYTES + progress.MAX_REPORT_BYTES + scope.MAX_BYTES + 2 * extension.MAX_BYTES
require = ab.require
canonical = extension.canonical


def _root(value, verify=False):
    path = Path(value)
    require(path.is_absolute() and path.resolve() == path and path.parent != path and not path.is_symlink(),
            'Use a canonical private absolute scope extension directory')
    ws.private_dir(path.parent)
    if verify:
        ws.private_dir(path)
    else:
        require(not path.exists(), 'Use a new exclusive scope extension directory')
    return path


def _prior_occurrences(previous, current, version_count, *, progress_view):
    require(previous['version_count'] == version_count and current['version_count'] == version_count + 1
            and previous['versions'] == current['versions'][:-1]
            and previous['original_proposal_count'] == current['original_proposal_count']
            and previous['human_review_sha256'] == current['human_review_sha256'],
            'Extended lineage cannot change earlier version records or original review population')
    old = {row['task_id']: row for row in previous['task_histories']}
    new = {row['task_id']: row for row in current['task_histories']}
    require(len(old) == previous['distinct_task_id_count'] and len(new) == current['distinct_task_id_count']
            and set(old) <= set(new), 'Extended lineage cannot discard original task identities')
    for name, row in new.items():
        occurrences = row['occurrences']
        require(len(occurrences) == version_count + 1, 'Extended task occurrence population differs')
        if name in old:
            require(old[name]['occurrences'] == occurrences[:-1], 'Earlier task occurrence changed during extension')
        else:
            require(all(item['task_sha256'] is None and item['state'] == lineage.STATES[0]
                        and (not progress_view or item['progress_state'] == progress.STATES[0])
                        for item in occurrences[:-1]),
                    'New task identity cannot be present in an earlier version')
    for left, right in zip(previous['proposal_histories'], current['proposal_histories']):
        require({key: value for key, value in left.items() if key != 'versions'}
                == {key: value for key, value in right.items() if key != 'versions'}
                and left['versions'] == right['versions'][:-1],
                'Earlier original proposal occurrence changed during extension')


def _source_tuple(value, fields):
    extension._entry(fields, value)
    return tuple(Path(value[key]) if not key.endswith('_sha256') else value[key] for key in fields)


def _values(scope_path, scope_pin, plan, amendment, root):
    root, scope_path = Path(root), Path(scope_path)
    raw, previous = scoped._manifest(scope_path, scope_pin)
    plan_source = _source_tuple(plan, extension.PLAN_FIELDS)
    amendment_source = _source_tuple(amendment, extension.AMENDMENT_FIELDS)
    args, report_path, report_pin = scoped.compile_scope(previous, scope_pin)
    human, plans, amendments, old_lineage_path, old_lineage_pin, stages = args
    require(len(plans) < lineage.MAX_VERSIONS, 'Original lineage has reached its bounded version limit')
    sources = [scope_path, root, report_path, *plan_source[::2], *amendment_source[::2]]
    operator._separate(sources)
    original, old_plans, old_amendments, original_stages = retained._verified_sources(*args, additional=sources)
    require(original[progress.PIN] == report_pin
            and batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == canonical(original),
            'Retained original progress differs from exact recomputation')
    old_lineage = lineage.project(old_plans, old_amendments)
    require(old_lineage[lineage.PIN] == old_lineage_pin
            and batch._private_bytes(old_lineage_path, lineage.MAX_REPORT_BYTES) == canonical(old_lineage),
            'Retained original lineage differs from exact recomputation')
    # Protect every previous stage source and artifact while reproducing
    # the complete extended plan and amendment chain. The earlier pass
    # already checked the new plan/amendment paths against these sources.
    inventory = retained._inventory(plans, stages)
    protected = [scope_path, root, report_path, old_lineage_path, *inventory]
    new_lineage, plan_pairs, amendment_pairs = lineage_operator._material(
        human, [*plans, plan_source], [*amendments, amendment_source], additional=protected)
    require(plan_pairs[:-1] == old_plans and amendment_pairs[:-1] == old_amendments
            and plan_pairs[-1][1] == plan['report_sha256']
            and amendment_pairs[-1][1] == amendment['report_sha256'],
            'Extended plan and amendment chain must preserve exact original source population')
    version_count = len(plans)
    _prior_occurrences(old_lineage, new_lineage, version_count, progress_view=False)
    new_stage = progress.stage(plan['report_sha256'])
    current = progress.project(plan_pairs, amendment_pairs, [*original_stages, new_stage])
    _prior_occurrences(original, current, version_count, progress_view=True)
    latest = current['versions'][-1]
    require(latest['investigation_plan_sha256'] == plan['report_sha256']
            and latest['version_evidence_sha256'] is None and latest['version_acceptance_sha256'] is None
            and latest['planned_tasks_with_local_acceptance_declared'] == 0
            and latest['planned_task_progress_counts'][progress.STATES[1]] == latest['task_count'],
            'New plan version must be explicitly unobserved and unaccepted')
    line_pair = scope.pair(root / LINEAGE, new_lineage[lineage.PIN])
    report_pair = scope.pair(root / PROGRESS, current[progress.PIN])
    adopted = extension.extend(previous, scope_pin, plan, amendment, line_pair, report_pair)
    adoption = extension.receipt(previous, scope_pin, plan, amendment, line_pair, report_pair,
                                 adopted, adopted[scope.PIN])
    # Recompile the prospective scope without reading its future outputs.
    # This checks the actual CLI source argument order and stage roster.
    new_args, new_report_path, new_report_pin = scoped.compile_scope(adopted, adopted[scope.PIN])
    require(new_args[0] == human and new_args[1] == [*plans, plan_source]
            and new_args[2] == [*amendments, amendment_source]
            and new_args[3] == root / LINEAGE and new_args[4] == new_lineage[lineage.PIN]
            and new_args[5][:-1] == stages and new_args[5][-1]['evidence'] is None
            and new_args[5][-1]['acceptance'] is None
            and new_report_path == root / PROGRESS and new_report_pin == current[progress.PIN],
            'Prospective extended scope does not compile to exact source chain')
    files = {LINEAGE: canonical(new_lineage), PROGRESS: canonical(current),
             SCOPE: canonical(adopted), EXTENSION: canonical(adoption)}
    require(len(files[LINEAGE]) <= lineage.MAX_REPORT_BYTES and len(files[PROGRESS]) <= progress.MAX_REPORT_BYTES
            and len(files[SCOPE]) <= scope.MAX_BYTES and len(files[EXTENSION]) <= extension.MAX_BYTES,
            'Extended scope file exceeds byte budget')
    result = {
        'format': FORMAT, 'original_scope_sha256': scope_pin, 'updated_scope_sha256': adopted[scope.PIN],
        'scope_extension_sha256': adoption[extension.PIN], 'retained_amendment_sha256': amendment['report_sha256'],
        'previous_plan_lineage_sha256': old_lineage_pin, 'current_plan_lineage_sha256': new_lineage[lineage.PIN],
        'previous_lineage_progress_sha256': report_pin, 'current_lineage_progress_sha256': current[progress.PIN],
        'previous_version_count': version_count, 'current_version_count': version_count + 1,
        'current_plan_sha256': plan['report_sha256'], 'current_planned_task_count': latest['task_count'],
        'current_evidence_sha256': None, 'current_acceptance_sha256': None,
        'earlier_task_occurrences_preserved': True, 'earlier_proposal_occurrences_preserved': True,
        'prior_evidence_carried_forward': False, 'prior_acceptance_carried_forward': False,
        'files': {name: {'bytes_sha256': collector.sha(data), 'byte_count': len(data)} for name, data in files.items()},
        'actual_task_execution_verified': False, 'production_deployment_approved': False,
        'business_outcome_verified': False, 'execution_authorized': False,
        'external_distribution_authorized': False, 'resolved_original_action_count': 0,
    }
    result[PIN] = extension.digest(result)
    files[RECEIPT] = canonical(result)
    require(sum(map(len, files.values())) <= MAX_BUNDLE_BYTES, 'Extended scope bundle exceeds byte budget')
    require(scoped._manifest(scope_path, scope_pin)[0] == raw
            and retained._inventory(plans, stages) == inventory
            and retained._verified_sources(*args, additional=sources) == (original, old_plans, old_amendments, original_stages)
            and lineage_operator._material(human, [*plans, plan_source], [*amendments, amendment_source],
                                           additional=protected) == (new_lineage, plan_pairs, amendment_pairs)
            and batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == canonical(original),
            'Original retained scope extension inputs changed during inspection')
    return files, result


def preview(scope_path, scope_pin, plan, amendment, root, *, confirmed=False):
    require(confirmed is True, 'Explicit private scope extension preview required')
    root = _root(root)
    return _values(scope_path, scope_pin, plan, amendment, root)[1]


def _bundle(scope_path, scope_pin, plan, amendment, root, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent private scope extension preview required')
    root = _root(root, verify)
    files, result = _values(scope_path, scope_pin, plan, amendment, root)
    require(result[PIN] == expected, 'Original scope extension preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name in FILES[:-1]:
            collector.save(root / name, files[name])
    # The prospective scope must actually be usable as an ordinary
    # independently verified next-iteration source before completion.
    summary = scoped.inspect(root / SCOPE, result['updated_scope_sha256'], confirmed=True)
    require(summary['plan_lineage_sha256'] == result['current_plan_lineage_sha256']
            and summary['lineage_progress_sha256'] == result['current_lineage_progress_sha256']
            and summary['latest_plan_sha256'] == result['current_plan_sha256']
            and summary['latest_evidence_sha256'] is None and summary['latest_acceptance_sha256'] is None,
            'Retained extended scope does not reproduce exact next-iteration state')
    if not verify:
        ws.exact_names(root, FILES[:-1])
        require(all(batch._private_bytes(root / name, MAX_BUNDLE_BYTES) == files[name] for name in FILES[:-1]),
                'Retained extended scope files differ before completion')
        collector.save(root / RECEIPT, files[RECEIPT])
    ws.exact_names(root, FILES)
    require(all(batch._private_bytes(root / name, MAX_BUNDLE_BYTES) == files[name] for name in FILES),
            'Retained scope extension bundle differs from exact recomputation')
    return result


def export(*args, confirmed=False):
    return _bundle(*args, False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(*args, True, confirmed)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('scope', 'new-plan-specification', 'new-plan-report', 'new-amendment-declaration', 'new-amendment-report'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--output', type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        plan = extension.plan_entry(a.new_plan_specification, a.new_plan_specification_sha256,
                                    a.new_plan_report, a.new_plan_report_sha256)
        amendment = extension.amendment_entry(a.new_amendment_declaration, a.new_amendment_declaration_sha256,
                                               a.new_amendment_report, a.new_amendment_report_sha256)
        args = (a.scope, a.scope_sha256, plan, amendment, a.output)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            operation = export if a.operation == 'export' else verify
            result = operation(*args, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Scope extension refused or incomplete; preserve partial output and inspect exact sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
