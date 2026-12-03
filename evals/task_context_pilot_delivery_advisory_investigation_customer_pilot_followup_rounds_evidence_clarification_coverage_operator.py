"""Source-bound coverage reconciliation for separate clarification sessions.

Common immutable original source roles may be reused across sessions;
separate session, human declaration, reason index and trace bindings
must be exact. Each session independently guards the coverage index and
output against its complete original source population. Reproduction
is sequential, not a transaction or atomic snapshot across sessions.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_trace_operator as traceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-coverage-index.v1'
MAX_INDEX_BYTES = 512 * 1024
FIELDS = ('session_path', 'session_bytes_sha256', 'declaration_path', 'declaration_bytes_sha256',
          'reason_index_path', 'reason_index_bytes_sha256', 'clarification_review_sha256',
          'trace_specification_path', 'trace_specification_bytes_sha256', 'trace_sha256')
PATH_FIELDS = ('session_path', 'declaration_path', 'reason_index_path', 'trace_specification_path')
# A common session source path may recur only in the same fixed role with
# the identical independent digest. The question and packet sources are
# immutable logical artifacts, not arbitrary reused command inputs.
SESSION_PATH_PINS = {
    'pilot_history_index': 'pilot_history_index_bytes_sha256',
    'round_index': 'round_index_bytes_sha256',
    'batch_specification': 'batch_specification_bytes_sha256',
    'batch_root': 'batch_package_sha256',
    'response_index': 'response_index_bytes_sha256',
    'question_declaration': 'question_declaration_bytes_sha256',
    'question_reason_index': 'question_reason_index_bytes_sha256',
    'question_drilldown_specification': 'question_drilldown_specification_bytes_sha256',
    'supplement_specification': 'supplement_specification_bytes_sha256',
    'supplement': 'supplement_sha256',
    'clarification_response': 'clarification_response_sha256',
}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _index(value, expected):
    matrix.exact(value, ('format', 'sessions'))
    require(value['format'] == SPEC and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Independent exact clarification coverage index required')
    rows = value['sessions']
    require(isinstance(rows, list) and 2 <= len(rows) <= coverage.MAX_SESSIONS,
            'Two to twelve exact separate session bindings required')
    paths = []
    identities = {key: set() for key in ('session_bytes_sha256', 'clarification_review_sha256', 'trace_sha256')}
    for row in rows:
        matrix.exact(row, FIELDS)
        for key in FIELDS:
            if key in PATH_FIELDS:
                paths.append(reviewop._path(row[key]))
            else:
                require(matrix.pin(row[key]), 'Exact independent coverage binding digest required')
        for key, seen in identities.items():
            require(row[key] not in seen, 'Repeated exact coverage session, review or trace identity')
            seen.add(row[key])
    operator._separate(paths)
    return rows, paths


def specification(bindings):
    rows = []
    for binding in bindings:
        require(isinstance(binding, (list, tuple)) and len(binding) == len(FIELDS),
                'Complete exact clarification coverage binding required')
        row = dict(zip(FIELDS, binding))
        for key in PATH_FIELDS:
            row[key] = str(row[key])
        rows.append(row)
    result = {'format': SPEC, 'sessions': rows}
    _index(result, digest(result))
    return result


def _descriptors(rows, paths, extras):
    """Reject top-level role aliasing; allow exact common source reuse.

    The nested source population is still verified independently by the
    authoritative source-bound operator for every session.
    """
    retained = []
    source_roles = {}
    for row in rows:
        path, raw, descriptor, args, pin = session._load(Path(row['session_path']), row['session_bytes_sha256'])
        require(set(descriptor['paths']) == set(SESSION_PATH_PINS), 'Unexpected retained session source role')
        for role, pin_key in SESSION_PATH_PINS.items():
            path_value = reviewop._path(descriptor['paths'][role])
            identity = role, descriptor['pins'][pin_key]
            require(path_value not in source_roles or source_roles[path_value] == identity,
                    'Shared exact source path has a conflicting role or digest')
            source_roles[path_value] = identity
        retained.append((path, raw))
    operator._separate([*paths, *sorted(source_roles), *map(Path, extras)])
    return retained


def _project(value, expected, extras=(), *, include_sources=False):
    rows, paths = _index(value, expected)
    retained = _descriptors(rows, paths, extras)
    sources = []
    trace_files = []
    for row in rows:
        trace_path = Path(row['trace_specification_path'])
        trace_raw, spec = source._read_canonical(trace_path, row['trace_specification_bytes_sha256'],
                                                 trace.MAX_SPEC_BYTES)
        # Pass the coverage index/output and this trace specification into
        # the source guard. Shared nested sources are not duplicated as
        # extras: the source operator owns their exact roles.
        args = (Path(row['session_path']), row['session_bytes_sha256'],
                Path(row['declaration_path']), row['declaration_bytes_sha256'],
                Path(row['reason_index_path']), row['reason_index_bytes_sha256'],
                row['clarification_review_sha256'])
        context = traceop._context(*args, extras=[trace_path, *extras])
        sources.append({'context': context, 'trace_specification': spec,
                        'trace_specification_bytes_sha256': row['trace_specification_bytes_sha256'],
                        'trace_sha256': row['trace_sha256']})
        trace_files.append((trace_path, trace_raw))
    result = coverage.project(sources)
    for path, raw in retained:
        session._repeat(path, raw)
    for path, raw in trace_files:
        require(storage._private_bytes(path, trace.MAX_SPEC_BYTES) == raw,
                'Original retained trace specification changed during combined coverage')
    # Deliberately do not claim atomic isolation or independent semantic
    # verification: each source-bound context was reproduced sequentially.
    return (result, sources) if include_sources else result


def index_preview(bindings, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private multi-session coverage index required')
    value = specification(bindings)
    pin = digest(value)
    report = _project(value, pin, [target] if target is not None else [])
    return value, {'coverage_index_bytes_sha256': pin, 'coverage_sha256': report[coverage.PIN],
                   'session_count': report['session_count'],
                   'original_selected_question_count': report['original_selected_question_count'],
                   'original_source_membership_count': report['original_source_membership_count'],
                   'selected_source_membership_count': report['selected_source_membership_count'],
                   'repeated_source_membership_selection_count': report['repeated_source_membership_selection_count'],
                   'atomic_source_snapshot_established': False, 'question_answered': False,
                   'execution_authorized': False, 'external_distribution_authorized': False}


def index_retain(bindings, target, expected, *, verify=False, confirmed=False):
    value, receipt = index_preview(bindings, target=target, confirmed=confirmed)
    reviewop._save_value(value, target, expected, MAX_INDEX_BYTES, verify)
    return receipt


def preview(index_path, index_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private multi-session clarification coverage required')
    raw, value = source._read_canonical(index_path, index_pin, MAX_INDEX_BYTES)
    result = _project(value, index_pin, [index_path, *([target] if target is not None else [])])
    require(storage._private_bytes(Path(index_path), MAX_INDEX_BYTES) == raw,
            'Original retained combined clarification coverage index changed')
    return result


def retain(index_path, index_pin, target, expected, *, verify=False, confirmed=False):
    result = preview(index_path, index_pin, target=target, confirmed=confirmed)
    return source._saved(result, coverage.PIN, target, expected, coverage.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('index-preview', 'index-export', 'index-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('index-'):
            p.add_argument('--session-binding', nargs=len(FIELDS), action='append', required=True,
                           metavar=('SESSION', 'SESSION_SHA256', 'DECLARATION', 'DECLARATION_SHA256',
                                    'REASON_INDEX', 'REASON_INDEX_SHA256', 'REVIEW_SHA256',
                                    'TRACE_SPEC', 'TRACE_SPEC_SHA256', 'TRACE_SHA256'))
        else:
            p.add_argument('--coverage-index', type=Path, required=True)
            p.add_argument('--coverage-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation.startswith('index-'):
            field = 'coverage_index_bytes_sha256'
            if a.operation == 'index-preview':
                _, result = index_preview(a.session_binding, confirmed=True)
            else:
                result = index_retain(a.session_binding, a.output, a.expected_sha256,
                                      verify=a.operation == 'index-verify', confirmed=True)
        else:
            field = coverage.PIN
            args = (a.coverage_index, a.coverage_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, a.output, a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private combined clarification coverage refused; inspect exact session and trace bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
