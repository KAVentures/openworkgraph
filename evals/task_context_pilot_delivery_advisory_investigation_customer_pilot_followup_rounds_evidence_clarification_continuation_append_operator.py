"""Retain a new append-only coverage index and reconciliation receipt.

Every prior and appended session is independently reproduced in its
declared order, with the old index, continuation selection and new
output protected by the same source guard. The original index is
never overwritten. Partial new returns remain visible as pending.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator as supplementop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-append-package.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_append_package_sha256'
INDEX = 'private-next-coverage-index.json'
COVERAGE = 'private-next-coverage.json'
APPEND = 'private-continuation-append.json'
RECEIPT = 'private-continuation-append-receipt.json'
MAX_RECEIPT_BYTES = 64 * 1024
LIMITS = {INDEX: coverageop.MAX_INDEX_BYTES, COVERAGE: coverage.MAX_BYTES,
          APPEND: append.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _combined_index(previous, bindings):
    require(isinstance(bindings, list) and 1 <= len(bindings) <= coverage.MAX_SESSIONS - len(previous['sessions']),
            'Explicit bounded new coverage session bindings required')
    retained = [tuple(row[key] for key in coverageop.FIELDS) for row in previous['sessions']]
    result = coverageop.specification(retained + bindings)
    require(result['sessions'][:len(retained)] == previous['sessions'],
            'Original exact coverage index prefix differs')
    return result


@replay.unchanged_sources
def _material(args, bindings, extras=()):
    index_path, index_pin, previous_pin, spec_path, spec_pin, continuation_pin = args
    raw, previous_index = source._read_canonical(index_path, index_pin, coverageop.MAX_INDEX_BYTES)
    rows, _ = coverageop._index(previous_index, index_pin)
    spec_raw, spec = source._read_canonical(spec_path, spec_pin, continuation.MAX_SPEC_BYTES)
    new_index = _combined_index(previous_index, bindings)
    new_index_pin = digest(new_index)
    protected = [index_path, spec_path, *extras]
    combined, sources = coverageop._project(new_index, new_index_pin, protected, include_sources=True)
    prior_sources, new_sources = sources[:len(rows)], sources[len(rows):]
    prior = coverage.project(prior_sources)
    require(prior[coverage.PIN] == previous_pin, 'Original retained previous coverage changed')
    anchor = rows[0]
    path, session_raw, descriptor, session_args, _ = session._load(
        Path(anchor['session_path']), anchor['session_bytes_sha256'])
    question_args, question_pin, _, supplement_spec, _, supplement_path, _, response_path, _ = session_args
    batch_material, requested = supplementop._batch_context(
        question_args, question_pin, [path, supplement_spec, supplement_path, response_path, *protected])
    report, verified = append._project(prior_sources, new_sources, requested, question_pin, batch_material,
                                      spec, spec_pin, continuation_pin, previous_report=prior,
                                      combined_report=combined)
    require(verified == combined, 'Combined coverage differs from continuation reconciliation')
    session._repeat(path, session_raw)
    require(storage._private_bytes(Path(index_path), coverageop.MAX_INDEX_BYTES) == raw
            and storage._private_bytes(Path(spec_path), continuation.MAX_SPEC_BYTES) == spec_raw,
            'Original coverage index or continuation specification changed')
    return new_index, combined, report


def _package(new_index, combined, report):
    files = {INDEX: canonical(new_index), COVERAGE: canonical(combined), APPEND: canonical(report)}
    entries = [{'name': name, 'byte_count': len(raw), 'bytes_sha256': digest(value)}
               for name, raw, value in ((INDEX, files[INDEX], new_index),
                                         (COVERAGE, files[COVERAGE], combined),
                                         (APPEND, files[APPEND], report))]
    receipt = {'format': FORMAT, 'previous_coverage_sha256': report['previous_coverage_sha256'],
               'continuation_sha256': report['continuation_sha256'],
               'combined_coverage_sha256': combined[coverage.PIN],
               'new_coverage_index_bytes_sha256': digest(new_index), 'append_sha256': report[append.PIN],
               'previous_session_count': report['previous_session_count'],
               'appended_session_count': report['appended_session_count'],
               'pending_prepared_supplement_count': report['pending_prepared_supplement_count'],
               'newly_selected_source_membership_count': report['newly_selected_source_membership_count'],
               'remaining_unselected_source_membership_count': report['remaining_unselected_source_membership_count'],
               'files': entries, 'private_source_paths_included_in_index': True,
               'previous_index_modified': False, 'atomic_source_snapshot_established': False,
               'source_truth_verified': False, 'question_answered': False, 'original_gate_resolved': False,
               'execution_authorized': False, 'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(raw) <= LIMITS[name] for name, raw in files.items()),
            'Private continuation append package exceeds artifact byte limit')
    return files, receipt


def preview(args, bindings, *, confirmed=False):
    require(confirmed is True, 'Explicit private continuation append preview required')
    return _package(*_material(args, bindings))[1]


def retain(args, bindings, target, expected, *, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private continuation append preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _package(*_material(args, bindings, [root]))
    require(receipt[PIN] == expected, 'Original private continuation append preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained private continuation append package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--coverage-index', type=Path, required=True)
        p.add_argument('--coverage-index-sha256', required=True)
        p.add_argument('--coverage-sha256', required=True)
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
        args = (a.coverage_index, a.coverage_index_sha256, a.coverage_sha256,
                a.continuation_specification, a.continuation_specification_sha256, a.continuation_sha256)
        if a.operation == 'preview':
            result = preview(args, a.session_binding, confirmed=True)
        else:
            result = retain(args, a.session_binding, a.output, a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private continuation append refused; inspect exact prior and new session bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
