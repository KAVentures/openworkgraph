"""Operate the private investigation plan, evidence and acceptance workflow.

Every stage independently recomputes its retained upstream artifacts.
Artifact bytes are explicitly declared and pinned; no directory traversal,
automatic execution, provider request or production approval occurs.
"""
import argparse
from contextvars import ContextVar
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_mixed_human as human_operator
from . import task_context_pilot_delivery_advisory_mixed_human_projection as human
from . import task_context_pilot_delivery_advisory_mixed_review as exchange
from . import task_context_pilot_delivery_advisory_mixed_review_projection as review
from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-investigation-artifact-index.v1'
MAX_INDEX = 512 * 1024
MAX_REPORT = 2 * 1024 * 1024
MAX_FILES = planning.MAX_TASKS * planning.MAX_ARTIFACTS
STAGES = ('plan', 'evidence', 'acceptance')
MAX_RELEASE_REVIEW_DEPTH = 3
_RELEASE_DEPTH = ContextVar('investigation_release_review_depth', default=0)
require = ab.require
canonical = planning.canonical


def _separate(paths):
    output.disjoint_population(paths)


def _canonical_file(path, expected, limit):
    require(ab.pin(expected), 'Independent private declaration byte digest required')
    raw = batch._private_bytes(path, limit)
    require(collector.sha(raw) == expected, 'Original private declaration bytes changed')
    value = collector.decode(raw)
    require(canonical(value) == raw, 'Private declaration must use canonical compact JSON')
    return raw, value


def _save(target, raw, limit):
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive private investigation artifact')
    require(0 < len(raw) <= limit, 'Private investigation artifact exceeds byte budget')
    collector.save(target, raw)
    require(batch._private_bytes(target, limit) == raw, 'Saved investigation artifact differs')


def _report(path, expected, value, field):
    require(ab.pin(expected) and value[field] == expected
            and batch._private_bytes(path, MAX_REPORT) == canonical(value),
            'Retained investigation report differs from exact recomputation')
    return value


def release_review_source(*args):
    """Tag an exact release decision source without changing the existing mixed API."""
    require(len(args) == 5, 'Complete retained release decision source required')
    return {'source_kind': 'release_review', 'decision_args': tuple(args)}


def _release_args(params):
    require(isinstance(params, dict) and set(params) == {'source_kind', 'decision_args'}
            and params['source_kind'] == 'release_review'
            and isinstance(params['decision_args'], (tuple, list))
            and len(params['decision_args']) == 5,
            'Explicit supported investigation human source required')
    return params['decision_args']


def _human_paths(params, retained):
    if isinstance(params, dict):
        _, returned, _, declaration, _ = _release_args(params)
        return [returned, declaration, retained]
    exchange_args, returned, _, declaration, _ = params
    return [*human_operator._protected(exchange_args), returned, declaration, retained]


def _human(params, retained, expected, target=None):
    if isinstance(params, dict):
        # Lazy import avoids the release operator's dependency on our
        # shared canonical filesystem and path-boundary primitives.
        from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
        from . import task_context_pilot_delivery_advisory_investigation_release_decision_operator as release
        args = _release_args(params)
        require(ab.pin(expected), 'Independent retained release decision digest required')
        protected = _human_paths(params, retained)
        _separate(protected)
        if target is not None:
            output.disjoint_outputs([target], protected)
        candidates = output.OutputTargets(retained, *((target,) if target is not None else ()))
        depth = _RELEASE_DEPTH.get()
        require(depth < MAX_RELEASE_REVIEW_DEPTH,
                'Nested release investigation source exceeds bounded verification depth')
        token = _RELEASE_DEPTH.set(depth + 1)
        try:
            value = release._values(*args, target=candidates.paths[0], additional=candidates.paths[1:])
        finally:
            _RELEASE_DEPTH.reset(token)
        require(value[decision.PIN] == expected
                and batch._private_bytes(retained, decision.MAX_REPORT_BYTES) == canonical(value),
                'Retained release decision differs from exact recomputation')
        return value
    require(len(params) == 5 and ab.pin(expected), 'Exact original human review custody required')
    protected = _human_paths(params, retained)
    _separate(protected)
    if target is not None:
        output.disjoint_outputs([target], protected)
    candidates = output.OutputTargets(retained, *((target,) if target is not None else ()))
    value = human_operator._values(*params, target=candidates)
    require(value[human.PIN] == expected
            and batch._private_bytes(retained, human_operator.MAX_REPORT) == canonical(value),
            'Retained human review differs from exact recomputation')
    return value


