"""Resume an exact partially completed continuation without rewriting history.

Both original and current coverage indices are independently retained.
Their binding prefix is checked before any new session is accepted. The
new index, combined coverage and reconciliation receipt are written to
a separate private package. Source reproduction is sequential, not an
atomic cross-session snapshot.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_append_operator as appendop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator as supplementop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_resume as resume
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-resume-package.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_resume_package_sha256'
INDEX = 'private-next-coverage-index.json'
COVERAGE = 'private-next-coverage.json'
RESUME = 'private-continuation-resume.json'
RECEIPT = 'private-continuation-resume-receipt.json'
MAX_RECEIPT_BYTES = 64 * 1024
LIMITS = {INDEX: coverageop.MAX_INDEX_BYTES, COVERAGE: coverage.MAX_BYTES,
          RESUME: resume.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _index_prefix(baseline, current):
    base_rows, _ = coverageop._index(baseline, digest(baseline))
    current_rows, _ = coverageop._index(current, digest(current))
    require(len(base_rows) < len(current_rows) < coverage.MAX_SESSIONS
            and current_rows[:len(base_rows)] == base_rows,
            'Current coverage index must retain the exact baseline binding prefix with partial returns')
    return len(base_rows), len(current_rows)


@replay.unchanged_sources
def _material(args, bindings, extras=()):
    (base_path, base_index_pin, base_pin, current_path, current_index_pin, current_pin,
     spec_path, spec_pin, continuation_pin) = args
    raw_base, baseline_index = source._read_canonical(base_path, base_index_pin, coverageop.MAX_INDEX_BYTES)
    raw_current, current_index = source._read_canonical(current_path, current_index_pin, coverageop.MAX_INDEX_BYTES)
    base_n, current_n = _index_prefix(baseline_index, current_index)
    raw_spec, spec = source._read_canonical(spec_path, spec_pin, continuation.MAX_SPEC_BYTES)
    next_index = appendop._combined_index(current_index, bindings)
    next_pin = digest(next_index)
    protected = [base_path, current_path, spec_path, *extras]
    # Source-bound reconstruction of the new index checks every original,
    # earlier returned and newly returned session against its exact sources.
    # Derive the two earlier coverage prefixes from those exact contexts.
    combined, sources = coverageop._project(next_index, next_pin, protected, include_sources=True)
    base_sources = sources[:base_n]
    retained_sources = sources[base_n:current_n]
    new_sources = sources[current_n:]
    baseline = coverage.project(base_sources)
    current = coverage.project(sources[:current_n])
    require(baseline[coverage.PIN] == base_pin and current[coverage.PIN] == current_pin,
            'Original baseline or current coverage digest changed')
    anchor = baseline_index['sessions'][0]
    path, session_raw, _, session_args, _ = session._load(
        Path(anchor['session_path']), anchor['session_bytes_sha256'])
    question_args, question_pin, _, supplement_spec, _, supplement_path, _, response_path, _ = session_args
    material, requested = supplementop._batch_context(
        question_args, question_pin, [path, supplement_spec, supplement_path, response_path, *protected])
    report, verified = resume._reconcile(
        base_sources, retained_sources, new_sources, requested, question_pin, material,
        spec, spec_pin, continuation_pin, baseline=baseline, current=current, combined=combined)
    require(verified == combined, 'Exact continuation resume coverage changed')
    session._repeat(path, session_raw)
    require(storage._private_bytes(Path(base_path), coverageop.MAX_INDEX_BYTES) == raw_base
            and storage._private_bytes(Path(current_path), coverageop.MAX_INDEX_BYTES) == raw_current
            and storage._private_bytes(Path(spec_path), continuation.MAX_SPEC_BYTES) == raw_spec,
            'Original baseline, current index or continuation specification changed')
    return next_index, combined, report


def _package(next_index, combined, report):
    values = {INDEX: next_index, COVERAGE: combined, RESUME: report}
    files = {name: canonical(value) for name, value in values.items()}
    receipt = {'format': FORMAT, 'baseline_coverage_sha256': report['baseline_coverage_sha256'],
               'previous_coverage_sha256': report['previous_coverage_sha256'],
               'combined_coverage_sha256': combined[coverage.PIN],
               'continuation_sha256': report['continuation_sha256'],
               'next_coverage_index_bytes_sha256': digest(next_index), 'resume_sha256': report[resume.PIN],
               'previous_session_count': report['previous_session_count'],
               'appended_session_count': report['appended_session_count'],
               'pending_prepared_supplement_count': report['pending_prepared_supplement_count'],
               'newly_selected_source_membership_count': report['newly_selected_source_membership_count'],
               'remaining_unselected_source_membership_count': report['remaining_unselected_source_membership_count'],
               'files': [{'name': name, 'byte_count': len(files[name]), 'bytes_sha256': digest(value)}
                         for name, value in values.items()],
               'private_source_paths_included_in_index': True,
               'baseline_index_modified': False, 'previous_index_modified': False,
               'retained_arrival_order_preserved': True, 'atomic_source_snapshot_established': False,
               'source_truth_verified': False, 'question_answered': False,
               'original_gate_resolved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(raw) <= LIMITS[name] for name, raw in files.items()),
            'Private continuation resume package exceeds artifact byte limit')
    return files, receipt


def preview(args, bindings, *, confirmed=False):
    require(confirmed is True, 'Explicit private continuation resume preview required')
    return _package(*_material(args, bindings))[1]


def retain(args, bindings, target, expected, *, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private continuation resume preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _package(*_material(args, bindings, [root]))
    require(receipt[PIN] == expected, 'Original private continuation resume preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained private continuation resume package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        for role in ('baseline', 'current'):
            p.add_argument('--' + role + '-coverage-index', type=Path, required=True)
            p.add_argument('--' + role + '-coverage-index-sha256', required=True)
            p.add_argument('--' + role + '-coverage-sha256', required=True)
        p.add_argument('--continuation-specification', type=Path, required=True)
        p.add_argument('--continuation-specification-sha256', required=True)
        p.add_argument('--continuation-sha256', required=True)
        p.add_argument('--session-binding', nargs=len(coverageop.FIELDS), action='append', required=True,
                       metavar=('SESSION', 'SESSION_SHA256', 'DECLARATION', 'DECLARATION_SHA256',
                                'REASON_INDEX', 'REASON_INDEX_SHA256', 'REVIEW_SHA256',
                                'TRACE_SPEC', 'TRACE_SPEC_SHA256', 'TRACE_SHA256'))
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.baseline_coverage_index, a.baseline_coverage_index_sha256, a.baseline_coverage_sha256,
                a.current_coverage_index, a.current_coverage_index_sha256, a.current_coverage_sha256,
                a.continuation_specification, a.continuation_specification_sha256, a.continuation_sha256)
        if a.operation == 'preview':
            result = preview(args, a.session_binding, confirmed=True)
        else:
            result = retain(args, a.session_binding, a.output, a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private continuation resume refused; inspect exact baseline, current and newly returned sessions.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
