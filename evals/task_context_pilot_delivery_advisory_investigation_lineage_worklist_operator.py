"""Operate the private current-version investigation worklist."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_lineage_worklist as worklist

require = ab.require


def _values(args, report_path, report_pin, target=None):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and ab.pin(report_pin),
            'Exact retained lineage progress source and independent report digest required')
    paths = [Path(report_path), *((Path(target),) if target is not None else ())]
    operator._separate(paths)
    original, plans, stages = retained._verified_material(*args, additional=paths)
    require(original[progress.PIN] == report_pin
            and batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == progress.canonical(original),
            'Retained lineage progress differs from exact original recomputation')
    result = worklist.project(original, report_pin, *plans[-1], stages[-1])
    require(batch._private_bytes(report_path, progress.MAX_REPORT_BYTES) == progress.canonical(original),
            'Original retained lineage progress changed during worklist projection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private current-version worklist inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent worklist preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[worklist.PIN] == expected, 'Original worklist preview changed')
    operator._save(target, worklist.canonical(result), worklist.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained worklist digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[worklist.PIN] == expected
            and batch._private_bytes(target, worklist.MAX_REPORT_BYTES) == worklist.canonical(result),
            'Retained current-version worklist differs from exact recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for source_kind in ('mixed', 'release'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(source_kind + '-' + operation)
            p.set_defaults(source_kind=source_kind, operation=operation)
            retained._flags(p, source_kind)
            p.add_argument('--lineage-progress-report', type=Path, required=True)
            p.add_argument('--lineage-progress-report-sha256', required=True)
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
        args = (retained._args(a), a.lineage_progress_report, a.lineage_progress_report_sha256)
        operation = {'preview': preview, 'export': export, 'verify': verify}[a.operation]
        if a.operation != 'preview':
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.operation == 'preview' and a.show_private_json:
            print(worklist.canonical(result).decode('ascii'))
        else:
            print(result[worklist.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Current-version worklist refused; inspect exact version progress and source custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
