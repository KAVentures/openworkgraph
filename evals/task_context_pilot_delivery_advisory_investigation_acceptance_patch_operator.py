"""Author and verify ordinary local acceptance revisions for exact retained evidence."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_acceptance_patch as patch
from . import task_context_pilot_delivery_advisory_investigation_acceptance_revision_impact as impact
from . import task_context_pilot_delivery_advisory_investigation_release_plan_operator as release_cli

FORMAT = 'openworkgraph.delivery-advisory-investigation-acceptance-revision-bundle.v1'
PIN = 'advisory_investigation_acceptance_revision_sha256'
DECLARATION = 'acceptance-declaration.json'
REPORT = 'acceptance-report.json'
PATCH_REPORT = 'patch-report.json'
IMPACT_REPORT = 'impact-report.json'
RECEIPT = 'revision-receipt.json'
FILES = (DECLARATION, REPORT, PATCH_REPORT, IMPACT_REPORT, RECEIPT)
MAX_BUNDLE_BYTES = 6 * 1024 * 1024
require = ab.require
canonical = patch.canonical


def _scope(evidence_source, previous_source):
    require(isinstance(evidence_source, (tuple, list)) and len(evidence_source) == 3
            and ab.pin(evidence_source[-1]) and isinstance(evidence_source[0], (tuple, list))
            and len(evidence_source[0]) == 7, 'Complete exact retained evidence source required')
    if previous_source is not None:
        require(isinstance(previous_source, (tuple, list)) and len(previous_source) == 3
                and ab.pin(previous_source[-1]) and isinstance(previous_source[0], (tuple, list))
                and len(previous_source[0]) == 5
                and tuple(previous_source[0][:3]) == tuple(evidence_source),
                'Previous acceptance must bind the same exact evidence source')
    return tuple(evidence_source[0][:3])


def _base(evidence_source, previous_source, target=None):
    plan_source = _scope(evidence_source, previous_source)
    plan, evidence, retained = operator._retained_stages(plan_source, evidence_source, previous_source, target)
    plan_pin, evidence_pin = plan_source[-1], evidence_source[-1]
    if previous_source is None:
        declaration = acceptance.declaration(plan, plan_pin, evidence, evidence_pin)
        previous = acceptance.project(plan, plan_pin, evidence, evidence_pin,
                                      declaration, patch.digest(declaration))
    else:
        args = previous_source[0]
        _, declaration = operator._canonical_file(args[3], args[4], acceptance.MAX_DECLARATION)
        previous = acceptance.project(plan, plan_pin, evidence, evidence_pin, declaration, args[4])
        require(previous == retained, 'Previous acceptance differs from independently reproduced report')
    return plan, evidence, declaration, previous


def preview_base(evidence_source, previous_source=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private acceptance revision base inspection required')
    plan, evidence, declaration, previous = _base(evidence_source, previous_source)
    return {
        'investigation_plan_sha256': evidence_source[0][2], 'investigation_evidence_sha256': evidence_source[-1],
        'previous_retained_acceptance_sha256': previous[acceptance.PIN] if previous_source is not None else None,
        'previous_declaration_sha256': patch.digest(declaration), 'declaration': declaration,
        'task_preconditions': [{'task_id': row['task_id'], 'task_sha256': row['task_sha256'],
                                'task_evidence_sha256': row['task_evidence_sha256'],
                                'previous_task_acceptance_declaration_sha256': patch.digest(row)}
                               for row in declaration['tasks']],
        'execution_authorized': False,
    }


def _assemble(base, plan_pin, evidence_pin, edits, patch_pin, prior_retained):
    """Assemble the complete revision using independently verified evidence.

    The caller protects and rechecks every original declaration path. No
    report is written and no local declaration is adopted by this helper.
    """
    require(type(prior_retained) is bool, 'Explicit prior retained review presence required')
    plan, evidence, previous, old_report = base
    previous_pin = patch.digest(previous)
    current, receipt = patch.project(plan_pin, evidence_pin, previous, previous_pin, edits, patch_pin)
    current_pin = patch.digest(current)
    report = acceptance.project(plan, plan_pin, evidence, evidence_pin, current, current_pin)
    old_pin, new_pin = old_report[acceptance.PIN], report[acceptance.PIN]
    changes = impact.project(old_report, old_pin, report, new_pin, receipt, receipt[patch.PIN])
    files = {DECLARATION: canonical(current), REPORT: canonical(report),
             PATCH_REPORT: canonical(receipt), IMPACT_REPORT: canonical(changes)}
    require(len(files[REPORT]) <= operator.MAX_REPORT, 'Revised acceptance report exceeds byte budget')
    result = {
        'format': FORMAT, 'investigation_plan_sha256': plan_pin, 'investigation_evidence_sha256': evidence_pin,
        'previous_retained_acceptance_sha256': old_pin if prior_retained else None,
        'comparison_base_acceptance_sha256': old_pin,
        'previous_declaration_sha256': previous_pin, 'patch_bytes_sha256': patch_pin,
        'current_declaration_bytes_sha256': current_pin, 'current_acceptance_sha256': new_pin,
        'acceptance_patch_sha256': receipt[patch.PIN], 'acceptance_revision_impact_sha256': changes[impact.PIN],
        'edited_task_count': receipt['edited_task_count'],
        'local_acceptance_lost_count': changes['local_acceptance_lost_count'],
        'local_acceptance_newly_declared_count': changes['local_acceptance_newly_declared_count'],
        'files': {name: {'bytes_sha256': collector.sha(data), 'byte_count': len(data)}
                  for name, data in files.items()},
        'dependency_acceptance_recomputed': True, 'reviewer_identity_verified': False,
        'measurement_truth_verified': False, 'actual_task_execution_verified': False,
        'production_deployment_approved': False, 'execution_authorized': False,
        'external_distribution_authorized': False, 'resolved_original_action_count': 0,
    }
    result[PIN] = patch.digest(result)
    files[RECEIPT] = canonical(result)
    require(sum(map(len, files.values())) <= MAX_BUNDLE_BYTES, 'Acceptance revision bundle exceeds byte budget')
    return files, result


def _values(evidence_source, previous_source, patch_path, patch_pin, target=None):
    candidates = [Path(patch_path), *((Path(target),) if target is not None else ())]
    operator._separate(candidates)
    candidate_set = output.OutputTargets(*candidates)
    raw, edits = operator._canonical_file(patch_path, patch_pin, patch.MAX_BYTES)
    base = _base(evidence_source, previous_source, candidate_set)
    plan_pin, evidence_pin = evidence_source[0][2], evidence_source[-1]
    assembled = _assemble(base, plan_pin, evidence_pin, edits, patch_pin, previous_source is not None)
    require(_base(evidence_source, previous_source, candidate_set) == base
            and operator._canonical_file(patch_path, patch_pin, patch.MAX_BYTES)[0] == raw,
            'Original retained acceptance revision inputs changed during inspection')
    return assembled


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private acceptance revision inspection required')
    return _values(*args)[1]


def _check(target, files):
    target = Path(target)
    require(not target.is_symlink(), 'Acceptance revision directory cannot be a symbolic link')
    ws.private_dir(target)
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, MAX_BUNDLE_BYTES) == raw for name, raw in files.items()),
            'Retained acceptance revision bundle differs from exact recomputation')


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent acceptance revision preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Acceptance revision directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive acceptance revision directory')
    files, result = _values(*args, target=target)
    require(result[PIN] == expected, 'Original acceptance revision preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in files.items():
            collector.save(target / name, raw)
    _check(target, files)
    return result


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def _flags(p, source_kind, operation):
    build = operator._flags if source_kind == 'mixed' else release_cli._flags
    build(p, 'acceptance', True)
    for name in ('previous-declaration', 'previous-report'):
        p.add_argument('--review-revision-' + name, type=Path)
        p.add_argument('--review-revision-' + name + '-sha256')
    if operation != 'preview-base':
        p.add_argument('--review-revision-patch', type=Path, required=True)
        p.add_argument('--review-revision-patch-sha256', required=True)


def _args(a):
    build = operator._args if a.source_kind == 'mixed' else release_cli._args
    evidence_source = build(a, 'acceptance', True)
    previous = (a.review_revision_previous_declaration, a.review_revision_previous_declaration_sha256,
                a.review_revision_previous_report, a.review_revision_previous_report_sha256)
    require(all(item is None for item in previous) or all(item is not None for item in previous),
            'Provide all or none of the previous retained acceptance custody arguments')
    old = None if previous[0] is None else ((*evidence_source, *previous[:2]), *previous[2:])
    args = (evidence_source, old)
    if a.operation != 'preview-base':
        args = (*args, a.review_revision_patch, a.review_revision_patch_sha256)
    return args


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for source_kind in ('mixed', 'release'):
        for operation in ('preview-base', 'preview', 'export', 'verify'):
            p = sub.add_parser(source_kind + '-' + operation)
            p.set_defaults(source_kind=source_kind, operation=operation)
            _flags(p, source_kind, operation)
            if operation.startswith('preview'):
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        operation = {'preview-base': preview_base, 'preview': preview,
                     'export': export, 'verify': verify}[a.operation]
        if not a.operation.startswith('preview'):
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.operation.startswith('preview') and a.show_private_json:
            print(canonical(result).decode('ascii'))
        else:
            print(result['previous_declaration_sha256'] if a.operation == 'preview-base' else result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Acceptance revision refused; inspect exact evidence, declaration and patch custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
