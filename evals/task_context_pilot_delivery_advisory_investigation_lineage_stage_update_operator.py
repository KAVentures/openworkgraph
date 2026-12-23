"""Apply a verified retained evidence or acceptance revision to the latest lineage version."""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_history_operator as history
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_evidence_patch_operator as evidence_revision
from . import task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator as acceptance_revision
from . import task_context_pilot_delivery_advisory_investigation_lineage_stage_update as update
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-stage-update-bundle.v1'
PIN = 'advisory_investigation_lineage_stage_update_bundle_sha256'
PROGRESS = 'progress-report.json'
TRANSITION = 'stage-transition.json'
STAGES = 'updated-stage-sources.json'
RECEIPT = 'update-receipt.json'
FILES = (PROGRESS, TRANSITION, STAGES, RECEIPT)
MAX_BUNDLE_BYTES = 20 * 1024 * 1024
require = ab.require
canonical = progress.canonical


def _current_sources(args):
    human, plans, _, _, _, stages = args
    spec, spec_pin, report, plan_pin = plans[-1]
    plan = ((*human, spec, spec_pin), report, plan_pin)
    last = stages[-1]
    require(last['investigation_plan_sha256'] == plan_pin, 'Current retained stage must bind latest plan')
    previous_evidence = previous_acceptance = None
    if last['evidence'] is not None:
        source = last['evidence']
        previous_evidence = ((*plan, Path(source['declaration']), source['declaration_sha256'],
                              Path(source['artifact_index']), source['artifact_index_sha256']),
                             Path(source['report']), source['report_sha256'])
    if last['acceptance'] is not None:
        require(previous_evidence is not None, 'Current acceptance requires retained current evidence')
        source = last['acceptance']
        previous_acceptance = ((*previous_evidence, Path(source['declaration']), source['declaration_sha256']),
                               Path(source['report']), source['report_sha256'])
    return plan, previous_evidence, previous_acceptance


def _revision_paths(args, kind, patch_path, patch_pin, replacement):
    require(kind in update.KINDS and ab.pin(patch_pin), 'Explicit retained revision kind and patch digest required')
    result = [Path(patch_path)]
    if kind == update.KINDS[0]:
        require(isinstance(replacement, (tuple, list)) and len(replacement) == 2 and ab.pin(replacement[-1]),
                'Evidence revision requires exact retained replacement index')
        path, pin = replacement
        _, value = operator._canonical_file(path, pin, operator.MAX_INDEX)
        _, paths = evidence_revision._replacement_rows(value, args[1][-1][-1], patch_pin)
        result.extend([Path(path), *paths])
    else:
        require(replacement is None, 'Acceptance revision cannot include replacement artifacts')
    operator._separate(result)
    return result


def _stage_from_files(kind, plan_pin, original_stage, original_source, files, receipt, bundle):
    """Build the exact current stage and custody from independently assembled files.

    Also used for a read-only preview: the prospective bundle directory
    need not exist yet, but its final absolute paths must be canonical.
    """
    if kind == update.KINDS[0]:
        evidence = collector.decode(files[evidence_revision.EVIDENCE])
        pin = receipt['current_evidence_sha256']
        value = progress.stage(plan_pin, evidence, pin)
        source = retained.stage_source(plan_pin, history.evidence_entry(
            bundle / evidence_revision.DECLARATION, receipt['current_declaration_bytes_sha256'],
            bundle / evidence_revision.INDEX, receipt['current_artifact_index_bytes_sha256'],
            bundle / evidence_revision.EVIDENCE, pin))
    else:
        require(kind == update.KINDS[1] and original_stage['evidence'] is not None
                and original_source['evidence'] is not None,
                'Current acceptance revision requires retained current evidence')
        review = collector.decode(files[acceptance_revision.REPORT])
        pin = receipt['current_acceptance_sha256']
        value = progress.stage(plan_pin, original_stage['evidence'], original_stage['evidence_pin'], review, pin)
        source = retained.stage_source(plan_pin, original_source['evidence'], history.acceptance_entry(
            bundle / acceptance_revision.DECLARATION, receipt['current_declaration_bytes_sha256'],
            bundle / acceptance_revision.REPORT, pin))
    return value, source


def _revision(args, kind, patch_path, patch_pin, replacement, bundle, expected, original_stage):
    plan, old_evidence, old_acceptance = _current_sources(args)
    if kind == update.KINDS[0]:
        files, receipt = evidence_revision._values(plan, old_evidence, patch_path, patch_pin, *replacement, target=bundle)
        require(receipt[evidence_revision.PIN] == expected, 'Retained evidence revision digest differs')
        evidence_revision._check(bundle, files)
    else:
        require(old_evidence is not None and original_stage['evidence'] is not None,
                'Current acceptance revision requires retained current evidence')
        files, receipt = acceptance_revision._values(old_evidence, old_acceptance, patch_path, patch_pin, target=bundle)
        require(receipt[acceptance_revision.PIN] == expected, 'Retained acceptance revision digest differs')
        acceptance_revision._check(bundle, files)
    value, source = _stage_from_files(kind, plan[-1], original_stage, args[-1][-1], files, receipt, bundle)
    return value, source, files


