"""Audit an ordered release context chain against exact retained local custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_inspect as inspect
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_context as context
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_context_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_chain as chain
from . import task_context_pilot_replay as replay

require = ab.require


def stage(plan_path, plan_pin, bundle_path, bundle_pin):
    require(ab.pin(plan_pin) and ab.pin(bundle_pin),
            'Independent retained stage plan and bundle digests required')
    return Path(plan_path), plan_pin, Path(bundle_path), bundle_pin


@replay.unchanged_sources
def _sources(rows):
    require(isinstance(rows, (tuple, list)) and 1 <= len(rows) <= chain.MAX_STAGES,
            'Explicit bounded retained stage source population required')
    result = []
    for row in rows:
        require(isinstance(row, (tuple, list)) and len(row) == 4,
                'Complete retained stage source tuple required')
        result.append(stage(*row))
    operator._separate([path for row in result for path in row[::2]])
    return result


@replay.unchanged_sources
def _material(args, rows, additional=()):
    sources = _sources(rows)
    protected = [*(path for row in sources for path in row[::2]),
                 *(Path(path) for path in additional)]
    operator._separate(protected)
    original = inspect._retained(*args, additional=protected)
    stages = []
    total_bytes = 0
    for plan_path, plan_pin, bundle_path, bundle_pin in sources:
        raw, value = retained._plan(plan_path, plan_pin)
        files, receipt = context.build(original, args[-1], value)
        require(receipt[context.PIN] == bundle_pin and receipt['plan_sha256'] == plan_pin,
                'Original retained release context stage changed')
        total_bytes += sum(map(len, files.values()))
        require(total_bytes <= chain.MAX_CHAIN_BYTES, 'Release context chain exceeds aggregate byte budget')
        retained._check(bundle_path, files)
        stages.append(chain.stage(value, files, receipt, bundle_pin))
        require(retained._plan(plan_path, plan_pin)[0] == raw,
                'Original release context stage plan changed during inspection')
    return original, stages, sources


def _recheck(args, stages, sources, original):
    for (value, files, receipt, _), (plan_path, plan_pin, bundle_path, _) in zip(stages, sources):
        require(retained._plan(plan_path, plan_pin)[1] == value,
                'Original release context stage plan changed during inspection')
        retained._check(bundle_path, files)
    require(batch._private_bytes(args[1], inspect.history.MAX_REPORT_BYTES) == chain.canonical(original),
            'Retained release history changed during chain inspection')


def _values(args, rows, target=None, *, additional=()):
    protected = [*(Path(path) for path in additional),
                 *((Path(target),) if target is not None else ())]
    original, stages, sources = _material(args, rows, additional=protected)
    result = chain.audit(original, args[-1], stages)
    _recheck(args, stages, sources, original)
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private release context chain inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release chain preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[chain.PIN] == expected, 'Original release context chain preview changed')
    operator._save(target, chain.canonical(result), chain.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained release chain digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[chain.PIN] == expected
            and batch._private_bytes(target, chain.MAX_REPORT_BYTES) == chain.canonical(result),
            'Retained release context chain differs from exact recomputation')
    return result


def _flags(p):
    inspect._flags(p)
    p.add_argument('--stage', nargs=4, action='append', required=True, metavar='FIELD',
                   help='PLAN PLAN_SHA BUNDLE BUNDLE_SHA')


def _args(a):
    return inspect._source_args(a), _sources([stage(*row) for row in a.stage])


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        _flags(p)
        if name == 'preview':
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
        operation = {'preview': preview, 'export': export, 'verify': verify}[a.command]
        if a.command != 'preview':
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.command == 'preview' and a.show_private_json:
            print(chain.canonical(result).decode('ascii'))
        else:
            print(result[chain.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release chain refused; inspect exact history and retained stage custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
