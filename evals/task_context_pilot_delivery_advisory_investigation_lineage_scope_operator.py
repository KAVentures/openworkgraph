"""Operate the current investigation lineage using one pinned private source manifest.

Only existing source-only argparse flags are parsed; no shell, arbitrary
command, provider request or captured content is executed. Every operation
reproduces its exact original retained source scope.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_replay as replay
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_operator as lineage
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_lineage_query as query
from . import task_context_pilot_delivery_advisory_investigation_lineage_worklist as worklist
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_lineage_stage_update_operator as update
from . import task_context_pilot_delivery_advisory_investigation_evidence_patch_operator as evidence_revision
from . import task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator as acceptance_revision

ROSTER = 'openworkgraph.delivery-advisory-investigation-lineage-stage-sources.v1'
SUMMARY = 'openworkgraph.delivery-advisory-investigation-lineage-scope-summary.v1'
SUMMARY_PIN = 'advisory_investigation_lineage_scope_summary_sha256'
MAX_ROSTER_BYTES = 2 * 1024 * 1024
require = ab.require
canonical = scope.canonical


class _SourceParser(argparse.ArgumentParser):
    def error(self, message):
        # Do not echo private argument values from a retained source manifest.
        raise ValueError('Invalid original lineage source-only arguments')


def _source_parser(kind):
    require(kind in scope.KINDS, 'Explicit supported original source kind required')
    parser = _SourceParser(add_help=False, allow_abbrev=False)
    lineage._flags(parser, kind)
    parser.set_defaults(source_kind=kind)
    return parser


def _absolute_paths(value):
    if isinstance(value, Path):
        require(value.is_absolute() and value.resolve() == value,
                'Manifest source paths must be canonical absolute private paths')
    elif isinstance(value, dict):
        for item in value.values():
            _absolute_paths(item)
    elif isinstance(value, (tuple, list)):
        for item in value:
            _absolute_paths(item)


def compile_scope(value, expected):
    original = scope.source(value, expected)
    parser = _source_parser(original['source_kind'])
    human, plans, amendments = lineage._args(parser.parse_args(original['source_arguments']))
    _absolute_paths((human, plans, amendments))
    require(len(plans) == len(original['stages'])
            and [row[-1] for row in plans] == [row['investigation_plan_sha256'] for row in original['stages']],
            'Manifest stage roster differs from exact original plan arguments')
    line = original['lineage_report']
    report = original['progress_report']
    args = (human, plans, amendments, Path(line['path']), line['sha256'], original['stages'])
    _absolute_paths((args, Path(report['path'])))
    return args, Path(report['path']), report['sha256']


@replay.unchanged_sources
def _verified(value, expected, additional=()):
    args, report_path, report_pin = compile_scope(value, expected)
    protected = [report_path, *(Path(path) for path in additional)]
    operator._separate(protected)
    report, plans, amendments, stages = retained._verified_sources(*args, additional=protected)
    require(report[progress.PIN] == report_pin
            and batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == canonical(report),
            'Manifest progress source differs from exact original recomputation')
    return args, report_path, report_pin, report, plans, stages


def _manifest(path, expected):
    path = Path(path)
    require(path.is_absolute() and path.resolve() == path, 'Use a canonical private absolute scope path')
    raw = batch._private_bytes(path, scope.MAX_BYTES)
    value = scope.source(collector.decode(raw), expected)
    require(canonical(value) == raw, 'Retained scope must use exact canonical compact JSON')
    return raw, value


def _load(path, expected, additional=()):
    raw, value = _manifest(path, expected)
    sources = _verified(value, expected, additional=(Path(path), *additional))
    require(batch._private_bytes(path, scope.MAX_BYTES) == raw,
            'Original retained scope changed during verification')
    return value, sources


def _roster(path, expected, lineage_pin, report_pin):
    _, value = operator._canonical_file(path, expected, MAX_ROSTER_BYTES)
    scope.exact(value, ('format', 'plan_lineage_sha256', 'lineage_progress_sha256', 'stages'))
    require(value['format'] == ROSTER and value['plan_lineage_sha256'] == lineage_pin
            and value['lineage_progress_sha256'] == report_pin,
            'Stage roster does not bind exact lineage and progress reports')
    scope._stages(value['stages'])
    return value


def _create(kind, arguments_path, arguments_pin, roster_path, roster_pin,
            lineage_path, lineage_pin, report_path, report_pin, target=None):
    raw, argv = operator._canonical_file(arguments_path, arguments_pin, scope.MAX_BYTES)
    scope._arguments(argv)
    roster = _roster(roster_path, roster_pin, lineage_pin, report_pin)
    value = scope.create(kind, argv, scope.pair(lineage_path, lineage_pin),
                         scope.pair(report_path, report_pin), roster['stages'])
    protected = [Path(arguments_path), Path(roster_path), *((Path(target),) if target is not None else ())]
    _verified(value, value[scope.PIN], additional=protected)
    require(operator._canonical_file(arguments_path, arguments_pin, scope.MAX_BYTES)[0] == raw
            and _roster(roster_path, roster_pin, lineage_pin, report_pin) == roster,
            'Original scope authoring sources changed during inspection')
    return value


def preview_create(*args, confirmed=False):
    require(confirmed is True, 'Explicit private scope creation required')
    return _create(*args)


def export_create(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent scope preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _create(*params, target=target)
    require(result[scope.PIN] == expected, 'Original scope preview changed')
    operator._save(target, canonical(result), scope.MAX_BYTES)
    return result


def _summary(report, expected):
    """Project a summary from already independently reproduced scope material."""
    latest = report['versions'][-1]
    result = {'format': SUMMARY, 'scope_sha256': expected, 'lineage_progress_sha256': report[progress.PIN],
              'plan_lineage_sha256': report['plan_lineage_sha256'], 'version_count': report['version_count'],
              'latest_plan_sha256': latest['investigation_plan_sha256'],
              'latest_evidence_sha256': latest['version_evidence_sha256'],
              'latest_acceptance_sha256': latest['version_acceptance_sha256'],
              'current_planned_task_count': latest['task_count'],
              'current_planned_task_progress_counts': latest['planned_task_progress_counts'],
              'current_local_acceptance_count': latest['planned_tasks_with_local_acceptance_declared'],
              'original_proposal_count': report['original_proposal_count'],
              'execution_authorized': False, 'external_distribution_authorized': False,
              'business_outcome_verified': False, 'resolved_original_action_count': 0}
    result[SUMMARY_PIN] = scope.digest(result)
    return result


def inspect(path, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private scope inspection required')
    _, (_, _, _, report, _, _) = _load(path, expected)
    return _summary(report, expected)

def read_worklist(path, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private current worklist inspection required')
    _, (_, _, pin, report, plans, stages) = _load(path, expected)
    return worklist.project(report, pin, *plans[-1], stages[-1])


def read_query(path, expected, value, cursor=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private lineage query required')
    query.validate(value)
    _, (_, _, pin, report, _, _) = _load(path, expected)
    return query.page(report, pin, value, cursor)


def revision_base(path, expected, kind, *, confirmed=False):
    require(confirmed is True and kind in scope.REVISIONS, 'Explicit private current revision base required')
    _, (args, _, _, _, _, _) = _load(path, expected)
    plan, evidence, review = update._current_sources(args)
    if kind == scope.REVISIONS[0]:
        return evidence_revision.preview_base(plan, evidence, confirmed=True)
    require(evidence is not None, 'Current acceptance requires retained current evidence')
    return acceptance_revision.preview_base(evidence, review, confirmed=True)


def _revision_inputs(path, expected, kind, patch_path, patch_pin, replacement, additional=()):
    raw, value = _manifest(path, expected)
    args, report_path, _ = compile_scope(value, expected)
    protected = [Path(path), *update._revision_paths(args, kind, patch_path, patch_pin, replacement),
                 *(Path(item) for item in additional)]
    operator._separate(protected)
    _verified(value, expected, additional=protected)
    require(batch._private_bytes(path, scope.MAX_BYTES) == raw, 'Original scope changed during revision preparation')
    plan, evidence, review = update._current_sources(args)
    if kind == scope.REVISIONS[0]:
        return evidence_revision, (plan, evidence, patch_path, patch_pin, *replacement)
    require(evidence is not None, 'Current acceptance requires retained current evidence')
    return acceptance_revision, (evidence, review, patch_path, patch_pin)


def preview_revision(path, expected, kind, patch_path, patch_pin, replacement, *, confirmed=False):
    require(confirmed is True, 'Explicit private current revision preview required')
    module, args = _revision_inputs(path, expected, kind, patch_path, patch_pin, replacement)
    return module.preview(*args, confirmed=True)


def retain_revision(path, expected, kind, patch_path, patch_pin, replacement,
                    target, revision_pin, *, verify=False, confirmed=False):
    require(confirmed is True and type(verify) is bool and ab.pin(revision_pin),
            'Independent private revision preview required')
    module, args = _revision_inputs(path, expected, kind, patch_path, patch_pin, replacement,
                                    additional=(target,))
    operation = module.verify if verify else module.export
    return operation(*args, target, revision_pin, confirmed=True)


def _update_args(path, expected, kind, patch_path, patch_pin, replacement, bundle, revision_pin,
                 additional=()):
    raw, value = _manifest(path, expected)
    args, report_path, report_pin = compile_scope(value, expected)
    protected = [Path(path), Path(report_path), Path(bundle),
                 *update._revision_paths(args, kind, patch_path, patch_pin, replacement),
                 *(Path(item) for item in additional)]
    operator._separate(protected)
    _verified(value, expected, additional=[item for item in protected if item != report_path])
    require(batch._private_bytes(path, scope.MAX_BYTES) == raw, 'Original scope changed during update preparation')
    return value, (args, report_path, report_pin, kind, patch_path, patch_pin, replacement, bundle, revision_pin)


def preview_update(*args, confirmed=False):
    require(confirmed is True, 'Explicit private current version update preview required')
    _, params = _update_args(*args)
    return update.preview(*params, confirmed=True)


def retain_update(*args, verify=False, confirmed=False):
    require(confirmed is True and type(verify) is bool and ab.pin(args[-1]),
            'Independent private version update preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    _, update_args = _update_args(*params, additional=(target,))
    operation = update.verify if verify else update.export
    return operation(*update_args, target, expected, confirmed=True)


def _adopt(path, expected, kind, patch_path, patch_pin, replacement, bundle, revision_pin,
           update_bundle, update_pin, target=None):
    protected = [Path(update_bundle), *((Path(target),) if target is not None else ())]
    previous, params = _update_args(path, expected, kind, patch_path, patch_pin, replacement,
                                    bundle, revision_pin, additional=protected)
    receipt = update.verify(*params, update_bundle, update_pin, confirmed=True)
    new_path = Path(update_bundle) / update.PROGRESS
    new_pin = receipt['current_lineage_progress_sha256']
    roster = _roster(Path(update_bundle) / update.STAGES, receipt['updated_stage_sources_bytes_sha256'],
                     previous['lineage_report']['sha256'], new_pin)
    value = scope.replace_progress(previous, expected, kind, scope.pair(new_path, new_pin), roster['stages'])
    # Do not treat the update directory itself as a protected candidate:
    # its new progress file is an exact source of the new manifest.
    _verified(value, value[scope.PIN], additional=(Path(path), Path(params[1]),
                  *((Path(target),) if target is not None else ())))
    require(_manifest(path, expected)[1] == previous
            and _roster(Path(update_bundle) / update.STAGES, receipt['updated_stage_sources_bytes_sha256'],
                         previous['lineage_report']['sha256'], new_pin) == roster,
            'Original scope adoption sources changed during inspection')
    return value


def preview_adopt(*args, confirmed=False):
    require(confirmed is True, 'Explicit private current scope adoption required')
    return _adopt(*args)


def export_adopt(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent scope adoption preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _adopt(*params, target=target)
    require(result[scope.PIN] == expected, 'Original scope adoption preview changed')
    operator._save(target, canonical(result), scope.MAX_BYTES)
    return result


def _pair_flags(p, name):
    p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--' + name + '-sha256', required=True)


def _revision_flags(p):
    p.add_argument('--kind', choices=scope.REVISIONS, required=True)
    _pair_flags(p, 'patch')
    p.add_argument('--replacement-index', type=Path)
    p.add_argument('--replacement-index-sha256')


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='command', required=True)
    commands = ('preview-create', 'export-create', 'inspect', 'worklist', 'query', 'revision-base',
                'preview-revision', 'export-revision', 'verify-revision',
                'preview-update', 'export-update', 'verify-update', 'preview-adopt', 'export-adopt')
    for command in commands:
        p = sub.add_parser(command, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if command.endswith('-create'):
            p.add_argument('--source-kind', choices=scope.KINDS, required=True)
            for name in ('source-arguments', 'stage-roster', 'lineage-report', 'progress-report'):
                _pair_flags(p, name)
        else:
            _pair_flags(p, 'scope')
            if command == 'query':
                p.add_argument('--view', choices=query.KINDS, required=True)
                p.add_argument('--version', action='append', type=int, default=[])
                p.add_argument('--task-id', action='append', default=[])
                p.add_argument('--proposal-number', action='append', type=int, default=[])
                p.add_argument('--state', default='all')
                p.add_argument('--latest-only', action='store_true')
                p.add_argument('--earlier-acceptance-uninherited-only', action='store_true')
                p.add_argument('--max-rows', type=int, default=20)
                p.add_argument('--max-bytes', type=int, default=16384)
                p.add_argument('--cursor-json')
            elif command == 'revision-base':
                p.add_argument('--kind', choices=scope.REVISIONS, required=True)
            elif command.endswith(('-revision', '-update', '-adopt')):
                _revision_flags(p)
                if command.endswith(('-update', '-adopt')):
                    _pair_flags(p, 'revision-bundle')
                if command.endswith('-adopt'):
                    _pair_flags(p, 'update-bundle')
        if command.startswith(('export-', 'verify-')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        else:
            p.add_argument('--show-private-json', action='store_true')
    return parser


def _pair_args(a, name):
    return getattr(a, name), getattr(a, name + '_sha256')


def _command(a):
    name = a.command
    if name.endswith('-create'):
        params = (a.source_kind, *_pair_args(a, 'source_arguments'), *_pair_args(a, 'stage_roster'),
                  *_pair_args(a, 'lineage_report'), *_pair_args(a, 'progress_report'))
        operation = preview_create if name.startswith('preview-') else export_create
        return operation, params, scope.PIN
    params = _pair_args(a, 'scope')
    if name == 'inspect':
        return inspect, params, SUMMARY_PIN
    if name == 'worklist':
        return read_worklist, params, worklist.PIN
    if name == 'query':
        value = query.query(a.view, versions=a.version, task_ids=a.task_id, proposal_numbers=a.proposal_number,
                            state=a.state, latest_only=a.latest_only,
                            earlier_acceptance_uninherited_only=a.earlier_acceptance_uninherited_only,
                            max_rows=a.max_rows, max_bytes=a.max_bytes)
        cursor = None
        if a.cursor_json is not None:
            raw = a.cursor_json.encode('utf-8')
            require(len(raw) <= 2048, 'Lineage cursor exceeds byte budget')
            cursor = collector.decode(raw)
        return read_query, (*params, value, cursor), query.PIN
    if name == 'revision-base':
        return revision_base, (*params, a.kind), 'previous_declaration_sha256'
    replacement = _pair_args(a, 'replacement_index')
    require(all(item is None for item in replacement) or all(item is not None for item in replacement),
            'Complete replacement index custody required')
    replacement = None if replacement[0] is None else replacement
    params = (*params, a.kind, *_pair_args(a, 'patch'), replacement)
    if name.endswith('-revision'):
        module = evidence_revision if a.kind == scope.REVISIONS[0] else acceptance_revision
        return preview_revision if name.startswith('preview-') else retain_revision, params, module.PIN
    params = (*params, *_pair_args(a, 'revision_bundle'))
    if name.endswith('-update'):
        return preview_update if name.startswith('preview-') else retain_update, params, update.PIN
    params = (*params, *_pair_args(a, 'update_bundle'))
    return preview_adopt if name.startswith('preview-') else export_adopt, params, scope.PIN


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        operation, params, pin = _command(a)
        kwargs = {'confirmed': True}
        if a.command.startswith(('export-', 'verify-')):
            params = (*params, a.output, a.expected_sha256)
            if a.command.startswith('verify-'):
                kwargs['verify'] = True
        result = operation(*params, **kwargs)
        if getattr(a, 'show_private_json', False):
            print(canonical(result).decode('ascii'))
        else:
            print(result[pin])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Lineage scope refused; inspect exact private manifest, source and revision custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
