"""Operate contiguous plan lineage from exact retained plans and amendment declarations."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan_amendment as amendment
from . import task_context_pilot_delivery_advisory_investigation_plan_amendment_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage as lineage
from . import task_context_pilot_delivery_advisory_investigation_release_plan_operator as release_cli
from . import task_context_pilot_replay as replay

require = ab.require
canonical = lineage.canonical


def amendment_source(declaration_path, declaration_pin, report_path, report_pin):
    require(ab.pin(declaration_pin) and ab.pin(report_pin),
            'Independent retained amendment declaration and report digests required')
    return Path(declaration_path), declaration_pin, Path(report_path), report_pin


def _amendment_tuple(value):
    require(isinstance(value, (tuple, list)) and len(value) == 4,
            'Complete retained amendment source required')
    return amendment_source(*value)


@replay.unchanged_sources
def _sources(plans, amendments):
    require(isinstance(plans, (tuple, list)) and 2 <= len(plans) <= lineage.MAX_VERSIONS
            and isinstance(amendments, (tuple, list)) and len(amendments) == len(plans) - 1,
            'Explicit bounded contiguous plan and amendment sources required')
    plans = [retained._source_tuple(row) for row in plans]
    amendments = [_amendment_tuple(row) for row in amendments]
    require(len({row[-1] for row in plans}) == len(plans)
            and len({row[-1] for row in amendments}) == len(amendments),
            'Repeated retained plan or amendment digest')
    operator._separate([path for row in (*plans, *amendments) for path in row[::2]])
    return plans, amendments


def _pass(human, plans, amendments, candidates):
    params, source_path, source_pin = human
    source = operator._human(params, source_path, source_pin, candidates)
    plan_material = [retained._plan(source, source_pin, row) for row in plans]
    amendment_material = []
    for index, row in enumerate(amendments):
        path, pin, report, expected = row
        raw, value = operator._canonical_file(path, pin, amendment.MAX_DECLARATION_BYTES)
        result = amendment.project(source, source_pin, plan_material[index][1], plans[index][-1],
                                   plan_material[index + 1][1], plans[index + 1][-1], value, pin)
        require(result[amendment.PIN] == expected
                and batch._private_bytes(report, amendment.MAX_REPORT_BYTES) == canonical(result),
                'Retained amendment differs from exact original declaration and adjacent plans')
        amendment_material.append((raw, result))
    return source, plan_material, amendment_material


@replay.unchanged_sources
def _material(human, plans, amendments, additional=()):
    require(isinstance(human, (tuple, list)) and len(human) == 3 and ab.pin(human[-1]),
            'Exact retained original human review source required')
    plans, amendments = _sources(plans, amendments)
    protected = [*(path for row in (*plans, *amendments) for path in row[::2]),
                 *(Path(path) for path in additional)]
    operator._separate(protected)
    candidates = output.OutputTargets(*protected)
    first = _pass(human, plans, amendments, candidates)
    source, plan_material, amendment_material = first
    plan_pairs = [(row[1], source_row[-1]) for row, source_row in zip(plan_material, plans)]
    amendment_pairs = [(row[1], source_row[-1]) for row, source_row in zip(amendment_material, amendments)]
    result = lineage.project(plan_pairs, amendment_pairs)
    require(_pass(human, plans, amendments, candidates) == first,
            'Original retained lineage sources changed during verification')
    return result, plan_pairs, amendment_pairs


def _values(human, plans, amendments, target=None):
    return _material(human, plans, amendments, additional=() if target is None else (target,))[0]


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private plan lineage inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent lineage preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[lineage.PIN] == expected, 'Original plan lineage preview changed')
    operator._save(target, canonical(result), lineage.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained lineage digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[lineage.PIN] == expected
            and batch._private_bytes(target, lineage.MAX_REPORT_BYTES) == canonical(result),
            'Retained plan lineage differs from exact recomputation')
    return result


def _flags(p, source_kind):
    if source_kind == 'mixed':
        operator._flags(p, 'plan', True)
    else:
        release_cli._flags(p, 'plan', True)
    p.add_argument('--lineage-plan', nargs=4, action='append', required=True, metavar='FIELD',
                   help='SPEC SPEC_SHA REPORT REPORT_SHA in declared version order')
    p.add_argument('--lineage-amendment', nargs=4, action='append', required=True, metavar='FIELD',
                   help='DECLARATION DECLARATION_SHA REPORT REPORT_SHA between adjacent versions')


def _args(a):
    human = operator._args(a, 'plan', True) if a.source_kind == 'mixed' else release_cli._source(a)
    plans = [retained.retained_plan(*row) for row in a.lineage_plan]
    amendments = [amendment_source(*row) for row in a.lineage_amendment]
    return human, plans, amendments


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for source_kind in ('mixed', 'release'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(source_kind + '-' + operation)
            p.set_defaults(source_kind=source_kind, operation=operation)
            _flags(p, source_kind)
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
            print(result[lineage.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Plan lineage refused; inspect exact original review and contiguous amendment custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
