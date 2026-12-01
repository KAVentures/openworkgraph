"""Author complete evidence revisions from exact retained plan and patch custody.

A revision produces ordinary evidence declaration, index, report and a new
pending acceptance template. All original and replacement bytes are
independently checked. The output index points to private retained files;
it does not copy, execute or distribute them.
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
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_evidence_patch as patch
from . import task_context_pilot_delivery_advisory_investigation_release_plan_operator as release_cli

FORMAT = 'openworkgraph.delivery-advisory-investigation-evidence-revision-bundle.v1'
REPLACEMENTS = 'openworkgraph.delivery-advisory-investigation-evidence-replacement-index.v1'
PIN = 'advisory_investigation_evidence_revision_sha256'
DECLARATION = 'evidence-declaration.json'
INDEX = 'artifact-index.json'
EVIDENCE = 'evidence-report.json'
PATCH_REPORT = 'patch-report.json'
ACCEPTANCE = 'acceptance-template.json'
RECEIPT = 'revision-receipt.json'
FILES = (DECLARATION, INDEX, EVIDENCE, PATCH_REPORT, ACCEPTANCE, RECEIPT)
MAX_BUNDLE_BYTES = 8 * 1024 * 1024
require = ab.require
canonical = patch.canonical


def replacement_index(plan_pin, patch_pin, rows):
    require(ab.pin(plan_pin) and ab.pin(patch_pin), 'Exact plan and patch digests required')
    result = {'format': REPLACEMENTS, 'investigation_plan_sha256': plan_pin,
              'patch_sha256': patch_pin, 'artifacts': list(rows)}
    _replacement_rows(result, plan_pin, patch_pin)
    return result


def _replacement_rows(value, plan_pin, patch_pin):
    planning.exact(value, ('format', 'investigation_plan_sha256', 'patch_sha256', 'artifacts'))
    require(value['format'] == REPLACEMENTS and value['investigation_plan_sha256'] == plan_pin
            and value['patch_sha256'] == patch_pin, 'Replacement index does not bind exact plan and patch')
    temporary = operator.artifact_index(plan_pin, patch_pin, value['artifacts'])
    return operator._index(temporary, plan_pin, patch_pin)


def _previous_scope(plan_source, previous_source):
    require(isinstance(plan_source, (tuple, list)) and len(plan_source) == 3 and ab.pin(plan_source[-1]),
            'Complete independently retained plan required')
    if previous_source is None:
        return [], None
    require(isinstance(previous_source, (tuple, list)) and len(previous_source) == 3
            and ab.pin(previous_source[-1]), 'Complete prior retained evidence required')
    args, report, pin = previous_source
    require(isinstance(args, (tuple, list)) and len(args) == 7
            and tuple(args[:3]) == tuple(plan_source), 'Prior evidence refers to another plan')
    raw, index = operator._canonical_file(args[5], args[6], operator.MAX_INDEX)
    rows, paths = operator._index(index, plan_source[-1], args[4])
    protected = [Path(args[3]), Path(args[5]), Path(report), *paths]
    operator._separate(protected)
    return protected, (raw, rows, paths)


def _base(plan_source, previous_source, target=None):
    plan, evidence, _ = operator._retained_stages(plan_source, previous_source, None, target)
    pin = plan_source[-1]
    if previous_source is None:
        return plan, None, intake.declaration(plan, pin), {}
    args = previous_source[0]
    _, value = operator._canonical_file(args[3], args[4], intake.MAX_DECLARATION)
    _, index = operator._canonical_file(args[5], args[6], operator.MAX_INDEX)
    rows, paths = operator._index(index, pin, args[4])
    raw = operator._artifact_bytes(value, rows, paths)
    require(intake.project(plan, pin, value, args[4], raw) == evidence,
            'Prior evidence declaration changed after independent verification')
    return plan, evidence, value, {(row['task_id'], row['artifact_id']): path
                                   for row, path in zip(rows, paths)}


def preview_base(plan_source, previous_source=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private evidence revision base inspection required')
    plan, evidence, declaration, _ = _base(plan_source, previous_source)
    result = {'investigation_plan_sha256': plan_source[-1],
              'previous_evidence_sha256': evidence[intake.PIN] if evidence is not None else None,
              'previous_declaration_sha256': patch.digest(declaration),
              'declaration': declaration, 'task_preconditions': [
                  {'task_id': row['task_id'], 'task_sha256': row['task_sha256'],
                   'previous_task_declaration_sha256': patch.digest(row),
                   'slots': [{'artifact_id': slot['artifact_id'], 'previous_slot_sha256': patch.digest(slot)}
                             for slot in row['artifacts']]} for row in declaration['tasks']],
              'execution_authorized': False}
    return result


def _current_paths(previous, current, previous_paths, replacement_rows, replacement_paths):
    before = {(row['task_id'], slot['artifact_id']): slot for row in previous['tasks'] for slot in row['artifacts']}
    after = {(row['task_id'], slot['artifact_id']): slot for row in current['tasks'] for slot in row['artifacts']}
    require(set(before) == set(after), 'Revision cannot change original artifact slot population')
    replacements = {(row['task_id'], row['artifact_id']): path
                    for row, path in zip(replacement_rows, replacement_paths)}
    required = {key for key, slot in after.items() if slot['state'] == 'retained' and slot != before[key]}
    require(set(replacements) == required, 'Replacement index must cover exactly changed retained slots')
    result = []
    for key, slot in after.items():
        if slot['state'] != 'retained':
            continue
        path = replacements[key] if key in required else previous_paths[key]
        result.append(operator.artifact_entry(*key, path))
    return result


def _assemble(base, plan_pin, changes, patch_pin, replacements, replacement_pin):
    """Assemble exact revision files from independently verified inputs.

    This does not write or apply a revision. The caller must protect every
    old and replacement source path and independently recheck the inputs.
    """
    replacement_rows, replacement_paths = _replacement_rows(replacements, plan_pin, patch_pin)
    plan, evidence, previous, previous_paths = base
    previous_pin = patch.digest(previous)
    current, receipt = patch.project(plan_pin, previous, previous_pin, changes, patch_pin)
    current_pin = patch.digest(current)
    rows = _current_paths(previous, current, previous_paths, replacement_rows, replacement_paths)
    index = operator.artifact_index(plan_pin, current_pin, rows)
    indexed, paths = operator._index(index, plan_pin, current_pin)
    artifacts = operator._artifact_bytes(current, indexed, paths)
    report = intake.project(plan, plan_pin, current, current_pin, artifacts)
    require(len(canonical(report)) <= operator.MAX_REPORT, 'Revised evidence report exceeds byte budget')
    review = acceptance.declaration(plan, plan_pin, report, report[intake.PIN])
    files = {DECLARATION: canonical(current), INDEX: canonical(index), EVIDENCE: canonical(report),
             PATCH_REPORT: canonical(receipt), ACCEPTANCE: canonical(review)}
    require(len(files[INDEX]) <= operator.MAX_INDEX and len(files[ACCEPTANCE]) <= acceptance.MAX_DECLARATION,
            'Revised declaration or artifact index exceeds byte budget')
    result = {'format': FORMAT, 'investigation_plan_sha256': plan_pin,
              'previous_evidence_sha256': evidence[intake.PIN] if evidence is not None else None,
              'previous_declaration_sha256': previous_pin, 'patch_bytes_sha256': patch_pin,
              'replacement_index_bytes_sha256': replacement_pin,
              'evidence_patch_sha256': receipt[patch.PIN], 'current_declaration_bytes_sha256': current_pin,
              'current_artifact_index_bytes_sha256': collector.sha(files[INDEX]),
              'current_evidence_sha256': report[intake.PIN],
              'fresh_acceptance_template_bytes_sha256': collector.sha(files[ACCEPTANCE]),
              'retained_artifact_count': len(artifacts), 'edited_task_count': receipt['edited_task_count'],
              'files': {name: {'bytes_sha256': collector.sha(data), 'byte_count': len(data)}
                        for name, data in files.items()},
              'exact_retained_artifact_bytes_verified': True,
              'previous_acceptance_carried_forward': False, 'actual_task_execution_verified': False,
              'measurement_truth_verified': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    result[PIN] = patch.digest(result)
    files[RECEIPT] = canonical(result)
    require(sum(map(len, files.values())) <= MAX_BUNDLE_BYTES, 'Evidence revision bundle exceeds byte budget')
    return files, result


def _values(plan_source, previous_source, patch_path, patch_pin, replacement_path, replacement_pin,
            target=None):
    plan_pin = plan_source[-1]
    old_paths, original_index = _previous_scope(plan_source, previous_source)
    raw, changes = operator._canonical_file(patch_path, patch_pin, patch.MAX_PATCH_BYTES)
    index_raw, replacements = operator._canonical_file(replacement_path, replacement_pin, operator.MAX_INDEX)
    replacement_rows, replacement_paths = _replacement_rows(replacements, plan_pin, patch_pin)
    candidates = [Path(patch_path), Path(replacement_path), *replacement_paths,
                  *((Path(target),) if target is not None else ())]
    operator._separate([*old_paths, *candidates])
    candidate_set = output.OutputTargets(*candidates)
    base = _base(plan_source, previous_source, candidate_set)
    assembled = _assemble(base, plan_pin, changes, patch_pin, replacements, replacement_pin)
    require(_previous_scope(plan_source, previous_source) == (old_paths, original_index)
            and _base(plan_source, previous_source, candidate_set) == base
            and operator._canonical_file(patch_path, patch_pin, patch.MAX_PATCH_BYTES)[0] == raw
            and operator._canonical_file(replacement_path, replacement_pin, operator.MAX_INDEX)[0] == index_raw
            and _assemble(base, plan_pin, changes, patch_pin, replacements, replacement_pin) == assembled,
            'Original evidence revision inputs changed during inspection')
    return assembled


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private evidence revision inspection required')
    return _values(*args)[1]


def _check(target, files):
    target = Path(target)
    require(not target.is_symlink(), 'Evidence revision directory cannot be a symbolic link')
    ws.private_dir(target)
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, MAX_BUNDLE_BYTES) == raw for name, raw in files.items()),
            'Retained evidence revision bundle differs from exact recomputation')


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent evidence revision preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Evidence revision directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive evidence revision directory')
    files, result = _values(*args, target=target)
    require(result[PIN] == expected, 'Original evidence revision preview changed')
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
    build(p, 'evidence', True)
    for name in ('previous-declaration', 'previous-index', 'previous-report'):
        p.add_argument('--revision-' + name, type=Path)
        p.add_argument('--revision-' + name + '-sha256')
    if operation != 'preview-base':
        for name in ('patch', 'replacement-index'):
            p.add_argument('--revision-' + name, type=Path, required=True)
            p.add_argument('--revision-' + name + '-sha256', required=True)


def _args(a):
    build = operator._args if a.source_kind == 'mixed' else release_cli._args
    plan_source = build(a, 'evidence', True)
    previous = (a.revision_previous_declaration, a.revision_previous_declaration_sha256,
                a.revision_previous_index, a.revision_previous_index_sha256,
                a.revision_previous_report, a.revision_previous_report_sha256)
    require(all(item is None for item in previous) or all(item is not None for item in previous),
            'Provide all or none of the prior retained evidence custody arguments')
    old = None if previous[0] is None else ((*plan_source, *previous[:4]), *previous[4:])
    result = (plan_source, old)
    if a.operation != 'preview-base':
        result = (*result, a.revision_patch, a.revision_patch_sha256,
                  a.revision_replacement_index, a.revision_replacement_index_sha256)
    return result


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
        parser.exit(2, 'Evidence revision refused; inspect exact plan, patch and artifact custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