def _plan(params, retained, expected, spec, spec_pin, target=None):
    protected = _human_paths(params, retained)
    output.disjoint_outputs([spec], protected)
    if target is not None:
        output.disjoint_outputs([target], [spec, *protected])
    candidates = output.OutputTargets(spec, *((target,) if target is not None else ()))
    source = _human(params, retained, expected, candidates)
    raw, value = _canonical_file(spec, spec_pin, planning.MAX_PLAN_BYTES)
    result = planning.project(source, expected, value, spec_pin)
    require(_canonical_file(spec, spec_pin, planning.MAX_PLAN_BYTES)[0] == raw,
            'Original plan changed during investigation planning')
    require(len(canonical(result)) <= MAX_REPORT, 'Investigation plan report exceeds byte budget')
    return result


def _plan_retained(args, path, expected, target=None):
    require(len(args) == 5, 'Original investigation plan specification required')
    protected = [*_human_paths(args[0], args[1]), args[3]]
    output.disjoint_outputs([path], protected)
    if target is not None:
        output.disjoint_outputs([target], [path, *protected])
    candidates = output.OutputTargets(path, *((target,) if target is not None else ()))
    value = _plan(*args, target=candidates)
    return _report(path, expected, value, planning.PIN)


def artifact_entry(task_id, artifact_id, path):
    return {'task_id': planning.identifier(task_id), 'artifact_id': planning.identifier(artifact_id),
            'path': str(comparison._path(str(path)))}


def artifact_index(plan_pin, declaration_pin, rows):
    require(ab.pin(plan_pin) and ab.pin(declaration_pin), 'Exact plan and evidence declaration pins required')
    value = {'format': INDEX, 'investigation_plan_sha256': plan_pin,
             'evidence_declaration_bytes_sha256': declaration_pin, 'artifacts': list(rows)}
    _index(value, plan_pin, declaration_pin)
    return value


def _index(value, plan_pin, declaration_pin):
    planning.exact(value, ('format', 'investigation_plan_sha256',
                           'evidence_declaration_bytes_sha256', 'artifacts'))
    require(value['format'] == INDEX and value['investigation_plan_sha256'] == plan_pin
            and value['evidence_declaration_bytes_sha256'] == declaration_pin
            and isinstance(value['artifacts'], list) and len(value['artifacts']) <= MAX_FILES,
            'Original private artifact index scope differs')
    keys, paths = set(), []
    for row in value['artifacts']:
        planning.exact(row, ('task_id', 'artifact_id', 'path'))
        key = (planning.identifier(row['task_id']), planning.identifier(row['artifact_id']))
        require(key not in keys, 'Duplicate original task artifact mapping')
        keys.add(key)
        paths.append(comparison._path(row['path']))
    _separate(paths)
    return value['artifacts'], paths


def _artifact_bytes(value, rows, paths):
    slots = {}
    total = 0
    for task in value['tasks']:
        for row in task['artifacts']:
            if row['state'] == 'retained':
                key = (task['task_id'], row['artifact_id'])
                require(key not in slots, 'Duplicate retained original task artifact')
                size = planning.integer(row['byte_count'], 1, intake.MAX_ARTIFACT_BYTES)
                require(ab.pin(row['bytes_sha256']), 'Independent retained artifact digest required')
                total += size
                slots[key] = row
    require(total <= intake.MAX_TOTAL_ARTIFACT_BYTES
            and set(slots) == {(row['task_id'], row['artifact_id']) for row in rows},
            'Original retained artifact population or aggregate byte budget differs')
    result = {}
    for row, path in zip(rows, paths):
        key = (row['task_id'], row['artifact_id'])
        slot = slots[key]
        raw = batch._private_bytes(path, slot['byte_count'])
        require(len(raw) == slot['byte_count'] and collector.sha(raw) == slot['bytes_sha256'],
                'Original retained task artifact bytes changed')
        result[key] = raw
    return result


