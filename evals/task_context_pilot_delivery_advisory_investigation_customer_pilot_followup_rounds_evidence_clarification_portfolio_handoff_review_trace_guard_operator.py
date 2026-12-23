"""Source-bound guarded append of traced jobs with exact last supplied human review.

Reproduce the original preparation, every explicit review observation, the
trace package from the first observation, and the independently current
portfolio. The existing reconciliation and append operators remain
authoritative; the additional guard only restricts their explicit selection.
Outputs are separate retained packages, not changes to prior indices.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard as guard
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-review-guard-package.v1'
PIN = 'advisory_customer_pilot_clarification_trace_review_guard_package_sha256'
STATUS = 'private-trace-review-guard-status.json'
SELECTION = 'private-trace-review-guard-selection.json'
RECEIPT = 'private-trace-review-guard-receipt.json'
MAX_RECEIPT_BYTES = 64 * 1024
LIMITS = {**reconcileop.LIMITS, STATUS: guard.MAX_BYTES,
          SELECTION: guard.MAX_SPEC_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(args, current, expected_history, trace_spec_path, trace_spec_pin,
             trace_root, trace_pin, trace_maximum, latest, latest_pin, extras=()):
    require(matrix.pin(expected_history), 'Independent exact source history reproduction required')
    trace_spec_path, trace_root = Path(trace_spec_path), Path(trace_root)
    history, snapshots, observations, paths, index_raw = historyop._material(
        args[0], current, *args[1:], [trace_spec_path, trace_root, *extras],
        include_observations=True)
    require(history[historyop.PIN] == expected_history,
            'Original source-bound review observation history changed')
    original_progress_pin, original_bindings, original_paths = observations[0]
    # The first explicit observation must reproduce the retained trace.
    # No later binding is substituted for its original trace inputs.
    progress_args = (*args[:6], original_bindings)
    trace_args = (progress_args, original_progress_pin, trace_spec_path,
                  trace_spec_pin, trace_root, trace_pin, trace_maximum)
    index_path = Path(args[6])
    # Original review paths are already protected by the trace package
    # reproduction. Protect all other observation input paths as extras.
    protected = [index_path, *extras, *(path for path in paths if path not in original_paths)]
    status, bindings, retained, portfolio_args, latest = reconcileop._context(
        trace_args, current, latest, latest_pin, protected)
    report = guard.project(status, status[reconcileop.reconcile.PIN],
                           history['source_history'], history['source_history_sha256'], snapshots)
    reconcileop._repeat(*retained)
    historyop._repeat(index_path, index_raw, paths)
    return report, status, bindings, retained, portfolio_args, latest, protected, (index_path, index_raw, paths)


def preview(args, expected_history, trace_spec_path, trace_spec_pin, trace_root, trace_pin,
            trace_maximum, latest_pin, *, current=None, latest=None, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private trace review guard inspection required')
    return _context(args, current, expected_history, trace_spec_path, trace_spec_pin, trace_root,
                    trace_pin, trace_maximum, latest, latest_pin,
                    [Path(target)] if target is not None else [])[0]


def candidates(*args, current=None, latest=None, confirmed=False):
    report = preview(*args, current=current, latest=latest, confirmed=confirmed)
    return {'trace_review_guard_sha256': report[guard.PIN],
            'matching_pending_job_count': report['matching_pending_job_count'],
            'max_selectable_matching_job_count': report['max_selectable_matching_job_count'],
            'blocked_pending_missing_or_changed_review_count': report['blocked_pending_missing_or_changed_review_count'],
            'jobs': [{'job_ordinal': row['job_ordinal'], 'guard_row_sha256': digest(row),
                      'trace_sha256': row['trace_sha256'],
                      'restored_after_different_or_missing_observation':
                          row['matching_review_restored_after_different_or_missing_observation']}
                     for row in report['jobs'] if row['append_candidate']],
            'coverage_modified': False, 'execution_authorized': False,
            'external_distribution_authorized': False}


def status_retain(*args, current=None, latest=None, target, expected, verify=False, confirmed=False):
    value = preview(*args, current=current, latest=latest, target=target, confirmed=confirmed)
    return source._saved(value, guard.PIN, target, expected, guard.MAX_BYTES, verify)


def selection_preview(args, expected_history, trace_spec_path, trace_spec_pin, trace_root, trace_pin,
                      trace_maximum, latest_pin, guard_pin, choices, *,
                      current=None, latest=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private guarded trace append selection required')
    report, status, *_ = _context(
        args, current, expected_history, trace_spec_path, trace_spec_pin, trace_root,
        trace_pin, trace_maximum, latest, latest_pin, [Path(target)] if target is not None else [])
    spec = guard.selection(report, guard_pin, status, choices)
    return spec, {'selection_bytes_sha256': digest(spec), 'trace_review_guard_sha256': guard_pin,
                  'selected_job_count': len(spec['selected_jobs']),
                  'coverage_modified': False, 'execution_authorized': False,
                  'external_distribution_authorized': False}


def selection_retain(*args, current=None, latest=None, target, expected, verify=False, confirmed=False):
    spec, receipt = selection_preview(*args, current=current, latest=latest, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['selection_bytes_sha256'] == expected,
            'Original guarded trace selection preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, guard.MAX_SPEC_BYTES)
    require(storage._private_bytes(Path(target), guard.MAX_SPEC_BYTES) == raw,
            'Retained guarded trace selection differs from exact reproduction')
    return receipt


def _package(report, status, spec, spec_pin, material, expected_history):
    original_spec, original_pin = guard.validate_selection(report, report[guard.PIN], status, spec, spec_pin)
    files, original_receipt = reconcileop._package(status, original_spec, original_pin, material)
    files[STATUS], files[SELECTION] = canonical(report), canonical(spec)
    receipt = {'format': FORMAT, 'trace_review_guard_sha256': report[guard.PIN],
               'source_history_reproduction_sha256': expected_history,
               'last_supplied_progress_sha256': report['last_supplied_progress_sha256'],
               'guarded_selection_bytes_sha256': spec_pin,
               'original_reconciliation_package_sha256': original_receipt[reconcileop.PIN],
               'previous_portfolio_sha256': original_receipt['previous_portfolio_sha256'],
               'current_portfolio_sha256': original_receipt['current_portfolio_sha256'],
               'next_coverage_index_bytes_sha256': original_receipt['next_coverage_index_bytes_sha256'],
               'newly_retained_job_ordinals': original_receipt['newly_retained_job_ordinals'],
               'new_session_count': original_receipt['new_session_count'],
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in sorted(files.items())],
               'last_supplied_review_match_required': True,
               'previous_index_modified': False, 'retained_arrival_order_preserved': True,
               'atomic_source_snapshot_established': False,
               'latest_review_chronology_verified': False, 'unobserved_reviews_ruled_out': False,
               'source_truth_verified': False, 'question_answered': False,
               'original_gate_resolved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(LIMITS) and all(0 < len(raw) <= LIMITS[name] for name, raw in files.items()),
            'Private guarded reconciliation package exceeds artifact limits')
    return files, receipt


@replay.unchanged_sources
def _material(args, current, expected_history, trace_spec_path, trace_spec_pin, trace_root, trace_pin,
              trace_maximum, latest, latest_pin, selection_path, selection_pin, extras=()):
    path = Path(selection_path)
    raw, spec = source._read_canonical(path, selection_pin, guard.MAX_SPEC_BYTES)
    require(raw == canonical(spec), 'Exact canonical guarded trace selection required')
    report, status, bindings, retained, portfolio_args, latest, protected, review_inputs = _context(
        args, current, expected_history, trace_spec_path, trace_spec_pin, trace_root, trace_pin,
        trace_maximum, latest, latest_pin, [path, *extras])
    guard.validate_selection(report, report[guard.PIN], status, spec, selection_pin)
    chosen = [bindings[row['job_ordinal']] for row in spec['selected_jobs']]
    # Reuse the authoritative existing transition and exact reconciliation
    # package validation rather than writing a new coverage mutation path.
    material = portfolioop._append_material(portfolio_args, chosen, latest_pin, latest, protected)
    files, receipt = _package(report, status, spec, selection_pin, material, expected_history)
    require(storage._private_bytes(path, guard.MAX_SPEC_BYTES) == raw,
            'Original guarded trace selection changed during append reproduction')
    reconcileop._repeat(*retained)
    historyop._repeat(*review_inputs)
    return files, receipt


def package_preview(args, expected_history, trace_spec_path, trace_spec_pin, trace_root, trace_pin,
                    trace_maximum, latest_pin, selection_path, selection_pin, *,
                    current=None, latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private guarded trace append preview required')
    return _material(args, current, expected_history, trace_spec_path, trace_spec_pin, trace_root,
                     trace_pin, trace_maximum, latest, latest_pin, selection_path, selection_pin)[1]


def package_retain(args, expected_history, trace_spec_path, trace_spec_pin, trace_root, trace_pin,
                   trace_maximum, latest_pin, selection_path, selection_pin, *,
                   current=None, latest=None, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact guarded trace append preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(args, current, expected_history, trace_spec_path, trace_spec_pin, trace_root,
                               trace_pin, trace_maximum, latest, latest_pin, selection_path, selection_pin, [root])
    require(receipt[PIN] == expected, 'Original guarded trace append package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    reconcileop._repeat(root, files, LIMITS)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    operations = ('preview', 'candidates', 'status-export', 'status-verify',
                  'selection-preview', 'selection-export', 'selection-verify',
                  'package-preview', 'package-export', 'package-verify')
    for name in operations:
        p = sub.add_parser(name, allow_abbrev=False)
        historyop._flags(p)
        p.add_argument('--reproduction-sha256', required=True)
        p.add_argument('--trace-selection', type=Path, required=True)
        p.add_argument('--trace-selection-sha256', required=True)
        p.add_argument('--trace-package', type=Path, required=True)
        p.add_argument('--trace-package-sha256', required=True)
        p.add_argument('--trace-package-max-bytes', type=int, required=True)
        p.add_argument('--latest-coverage-index', type=Path)
        p.add_argument('--latest-coverage-index-sha256')
        p.add_argument('--latest-coverage-sha256')
        p.add_argument('--latest-portfolio-sha256', required=True)
        if name.startswith('selection-'):
            p.add_argument('--guard-sha256', required=True)
            p.add_argument('--job', nargs=2, action='append', required=True,
                           metavar=('JOB', 'GUARD_ROW_SHA256'))
        if name.startswith('package-'):
            p.add_argument('--guarded-selection', type=Path, required=True)
            p.add_argument('--guarded-selection-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, current = historyop._arguments(a)
        latest = (a.latest_coverage_index, a.latest_coverage_index_sha256, a.latest_coverage_sha256)
        require(all(value is None for value in latest) or all(value is not None for value in latest),
                'Supply all latest coverage bindings or none')
        latest = latest if latest[0] is not None else None
        common = {'current': current, 'latest': latest, 'confirmed': True}
        params = (args, a.reproduction_sha256, a.trace_selection, a.trace_selection_sha256,
                  a.trace_package, a.trace_package_sha256, a.trace_package_max_bytes, a.latest_portfolio_sha256)
        if a.operation == 'candidates':
            require(a.show_private_json, 'Explicit private guarded trace candidate disclosure required')
            result = candidates(*params, **common)
            field = 'trace_review_guard_sha256'
        elif a.operation.startswith('selection-'):
            selection = (*params, a.guard_sha256, [(int(number), pin) for number, pin in a.job])
            field = 'selection_bytes_sha256'
            if a.operation == 'selection-preview':
                _, result = selection_preview(*selection, **common)
            else:
                result = selection_retain(*selection, target=a.output, expected=a.expected_sha256,
                                          verify=a.operation == 'selection-verify', **common)
        elif a.operation.startswith('package-'):
            field = PIN
            selection = (*params, a.guarded_selection, a.guarded_selection_sha256)
            if a.operation == 'package-preview':
                result = package_preview(*selection, **common)
            else:
                result = package_retain(*selection, target=a.output, expected=a.expected_sha256,
                                        verify=a.operation == 'package-verify', **common)
        elif a.operation.startswith('status-'):
            field = guard.PIN
            result = status_retain(*params, target=a.output, expected=a.expected_sha256,
                                   verify=a.operation == 'status-verify', **common)
        else:
            field = guard.PIN
            result = preview(*params, **common)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private guarded trace reconciliation refused; inspect exact history, trace, portfolio and selection bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
