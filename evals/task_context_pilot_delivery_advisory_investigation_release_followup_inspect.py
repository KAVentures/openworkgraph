"""Query an independently reproduced retained release follow-up coverage report."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_release_followup_coverage as coverage
from . import task_context_pilot_delivery_advisory_investigation_release_followup_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_release_followup_query as query
from . import task_context_pilot_workspace_review as output

require = ab.require
MAX_CURSOR_BYTES = 2048


def _retained(sources, report_path, report_pin, target=None):
    require(isinstance(sources, (tuple, list)) and len(sources) == 3 and ab.pin(report_pin),
            'Complete retained follow-up coverage source and independent report digest required')
    paths = [Path(report_path), *((Path(target),) if target is not None else ())]
    operator._separate(paths)
    candidates = output.OutputTargets(*paths)
    result = retained._material(*sources, target=candidates)
    require(result[coverage.PIN] == report_pin
            and batch._private_bytes(report_path, coverage.MAX_REPORT_BYTES) == coverage.canonical(result),
            'Retained follow-up coverage differs from exact original recomputation')
    return result


def _values(sources, report_path, report_pin, value, cursor=None, target=None):
    query.validate(value)
    original = _retained(sources, report_path, report_pin, target)
    result = query.page(original, report_pin, value, cursor)
    require(batch._private_bytes(report_path, coverage.MAX_REPORT_BYTES) == coverage.canonical(original),
            'Original retained follow-up coverage changed during query')
    return result


def read(*args, confirmed=False):
    require(confirmed is True, 'Explicit private release follow-up query required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release follow-up page preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[query.PIN] == expected, 'Original release follow-up page preview changed')
    operator._save(target, query.canonical(result), query.MAX_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release follow-up page digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[query.PIN] == expected
            and batch._private_bytes(target, query.MAX_BYTES) == query.canonical(result),
            'Retained release follow-up page differs from exact recomputation')
    return result


def _flags(p, stage):
    retained._flags(p, stage)
    p.add_argument('--followup-coverage-report', type=Path, required=True)
    p.add_argument('--followup-coverage-report-sha256', required=True)
    p.add_argument('--kind', choices=query.KINDS, required=True)
    p.add_argument('--reference', action='append', default=[])
    p.add_argument('--proposal-number', type=int, action='append', default=[])
    p.add_argument('--task-id', action='append', default=[])
    p.add_argument('--state', default='all')
    p.add_argument('--max-rows', type=int, default=20)
    p.add_argument('--max-bytes', type=int, default=16384)
    p.add_argument('--cursor-json')


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for stage in operator.STAGES:
        for action in ('preview', 'export', 'verify'):
            p = sub.add_parser(stage + '-' + action)
            p.set_defaults(stage=stage, action=action)
            _flags(p, stage)
            if action == 'preview':
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def _args(a):
    value = query.query(a.kind, references=a.reference, proposal_numbers=a.proposal_number,
                        task_ids=a.task_id, state=a.state, max_rows=a.max_rows, max_bytes=a.max_bytes)
    cursor = None
    if a.cursor_json is not None:
        raw = a.cursor_json.encode('utf-8')
        require(len(raw) <= MAX_CURSOR_BYTES, 'Release follow-up cursor exceeds byte budget')
        cursor = collector.decode(raw)
    return (retained._args(a, a.stage), a.followup_coverage_report,
            a.followup_coverage_report_sha256, value, cursor)


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        operation = {'preview': read, 'export': export, 'verify': verify}[a.action]
        if a.action != 'preview':
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.action == 'preview' and a.show_private_json:
            print(query.canonical(result).decode('ascii'))
        else:
            print(result[query.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release follow-up query refused; inspect exact source, selectors and cursor.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