@replay.unchanged_sources
def _values(args, report_path, report_pin, kind, patch_path, patch_pin, replacement,
            revision_bundle, revision_pin, target=None):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and ab.pin(report_pin) and ab.pin(revision_pin),
            'Exact retained lineage progress and revision bundle custody required')
    bundle = Path(revision_bundle)
    require(bundle.is_absolute() and not bundle.is_symlink() and bundle.resolve() == bundle,
            'Use a canonical private absolute revision directory')
    paths = _revision_paths(args, kind, patch_path, patch_pin, replacement)
    protected = [Path(report_path), bundle, *paths, *((Path(target),) if target is not None else ())]
    operator._separate(protected)
    original, plans, amendments, stages = retained._verified_sources(*args, additional=protected)
    require(original[progress.PIN] == report_pin
            and batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == canonical(original),
            'Retained original lineage progress differs from exact recomputation')
    new_stage, stage_source, revision_files = _revision(
        args, kind, patch_path, patch_pin, replacement, bundle, revision_pin, stages[-1])
    updated, transition = update.project(plans, amendments, stages, original, report_pin, kind, new_stage, revision_pin)
    updated_sources = [*deepcopy(args[-1][:-1]), stage_source]
    # The current evidence revision must invalidate the old review source,
    # even when some earlier tasks retain the same exact artifact bytes.
    require(updated_sources[-1]['investigation_plan_sha256'] == plans[-1][1]
            and (kind != update.KINDS[0] or updated_sources[-1]['acceptance'] is None),
            'Updated version custody differs from new exact revision')
    roster = {'format': 'openworkgraph.delivery-advisory-investigation-lineage-stage-sources.v1',
              'plan_lineage_sha256': updated['plan_lineage_sha256'], 'lineage_progress_sha256': updated[progress.PIN],
              'stages': updated_sources}
    files = {PROGRESS: canonical(updated), TRANSITION: canonical(transition), STAGES: canonical(roster)}
    result = {
        'format': FORMAT, 'kind': kind, 'previous_lineage_progress_sha256': report_pin,
        'current_lineage_progress_sha256': updated[progress.PIN], 'retained_revision_sha256': revision_pin,
        'stage_transition_sha256': transition[update.PIN],
        'updated_stage_sources_bytes_sha256': collector.sha(files[STAGES]),
        'current_plan_sha256': transition['current_plan_sha256'],
        'current_evidence_sha256': transition['current_evidence_sha256'],
        'current_acceptance_sha256': transition['current_acceptance_sha256'],
        'earlier_version_count_unchanged': transition['earlier_version_count_unchanged'],
        'local_acceptance_lost_count': transition['local_acceptance_lost_count'],
        'local_acceptance_newly_declared_count': transition['local_acceptance_newly_declared_count'],
        'files': {name: {'bytes_sha256': collector.sha(raw), 'byte_count': len(raw)} for name, raw in files.items()},
        'prior_version_acceptance_inherited': False, 'actual_task_execution_verified': False,
        'measurement_truth_verified': False, 'production_deployment_approved': False,
        'external_distribution_authorized': False, 'execution_authorized': False, 'resolved_original_action_count': 0,
    }
    result[PIN] = update.digest(result)
    files[RECEIPT] = canonical(result)
    require(sum(map(len, files.values())) <= MAX_BUNDLE_BYTES, 'Lineage stage update bundle exceeds byte budget')
    # Independently reproduce the new complete stage roster, not just its
    # last report, before making it available to subsequent operators.
    changed_args = (*args[:-1], updated_sources)
    verified = retained._material(*changed_args, additional=(Path(report_path), *((Path(target),) if target is not None else ())))
    require(verified == updated
            and batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == canonical(original),
            'Updated stage source roster does not reproduce exact current progress')
    check = evidence_revision._check if kind == update.KINDS[0] else acceptance_revision._check
    check(bundle, revision_files)
    return files, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private current-version revision required')
    return _values(*args)[1]


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent current-version update preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Current-version update directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive current-version update directory')
    files, result = _values(*args, target=target)
    require(result[PIN] == expected, 'Original current-version update preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in files.items():
            collector.save(target / name, raw)
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, MAX_BUNDLE_BYTES) == raw for name, raw in files.items()),
            'Retained current-version update bundle differs from exact recomputation')
    return result


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


@replay.unchanged_sources
def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def _flags(p, source_kind, kind):
    retained._flags(p, source_kind)
    for name in ('lineage-progress-report', 'stage-revision-patch', 'stage-revision-bundle'):
        p.add_argument('--' + name, type=Path, required=True)
        p.add_argument('--' + name + '-sha256', required=True)
    if kind == update.KINDS[0]:
        p.add_argument('--stage-replacement-index', type=Path, required=True)
        p.add_argument('--stage-replacement-index-sha256', required=True)


def _args(a):
    replacement = ((a.stage_replacement_index, a.stage_replacement_index_sha256)
                   if a.kind == update.KINDS[0] else None)
    return (retained._args(a), a.lineage_progress_report, a.lineage_progress_report_sha256,
            a.kind, a.stage_revision_patch, a.stage_revision_patch_sha256, replacement,
            a.stage_revision_bundle, a.stage_revision_bundle_sha256)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for source in ('mixed', 'release'):
        for kind in update.KINDS:
            for operation in ('preview', 'export', 'verify'):
                p = sub.add_parser(source + '-' + kind.replace('_', '-') + '-' + operation)
                p.set_defaults(source_kind=source, kind=kind, operation=operation)
                _flags(p, source, kind)
                if operation == 'preview':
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
        operation = {'preview': preview, 'export': export, 'verify': verify}[a.operation]
        if a.operation != 'preview':
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.operation == 'preview' and a.show_private_json:
            print(canonical(result).decode('ascii'))
        else:
            print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Current-version update refused; inspect exact retained lineage and revision custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