def _evidence_material(plan_args, plan_path, plan_pin, declaration, declaration_pin, index, index_pin,
                       target=None):
    protected = [*_human_paths(plan_args[0], plan_args[1]), plan_args[3], plan_path, declaration, index]
    _separate(protected)
    if target is not None:
        output.disjoint_outputs([target], protected)
    raw, value = _canonical_file(declaration, declaration_pin, intake.MAX_DECLARATION)
    index_raw, index_value = _canonical_file(index, index_pin, MAX_INDEX)
    rows, paths = _index(index_value, plan_pin, declaration_pin)
    output.disjoint_outputs(paths, protected)
    if target is not None:
        output.disjoint_outputs([target], paths)
    # Verify all candidates against the same independently recomputed source.
    # The wrapper is passed only through read-only disjoint-output checks.
    candidates = output.OutputTargets(declaration, index, *paths,
                                      *((target,) if target is not None else ()))
    plan = _plan_retained(plan_args, plan_path, plan_pin, candidates)
    result = _evidence_from_verified_plan(plan, plan_pin, declaration, declaration_pin,
                                          index, index_pin, raw, value, index_raw, rows, paths)
    return result, plan


def _evidence_from_verified_plan(plan, plan_pin, declaration, declaration_pin,
                                 index, index_pin, raw, value, index_raw, rows, paths):
    """Only call after independent plan verification and complete path separation."""
    artifacts = _artifact_bytes(value, rows, paths)
    result = intake.project(plan, plan_pin, value, declaration_pin, artifacts)
    require(_canonical_file(declaration, declaration_pin, intake.MAX_DECLARATION)[0] == raw
            and _canonical_file(index, index_pin, MAX_INDEX)[0] == index_raw
            and _artifact_bytes(value, rows, paths) == artifacts,
            'Original investigation evidence changed during inspection')
    require(len(canonical(result)) <= MAX_REPORT, 'Investigation evidence report exceeds byte budget')
    return result


def _evidence(plan_args, plan_path, plan_pin, declaration, declaration_pin, index, index_pin, target=None):
    return _evidence_material(plan_args, plan_path, plan_pin, declaration, declaration_pin,
                              index, index_pin, target=target)[0]


def _evidence_retained_material(args, path, expected, target=None):
    require(len(args) == 7, 'Original investigation evidence custody required')
    plan_args, plan_path, _, declaration, _, index, _ = args
    protected = [*_human_paths(plan_args[0], plan_args[1]), plan_args[3],
                 plan_path, declaration, index]
    output.disjoint_outputs([path], protected)
    if target is not None:
        output.disjoint_outputs([target], [path, *protected])
    _, value = _canonical_file(index, args[-1], MAX_INDEX)
    _, artifact_paths = _index(value, args[2], args[4])
    output.disjoint_outputs([path], artifact_paths)
    candidates = output.OutputTargets(path, *((target,) if target is not None else ()))
    result, plan = _evidence_material(*args, target=candidates)
    return _report(path, expected, result, intake.PIN), plan


def _evidence_retained(args, path, expected, target=None):
    return _evidence_retained_material(args, path, expected, target)[0]


def _acceptance_material(evidence_args, evidence_path, evidence_pin, declaration, declaration_pin, target=None):
    plan_args, plan_path, plan_pin, evidence_declaration, _, index, _ = evidence_args
    protected = [*_human_paths(plan_args[0], plan_args[1]), plan_args[3],
                 plan_path, evidence_declaration, index, evidence_path]
    output.disjoint_outputs([declaration], protected)
    if target is not None:
        output.disjoint_outputs([target], [declaration, *protected])
    _, index_value = _canonical_file(index, evidence_args[-1], MAX_INDEX)
    _, artifact_paths = _index(index_value, plan_pin, evidence_args[4])
    output.disjoint_outputs([declaration], artifact_paths)
    candidates = output.OutputTargets(declaration, *((target,) if target is not None else ()))
    evidence, plan = _evidence_retained_material(evidence_args, evidence_path, evidence_pin, candidates)
    result = _acceptance_from_verified_evidence(plan, plan_pin, evidence, evidence_pin,
                                               declaration, declaration_pin)
    return result, plan, evidence


def _acceptance(evidence_args, evidence_path, evidence_pin, declaration, declaration_pin, target=None):
    return _acceptance_material(evidence_args, evidence_path, evidence_pin,
                                declaration, declaration_pin, target)[0]


