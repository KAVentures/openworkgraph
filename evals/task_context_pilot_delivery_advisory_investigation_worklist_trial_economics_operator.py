"""Independently reproduce frozen local attempts and declared cost scenarios."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_query_operator as trial_query
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_economics as economics

require = economics.require
canonical = economics.canonical


def _values(source_path, source_pin, spec_path, spec_pin, attempt_path, attempt_pin,
            report_path, report_pin, tariffs_path, tariffs_pin, target=None, additional=()):
    material = trial_query._report(spec_path, spec_pin, report_path, report_pin)
    _, spec, _, report = material
    raw, tariffs = operator._canonical_file(tariffs_path, tariffs_pin, economics.MAX_SPEC_BYTES)
    economics.validate(spec, spec_pin, tariffs, tariffs_pin)
    protected = (Path(tariffs_path), *((Path(target),) if target is not None else ()),
                 *(Path(path) for path in additional))
    actual = retained._values(source_path, source_pin, spec_path, spec_pin, attempt_path, attempt_pin,
                              target=report_path, additional=protected)
    require(actual == report and actual[matrix.PIN] == report_pin,
            'Original retained matrix differs from independently reproduced attempts')
    result = economics.project(spec, spec_pin, actual, report_pin, tariffs, tariffs_pin)
    require(trial_query._report(spec_path, spec_pin, report_path, report_pin) == material
            and operator._canonical_file(tariffs_path, tariffs_pin, economics.MAX_SPEC_BYTES)[0] == raw,
            'Original trial report or tariff roster changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private trial economics inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent economics scenario preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[economics.PIN] == expected, 'Original economics scenario preview changed')
    operator._save(target, canonical(result), economics.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained economics scenario digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[economics.PIN] == expected
            and batch._private_bytes(target, economics.MAX_REPORT_BYTES) == canonical(result),
            'Retained economics scenario differs from exact original sources')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('source-index', 'specification', 'attempt-index', 'trial-report', 'tariff-roster'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    args = (a.source_index, a.source_index_sha256, a.specification, a.specification_sha256,
            a.attempt_index, a.attempt_index_sha256, a.trial_report, a.trial_report_sha256,
            a.tariff_roster, a.tariff_roster_sha256)
    try:
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[economics.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Trial economics refused; inspect exact frozen trial and declared tariff custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
