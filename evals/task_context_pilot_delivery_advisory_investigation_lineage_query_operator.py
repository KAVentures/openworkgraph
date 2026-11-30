"""Retrieve a bounded page from independently reproduced retained version progress."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_lineage_query as query

require = ab.require
MAX_CURSOR_BYTES = 2048


def _original(args, path, pin, additional=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and ab.pin(pin),
            'Exact retained lineage progress source and independent report digest required')
    paths = [Path(path), *(Path(item) for item in additional)]
    operator._separate(paths)
    report = retained._material(*args, additional=paths)
    require(report[progress.PIN] == pin
            and batch._private_bytes(path, progress.MAX_REPORT_BYTES) == progress.canonical(report),
            'Retained lineage progress differs from exact original recomputation')
    return report


def _values(args, path, pin, value, cursor=None, target=None):
    query.validate(value)
    report = _original(args, path, pin, additional=() if target is None else (target,))
    result = query.page(report, pin, value, cursor)
    require(batch._private_bytes(path, progress.MAX_REPORT_BYTES) == progress.canonical(report),
            'Original retained lineage progress changed during query')
    return result


def read(*args, confirmed=False):
    require(confirmed is True, 'Explicit private lineage query inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent lineage query preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[query.PIN] == expected, 'Original lineage query preview changed')
    operator._save(target, query.canonical(result), query.MAX_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained lineage page digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[query.PIN] == expected
            and batch._private_bytes(target, query.MAX_BYTES) == query.canonical(result),
            'Retained lineage page differs from exact recomputation')
    return result


def _flags(p, source_kind):
    retained._flags(p, source_kind)
    p.add_argument('--lineage-progress-report', type=Path, required=True)
    p.add_argument('--lineage-progress-report-sha256', required=True)
    p.add_argument('--lineage-query-kind', choices=query.KINDS, required=True)
    p.add_argument('--lineage-query-version', type=int, action='append', default=[])
    p.add_argument('--lineage-query-task', action='append', default=[])
    p.add_argument('--lineage-query-proposal', type=int, action='append', default=[])
    p.add_argument('--lineage-query-state', default='all')
    p.add_argument('--lineage-query-latest-only', action='store_true')
    p.add_argument('--lineage-query-earlier-acceptance-uninherited-only', action='store_true')
    p.add_argument('--lineage-query-max-rows', type=int, default=20)
    p.add_argument('--lineage-query-max-bytes', type=int, default=16384)
    p.add_argument('--lineage-query-cursor-json')


def _args(a):
    value = query.query(a.lineage_query_kind, versions=a.lineage_query_version,
                        task_ids=a.lineage_query_task, proposal_numbers=a.lineage_query_proposal,
                        state=a.lineage_query_state, latest_only=a.lineage_query_latest_only,
                        earlier_acceptance_uninherited_only=a.lineage_query_earlier_acceptance_uninherited_only,
                        max_rows=a.lineage_query_max_rows, max_bytes=a.lineage_query_max_bytes)
    cursor = None
    if a.lineage_query_cursor_json is not None:
        raw = a.lineage_query_cursor_json.encode('utf-8')
        require(len(raw) <= MAX_CURSOR_BYTES, 'Lineage query cursor exceeds byte budget')
        cursor = collector.decode(raw)
    return retained._args(a), a.lineage_progress_report, a.lineage_progress_report_sha256, value, cursor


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
        operation = {'preview': read, 'export': export, 'verify': verify}[a.operation]
        if a.operation != 'preview':
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.operation == 'preview' and a.show_private_json:
            print(query.canonical(result).decode('ascii'))
        else:
            print(result[query.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Lineage query refused; inspect exact version progress and query custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