def _acceptance_from_verified_evidence(plan, plan_pin, evidence, evidence_pin, declaration, declaration_pin):
    """Only call after independent plan/evidence verification and path separation."""
    raw, value = _canonical_file(declaration, declaration_pin, acceptance.MAX_DECLARATION)
    result = acceptance.project(plan, plan_pin, evidence, evidence_pin, value, declaration_pin)
    require(_canonical_file(declaration, declaration_pin, acceptance.MAX_DECLARATION)[0] == raw,
            'Original acceptance declaration changed during inspection')
    require(len(canonical(result)) <= MAX_REPORT, 'Investigation acceptance report exceeds byte budget')
    return result


def _retained_stages(plan_source, evidence_source=None, acceptance_source=None, target=None):
    """Reproduce the latest retained stage once and return exact upstream material.

    All provided tuples must refer to the same original custody. The
    latest stage protects every candidate path against nested sources.
    This is an in-call optimization, not a persistent verification cache.
    """
    require(isinstance(plan_source, (tuple, list)) and len(plan_source) == 3,
            'Complete retained investigation plan source required')
    plan_args, plan_path, plan_pin = plan_source
    require(isinstance(plan_args, (tuple, list)) and len(plan_args) == 5,
            'Complete investigation plan declaration custody required')
    if evidence_source is not None:
        require(isinstance(evidence_source, (tuple, list)) and len(evidence_source) == 3,
                'Complete retained investigation evidence source required')
        evidence_args, evidence_path, evidence_pin = evidence_source
        require(isinstance(evidence_args, (tuple, list)) and len(evidence_args) == 7
                and tuple(evidence_args[:3]) == tuple(plan_source),
                'Retained evidence refers to another original plan')
    if acceptance_source is not None:
        require(evidence_source is not None and isinstance(acceptance_source, (tuple, list))
                and len(acceptance_source) == 3,
                'Complete retained investigation acceptance and evidence sources required')
        decision_args, decision_path, decision_pin = acceptance_source
        require(isinstance(decision_args, (tuple, list)) and len(decision_args) == 5
                and tuple(decision_args[:3]) == tuple(evidence_source),
                'Retained acceptance refers to another original evidence source')
        if target is not None:
            output.disjoint_outputs([target], [decision_path])
        candidates = output.OutputTargets(decision_path, *((target,) if target is not None else ()))
        decision, plan, evidence = _acceptance_material(*decision_args, target=candidates)
        _report(decision_path, decision_pin, decision, acceptance.PIN)
        return plan, evidence, decision
    if evidence_source is not None:
        evidence, plan = _evidence_retained_material(*evidence_source, target=target)
        return plan, evidence, None
    return _plan_retained(*plan_source, target=target), None, None


def _stage(stage, args, target=None):
    require(stage in STAGES, 'Explicit investigation stage required')
    operation = {'plan': _plan, 'evidence': _evidence, 'acceptance': _acceptance}[stage]
    return operation(*args, target=target)


def _pin_field(stage):
    return {'plan': planning.PIN, 'evidence': intake.PIN, 'acceptance': acceptance.PIN}[stage]


def preview(stage, args, *, confirmed=False):
    require(confirmed is True, 'Explicit local investigation inspection required')
    return _stage(stage, args)


