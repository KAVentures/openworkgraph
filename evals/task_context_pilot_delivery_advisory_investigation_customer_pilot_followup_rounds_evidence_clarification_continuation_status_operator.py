"""Inspect the exact prepared continuation and retained session status locally.

The current coverage index may equal the baseline or extend its exact
prefix with returns from the same plan. This operation never initializes
a new session or modifies an index.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator as supplementop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_status as status
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


@replay.unchanged_sources
def _material(base_path, base_index_pin, base_pin, spec_path, spec_pin, continuation_pin,
              current=None, extras=()):
    raw_base, baseline_index = source._read_canonical(base_path, base_index_pin, coverageop.MAX_INDEX_BYTES)
    base_rows, _ = coverageop._index(baseline_index, base_index_pin)
    raw_spec, spec = source._read_canonical(spec_path, spec_pin, continuation.MAX_SPEC_BYTES)
    protected = [base_path, spec_path, *extras]
    if current is None:
        current_index, current_index_pin, current_pin = baseline_index, base_index_pin, base_pin
    else:
        current_path, current_index_pin, current_pin = current
        raw_current, current_index = source._read_canonical(current_path, current_index_pin, coverageop.MAX_INDEX_BYTES)
        protected.append(current_path)
    current_rows, _ = coverageop._index(current_index, current_index_pin)
    require(current_rows[:len(base_rows)] == base_rows,
            'Current coverage index does not preserve the exact baseline binding prefix')
    current_report, sources = coverageop._project(current_index, current_index_pin, protected, include_sources=True)
    require(current_report[coverage.PIN] == current_pin, 'Original current coverage digest changed')
    base_sources, retained_sources = sources[:len(base_rows)], sources[len(base_rows):]
    baseline = coverage.project(base_sources) if retained_sources else current_report
    require(baseline[coverage.PIN] == base_pin, 'Original baseline coverage digest changed')
    anchor = base_rows[0]
    path, session_raw, _, session_args, _ = session._load(Path(anchor['session_path']), anchor['session_bytes_sha256'])
    question_args, question_pin, _, supplement_spec, _, supplement_path, _, response_path, _ = session_args
    material, requested = supplementop._batch_context(
        question_args, question_pin, [path, supplement_spec, supplement_path, response_path, *protected])
    report = status._project(base_sources, retained_sources, requested, question_pin, material,
                             spec, spec_pin, continuation_pin, baseline=baseline, current=current_report)
    session._repeat(path, session_raw)
    require(storage._private_bytes(Path(base_path), coverageop.MAX_INDEX_BYTES) == raw_base
            and storage._private_bytes(Path(spec_path), continuation.MAX_SPEC_BYTES) == raw_spec,
            'Original continuation status sources changed')
    if current is not None:
        require(storage._private_bytes(Path(current_path), coverageop.MAX_INDEX_BYTES) == raw_current,
                'Original current coverage index changed')
    return report


def preview(*args, current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private continuation status inspection required')
    return _material(*args, current=current, extras=[target] if target is not None else [])


def retain(*args, current=None, target, expected, verify=False, confirmed=False):
    result = preview(*args, current=current, target=target, confirmed=confirmed)
    return source._saved(result, status.PIN, target, expected, status.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--baseline-coverage-index', type=Path, required=True)
        p.add_argument('--baseline-coverage-index-sha256', required=True)
        p.add_argument('--baseline-coverage-sha256', required=True)
        p.add_argument('--current-coverage-index', type=Path)
        p.add_argument('--current-coverage-index-sha256')
        p.add_argument('--current-coverage-sha256')
        p.add_argument('--continuation-specification', type=Path, required=True)
        p.add_argument('--continuation-specification-sha256', required=True)
        p.add_argument('--continuation-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.baseline_coverage_index, a.baseline_coverage_index_sha256, a.baseline_coverage_sha256,
                a.continuation_specification, a.continuation_specification_sha256, a.continuation_sha256)
        current = (a.current_coverage_index, a.current_coverage_index_sha256, a.current_coverage_sha256)
        require(all(value is None for value in current) or all(value is not None for value in current),
                'Supply all current coverage bindings or none')
        current = current if current[0] is not None else None
        if a.operation == 'preview':
            result = preview(*args, current=current, confirmed=True)
        else:
            result = retain(*args, current=current, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[status.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private continuation status refused; inspect exact baseline, current and prepared plan bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
