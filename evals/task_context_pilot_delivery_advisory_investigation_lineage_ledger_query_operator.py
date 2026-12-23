"""Query an independently retained ledger or reproduce its complete source chain.

Fast read-only inspection trusts the independently supplied logical
ledger digest and checks exact canonical bytes and structural invariants.
It does not re-open all historical source custody. Auditable export and
verification instead reproduce the complete ledger from the exact index
and protect the output against every original retained source.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_ledger as ledger
from . import task_context_pilot_delivery_advisory_investigation_lineage_ledger_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_lineage_ledger_query as query

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-ledger-query-result.v1'
PIN = 'advisory_investigation_lineage_ledger_query_result_sha256'
MAX_RESULT_BYTES = query.MAX_BYTES + 2048
MAX_CURSOR_BYTES = 2048
require = ab.require
canonical = query.canonical


def _report(path, expected):
    require(ab.pin(expected), 'Independent retained ledger digest required')
    path = Path(path)
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
            'Use a canonical private absolute ledger report path')
    raw = batch._private_bytes(path, ledger.MAX_REPORT_BYTES)
    value = collector.decode(raw)
    require(canonical(value) == raw, 'Retained ledger report must use exact canonical compact JSON')
    query.source(value, expected)
    return raw, value


def _result(value, *, source_reproduced, index_pin=None):
    require(type(source_reproduced) is bool
            and ((source_reproduced and ab.pin(index_pin)) or (not source_reproduced and index_pin is None)),
            'Explicit source reproduction status required')
    result = {
        'format': FORMAT, 'ledger_sha256': value['ledger_sha256'],
        'ledger_index_bytes_sha256': index_pin, 'source_chain_reproduced_in_this_operation': source_reproduced,
        'independent_retained_report_digest_checked': True, 'page': value,
        'historical_completeness_verified': False, 'actual_task_execution_verified': False,
        'business_outcome_verified': False, 'execution_authorized': False,
        'external_distribution_authorized': False,
    }
    result[PIN] = query.digest(result)
    require(len(canonical(result)) <= MAX_RESULT_BYTES, 'Private query result exceeds byte budget')
    return result


def read_pinned(report_path, report_pin, value, cursor=None, *, confirmed=False):
    """Fast private inspection only, never represented as fresh source verification."""
    require(confirmed is True, 'Explicit private pinned-ledger inspection required')
    query.validate(value)
    raw, report = _report(report_path, report_pin)
    page = query.page(report, report_pin, value, cursor)
    require(_report(report_path, report_pin)[0] == raw, 'Retained ledger report changed during inspection')
    return _result(page, source_reproduced=False)


def _values(index_path, index_pin, report_path, report_pin, value, cursor=None, target=None):
    query.validate(value)
    report_path = Path(report_path)
    raw, report = _report(report_path, report_pin)
    actual = retained._values(index_path, index_pin, target=report_path,
                              additional=() if target is None else (target,))
    require(actual == report and actual[ledger.PIN] == report_pin,
            'Retained ledger differs from exact independently reproduced source chain')
    page = query.page(actual, report_pin, value, cursor)
    require(_report(report_path, report_pin)[0] == raw,
            'Retained ledger changed during source-reproduced query')
    return _result(page, source_reproduced=True, index_pin=index_pin)


def preview(index_path, index_pin, report_path, report_pin, value, cursor=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private source-reproduced ledger query required')
    return _values(index_path, index_pin, report_path, report_pin, value, cursor)


def export(index_path, index_pin, report_path, report_pin, value, cursor, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent source-reproduced ledger query preview required')
    result = _values(index_path, index_pin, report_path, report_pin, value, cursor, target)
    require(result[PIN] == expected, 'Original ledger query preview changed')
    operator._save(target, canonical(result), MAX_RESULT_BYTES)
    return result


def verify(index_path, index_pin, report_path, report_pin, value, cursor, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent retained ledger query digest required')
    result = _values(index_path, index_pin, report_path, report_pin, value, cursor, target)
    require(result[PIN] == expected and batch._private_bytes(target, MAX_RESULT_BYTES) == canonical(result),
            'Retained source-reproduced query differs from exact recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('read-pinned', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--ledger-report', type=Path, required=True)
        p.add_argument('--ledger-report-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--view', choices=query.VIEWS, default=query.VIEWS[1])
        p.add_argument('--kind', choices=ledger.KINDS, action='append', default=[])
        p.add_argument('--version', type=int, action='append', default=[])
        p.add_argument('--acceptance-filter', choices=query.FILTERS, default='all')
        p.add_argument('--max-rows', type=int, default=20)
        p.add_argument('--max-bytes', type=int, default=16384)
        p.add_argument('--cursor-json')
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'read-pinned':
            p.add_argument('--ledger-index', type=Path, required=True)
            p.add_argument('--ledger-index-sha256', required=True)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        value = query.query(a.view, kinds=a.kind, versions=a.version, acceptance_filter=a.acceptance_filter,
                            max_rows=a.max_rows, max_bytes=a.max_bytes)
        cursor = None
        if a.cursor_json is not None:
            raw = a.cursor_json.encode('utf-8')
            require(len(raw) <= MAX_CURSOR_BYTES, 'Ledger cursor exceeds byte budget')
            cursor = collector.decode(raw)
        args = (a.ledger_report, a.ledger_report_sha256, value, cursor)
        if a.operation == 'read-pinned':
            result = read_pinned(*args, confirmed=True)
        else:
            args = (a.ledger_index, a.ledger_index_sha256, *args)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Ledger query refused; inspect exact source, report and query custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
