"""Query exact retained investigation histories through verified local custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_history as history
from . import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from . import task_context_pilot_delivery_advisory_investigation_history_query as query
from . import task_context_pilot_delivery_advisory_investigation_history_delta as delta
from . import task_context_pilot_workspace_review as output

require = ab.require


def _values(base, index, index_pin, report_path, report_pin, value, cursor, target=None):
    query.validate(value)
    require(ab.pin(report_pin), 'Independent retained history report digest required')
    if target is not None:
        output.disjoint_outputs([target], [report_path])
    candidates = output.OutputTargets(report_path, *((target,) if target is not None else ()))
    original = archive._retained(base, index, index_pin, candidates)
    require(original[history.PIN] == report_pin
            and batch._private_bytes(report_path, archive.MAX_REPORT) == history.canonical(original),
            'Retained history report differs from exact recomputation')
    result = query.page(original, report_pin, value, cursor)
    require(batch._private_bytes(report_path, archive.MAX_REPORT) == history.canonical(original),
            'Retained history report changed during query')
    return result


def read(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained history query required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained history page export required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    require(ab.pin(expected), 'Independent history page preview digest required')
    result = _values(*params, target=target)
    require(result[query.PIN] == expected, 'Original history page preview changed')
    operator._save(target, query.canonical(result), query.MAX_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained history page verification required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    require(ab.pin(expected), 'Independent history page digest required')
    result = _values(*params, target=target)
    require(result[query.PIN] == expected
            and batch._private_bytes(target, query.MAX_BYTES) == query.canonical(result),
            'Retained history page differs from exact recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        archive._flags(p)
        for flag in ('history-index', 'history-report'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--kind', choices=query.KINDS, required=True)
        p.add_argument('--first-snapshot', type=int)
        p.add_argument('--last-snapshot', type=int)
        p.add_argument('--task-id', action='append', default=[])
        p.add_argument('--proposal-number', type=int, action='append', default=[])
        p.add_argument('--slot-id', action='append', default=[])
        p.add_argument('--evidence-change', choices=('all', *history.EVIDENCE_CHANGES), default='all')
        p.add_argument('--acceptance-change', choices=('all', *history.ACCEPTANCE_CHANGES), default='all')
        p.add_argument('--slot-change', choices=tuple(dict.fromkeys(
            ('all', *history.CRITERION_CHANGES, *delta.ARTIFACT_CHANGES))), default='all')
        p.add_argument('--max-rows', type=int, default=20)
        p.add_argument('--max-bytes', type=int, default=16384)
        p.add_argument('--cursor-json')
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
        base = archive._base(a)
        value = query.query(a.kind, first_snapshot=a.first_snapshot, last_snapshot=a.last_snapshot,
                            task_ids=a.task_id, proposal_numbers=a.proposal_number, slot_ids=a.slot_id,
                            evidence_change=a.evidence_change, acceptance_change=a.acceptance_change,
                            slot_change=a.slot_change, max_rows=a.max_rows, max_bytes=a.max_bytes)
        cursor = None
        if a.cursor_json is not None:
            raw = a.cursor_json.encode('utf-8')
            require(len(raw) <= 2048, 'History cursor exceeds byte budget')
            cursor = collector.decode(raw)
        args = (base, a.history_index, a.history_index_sha256,
                a.history_report, a.history_report_sha256, value, cursor)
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
        parser.exit(2, 'History query refused; inspect exact source, retained report and cursor pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
