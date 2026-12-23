"""Reproduce multiple independently retained trace packages and append exact choices.

Each supplied package is independently verified against its explicitly bound
source-history observation. The current portfolio is reproduced separately.
The output contains the ordinary authoritative append package and additional
lineage status/selection/receipt. No original coverage index is overwritten.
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
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch_operator as traceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-lineage-inputs.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-lineage-package.v1'
PIN = 'advisory_customer_pilot_clarification_trace_lineage_package_sha256'
STATUS = 'private-trace-lineage-status.json'
SELECTION = 'private-trace-lineage-selection.json'
RECEIPT = 'private-trace-lineage-receipt.json'
MAX_INDEX_BYTES = 512 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_TRACE_BYTES = 192 * 1024 * 1024
MAX_PACKAGE_BYTES = 192 * 1024 * 1024
LIMITS = {**portfolioop.LIMITS, STATUS: lineage.MAX_BYTES,
          SELECTION: lineage.MAX_SPEC_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
FIELDS = ('package_ordinal', 'observation_ordinal', 'trace_selection_path',
          'trace_selection_bytes_sha256', 'trace_package_path',
          'trace_package_sha256', 'max_trace_package_bytes')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def specification(history_pin, packages):
    require(matrix.pin(history_pin) and isinstance(packages, (list, tuple))
            and 1 <= len(packages) <= lineage.MAX_PACKAGES,
            'Explicit bounded multi-package input roster required')
    rows = []
    for ordinal, entry in enumerate(packages, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == len(FIELDS) - 1,
                'Exact observation, trace selection, package and independent digests required')
        row = dict(zip(FIELDS, (ordinal, *entry)))
        for key in ('trace_selection_path', 'trace_package_path'):
            if isinstance(row[key], Path):
                row[key] = str(row[key])
        rows.append(row)
    result = {'format': SPEC, 'source_history_reproduction_sha256': history_pin, 'packages': rows}
    validate_specification(result, digest(result), history_pin)
    return result


def validate_specification(value, expected, history_pin):
    matrix.exact(value, ('format', 'source_history_reproduction_sha256', 'packages'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == SPEC and matrix.pin(history_pin)
            and value['source_history_reproduction_sha256'] == history_pin
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Independent exact multi-package input index required')
    rows = value['packages']
    require(isinstance(rows, list) and 1 <= len(rows) <= lineage.MAX_PACKAGES,
            'Explicit bounded trace package roster required')
    parsed, seen, paths = [], set(), []
    for ordinal, row in enumerate(rows, 1):
        matrix.exact(row, FIELDS)
        require(matrix.integer(row['package_ordinal'], 1, lineage.MAX_PACKAGES) == ordinal
                and all(matrix.pin(row[key]) for key in ('trace_selection_bytes_sha256',
                                                         'trace_package_sha256'))
                and row['trace_package_sha256'] not in seen,
                'Distinct exact trace package in declared roster order required')
        seen.add(row['trace_package_sha256'])
        observation = matrix.integer(row['observation_ordinal'], 1, 12)
        selection = historyop._path(row['trace_selection_path'])
        root = historyop._path(row['trace_package_path'])
        maximum = matrix.integer(row['max_trace_package_bytes'], traceop.MIN_BYTES, traceop.MAX_BYTES)
        paths.extend((selection, root))
        parsed.append((observation, selection, row['trace_selection_bytes_sha256'],
                       root, row['trace_package_sha256'], maximum))
    operator._separate(paths)
    return parsed


def _repeat(index_path, index_raw, retained, review_inputs):
    require(storage._private_bytes(index_path, MAX_INDEX_BYTES) == index_raw,
            'Original multi-package index changed during reproduction')
    for item in retained:
        reconcileop._repeat(*item)
    historyop._repeat(*review_inputs)


def _context(args, current, expected_history, index_path, index_pin, latest, latest_pin, extras=()):
    require(matrix.pin(expected_history), 'Independent exact source history reproduction required')
    index_path = Path(index_path)
    raw, value = source._read_canonical(index_path, index_pin, MAX_INDEX_BYTES)
    require(raw == canonical(value), 'Exact canonical multi-package index required')
    packages = validate_specification(value, index_pin, expected_history)
    trace_paths = [path for _, selection, _, root, _, _ in packages for path in (selection, root)]
    operator._separate([index_path, *trace_paths, *extras])
    wrapper, snapshots, observations, review_paths, history_raw = historyop._material(
        args[0], current, *args[1:], [index_path, *trace_paths, *extras], include_observations=True)
    require(wrapper[historyop.PIN] == expected_history,
            'Original source-bound review observation history changed')
    history_path = Path(args[6])
    trace_packages, bindings, retained = [], {}, []
    total = 0
    for package_number, entry in enumerate(packages, 1):
        observation, selection, selection_pin, root, package_pin, maximum = entry
        require(observation <= len(observations), 'Trace package observation outside exact history')
        progress_pin, review_bindings, local_paths = observations[observation - 1]
        trace_args = (*args[:6], review_bindings)
        protected = [history_path, index_path, *extras,
                     *(path for path in trace_paths if path not in (selection, root)),
                     *(path for path in review_paths if path not in local_paths)]
        jobs, local, original = reconcileop._verified_trace(
            trace_args, current, progress_pin, selection, selection_pin, root, package_pin,
            maximum, protected)
        require(set(local) == {row['job_ordinal'] for row in jobs},
                'Exact reproduced trace binding roster differs')
        total += sum(map(len, original[1].values()))
        require(total <= MAX_TRACE_BYTES, 'Combined reproduced trace package bytes exceed budget')
        trace_packages.append((observation, package_pin, jobs))
        retained.append(original)
        for job, binding in local.items():
            bindings[package_number, job] = binding
    portfolio_args = args[0][0]
    latest = latest if latest is not None else current
    # Current coverage can legitimately reference a supplied trace package.
    # Do not mark those immutable inputs as new outputs in its path guard.
    report, _, _ = portfolioop._material(*portfolio_args, current=latest,
                                          extras=[index_path, history_path, *extras],
                                          handoff_material=True)
    result, statuses = lineage.project(report, latest_pin, wrapper['source_history'],
                                       wrapper['source_history_sha256'], snapshots, trace_packages)
    require(len(statuses) == len(packages), 'Exact reproduced trace package count differs')
    inputs = (history_path, history_raw, review_paths)
    _repeat(index_path, raw, retained, inputs)
    return result, bindings, retained, portfolio_args, latest, (index_path, raw, retained, inputs)


def preview(args, expected_history, index_path, index_pin, latest_pin, *,
            current=None, latest=None, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private multi-package trace inspection required')
    return _context(args, current, expected_history, index_path, index_pin, latest, latest_pin,
                    [Path(target)] if target is not None else [])[0]


def candidates(*args, current=None, latest=None, confirmed=False):
    result = preview(*args, current=current, latest=latest, confirmed=confirmed)
    return {'trace_lineage_sha256': result[lineage.PIN],
            'max_selectable_distinct_job_count': result['max_selectable_distinct_job_count'],
            'matching_pending_occurrence_count': result['matching_pending_occurrence_count'],
            'distinct_matching_pending_job_count': result['distinct_matching_pending_job_count'],
            'occurrences': [{'package_ordinal': row['package_ordinal'], 'job_ordinal': row['job_ordinal'],
                             'occurrence_row_sha256': digest(row), 'trace_sha256': row['trace_sha256']}
                            for row in result['occurrences'] if row['append_candidate']],
            'automatic_selection_performed': False, 'coverage_modified': False,
            'execution_authorized': False, 'external_distribution_authorized': False}


def status_retain(*args, current=None, latest=None, target, expected, verify=False, confirmed=False):
    result = preview(*args, current=current, latest=latest, target=target, confirmed=confirmed)
    return source._saved(result, lineage.PIN, target, expected, lineage.MAX_BYTES, verify)


def selection_preview(args, expected_history, index_path, index_pin, latest_pin, status_pin, choices,
                      *, current=None, latest=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private multi-package trace selection required')
    status = _context(args, current, expected_history, index_path, index_pin, latest, latest_pin,
                      [Path(target)] if target is not None else [])[0]
    spec = lineage.selection(status, status_pin, choices)
    return spec, {'selection_bytes_sha256': digest(spec), 'trace_lineage_sha256': status_pin,
                  'selected_occurrence_count': len(spec['selected_occurrences']),
                  'coverage_modified': False, 'execution_authorized': False,
                  'external_distribution_authorized': False}


def selection_retain(*args, current=None, latest=None, target, expected, verify=False, confirmed=False):
    spec, receipt = selection_preview(*args, current=current, latest=latest, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['selection_bytes_sha256'] == expected,
            'Original multi-package trace selection preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, lineage.MAX_SPEC_BYTES)
    require(storage._private_bytes(Path(target), lineage.MAX_SPEC_BYTES) == raw,
            'Retained multi-package trace selection differs from exact reproduction')
    return receipt


def _package(status, spec, spec_pin, material, history_pin, index_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    index, combined, result, transition = material
    selected = lineage.validate_transition(status, spec, spec_pin, result, transition)
    files, portfolio_receipt = portfolioop._package(*material)
    files[STATUS], files[SELECTION] = canonical(status), canonical(spec)
    receipt = {'format': FORMAT, 'trace_lineage_sha256': status[lineage.PIN],
               'selection_bytes_sha256': spec_pin, 'trace_package_index_sha256': index_pin,
               'source_history_reproduction_sha256': history_pin,
               'portfolio_append_package_sha256': portfolio_receipt[portfolioop.PIN],
               'previous_portfolio_sha256': status['current_portfolio_sha256'],
               'current_portfolio_sha256': portfolio_receipt['current_portfolio_sha256'],
               'next_coverage_index_bytes_sha256': portfolio_receipt['next_coverage_index_bytes_sha256'],
               'last_supplied_progress_sha256': status['last_supplied_progress_sha256'],
               'newly_retained_occurrences': [
                   {'package_ordinal': row['package_ordinal'], 'job_ordinal': row['job_ordinal'],
                    'trace_package_sha256': row['trace_package_sha256'], 'trace_sha256': row['trace_sha256']}
                   for row in selected],
               'new_session_count': len(selected), 'maximum_package_bytes': maximum,
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in sorted(files.items())],
               'previous_index_modified': False, 'retained_arrival_order_preserved': True,
               'atomic_source_snapshot_established': False,
               'last_supplied_review_match_required': True, **dict.fromkeys(lineage.FALSE_FIELDS, False)}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(LIMITS) and all(0 < len(raw) <= LIMITS[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Private multi-package trace append package exceeds byte budget')
    return files, receipt


@replay.unchanged_sources
def _material(args, current, expected_history, index_path, index_pin, latest, latest_pin,
              selection_path, selection_pin, maximum, extras=()):
    path = Path(selection_path)
    raw, spec = source._read_canonical(path, selection_pin, lineage.MAX_SPEC_BYTES)
    require(raw == canonical(spec), 'Exact canonical multi-package trace selection required')
    status, bindings, retained, portfolio_args, latest, inputs = _context(
        args, current, expected_history, index_path, index_pin, latest, latest_pin, [path, *extras])
    selected = lineage.validate_selection(status, status[lineage.PIN], spec, selection_pin)
    chosen = [bindings[row['package_ordinal'], row['job_ordinal']] for row in selected]
    # The existing portfolio append reproduces all chosen session, review
    # and trace files, checks exact session prefix and enforces capacity.
    material = portfolioop._append_material(portfolio_args, chosen, latest_pin, latest,
                                            [Path(index_path), Path(args[6]), path, *extras])
    files, receipt = _package(status, spec, selection_pin, material, expected_history, index_pin, maximum)
    require(storage._private_bytes(path, lineage.MAX_SPEC_BYTES) == raw,
            'Original multi-package trace selection changed')
    _repeat(*inputs)
    return files, receipt


def package_preview(args, expected_history, index_path, index_pin, latest_pin, selection_path,
                    selection_pin, maximum, *, current=None, latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private multi-package append preview required')
    return _material(args, current, expected_history, index_path, index_pin, latest, latest_pin,
                     selection_path, selection_pin, maximum)[1]


def package_retain(args, expected_history, index_path, index_pin, latest_pin, selection_path,
                   selection_pin, maximum, *, current=None, latest=None, target, expected,
                   verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Independent exact multi-package append preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(args, current, expected_history, index_path, index_pin, latest, latest_pin,
                               selection_path, selection_pin, maximum, [root])
    require(receipt[PIN] == expected, 'Original multi-package append preview changed')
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
        p.add_argument('--trace-package-index', type=Path, required=True)
        p.add_argument('--trace-package-index-sha256', required=True)
        p.add_argument('--latest-coverage-index', type=Path)
        p.add_argument('--latest-coverage-index-sha256')
        p.add_argument('--latest-coverage-sha256')
        p.add_argument('--latest-portfolio-sha256', required=True)
        if name.startswith('selection-'):
            p.add_argument('--lineage-sha256', required=True)
            p.add_argument('--occurrence', nargs=3, action='append', required=True,
                           metavar=('PACKAGE', 'JOB', 'OCCURRENCE_ROW_SHA256'))
        if name.startswith('package-'):
            p.add_argument('--lineage-selection', type=Path, required=True)
            p.add_argument('--lineage-selection-sha256', required=True)
            p.add_argument('--max-package-bytes', type=int, required=True)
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
        params = (args, a.reproduction_sha256, a.trace_package_index,
                  a.trace_package_index_sha256, a.latest_portfolio_sha256)
        if a.operation == 'candidates':
            require(a.show_private_json, 'Explicit private matching trace occurrence disclosure required')
            result = candidates(*params, **common)
            field = 'trace_lineage_sha256'
        elif a.operation.startswith('selection-'):
            choices = [(int(package), int(job), pin) for package, job, pin in a.occurrence]
            selection = (*params, a.lineage_sha256, choices)
            field = 'selection_bytes_sha256'
            if a.operation == 'selection-preview':
                _, result = selection_preview(*selection, **common)
            else:
                result = selection_retain(*selection, target=a.output, expected=a.expected_sha256,
                                          verify=a.operation == 'selection-verify', **common)
        elif a.operation.startswith('package-'):
            field = PIN
            selection = (*params, a.lineage_selection, a.lineage_selection_sha256, a.max_package_bytes)
            if a.operation == 'package-preview':
                result = package_preview(*selection, **common)
            else:
                result = package_retain(*selection, target=a.output, expected=a.expected_sha256,
                                        verify=a.operation == 'package-verify', **common)
        elif a.operation.startswith('status-'):
            field = lineage.PIN
            result = status_retain(*params, target=a.output, expected=a.expected_sha256,
                                   verify=a.operation == 'status-verify', **common)
        else:
            field = lineage.PIN
            result = preview(*params, **common)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private multi-package reconciliation refused; inspect exact history, trace packages and current portfolio.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
