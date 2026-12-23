"""One explicitly confirmed, local revision session using the retained scope.

Preview freezes the original intent, authored patch hashes and output
layout. Run independently reproduces that preflight before writing.
Every stage uses the existing independently pinned operators. A failed
run leaves its private directory intact; no partial result is adopted
as a complete session and no existing file is overwritten.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_author as author
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_author_operator as authoring
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_checkpoint as checkpoint
from . import task_context_pilot_delivery_advisory_investigation_lineage_stage_update_operator as update
from . import task_context_pilot_delivery_advisory_investigation_lineage_stage_update as transition
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_evidence_patch_operator as evidence
from . import task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator as acceptance
from . import task_context_pilot_replay as replay

require = ab.require
canonical = session.canonical


def _root(value, retained=False):
    path = Path(value)
    require(path.is_absolute() and path.resolve() == path and path.parent != path
            and not path.is_symlink(), 'Use a canonical private absolute session directory')
    ws.private_dir(path.parent)
    if retained:
        ws.private_dir(path)
    else:
        require(not path.exists(), 'Use a new exclusive revision session directory')
    return path


def _predict(scope_path, scope_pin, intent_path, intent_pin, root, previous, intent, files, authored):
    """Reproduce the exact proposed revision and new progress without writing.

    The same assembly and stage projection functions are used during the
    actual retained revision. No numerical threshold or review decision
    is guessed here. Invalid metric artifacts and invalid acceptance
    declarations fail before a session directory is created.
    """
    args, report_path, report_pin = scoped.compile_scope(previous, scope_pin)
    replacements = author.artifact_paths(intent, intent_pin)
    protected = [Path(scope_path), Path(intent_path), Path(root),
                 *(Path(path) for path in replacements.values())]
    operator._separate([report_path, *protected])
    original, plans, amendments, stages = retained._verified_sources(
        *args, additional=(report_path, *protected))
    require(original[progress.PIN] == report_pin
            and batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == canonical(original),
            'Retained original progress differs during read-only revision preview')
    plan_source, old_evidence, old_acceptance = update._current_sources(args)
    plan, plan_pin = plans[-1]
    require(plan_source[-1] == plan_pin, 'Read-only revision must bind latest exact plan')
    kind = intent['kind']
    changes = collector.decode(files['patch.json'])
    patch_pin = authored['patch_sha256']
    require(collector.sha(files['patch.json']) == patch_pin, 'Authored patch bytes differ')
    candidates = output.OutputTargets(*protected)
    if kind == scope.REVISIONS[0]:
        index_raw = files['replacement-index.json']
        index = collector.decode(index_raw)
        index_pin = collector.sha(index_raw)
        base = evidence._base(plan_source, old_evidence, candidates)
        require(base[0] == plan and base[1] == stages[-1]['evidence'],
                'Verified original evidence differs from the latest retained stage')
        proposed_files, revision = evidence._assemble(base, plan_pin, changes, patch_pin, index, index_pin)
        revision_pin = revision[evidence.PIN]
    else:
        require(old_evidence is not None, 'Read-only acceptance preview requires retained evidence')
        base = acceptance._base(old_evidence, old_acceptance, candidates)
        require(base[0] == plan and base[1] == stages[-1]['evidence']
                and (old_acceptance is None or base[3] == stages[-1]['acceptance']),
                'Verified original acceptance differs from the latest retained stage')
        proposed_files, revision = acceptance._assemble(
            base, plan_pin, old_evidence[-1], changes, patch_pin, old_acceptance is not None)
        revision_pin = revision[acceptance.PIN]
    proposed_stage, proposed_source = update._stage_from_files(
        kind, plan_pin, stages[-1], args[-1][-1], proposed_files, revision, root / 'revision')
    proposed, change = transition.project(plans, amendments, stages, original, report_pin,
                                          kind, proposed_stage, revision_pin)
    proposed_pin = proposed[progress.PIN]
    adopted = scope.replace_progress(previous, scope_pin, kind,
                                     scope.pair(root / 'update' / update.PROGRESS, proposed_pin),
                                     [*args[-1][:-1], proposed_source])
    require(batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == canonical(original),
            'Original retained progress changed during read-only revision preview')
    return session.prediction(revision_pin, proposed_pin, change['current_evidence_sha256'],
                              change['current_acceptance_sha256'], adopted[scope.PIN],
                              change['local_acceptance_lost_count'], change['local_acceptance_newly_declared_count'])


@replay.unchanged_sources
def _inputs(scope_path, scope_pin, intent_path, intent_pin, root):
    root = Path(root)
    require(ab.pin(scope_pin) and ab.pin(intent_pin), 'Independent scope and intent digests required')
    source, intent_path = Path(scope_path), Path(intent_path)
    operator._separate([source, intent_path, root])
    raw, previous = scoped._manifest(source, scope_pin)
    intent_raw = batch._private_bytes(intent_path, author.MAX_INTENT_BYTES)
    intent = collector.decode(intent_raw)
    require(author.canonical(intent) == intent_raw, 'Retained revision intent must be canonical')
    author.artifact_paths(intent, intent_pin)
    # Passing the entire intended root to the authoring verifier prevents
    # every prospective output from aliasing any original retained input.
    files, authored = authoring._values(source, scope_pin, intent_path, intent_pin, target=root)
    predicted = _predict(source, scope_pin, intent_path, intent_pin, root, previous, intent, files, authored)
    frozen = session.preflight(previous, scope_pin, intent, intent_pin, authored, authored[author.PIN],
                               str(root), predicted)
    require(scoped._manifest(source, scope_pin)[0] == raw
            and batch._private_bytes(intent_path, author.MAX_INTENT_BYTES) == intent_raw,
            'Original session inputs changed during preflight')
    return previous, intent, authored, frozen


def preview(scope_path, scope_pin, intent_path, intent_pin, root, *, confirmed=False):
    require(confirmed is True, 'Explicit private session preflight required')
    root = _root(root)
    return _inputs(scope_path, scope_pin, intent_path, intent_pin, root)[-1]


def _retained_json(path, limit):
    raw = batch._private_bytes(path, limit)
    value = collector.decode(raw)
    require(canonical(value) == raw, 'Retained session JSON differs from canonical bytes')
    return value


def _revision_inputs(scope_path, scope_pin, frozen):
    layout = frozen['layout']
    authored = Path(layout['authored'])
    kind = frozen['kind']
    pins = frozen['authored_file_sha256']
    replacement = ((authored / 'replacement-index.json', pins['replacement-index.json'])
                   if kind == scope.REVISIONS[0] else None)
    return scope_path, scope_pin, kind, authored / 'patch.json', pins['patch.json'], replacement


def _receipt(module, directory, field):
    value = _retained_json(Path(directory) / module.RECEIPT, session.MAX_BYTES)
    require(ab.pin(value[field]), 'Independent exact retained stage digest required')
    return value


@replay.unchanged_sources
def _complete(scope_path, scope_pin, intent_path, intent_pin, root, inputs, frozen_pin, verify):
    previous, intent, authored, frozen = inputs
    require(frozen[session.PREFLIGHT_PIN] == frozen_pin, 'Original revision session preflight changed')
    paths = {name: Path(path) for name, path in frozen['layout'].items()}
    author_args = (scope_path, scope_pin, intent_path, intent_pin)
    if verify:
        require(_retained_json(paths[session.PREFLIGHT_FILE], session.MAX_BYTES) == frozen,
                'Retained revision session preflight differs')
        result = authoring.verify(*author_args, paths['authored'], authored[author.PIN], confirmed=True)
    else:
        operator._save(paths[session.PREFLIGHT_FILE], canonical(frozen), session.MAX_BYTES)
        result = authoring.export(*author_args, paths['authored'], authored[author.PIN], confirmed=True)
    require(result == authored, 'Retained authored revision differs from frozen preview')
    revision_args = _revision_inputs(scope_path, scope_pin, frozen)
    module = evidence if frozen['kind'] == scope.REVISIONS[0] else acceptance
    if verify:
        revision = _receipt(module, paths['revision'], module.PIN)
        revision_pin = revision[module.PIN]
        checked = scoped.retain_revision(*revision_args, paths['revision'], revision_pin, verify=True, confirmed=True)
    else:
        revision = scoped.preview_revision(*revision_args, confirmed=True)
        revision_pin = revision[module.PIN]
        checked = scoped.retain_revision(*revision_args, paths['revision'], revision_pin, confirmed=True)
    require(checked == revision, 'Retained revision differs from exact preview')
    # Reconcile the authored patch and original scope before writing any
    # updated progress or scope. The stage-specific operator has already
    # reproduced all exact declaration and retained artifact bytes.
    session._revision(frozen, revision, revision_pin)
    require(revision_pin == frozen['predicted_result']['revision_sha256'],
            'Retained revision differs from read-only prediction')
    update_args = (*revision_args, paths['revision'], revision_pin)
    if verify:
        transition = _receipt(update, paths['update'], update.PIN)
        update_pin = transition[update.PIN]
        checked = scoped.retain_update(*update_args, paths['update'], update_pin, verify=True, confirmed=True)
    else:
        transition = scoped.preview_update(*update_args, confirmed=True)
        update_pin = transition[update.PIN]
        checked = scoped.retain_update(*update_args, paths['update'], update_pin, confirmed=True)
    require(checked == transition and transition['current_lineage_progress_sha256'] == frozen['predicted_result']['progress_sha256'],
            'Retained stage update differs from exact read-only prediction')
    adoption_args = (*update_args, paths['update'], update_pin)
    adopted = scoped.preview_adopt(*adoption_args, confirmed=True)
    adopted_pin = adopted[scope.PIN]
    require(adopted_pin == frozen['predicted_result']['adopted_scope_sha256'],
            'Adopted scope differs from read-only prediction')
    if verify:
        require(scoped._manifest(paths[session.SCOPE_FILE], adopted_pin)[1] == adopted,
                'Retained adopted scope differs from exact recomputation')
    else:
        actual = scoped.export_adopt(*adoption_args, paths[session.SCOPE_FILE], adopted_pin, confirmed=True)
        require(actual == adopted, 'Retained adopted scope differs from exact preview')
    receipt = session.complete(previous, scope_pin, intent, intent_pin, authored, authored[author.PIN],
                               frozen, frozen_pin, revision, revision_pin, transition, update_pin, adopted, adopted_pin)
    # Verify the original scope/intent and exact authoring material one
    # final time. This also catches a changed original replacement file.
    require(_inputs(scope_path, scope_pin, intent_path, intent_pin, root) == inputs,
            'Original revision session source changed during application')
    # Adoption verifies the update against the original full custody and
    # reproduces the complete new roster. Explicitly load the new scope
    # as a regular next-iteration source before marking the session complete.
    summary = scoped.inspect(paths[session.SCOPE_FILE], adopted_pin, confirmed=True)
    require(summary['lineage_progress_sha256'] == receipt['current_lineage_progress_sha256']
            and summary['latest_plan_sha256'] == receipt['current_plan_sha256']
            and summary['latest_evidence_sha256'] == receipt['current_evidence_sha256']
            and summary['latest_acceptance_sha256'] == receipt['current_acceptance_sha256'],
            'Adopted scope does not reproduce exact final session state')
    return receipt


def run(scope_path, scope_pin, intent_path, intent_pin, root, frozen_pin, *, confirmed=False):
    """Apply one explicit local revision; leave all originals and partial files intact."""
    require(confirmed is True and ab.pin(frozen_pin), 'Independent session preflight confirmation required')
    root = _root(root)
    inputs = _inputs(scope_path, scope_pin, intent_path, intent_pin, root)
    require(inputs[-1][session.PREFLIGHT_PIN] == frozen_pin, 'Original revision session preflight changed')
    root.mkdir(mode=0o700)
    receipt = _complete(scope_path, scope_pin, intent_path, intent_pin, root, inputs, frozen_pin, False)
    # Completion marker is exclusive and is written only after all
    # stages and the adopted scope have reproduced successfully.
    ws.exact_names(root, set(inputs[-1]['layout']) - {session.RECEIPT_FILE})
    operator._save(root / session.RECEIPT_FILE, canonical(receipt), session.MAX_BYTES)
    ws.exact_names(root, inputs[-1]['layout'])
    return receipt


@replay.unchanged_sources
def verify(scope_path, scope_pin, intent_path, intent_pin, root, frozen_pin, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(frozen_pin) and ab.pin(expected),
            'Independent retained session preflight and receipt digests required')
    root = _root(root, retained=True)
    inputs = _inputs(scope_path, scope_pin, intent_path, intent_pin, root)
    ws.exact_names(root, inputs[-1]['layout'])
    saved = _retained_json(root / session.RECEIPT_FILE, session.MAX_BYTES)
    require(saved.get(session.PIN) == expected
            and session.digest({key: value for key, value in saved.items() if key != session.PIN}) == expected,
            'Retained complete session receipt digest differs')
    receipt = _complete(scope_path, scope_pin, intent_path, intent_pin, root, inputs, frozen_pin, True)
    require(receipt[session.PIN] == expected and saved == receipt
            and _retained_json(root / session.RECEIPT_FILE, session.MAX_BYTES) == receipt,
            'Retained complete revision session differs from exact recomputation')
    ws.exact_names(root, inputs[-1]['layout'])
    return receipt


def _entry_names(root):
    # Bound the name population without reading unknown file contents.
    names = set()
    for path in root.iterdir():
        names.add(path.name)
        require(len(names) <= 1000000, 'Session directory entry population exceeds bound')
    return names


def _check_prefix_stage(stage, paths, source, scope_pin, intent, intent_pin, frozen, known):
    pred = frozen['predicted_result']
    revision_args = _revision_inputs(source, scope_pin, frozen)
    module = evidence if frozen['kind'] == scope.REVISIONS[0] else acceptance
    if stage == session.PREFLIGHT_FILE:
        require(_retained_json(paths[stage], session.MAX_BYTES) == frozen, 'Retained preflight differs')
        return frozen[session.PREFLIGHT_PIN]
    if stage == 'authored':
        value = authoring.verify(source, scope_pin, intent, intent_pin, paths[stage],
                                 frozen['authoring_sha256'], confirmed=True)
        require(value[author.PIN] == frozen['authoring_sha256'], 'Retained authoring differs')
        known['authoring'] = value
        return value[author.PIN]
    if stage == 'revision':
        pin = pred['revision_sha256']
        value = scoped.retain_revision(*revision_args, paths[stage], pin, verify=True, confirmed=True)
        session._revision(frozen, value, pin)
        require(value[module.PIN] == pin, 'Retained revision differs from prediction')
        known['revision'] = value
        return pin
    update_args = (*revision_args, paths['revision'], pred['revision_sha256'])
    if stage == 'update':
        value = scoped.preview_update(*update_args, confirmed=True)
        pin = value[update.PIN]
        require(value['current_lineage_progress_sha256'] == pred['progress_sha256']
                and scoped.retain_update(*update_args, paths[stage], pin, verify=True, confirmed=True) == value,
                'Retained update differs from exact prediction')
        known['update'] = value
        return value['current_lineage_progress_sha256']
    adoption_args = (*update_args, paths['update'], known['update'][update.PIN])
    if stage == session.SCOPE_FILE:
        value = scoped.preview_adopt(*adoption_args, confirmed=True)
        pin = pred['adopted_scope_sha256']
        require(value[scope.PIN] == pin and scoped._manifest(paths[stage], pin)[1] == value,
                'Retained adopted scope differs from prediction')
        summary = scoped.inspect(paths[stage], pin, confirmed=True)
        require(summary['lineage_progress_sha256'] == pred['progress_sha256']
                and summary['latest_plan_sha256'] == frozen['current_plan_sha256']
                and summary['latest_evidence_sha256'] == pred['evidence_sha256']
                and summary['latest_acceptance_sha256'] == pred['acceptance_sha256'],
                'Retained adopted scope does not reproduce predicted state')
        known['scope'] = value
        return pin
    require(stage == session.RECEIPT_FILE, 'Unexpected checkpoint stage')
    previous, original_intent, authored, _ = known['inputs']
    revision, transition, adopted = known['revision'], known['update'], known['scope']
    result = session.complete(previous, scope_pin, original_intent, intent_pin, authored, authored[author.PIN],
                              frozen, frozen[session.PREFLIGHT_PIN], revision, revision[module.PIN],
                              transition, transition[update.PIN], adopted, adopted[scope.PIN])
    require(_retained_json(paths[stage], session.MAX_BYTES) == result,
            'Retained complete session receipt differs from exact recomputation')
    return result[session.PIN]


def inspect_partial(scope_path, scope_pin, intent_path, intent_pin, root, frozen_pin, *, confirmed=False):
    """Independently verify the contiguous prefix without writing or resuming.

    The exact original source and read-only prediction must still reproduce.
    A stage that exists but cannot be independently verified is categorized
    as invalid; subsequent present stages remain unverified. Unknown
    names are counted, not opened or returned.
    """
    require(confirmed is True and ab.pin(frozen_pin), 'Independent private session preflight required')
    root = _root(root, retained=True)
    inputs = _inputs(scope_path, scope_pin, intent_path, intent_pin, root)
    frozen = inputs[-1]
    require(frozen[session.PREFLIGHT_PIN] == frozen_pin, 'Original revision session preflight changed')
    paths = {name: Path(path) for name, path in frozen['layout'].items()}
    names = _entry_names(root)
    known = {'inputs': inputs}
    observations = []
    blocked = False
    for stage in checkpoint.STAGES:
        if stage not in names:
            observations.append(checkpoint.observation(stage, 'absent'))
            blocked = True
        elif blocked:
            observations.append(checkpoint.observation(stage, 'unverified_predecessor'))
        else:
            try:
                require(not paths[stage].is_symlink(), 'Retained session stage cannot be a symbolic link')
                pin = _check_prefix_stage(stage, paths, scope_path, scope_pin, intent_path, intent_pin,
                                          frozen, known)
            except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
                observations.append(checkpoint.observation(stage, 'invalid'))
                blocked = True
            else:
                observations.append(checkpoint.observation(stage, 'verified', pin))
    require(_entry_names(root) == names and _inputs(scope_path, scope_pin, intent_path, intent_pin, root) == inputs,
            'Original source or session entry population changed during checkpoint inspection')
    return checkpoint.project(frozen, frozen_pin, observations, len(names - set(paths)))


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'run', 'verify', 'inspect-partial'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('scope', 'intent'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--session-root', type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--preflight-sha256', required=True)
        if operation == 'verify':
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    args = (a.scope, a.scope_sha256, a.intent, a.intent_sha256, a.session_root)
    try:
        if a.operation == 'preview':
            receipt = preview(*args, confirmed=True)
            field = session.PREFLIGHT_PIN
        elif a.operation == 'run':
            receipt = run(*args, a.preflight_sha256, confirmed=True)
            field = session.PIN
        elif a.operation == 'inspect-partial':
            receipt = inspect_partial(*args, a.preflight_sha256, confirmed=True)
            field = checkpoint.PIN
        else:
            receipt = verify(*args, a.preflight_sha256, a.expected_sha256, confirmed=True)
            field = session.PIN
        if a.show_private_json:
            print(canonical(receipt).decode('ascii'))
        else:
            print(receipt[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Local revision session refused or incomplete; preserve any partial directory and inspect exact sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