def export(stage, args, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent investigation preview required')
    result = _stage(stage, args, Path(target))
    require(result[_pin_field(stage)] == expected, 'Original investigation preview changed')
    _save(target, canonical(result), MAX_REPORT)
    return result


def verify(stage, args, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent investigation report digest required')
    result = _stage(stage, args, Path(target))
    return _report(target, expected, result, _pin_field(stage))


def _template(stage, args, target=None):
    if stage == 'plan':
        params, retained, expected = args
        source = _human(params, retained, expected, target)
        value = planning.specification(source, expected)
    elif stage == 'evidence':
        plan_args, plan_path, plan_pin = args
        source = _plan_retained(plan_args, plan_path, plan_pin, target)
        value = intake.declaration(source, plan_pin)
    else:
        require(stage == 'acceptance', 'Explicit investigation template stage required')
        evidence_args, evidence_path, evidence_pin = args
        plan_args, plan_path, plan_pin = evidence_args[:3]
        evidence, plan = _evidence_retained_material(evidence_args, evidence_path, evidence_pin, target)
        value = acceptance.declaration(plan, plan_pin, evidence, evidence_pin)
    raw = canonical(value)
    limit = {'plan': planning.MAX_PLAN_BYTES, 'evidence': intake.MAX_DECLARATION,
             'acceptance': acceptance.MAX_DECLARATION}[stage]
    require(len(raw) <= limit, 'Investigation template exceeds byte budget')
    return raw, value, limit


def preview_template(stage, args, *, confirmed=False):
    require(confirmed is True, 'Explicit private investigation template required')
    raw, value, _ = _template(stage, args)
    return {'declaration': value, 'declaration_bytes_sha256': collector.sha(raw),
            'execution_authorized': False}


def export_template(stage, args, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent investigation template preview required')
    raw, _, limit = _template(stage, args, Path(target))
    require(collector.sha(raw) == expected, 'Original investigation template preview changed')
    _save(target, raw, limit)
    return expected


def _flags(p, stage, template):
    p.add_argument('--descriptor', type=Path, action='append', required=True)
    p.add_argument('--descriptor-sha256', action='append', required=True)
    names = ['source', 'plan', 'batch', 'workbench', 'timeline-index', 'timeline-bundle',
             'context-plan', 'context-bundle', 'review-bundle', 'response', 'return-report',
             'human-declaration', 'human-report']
    if stage != 'plan' or not template:
        names.append('investigation-spec')
    if stage != 'plan':
        names.append('investigation-plan-report')
    if stage == 'acceptance' or stage == 'evidence' and not template:
        names.extend(('evidence-declaration', 'artifact-index'))
    if stage == 'acceptance':
        names.append('investigation-evidence-report')
        if not template:
            names.append('acceptance-declaration')
    for flag in names:
        p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--' + flag + '-sha256', required=True)
    p.add_argument('--select', action='append', required=True)
    p.add_argument('--max-packet-bytes', type=int, default=review.MAX_PACKET)
    p.add_argument('--confirm-local', action='store_true', required=True)


def _args(a, stage, template):
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256, a.workbench, a.workbench_sha256)
    args = (common, a.timeline_index, a.timeline_index_sha256,
            a.timeline_bundle, a.timeline_bundle_sha256, a.context_plan, a.context_plan_sha256)
    exchange_args = (args, a.context_bundle, a.context_bundle_sha256,
                     [exchange._selector(x) for x in a.select], a.max_packet_bytes,
                     a.review_bundle, a.review_bundle_sha256, a.response, a.response_sha256)
    human_args = (exchange_args, a.return_report, a.return_report_sha256,
                  a.human_declaration, a.human_declaration_sha256)
    base = (human_args, a.human_report, a.human_report_sha256)
    if stage == 'plan' and template:
        return base
    plan_args = (*base, a.investigation_spec, a.investigation_spec_sha256)
    if stage == 'plan':
        return plan_args
    base = (plan_args, a.investigation_plan_report, a.investigation_plan_report_sha256)
    if stage == 'evidence' and template:
        return base
    evidence_args = (*base, a.evidence_declaration, a.evidence_declaration_sha256,
                     a.artifact_index, a.artifact_index_sha256)
    if stage == 'evidence':
        return evidence_args
    base = (evidence_args, a.investigation_evidence_report, a.investigation_evidence_report_sha256)
    if template:
        return base
    return (*base, a.acceptance_declaration, a.acceptance_declaration_sha256)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for stage in STAGES:
        for operation in ('preview-template', 'export-template', 'preview', 'export', 'verify'):
            p = sub.add_parser(stage + '-' + operation)
            p.set_defaults(stage=stage, operation=operation)
            _flags(p, stage, operation.endswith('-template'))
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
        args = _args(a, a.stage, a.operation.endswith('-template'))
        if a.operation == 'preview-template':
            result = preview_template(a.stage, args, confirmed=True)
            digest = result['declaration_bytes_sha256']
        elif a.operation == 'export-template':
            digest = export_template(a.stage, args, a.output, a.expected_sha256, confirmed=True)
        else:
            if a.operation == 'preview':
                result = preview(a.stage, args, confirmed=True)
            else:
                operation = export if a.operation == 'export' else verify
                result = operation(a.stage, args, a.output, a.expected_sha256, confirmed=True)
            digest = result[_pin_field(a.stage)]
        if a.operation.startswith('preview') and a.show_private_json:
            print(canonical(result).decode('ascii'))
        else:
            print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Investigation refused; inspect exact source, declaration and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
