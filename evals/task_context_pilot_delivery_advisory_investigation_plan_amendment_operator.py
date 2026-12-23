"""Operate exact local amendments between two retained investigation plans."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_release_plan_operator as release_cli
from . import task_context_pilot_delivery_advisory_investigation_plan_amendment as amendment
from . import task_context_pilot_replay as replay

require = ab.require
canonical = amendment.canonical


def retained_plan(spec_path, spec_pin, report_path, report_pin):
    require(ab.pin(spec_pin) and ab.pin(report_pin),
            'Independent retained plan specification and report digests required')
    return Path(spec_path), spec_pin, Path(report_path), report_pin


def _source_tuple(value):
    require(isinstance(value, (tuple, list)) and len(value) == 4,
            'Complete retained plan specification and report custody required')
    return retained_plan(*value)


def _plan(source, source_pin, retained):
    spec_path, spec_pin, report_path, report_pin = retained
    raw, spec = operator._canonical_file(spec_path, spec_pin, planning.MAX_PLAN_BYTES)
    result = planning.project(source, source_pin, spec, spec_pin)
    return raw, operator._report(report_path, report_pin, result, planning.PIN)


@replay.unchanged_sources
def _material(human_source, previous, current, additional=()):
    require(isinstance(human_source, (tuple, list)) and len(human_source) == 3,
            'Complete original human review custody required')
    params, source_path, source_pin = human_source
    previous, current = _source_tuple(previous), _source_tuple(current)
    protected = [*previous[::2], *current[::2], *(Path(path) for path in additional)]
    operator._separate(protected)
    candidates = output.OutputTargets(*protected)
    source = operator._human(params, source_path, source_pin, candidates)
    old_raw, old = _plan(source, source_pin, previous)
    new_raw, new = _plan(source, source_pin, current)
    # Both plans share exactly one reproduced original human source. Recheck
    # every retained source with a fresh independent verification pass.
    checked = operator._human(params, source_path, source_pin, candidates)
    require(checked == source
            and _plan(checked, source_pin, previous) == (old_raw, old)
            and _plan(checked, source_pin, current) == (new_raw, new),
            'Original retained plan amendment inputs changed during inspection')
    return source, source_pin, old, previous[-1], new, current[-1]


def _template(human_source, previous, current, reviewer_label, declared_date, policy,
              target=None):
    material = _material(human_source, previous, current,
                         additional=() if target is None else (target,))
    value = amendment.declaration(*material, reviewer_label, declared_date, policy)
    raw = canonical(value)
    require(len(raw) <= amendment.MAX_DECLARATION_BYTES,
            'Private plan amendment declaration template exceeds byte budget')
    return raw, value


def preview_template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private plan amendment template required')
    raw, value = _template(*args)
    return {'declaration': value, 'declaration_bytes_sha256': collector.sha(raw),
            'execution_authorized': False}


def export_template(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent amendment template preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, _ = _template(*params, target=target)
    require(collector.sha(raw) == expected, 'Original amendment template preview changed')
    operator._save(target, raw, amendment.MAX_DECLARATION_BYTES)
    return expected


def verify_template(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained amendment template digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, _ = _template(*params, target=target)
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, amendment.MAX_DECLARATION_BYTES) == raw,
            'Retained amendment template differs from exact recomputation')
    return expected


def _values(human_source, previous, current, declaration, declaration_pin, target=None):
    additional = [Path(declaration), *((Path(target),) if target is not None else ())]
    material = _material(human_source, previous, current, additional=additional)
    raw, value = operator._canonical_file(declaration, declaration_pin,
                                           amendment.MAX_DECLARATION_BYTES)
    result = amendment.project(*material, value, declaration_pin)
    require(operator._canonical_file(declaration, declaration_pin,
                                     amendment.MAX_DECLARATION_BYTES)[0] == raw,
            'Original plan amendment declaration changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained plan amendment inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent plan amendment preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[amendment.PIN] == expected, 'Original plan amendment preview changed')
    operator._save(target, canonical(result), amendment.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent plan amendment report digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[amendment.PIN] == expected
            and batch._private_bytes(target, amendment.MAX_REPORT_BYTES) == canonical(result),
            'Retained plan amendment differs from exact recomputation')
    return result


def _flags(p, source_kind, template):
    if source_kind == 'mixed':
        operator._flags(p, 'plan', True)
    else:
        release_cli._flags(p, 'plan', True)
    for name in ('previous-plan-spec', 'previous-plan-report', 'current-plan-spec', 'current-plan-report'):
        p.add_argument('--' + name, type=Path, required=True)
        p.add_argument('--' + name + '-sha256', required=True)
    if template:
        p.add_argument('--amendment-reviewer-label', required=True)
        p.add_argument('--amendment-date', required=True)
        p.add_argument('--amendment-policy', choices=amendment.POLICIES, required=True)
    else:
        p.add_argument('--amendment-declaration', type=Path, required=True)
        p.add_argument('--amendment-declaration-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for source_kind in ('mixed', 'release'):
        for operation in ('preview-template', 'export-template', 'verify-template', 'preview', 'export', 'verify'):
            p = sub.add_parser(source_kind + '-' + operation)
            p.set_defaults(source_kind=source_kind, operation=operation)
            _flags(p, source_kind, operation.endswith('-template'))
            if operation.startswith('preview'):
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def _args(a):
    human = (operator._args(a, 'plan', True) if a.source_kind == 'mixed' else release_cli._source(a))
    previous = retained_plan(a.previous_plan_spec, a.previous_plan_spec_sha256,
                             a.previous_plan_report, a.previous_plan_report_sha256)
    current = retained_plan(a.current_plan_spec, a.current_plan_spec_sha256,
                            a.current_plan_report, a.current_plan_report_sha256)
    args = (human, previous, current)
    if a.operation.endswith('-template'):
        return (*args, a.amendment_reviewer_label, a.amendment_date, a.amendment_policy)
    return (*args, a.amendment_declaration, a.amendment_declaration_sha256)


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        operation = {'preview-template': preview_template, 'export-template': export_template,
                     'verify-template': verify_template, 'preview': preview,
                     'export': export, 'verify': verify}[a.operation]
        if not a.operation.startswith('preview'):
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.operation.startswith('preview') and a.show_private_json:
            print(canonical(result).decode('ascii'))
        elif isinstance(result, str):
            print(result)
        else:
            field = 'declaration_bytes_sha256' if a.operation.endswith('-template') else amendment.PIN
            print(result[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Plan amendment refused; inspect exact original review and retained plan custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
