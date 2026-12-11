"""Author independently reproducible plan/amendment sources from explicit task edits.

Preview does not write or adopt anything. Export creates a new exclusive
private directory compatible with the existing scope extension operator.
The complete ordinary plan and amendment evaluators remain authoritative.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_plan_amendment as amendment
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension as extension
from . import task_context_pilot_delivery_advisory_investigation_lineage_plan_author as author

FORMAT = 'openworkgraph.delivery-advisory-investigation-plan-amendment-authoring-bundle.v1'
PIN = 'advisory_investigation_plan_amendment_authoring_bundle_sha256'
SPECIFICATION = 'plan-specification.json'
PLAN = 'plan-report.json'
DECLARATION = 'amendment-declaration.json'
AMENDMENT = 'amendment-report.json'
AUTHORING = 'authoring-report.json'
RECEIPT = 'authoring-receipt.json'
FILES = (SPECIFICATION, PLAN, DECLARATION, AMENDMENT, AUTHORING, RECEIPT)
MAX_BUNDLE_BYTES = 8 * 1024 * 1024
require = ab.require
canonical = author.canonical


def _root(value, verify=False):
    path = Path(value)
    require(path.is_absolute() and path.resolve() == path and path != path.parent
            and not path.is_symlink(), 'Use a canonical private absolute plan authoring directory')
    ws.private_dir(path.parent)
    if verify:
        ws.private_dir(path)
    else:
        require(not path.exists(), 'Use a new exclusive plan authoring directory')
    return path


def preview_base(scope_path, scope_pin, *, confirmed=False):
    """Expose the current exact private task contracts and edit preconditions."""
    require(confirmed is True, 'Explicit private plan amendment base inspection required')
    original, (_, _, _, report, plans, _) = scoped._load(scope_path, scope_pin)
    plan, plan_pin = plans[-1]
    spec, _ = author._spec(plan, plan_pin)
    return {
        'scope_sha256': scope_pin, 'previous_plan_sha256': plan_pin,
        'previous_specification_sha256': plan['specification_sha256'],
        'previous_declared_amendment_date': report['versions'][-1]['declared_amendment_date'],
        'remaining_plan_version_capacity': scope.MAX_VERSIONS - len(original['stages']),
        'allowed_policies': list(author.POLICIES),
        'task_preconditions': [{'task_id': row['task_id'], 'previous_task_sha256': row['task_sha256'],
                                'contract': contract} for row, contract in zip(plan['tasks'], spec['tasks'])],
        'execution_authorized': False, 'external_distribution_authorized': False,
    }


def _assemble(source, source_pin, old, old_pin, scope_pin, intent, intent_pin):
    specification, reasons, authored = author.project(scope_pin, old, old_pin, intent, intent_pin)
    spec_pin = author.digest(specification)
    new = planning.project(source, source_pin, specification, spec_pin)
    new_pin = new[planning.PIN]
    args = (source, source_pin, old, old_pin, new, new_pin)
    declaration = amendment.declaration(*args, intent['reviewer_label'],
                                        intent['declared_amendment_date'], intent['policy'])
    declaration['private_overall_reason'] = intent['private_overall_reason']
    for row in declaration['task_changes']:
        row['private_reason'] = reasons.get(row['task_id'])
    declaration_pin = author.digest(declaration)
    report = amendment.project(*args, declaration, declaration_pin)
    require([{key: value for key, value in row.items() if key != 'private_declared_reason'}
             for row in report['task_changes']] == authored['task_changes'],
            'Ordinary amendment evaluator differs from exact explicit task edits')
    files = {SPECIFICATION: canonical(specification), PLAN: canonical(new),
             DECLARATION: canonical(declaration), AMENDMENT: canonical(report),
             AUTHORING: canonical(authored)}
    require(len(files[SPECIFICATION]) <= planning.MAX_PLAN_BYTES
            and len(files[PLAN]) <= operator.MAX_REPORT
            and len(files[DECLARATION]) <= amendment.MAX_DECLARATION_BYTES
            and len(files[AMENDMENT]) <= amendment.MAX_REPORT_BYTES,
            'Authored ordinary plan or amendment file exceeds original byte budget')
    result = {
        'format': FORMAT, 'original_scope_sha256': scope_pin, 'intent_sha256': intent_pin,
        'previous_plan_sha256': old_pin, 'previous_specification_sha256': old['specification_sha256'],
        'current_plan_sha256': new_pin, 'current_specification_bytes_sha256': spec_pin,
        'amendment_declaration_bytes_sha256': declaration_pin, 'retained_amendment_sha256': report[amendment.PIN],
        'authoring_sha256': authored[author.PIN], 'previous_task_count': old['task_count'],
        'current_task_count': new['task_count'], 'task_change_counts': report['task_change_counts'],
        'files': {name: {'bytes_sha256': collector.sha(data), 'byte_count': len(data)}
                  for name, data in files.items()},
        'full_plan_semantics_verified': True, 'amendment_applied': False,
        'previous_evidence_carried_forward': False, 'previous_acceptance_carried_forward': False,
        'reviewer_identity_verified': False, 'actual_task_execution_verified': False,
        'production_deployment_approved': False, 'execution_authorized': False,
        'external_distribution_authorized': False, 'resolved_original_action_count': 0,
    }
    result[PIN] = author.digest(result)
    files[RECEIPT] = canonical(result)
    require(sum(map(len, files.values())) <= MAX_BUNDLE_BYTES, 'Private plan authoring bundle exceeds byte budget')
    return files, result


def _values(scope_path, scope_pin, intent_path, intent_pin, root):
    root, scope_path, intent_path = Path(root), Path(scope_path), Path(intent_path)
    require(intent_path.is_absolute() and intent_path.resolve() == intent_path,
            'Use a canonical private absolute amendment intent path')
    operator._separate([scope_path, intent_path, root])
    raw, intent = operator._canonical_file(intent_path, intent_pin, author.MAX_INTENT_BYTES)
    author._intent(intent, intent_pin)
    require(intent['scope_sha256'] == scope_pin, 'Plan amendment intent refers to another original scope')
    material = scoped._load(scope_path, scope_pin, additional=(intent_path, root))
    original, (args, _, _, progress, plans, _) = material
    require(len(plans) < scope.MAX_VERSIONS, 'Original scope has reached its bounded version limit')
    old, old_pin = plans[-1]
    last_day = progress['versions'][-1]['declared_amendment_date']
    require(last_day is None or intent['declared_amendment_date'] >= last_day,
            'New declared amendment date precedes the retained lineage')
    human = args[0]
    candidates = output.OutputTargets(scope_path, intent_path, root)
    source = operator._human(*human, target=candidates)
    files, result = _assemble(source, human[-1], old, old_pin, scope_pin, intent, intent_pin)
    require(result['current_plan_sha256'] not in {pin for _, pin in plans},
            'A previously retained exact plan digest is not a new distinct version')
    require(operator._canonical_file(intent_path, intent_pin, author.MAX_INTENT_BYTES)[0] == raw
            and scoped._load(scope_path, scope_pin, additional=(intent_path, root)) == material
            and operator._human(*human, target=candidates) == source,
            'Original retained plan authoring sources changed during inspection')
    return files, result


def preview(scope_path, scope_pin, intent_path, intent_pin, root, *, confirmed=False):
    require(confirmed is True, 'Explicit private plan amendment authoring preview required')
    return _values(scope_path, scope_pin, intent_path, intent_pin, _root(root))[1]


def _bundle(scope_path, scope_pin, intent_path, intent_pin, root, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent private plan amendment authoring preview required')
    root = _root(root, verify)
    files, result = _values(scope_path, scope_pin, intent_path, intent_pin, root)
    require(result[PIN] == expected, 'Original plan amendment authoring preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name in FILES[:-1]:
            collector.save(root / name, files[name])
        ws.exact_names(root, FILES[:-1])
        require(all(batch._private_bytes(root / name, MAX_BUNDLE_BYTES) == files[name] for name in FILES[:-1]),
                'Authored private plan files differ before completion')
        collector.save(root / RECEIPT, files[RECEIPT])
    ws.exact_names(root, FILES)
    require(all(batch._private_bytes(root / name, MAX_BUNDLE_BYTES) == files[name] for name in FILES),
            'Retained plan amendment authoring differs from exact recomputation')
    return result


def export(*args, confirmed=False):
    return _bundle(*args, False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(*args, True, confirmed)


def extension_sources(root, receipt):
    """Translate a verified authoring receipt into the ordinary extension arguments.

    This helper does not verify custody; the caller must invoke verify and
    the existing scope extension operator independently reproduces sources.
    """
    root = Path(root)
    require(receipt.get('format') == FORMAT and receipt.get('full_plan_semantics_verified') is True
            and receipt.get('amendment_applied') is False and receipt.get('execution_authorized') is False
            and ab.pin(receipt.get(PIN))
            and author.digest({key: value for key, value in receipt.items() if key != PIN}) == receipt[PIN],
            'Exact authored plan receipt required')
    return (
        extension.plan_entry(root / SPECIFICATION, receipt['current_specification_bytes_sha256'],
                             root / PLAN, receipt['current_plan_sha256']),
        extension.amendment_entry(root / DECLARATION, receipt['amendment_declaration_bytes_sha256'],
                                  root / AMENDMENT, receipt['retained_amendment_sha256']),
    )


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview-base', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--scope', type=Path, required=True)
        p.add_argument('--scope-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview-base':
            p.add_argument('--intent', type=Path, required=True)
            p.add_argument('--intent-sha256', required=True)
            p.add_argument('--output', type=Path, required=True)
        if operation in ('export', 'verify'):
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = (a.scope, a.scope_sha256)
        if a.operation == 'preview-base':
            result = preview_base(*args, confirmed=True)
            pin = result['previous_specification_sha256']
        else:
            args = (*args, a.intent, a.intent_sha256, a.output)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Plan amendment authoring refused; inspect exact retained scope and explicit task intent.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
