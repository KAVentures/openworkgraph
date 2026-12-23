"""Source-bound batch trace preparation for a retained human review package.

The operator reproduces the prepared package, independent human
declarations and reason bytes, and exact original request context.
Associations are explicitly selected for each chosen job; no candidate
is automatically linked. The resulting private trace package can supply
the existing portfolio append command with exact session bindings.

This is not a coverage mutation, a review signoff, or authority to act.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress_operator as progressop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_trace_operator as traceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-trace-package.v1'
PIN = 'advisory_customer_pilot_clarification_handoff_trace_package_sha256'
BINDINGS_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-trace-bindings.v1'
RECEIPT = 'private-trace-package-receipt.json'
BATCH = 'private-trace-batch.json'
SELECTION = 'private-trace-selection.json'
BINDINGS = 'private-new-session-bindings.json'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_BINDINGS_BYTES = 256 * 1024
MIN_BYTES = 64 * 1024
MAX_BYTES = 128 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _context(args, current, expected, extras=()):
    require(matrix.pin(expected), 'Independent exact retained review progress digest required')
    queue_args, spec_path, spec_pin, root, package_pin, maximum, bindings = args
    report, contexts, by_job = progressop._material(
        queue_args, current, spec_path, spec_pin, root, package_pin, maximum, bindings, extras,
        include_contexts=True)
    require(report[progress.PIN] == expected, 'Original retained human review progress changed')
    return report, contexts, by_job


def candidates(args, expected, *, current=None, confirmed=False):
    require(confirmed is True, 'Explicit private batch trace candidate inspection required')
    report, contexts, _ = _context(args, current, expected)
    return batch.candidates(report, expected, contexts)


def selection_preview(args, expected, choices, *, current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private batch trace selection required')
    report, contexts, _ = _context(args, current, expected, [target] if target is not None else [])
    spec = batch.specification(report, expected, contexts, choices)
    pin = digest(spec)
    result, _ = batch.project(report, expected, contexts, spec, pin)
    return spec, {'specification_bytes_sha256': pin, 'trace_batch_sha256': result[batch.PIN],
                  'review_progress_sha256': expected, 'selected_trace_job_count': result['selected_trace_job_count'],
                  'explicit_association_count': result['explicit_association_count'],
                  'automatic_association_performed': False, 'coverage_modified': False,
                  'question_answered': False, 'execution_authorized': False,
                  'external_distribution_authorized': False}


def selection_retain(args, expected, choices, *, current=None, target, output_pin, verify=False, confirmed=False):
    spec, receipt = selection_preview(args, expected, choices, current=current, target=target,
                                      confirmed=confirmed)
    reviewop._save_value(spec, target, output_pin, batch.MAX_SPEC_BYTES, verify)
    return receipt


def _name(role, ordinal):
    require(role in ('trace-specification', 'trace'), 'Unknown fixed private batch trace artifact')
    return role + '-' + str(matrix.integer(ordinal, 1, handoff.MAX_JOBS)).zfill(2) + '.json'


def _package(result, products, by_job, spec, spec_pin, root, maximum):
    matrix.integer(maximum, MIN_BYTES, MAX_BYTES)
    require(len(products) == result['selected_trace_job_count'] == len(result['jobs']),
            'Exact selected trace product population differs')
    files = {BATCH: canonical(result), SELECTION: canonical(spec)}
    limits = {BATCH: batch.MAX_BYTES, SELECTION: batch.MAX_SPEC_BYTES}
    entries, new_bindings = [], []
    for row, (ordinal, selection, report) in zip(result['jobs'], products):
        require(row['job_ordinal'] == ordinal and ordinal in by_job
                and digest(selection) == row['trace_specification_bytes_sha256']
                and report[trace.PIN] == row['trace_sha256'],
                'Exact private trace product identity differs')
        partial = by_job[ordinal]
        require(isinstance(partial, (tuple, list)) and len(partial) == 7
                and partial[-1] == row['clarification_review_sha256'],
                'Exact prepared session and human review binding differs')
        spec_name, report_name = _name('trace-specification', ordinal), _name('trace', ordinal)
        files[spec_name], limits[spec_name] = canonical(selection), trace.MAX_SPEC_BYTES
        files[report_name], limits[report_name] = canonical(report), trace.MAX_BYTES
        binding = (*partial, root / spec_name, row['trace_specification_bytes_sha256'], row['trace_sha256'])
        require(len(binding) == len(coverageop.FIELDS), 'Complete exact new coverage binding required')
        record = dict(zip(coverageop.FIELDS, binding))
        for key in coverageop.PATH_FIELDS:
            record[key] = str(reviewop._path(str(record[key])))
        require(all(matrix.pin(record[key]) for key in coverageop.FIELDS if key not in coverageop.PATH_FIELDS),
                'Independent exact new coverage binding digests required')
        new_bindings.append({'job_ordinal': ordinal, 'session_binding': record})
        entries.append({'job_ordinal': ordinal, 'session_bytes_sha256': partial[1],
                        'clarification_review_sha256': partial[-1], 'trace_specification_name': spec_name,
                        'trace_specification_bytes_sha256': row['trace_specification_bytes_sha256'],
                        'trace_name': report_name, 'trace_sha256': row['trace_sha256'],
                        'explicit_association_count': row['explicit_association_count'],
                        'question_answered': False})
    # This is deliberately not a coverage index. It can contain a single
    # new job and has not been appended to an independently current index.
    binding_value = {'format': BINDINGS_FORMAT, 'trace_batch_sha256': result[batch.PIN],
                     'prepared_review_package_sha256': result['prepared_review_package_sha256'],
                     'binding_count': len(new_bindings), 'jobs': new_bindings,
                     'private_source_paths_included': True, 'coverage_modified': False,
                     'execution_authorized': False, 'external_distribution_authorized': False}
    files[BINDINGS], limits[BINDINGS] = canonical(binding_value), MAX_BINDINGS_BYTES
    receipt = {'format': FORMAT, 'trace_batch_sha256': result[batch.PIN],
               'review_progress_sha256': result['review_progress_sha256'],
               'prepared_review_package_sha256': result['prepared_review_package_sha256'],
               'specification_bytes_sha256': spec_pin, 'bindings_bytes_sha256': digest(binding_value),
               'selected_trace_job_count': len(entries), 'explicit_association_count': result['explicit_association_count'],
               'jobs': entries, 'max_total_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in files.items()],
               'private_source_paths_included_in_bindings': True, 'output_location_bound': True,
               'automatic_association_performed': False, 'semantic_relevance_inferred': False,
               'coverage_modified': False, 'source_truth_verified': False, 'question_answered': False,
               'original_gate_resolved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT], limits[RECEIPT] = canonical(receipt), MAX_RECEIPT_BYTES
    require(all(0 < len(raw) <= limits[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Private batch trace package exceeds byte budget; no selected jobs silently omitted')
    return files, limits, receipt


@replay.unchanged_sources
def _material(args, current, expected, spec_path, spec_pin, root, maximum, extras=()):
    raw, spec = source._read_canonical(spec_path, spec_pin, batch.MAX_SPEC_BYTES)
    report, contexts, by_job = _context(args, current, expected, [spec_path, root, *extras])
    result, products = batch.project(report, expected, contexts, spec, spec_pin)
    files, limits, receipt = _package(result, products, by_job, spec, spec_pin, root, maximum)
    require(storage._private_bytes(Path(spec_path), batch.MAX_SPEC_BYTES) == raw,
            'Original retained batch trace selection changed')
    return files, limits, receipt


def package_preview(args, expected, spec_path, spec_pin, *, current=None, target, maximum, confirmed=False):
    require(confirmed is True, 'Explicit private batch trace package preview required')
    root = clientop._root(Path(target), verify=False)
    return _material(args, current, expected, spec_path, spec_pin, root, maximum)[2]


def package_retain(args, expected, spec_path, spec_pin, *, current=None, target, maximum,
                   output_pin, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(output_pin), 'Independent exact private trace package preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, receipt = _material(args, current, expected, spec_path, spec_pin, root, maximum)
    require(receipt[PIN] == output_pin, 'Original private batch trace package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Retained private batch trace package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(limits))
    return receipt


def _choices(jobs, associations):
    require(isinstance(jobs, list) and isinstance(associations, list), 'Explicit selected job and association rosters required')
    by_job = {}
    choices = []
    for ordinal, row_pin, candidate_pin in jobs:
        ordinal = int(ordinal)
        require(ordinal not in by_job, 'Repeated explicit trace job')
        by_job[ordinal] = []
        choices.append((ordinal, row_pin, candidate_pin, by_job[ordinal]))
    for ordinal, *row in associations:
        ordinal = int(ordinal)
        require(ordinal in by_job, 'Association supplied for an unselected job')
        by_job[ordinal].extend(traceop._association_rows([row]))
    return choices


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('candidates', 'selection-preview', 'selection-export', 'selection-verify',
                 'package-preview', 'package-export', 'package-verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        handoffop._portfolio_flags(p)
        handoffop._recipient_flags(p)
        p.add_argument('--return-archive', type=Path, required=True)
        p.add_argument('--return-archive-sha256', required=True)
        p.add_argument('--review-selection', type=Path, required=True)
        p.add_argument('--review-selection-sha256', required=True)
        p.add_argument('--prepared-review-package', type=Path, required=True)
        p.add_argument('--prepared-review-package-sha256', required=True)
        p.add_argument('--review-package-max-bytes', type=int, required=True)
        p.add_argument('--review-progress-sha256', required=True)
        p.add_argument('--review', nargs=6, action='append', required=True,
                       metavar=('JOB', 'DECLARATION', 'DECLARATION_SHA256',
                                'REASON_INDEX', 'REASON_INDEX_SHA256', 'REVIEW_SHA256'))
        handoffop._confirmation(p)
        if name.startswith('selection-'):
            p.add_argument('--job', nargs=3, action='append', required=True,
                           metavar=('JOB', 'PROGRESS_ROW_SHA256', 'CANDIDATE_POPULATION_SHA256'))
            p.add_argument('--association', nargs=6, action='append', default=[],
                           metavar=('JOB', 'QUESTION', 'QUESTION_ROW', 'CLAIM', 'REVIEWED_CLAIM_ROW', 'STATE'))
        elif name.startswith('package-'):
            p.add_argument('--trace-selection', type=Path, required=True)
            p.add_argument('--trace-selection-sha256', required=True)
            p.add_argument('--max-total-bytes', type=int, required=True)
        if name.endswith(('export', 'verify')):
            handoffop._output(p)
        elif name == 'package-preview':
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        args, current = handoffop._portfolio_args(a)
        queue_args = (args, a.portfolio_sha256, a.handoff, a.handoff_sha256, a.original_packet,
                      a.return_archive, a.return_archive_sha256)
        bindings = [(int(ordinal), Path(declaration), declaration_pin, Path(reason), reason_pin, review_pin)
                    for ordinal, declaration, declaration_pin, reason, reason_pin, review_pin in a.review]
        params = (queue_args, a.review_selection, a.review_selection_sha256, a.prepared_review_package,
                  a.prepared_review_package_sha256, a.review_package_max_bytes, bindings)
        expected = a.review_progress_sha256
        if a.operation == 'candidates':
            require(a.show_private_json, 'Explicit private batch candidate disclosure required')
            result = candidates(params, expected, current=current, confirmed=True)
            field = 'review_progress_sha256'
        elif a.operation.startswith('selection-'):
            choices = _choices(a.job, a.association)
            field = 'specification_bytes_sha256'
            if a.operation == 'selection-preview':
                _, result = selection_preview(params, expected, choices, current=current, confirmed=True)
            else:
                result = selection_retain(params, expected, choices, current=current, target=a.output,
                                          output_pin=a.expected_sha256, verify=a.operation == 'selection-verify',
                                          confirmed=True)
        else:
            field = PIN
            common = {'current': current, 'target': a.output, 'maximum': a.max_total_bytes, 'confirmed': True}
            selection = (params, expected, a.trace_selection, a.trace_selection_sha256)
            if a.operation == 'package-preview':
                result = package_preview(*selection, **common)
            else:
                result = package_retain(*selection, output_pin=a.expected_sha256,
                                        verify=a.operation == 'package-verify', **common)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private batch trace refused; inspect exact retained review progress and explicit association bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
