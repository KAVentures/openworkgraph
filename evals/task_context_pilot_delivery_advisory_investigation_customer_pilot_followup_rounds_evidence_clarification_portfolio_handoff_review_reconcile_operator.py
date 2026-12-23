"""Source-bound append of explicitly selected traced handoff jobs.

The preparation-time sources reproduce the immutable trace package.
The independently current portfolio then determines which traced
jobs are still pending. No stale or already retained job is silently
skipped, and no existing coverage file is modified.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch_operator as traceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-reconcile-package.v1'
PIN = 'advisory_customer_pilot_clarification_handoff_reconcile_package_sha256'
STATUS = 'private-handoff-reconcile-status.json'
SELECTION = 'private-handoff-reconcile-selection.json'
RECEIPT = 'private-handoff-reconcile-receipt.json'
MAX_RECEIPT_BYTES = 64 * 1024
LIMITS = {**portfolioop.LIMITS, STATUS: reconcile.MAX_BYTES,
          SELECTION: reconcile.MAX_SPEC_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _repeat(root, files, limits):
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Original retained trace package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(limits))


def _verified_trace(args, current, progress_pin, spec_path, spec_pin, trace_root, trace_pin,
                    maximum, extras=()):
    require(matrix.pin(trace_pin), 'Independent immutable trace package digest required')
    root = clientop._root(Path(trace_root), verify=True)
    files, limits, receipt = traceop._material(args, current, progress_pin, spec_path, spec_pin,
                                               root, maximum, extras)
    require(receipt[traceop.PIN] == trace_pin, 'Original retained trace package identity changed')
    _repeat(root, files, limits)
    value = json.loads(files[traceop.BINDINGS])
    require(digest(value) == receipt['bindings_bytes_sha256']
            and value['format'] == traceop.BINDINGS_FORMAT
            and value['binding_count'] == len(receipt['jobs']) == len(value['jobs']),
            'Exact private trace binding population differs')
    jobs, bindings = [], {}
    for original, row in zip(receipt['jobs'], value['jobs']):
        ordinal = row['job_ordinal']
        require(ordinal == original['job_ordinal'] and ordinal not in bindings,
                'Exact trace package job order differs')
        binding = row['session_binding']
        matrix.exact(binding, coverageop.FIELDS)
        require(binding['trace_specification_path'] == str(root / original['trace_specification_name'])
                and all(binding[key] == original[key] for key in ('session_bytes_sha256',
                        'clarification_review_sha256', 'trace_specification_bytes_sha256', 'trace_sha256')),
                'Exact private trace session binding differs')
        path, raw, descriptor, session_args, intake_pin = session._load(
            Path(binding['session_path']), binding['session_bytes_sha256'])
        pins = descriptor['pins']
        jobs.append({'job_ordinal': ordinal, 'packet_sha256': pins['packet_sha256'],
                     'supplement_sha256': pins['supplement_sha256'],
                     'selection_bytes_sha256': pins['supplement_specification_bytes_sha256'],
                     'clarification_intake_sha256': intake_pin, 'response_sha256': pins['clarification_response_sha256'],
                     'session_bytes_sha256': binding['session_bytes_sha256'],
                     'clarification_review_sha256': binding['clarification_review_sha256'],
                     'trace_specification_bytes_sha256': binding['trace_specification_bytes_sha256'],
                     'trace_sha256': binding['trace_sha256']})
        session._repeat(path, raw)
        bindings[ordinal] = tuple(binding[key] for key in coverageop.FIELDS)
    _repeat(root, files, limits)
    return jobs, bindings, (root, files, limits)


def _context(trace_args, current, latest, latest_pin, extras=()):
    args, progress_pin, spec_path, spec_pin, trace_root, trace_pin, maximum = trace_args
    jobs, bindings, retained = _verified_trace(args, current, progress_pin, spec_path, spec_pin,
                                               trace_root, trace_pin, maximum, extras)
    portfolio_args = args[0][0]
    latest = latest if latest is not None else current
    # The latest index may itself reference earlier jobs from these
    # packages. Guard only new output paths here; their original roots
    # were already guarded during the preparation-time reproduction.
    report, _, _ = portfolioop._material(*portfolio_args, current=latest, extras=extras, handoff_material=True)
    status = reconcile.project(report, latest_pin, trace_pin, jobs)
    _repeat(*retained)
    return status, bindings, retained, portfolio_args, latest


def preview(trace_args, latest_pin, *, current=None, latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private traced job reconciliation inspection required')
    return _context(trace_args, current, latest, latest_pin)[0]


def candidates(trace_args, latest_pin, *, current=None, latest=None, confirmed=False):
    status = preview(trace_args, latest_pin, current=current, latest=latest, confirmed=confirmed)
    return {'reconcile_status_sha256': status[reconcile.PIN],
            'pending_traced_job_count': status['pending_traced_job_count'],
            'jobs': [{'job_ordinal': row['job_ordinal'], 'status_row_sha256': digest(row),
                      'supplement_sha256': row['supplement_sha256'],
                      'trace_sha256': row['trace_sha256']}
                     for row in status['jobs'] if row['append_candidate']],
            'coverage_modified': False, 'execution_authorized': False,
            'external_distribution_authorized': False}


def selection_preview(trace_args, latest_pin, status_pin, choices, *,
                      current=None, latest=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private traced job append selection required')
    status, _, _, _, _ = _context(trace_args, current, latest, latest_pin,
                                   [target] if target is not None else [])
    spec = reconcile.selection(status, status_pin, choices)
    return spec, {'selection_bytes_sha256': digest(spec), 'reconcile_status_sha256': status_pin,
                  'selected_job_count': len(spec['selected_jobs']),
                  'coverage_modified': False, 'execution_authorized': False,
                  'external_distribution_authorized': False}


def selection_retain(*args, current=None, latest=None, target, expected, verify=False, confirmed=False):
    spec, receipt = selection_preview(*args, current=current, latest=latest, target=target, confirmed=confirmed)
    reviewop._save_value(spec, target, expected, reconcile.MAX_SPEC_BYTES, verify)
    return receipt


def _package(status, spec, spec_pin, material):
    index, combined, result, transition = material
    selected = reconcile.validate_transition(status, spec, spec_pin, result, transition)
    files, portfolio_receipt = portfolioop._package(*material)
    files[STATUS], files[SELECTION] = canonical(status), canonical(spec)
    receipt = {'format': FORMAT, 'reconcile_status_sha256': status[reconcile.PIN],
               'selection_bytes_sha256': spec_pin, 'trace_package_sha256': status['trace_package_sha256'],
               'portfolio_append_package_sha256': portfolio_receipt[portfolioop.PIN],
               'previous_portfolio_sha256': status['current_portfolio_sha256'],
               'current_portfolio_sha256': portfolio_receipt['current_portfolio_sha256'],
               'next_coverage_index_bytes_sha256': portfolio_receipt['next_coverage_index_bytes_sha256'],
               'newly_retained_job_ordinals': [row['job_ordinal'] for row in selected],
               'new_session_count': len(selected),
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in files.items()],
               'previous_index_modified': False, 'retained_arrival_order_preserved': True,
               'atomic_source_snapshot_established': False, 'source_truth_verified': False,
               'question_answered': False, 'original_gate_resolved': False,
               'execution_authorized': False, 'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(raw) <= LIMITS[name] for name, raw in files.items())
            and set(files) == set(LIMITS), 'Private traced job reconciliation package exceeds artifact limits')
    return files, receipt


@replay.unchanged_sources
def _material(trace_args, latest_pin, spec_path, spec_pin, current, latest, extras=()):
    raw, spec = source._read_canonical(spec_path, spec_pin, reconcile.MAX_SPEC_BYTES)
    protected = [spec_path, *extras]
    status, bindings, retained, portfolio_args, latest = _context(
        trace_args, current, latest, latest_pin, protected)
    reconcile.validate_selection(status, status[reconcile.PIN], spec, spec_pin)
    selected = [bindings[row['job_ordinal']] for row in spec['selected_jobs']]
    # Authoritative source reproduction of all current and new sessions.
    # No package is written until the exact transition matches the
    # independently selected traced jobs and declared arrival order.
    material = portfolioop._append_material(portfolio_args, selected, latest_pin, latest, protected)
    files, receipt = _package(status, spec, spec_pin, material)
    require(storage._private_bytes(Path(spec_path), reconcile.MAX_SPEC_BYTES) == raw,
            'Original traced job append selection changed')
    _repeat(*retained)
    return files, receipt


def package_preview(trace_args, latest_pin, spec_path, spec_pin, *,
                    current=None, latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private traced job append preview required')
    return _material(trace_args, latest_pin, spec_path, spec_pin, current, latest)[1]


def package_retain(trace_args, latest_pin, spec_path, spec_pin, *, current=None, latest=None,
                   target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact traced job append preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(trace_args, latest_pin, spec_path, spec_pin, current, latest, [root])
    require(receipt[PIN] == expected, 'Original traced job append preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    _repeat(root, files, LIMITS)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'candidates', 'selection-preview', 'selection-export', 'selection-verify',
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
        p.add_argument('--trace-selection', type=Path, required=True)
        p.add_argument('--trace-selection-sha256', required=True)
        p.add_argument('--trace-package', type=Path, required=True)
        p.add_argument('--trace-package-sha256', required=True)
        p.add_argument('--trace-package-max-bytes', type=int, required=True)
        p.add_argument('--latest-coverage-index', type=Path)
        p.add_argument('--latest-coverage-index-sha256')
        p.add_argument('--latest-coverage-sha256')
        p.add_argument('--latest-portfolio-sha256', required=True)
        handoffop._confirmation(p)
        if name.startswith('selection-'):
            p.add_argument('--status-sha256', required=True)
            p.add_argument('--job', nargs=2, action='append', required=True,
                           metavar=('JOB', 'STATUS_ROW_SHA256'))
        if name.startswith('package-'):
            p.add_argument('--append-selection', type=Path, required=True)
            p.add_argument('--append-selection-sha256', required=True)
        if name.endswith(('export', 'verify')):
            handoffop._output(p)
    a = parser.parse_args(argv)
    try:
        args, current = handoffop._portfolio_args(a)
        queue_args = (args, a.portfolio_sha256, a.handoff, a.handoff_sha256, a.original_packet,
                      a.return_archive, a.return_archive_sha256)
        bindings = [(int(ordinal), Path(declaration), declaration_pin, Path(reason), reason_pin, review_pin)
                    for ordinal, declaration, declaration_pin, reason, reason_pin, review_pin in a.review]
        progress_args = (queue_args, a.review_selection, a.review_selection_sha256, a.prepared_review_package,
                         a.prepared_review_package_sha256, a.review_package_max_bytes, bindings)
        trace_args = (progress_args, a.review_progress_sha256, a.trace_selection, a.trace_selection_sha256,
                      a.trace_package, a.trace_package_sha256, a.trace_package_max_bytes)
        latest = (a.latest_coverage_index, a.latest_coverage_index_sha256, a.latest_coverage_sha256)
        require(all(value is None for value in latest) or all(value is not None for value in latest),
                'Supply all latest coverage bindings or none')
        latest = latest if latest[0] is not None else None
        common = {'current': current, 'latest': latest, 'confirmed': True}
        params = (trace_args, a.latest_portfolio_sha256)
        if a.operation == 'candidates':
            require(a.show_private_json, 'Explicit private append candidate disclosure required')
            result = candidates(*params, **common)
            field = 'reconcile_status_sha256'
        elif a.operation.startswith('selection-'):
            choices = [(int(ordinal), pin) for ordinal, pin in a.job]
            selection = (*params, a.status_sha256, choices)
            field = 'selection_bytes_sha256'
            if a.operation == 'selection-preview':
                _, result = selection_preview(*selection, **common)
            else:
                result = selection_retain(*selection, target=a.output, expected=a.expected_sha256,
                                          verify=a.operation == 'selection-verify', **common)
        elif a.operation.startswith('package-'):
            field = PIN
            selection = (*params, a.append_selection, a.append_selection_sha256)
            if a.operation == 'package-preview':
                result = package_preview(*selection, **common)
            else:
                result = package_retain(*selection, target=a.output, expected=a.expected_sha256,
                                        verify=a.operation == 'package-verify', **common)
        else:
            field = reconcile.PIN
            result = preview(*params, **common)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private traced job reconciliation refused; inspect exact trace, latest portfolio and selection bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
