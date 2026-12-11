"""Query an independently reproduced frozen release history from local custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_operator as archive
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
from . import task_context_pilot_workspace_review as output

require = ab.require
MAX_CURSOR = 2048


def _retained(args, report_path, report_pin, *, additional=()):
    require(isinstance(args, (list, tuple)) and len(args) == 5 and ab.pin(report_pin),
            'Exact retained release history source and independent report digest required')
    report_path = Path(report_path)
    candidates = [report_path, *(Path(path) for path in additional)]
    operator._separate(candidates)
    original = archive._values(*args, target=report_path, additional=candidates[1:])
    require(original[history.PIN] == report_pin
            and batch._private_bytes(report_path, history.MAX_REPORT_BYTES) == history.canonical(original),
            'Retained release history differs from exact original recomputation')
    return original


def _values(args, report_path, report_pin, value, cursor=None, target=None):
    query.validate(value)
    original = _retained(args, report_path, report_pin,
                         additional=() if target is None else (target,))
    result = query.page(original, report_pin, value, cursor)
    require(batch._private_bytes(report_path, history.MAX_REPORT_BYTES) == history.canonical(original),
            'Retained release history report changed during query')
    return result


def read(*args, confirmed=False):
    require(confirmed is True, 'Explicit private release history query required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release query preview digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[query.PIN] == expected, 'Original release history page preview changed')
    operator._save(target, query.canonical(result), query.MAX_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained release page digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[query.PIN] == expected
            and batch._private_bytes(target, query.MAX_BYTES) == query.canonical(result),
            'Retained release history page differs from exact recomputation')
    return result


def _flags(p):
    archive._source_flags(p)
    p.add_argument('--release-history', type=Path, required=True)
    p.add_argument('--release-history-sha256', required=True)


def _query_flags(p):
    p.add_argument('--kind', choices=query.KINDS, required=True)
    p.add_argument('--group-id', action='append', default=[])
    p.add_argument('--case-id', action='append', default=[])
    p.add_argument('--first-release', type=int)
    p.add_argument('--last-release', type=int)
    p.add_argument('--change', choices=('all', *query.revision.CHANGES), default='all')
    p.add_argument('--max-rows', type=int, default=20)
    p.add_argument('--max-bytes', type=int, default=16384)
    p.add_argument('--cursor-json')


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        _flags(p)
        _query_flags(p)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def _source_args(a):
    return archive._source_args(a), a.release_history, a.release_history_sha256


def _query_args(a):
    value = query.query(a.kind, group_ids=a.group_id, case_ids=a.case_id,
                        first_release=a.first_release, last_release=a.last_release,
                        change=a.change, max_rows=a.max_rows, max_bytes=a.max_bytes)
    cursor = None
    if a.cursor_json is not None:
        raw = a.cursor_json.encode('utf-8')
        require(len(raw) <= MAX_CURSOR, 'Release query cursor exceeds byte budget')
        cursor = collector.decode(raw)
    return value, cursor


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = (*_source_args(a), *_query_args(a))
        if a.command == 'preview':
            result = read(*args, confirmed=True)
            if a.show_private_json:
                print(query.canonical(result).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*args, a.output, a.expected_sha256, confirmed=True)
        print(result[query.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release query refused; inspect exact history custody, selectors and cursor.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
