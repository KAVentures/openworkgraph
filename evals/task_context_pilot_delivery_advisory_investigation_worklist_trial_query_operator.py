"""Retrieve a bounded trial page locally, with explicit custody provenance.

Read-pinned reprojects the retained report against the independently pinned
frozen specification. Preview/export/verify instead reproduce all original
retained attempts, and protect the output from every original source.
No operation contacts a provider.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as retained
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_query as query

FORMAT = 'openworkgraph.delivery-advisory-trial-query-result.v1'
PIN = 'advisory_trial_query_result_sha256'
MAX_RESULT_BYTES = query.MAX_BYTES + 2048
MAX_CURSOR_BYTES = 2048
require = query.require
canonical = query.canonical


def _report(spec_path, spec_pin, report_path, report_pin):
    operator._separate([Path(spec_path), Path(report_path)])
    spec_raw, spec = operator._canonical_file(spec_path, spec_pin, matrix.MAX_SPEC_BYTES)
    raw = batch._private_bytes(report_path, matrix.MAX_REPORT_BYTES)
    report = client.decode(raw, matrix.MAX_REPORT_BYTES)
    require(canonical(report) == raw, 'Retained trial report must use exact canonical compact JSON')
    query.source(spec, spec_pin, report, report_pin)
    return spec_raw, spec, raw, report


def _result(page, source_pin=None, attempt_pin=None):
    require((source_pin is None and attempt_pin is None)
            or (matrix.pin(source_pin) and matrix.pin(attempt_pin)), 'Complete optional original source custody required')
    result = {'format': FORMAT, 'frozen_specification_sha256': page['frozen_specification_sha256'],
              'trial_report_sha256': page['trial_report_sha256'], 'page': page,
              'source_index_bytes_sha256': source_pin, 'attempt_index_bytes_sha256': attempt_pin,
              'retained_attempt_sources_reproduced_in_this_operation': source_pin is not None,
              'original_roster_reprojected': True, 'historical_completeness_verified': False,
              'semantic_correctness_verified': False, 'provider_ranking_established': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = query.digest(result)
    require(len(canonical(result)) <= MAX_RESULT_BYTES, 'Private trial query envelope exceeds byte budget')
    return result


def read_pinned(spec_path, spec_pin, report_path, report_pin, value, cursor=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private pinned trial report inspection required')
    query.validate(value)
    material = _report(spec_path, spec_pin, report_path, report_pin)
    _, spec, _, report = material
    page = query.page(spec, spec_pin, report, report_pin, value, cursor)
    require(_report(spec_path, spec_pin, report_path, report_pin) == material,
            'Original retained trial specification or report changed during inspection')
    return _result(page)


def _values(source_path, source_pin, spec_path, spec_pin, attempt_path, attempt_pin,
            report_path, report_pin, value, cursor=None, target=None):
    query.validate(value)
    material = _report(spec_path, spec_pin, report_path, report_pin)
    _, spec, _, report = material
    actual = retained._values(source_path, source_pin, spec_path, spec_pin, attempt_path, attempt_pin,
                              target=report_path, additional=() if target is None else (target,))
    require(actual == report and actual[matrix.PIN] == report_pin,
            'Retained trial report differs from independently reproduced attempts')
    page = query.page(spec, spec_pin, actual, report_pin, value, cursor)
    require(_report(spec_path, spec_pin, report_path, report_pin) == material,
            'Original trial specification or report changed during source reproduction')
    return _result(page, source_pin, attempt_pin)


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private source-reproduced trial query required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent source-reproduced trial query preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[PIN] == expected, 'Original trial query preview changed')
    operator._save(target, canonical(result), MAX_RESULT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained trial query digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[PIN] == expected and batch._private_bytes(target, MAX_RESULT_BYTES) == canonical(result),
            'Retained source-reproduced trial query differs from exact recomputation')
    return result


def _pair(p, flag):
    p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--' + flag + '-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('read-pinned', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('specification', 'trial-report'):
            _pair(p, flag)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        p.add_argument('--view', choices=query.VIEWS, default=query.VIEWS[0])
        p.add_argument('--case', action='append', default=[])
        p.add_argument('--arm', action='append', default=[])
        p.add_argument('--state', choices=matrix.STATES, action='append', default=[])
        p.add_argument('--replicate', type=int, action='append', default=[])
        p.add_argument('--max-rows', type=int, default=20)
        p.add_argument('--max-bytes', type=int, default=16384)
        p.add_argument('--cursor-json')
        if operation != 'read-pinned':
            _pair(p, 'source-index')
            _pair(p, 'attempt-index')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        value = query.query(a.view, cases=a.case, arms=a.arm, states=a.state, replicates=a.replicate,
                            max_rows=a.max_rows, max_bytes=a.max_bytes)
        cursor = None
        if a.cursor_json is not None:
            cursor = client.decode(a.cursor_json.encode('utf-8'), MAX_CURSOR_BYTES)
        if a.operation == 'read-pinned':
            result = read_pinned(a.specification, a.specification_sha256, a.trial_report,
                                 a.trial_report_sha256, value, cursor, confirmed=True)
        else:
            args = (a.source_index, a.source_index_sha256, a.specification, a.specification_sha256,
                    a.attempt_index, a.attempt_index_sha256, a.trial_report, a.trial_report_sha256, value, cursor)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Trial query refused; inspect exact source, frozen report and query custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
