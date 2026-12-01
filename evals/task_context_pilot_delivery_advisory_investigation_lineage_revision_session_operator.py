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
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_author as author
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_author_operator as authoring
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from . import task_context_pilot_delivery_advisory_investigation_lineage_stage_update_operator as update
from . import task_context_pilot_delivery_advisory_investigation_evidence_patch_operator as evidence
from . import task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator as acceptance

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
    _, authored = authoring._values(source, scope_pin, intent_path, intent_pin, target=root)
    frozen = session.preflight(previous, scope_pin, intent, intent_pin, authored, authored[author.PIN], str(root))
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
    update_args = (*revision_args, paths['revision'], revision_pin)
    if verify:
        transition = _receipt(update, paths['update'], update.PIN)
        update_pin = transition[update.PIN]
        checked = scoped.retain_update(*update_args, paths['update'], update_pin, verify=True, confirmed=True)
    else:
        transition = scoped.preview_update(*update_args, confirmed=True)
        update_pin = transition[update.PIN]
        checked = scoped.retain_update(*update_args, paths['update'], update_pin, confirmed=True)
    require(checked == transition, 'Retained stage update differs from exact preview')
    adoption_args = (*update_args, paths['update'], update_pin)
    adopted = scoped.preview_adopt(*adoption_args, confirmed=True)
    adopted_pin = adopted[scope.PIN]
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


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'run', 'verify'):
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
