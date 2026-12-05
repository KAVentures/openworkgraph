"""Private filesystem authoring for scope-bound local revision intent."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from . import task_context_pilot_delivery_advisory_investigation_lineage_stage_update_operator as update
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_author as author
from . import task_context_pilot_delivery_advisory_investigation_evidence_patch_operator as evidence
from . import task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator as acceptance

require = author.require
PIN = author.PIN
MAX_BUNDLE_BYTES = 2 * 1024 * 1024


def _read_materials(paths):
    result, total = {}, 0
    for key, path in paths.items():
        path = Path(path)
        require(path.resolve() == path, 'Replacement path must be canonical and nonsymlinked')
        data = batch._private_bytes(path, author.evidence.MAX_ARTIFACT_BYTES)
        total += len(data)
        require(total <= author.evidence.MAX_TOTAL_ARTIFACT_BYTES, 'Aggregate replacement bytes exceed bound')
        result[key] = data
    return result


def _base(args, kind):
    plan, evidence_source, review = update._current_sources(args)
    if kind == author.scope.REVISIONS[0]:
        return evidence.preview_base(plan, evidence_source, confirmed=True)
    require(evidence_source is not None, 'Current acceptance requires retained current evidence')
    return acceptance.preview_base(evidence_source, review, confirmed=True)


def _values(scope_path, scope_pin, intent_path, intent_pin, target=None):
    raw = batch._private_bytes(intent_path, author.MAX_INTENT_BYTES)
    intent = collector.decode(raw)
    require(author.canonical(intent) == raw, 'Retain canonical compact revision intent JSON')
    paths = author.artifact_paths(intent, intent_pin)
    require(intent['scope_sha256'] == scope_pin, 'Intent does not bind supplied scope')
    protected = [Path(intent_path), *(Path(path) for path in paths.values())]
    if target is not None:
        protected.append(Path(target))
    operator._separate([Path(scope_path), *protected])
    scope_raw, _ = scoped._manifest(scope_path, scope_pin)
    _, (args, _, _, _, _, _) = scoped._load(scope_path, scope_pin, additional=protected)
    base = _base(args, intent['kind'])
    materials = _read_materials(paths)
    files, result = author.project(scope_pin, base, intent, intent_pin, materials)
    require(all(len(value) <= MAX_BUNDLE_BYTES for value in files.values()),
            'Authored private bundle exceeds file bound')
    require(batch._private_bytes(intent_path, author.MAX_INTENT_BYTES) == raw
            and scoped._manifest(scope_path, scope_pin)[0] == scope_raw
            and _read_materials(paths) == materials, 'Source changed during revision authoring')
    return files, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit local revision authoring confirmation required')
    return _values(*args)[1]


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent private revision authoring preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Authored patch directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive authored patch directory')
    files, receipt = _values(*args, target=target)
    require(receipt[PIN] == expected, 'Original revision authoring preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in files.items():
            collector.save(target / name, raw)
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, MAX_BUNDLE_BYTES) == raw for name, raw in files.items()),
            'Retained authored patch bundle differs from exact recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('operation', choices=('preview', 'export', 'verify'))
    parser.add_argument('--scope', required=True, type=Path)
    parser.add_argument('--scope-sha256', required=True)
    parser.add_argument('--intent', required=True, type=Path)
    parser.add_argument('--intent-sha256', required=True)
    parser.add_argument('--confirm-local', action='store_true', required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--expected-sha256')
    args = parser.parse_args(argv)
    sources = (args.scope, args.scope_sha256, args.intent, args.intent_sha256)
    if args.operation == 'preview':
        if args.output is not None or args.expected_sha256 is not None:
            parser.error('Preview does not accept output or expected receipt flags')
        receipt = preview(*sources, confirmed=args.confirm_local)
    else:
        if args.output is None or args.expected_sha256 is None:
            parser.error('Export and verify require output and independent receipt digest')
        command = export if args.operation == 'export' else verify
        receipt = command(*sources, args.output, args.expected_sha256, confirmed=args.confirm_local)
    print(author.canonical(receipt).decode('utf-8'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
