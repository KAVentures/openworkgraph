"""Source-bound private trace replacement with explicit human association resolution.

Every operation reproduces the observation history, original immutable trace
package, and last supplied review candidates. The output contains a normal
trace package, compatible with the existing reconciliation operator, in a
fixed child directory. Its separate provenance receipt records the explicit
replacement decisions. No original files or coverage indices are changed.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch_operator as traceop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress_operator as progressop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-reauthor-package.v1'
PIN = 'advisory_customer_pilot_clarification_trace_reauthor_package_sha256'
CHOICES = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-reauthor-choices.v1'
STATUS = 'private-reauthor-status.json'
SELECTION = 'private-reauthor-selection.json'
RESULT = 'private-reauthor-result.json'
RECEIPT = 'private-reauthor-receipt.json'
TRACE_DIR = 'replacement-trace'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 192 * 1024 * 1024
LIMITS = {STATUS: reauthor.MAX_BYTES, SELECTION: reauthor.MAX_SPEC_BYTES,
          RESULT: reauthor.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _repeat(root, files, limits):
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Retained original trace package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(limits))


def _context(args, current, expected_history, old_spec_path, old_spec_pin,
             old_root, old_trace_pin, old_maximum, extras=()):
    require(matrix.pin(expected_history) and matrix.pin(old_trace_pin),
            'Independent exact source history and original trace package digests required')
    old_spec_path = Path(old_spec_path)
    old_root = clientop._root(Path(old_root), verify=True)
    wrapper, snapshots, observations, paths, index_raw = historyop._material(
        args[0], current, *args[1:], [old_spec_path, old_root, *extras],
        include_observations=True)
    require(wrapper[historyop.PIN] == expected_history,
            'Original source-bound review observation history changed')
    index_path = Path(args[6])
    original_pin, original_bindings, original_paths = observations[0]
    latest_pin, latest_bindings, latest_paths = observations[-1]
    old_args = (*args[:6], original_bindings)
    old_extras = [index_path, *extras, *(path for path in paths if path not in original_paths)]
    files, limits, receipt = traceop._material(old_args, current, original_pin, old_spec_path,
                                               old_spec_pin, old_root, old_maximum, old_extras)
    require(receipt[traceop.PIN] == old_trace_pin,
            'Original immutable trace package changed')
    _repeat(old_root, files, limits)
    old_spec = json.loads(files[traceop.SELECTION])
    old_batch = json.loads(files[traceop.BATCH])
    require(digest(old_spec) == old_spec_pin == receipt['specification_bytes_sha256']
            and old_batch[batch.PIN] == receipt['trace_batch_sha256'],
            'Original retained trace product identities differ')
    last_extras = [index_path, old_spec_path, old_root, *extras,
                   *(path for path in paths if path not in latest_paths)]
    latest, contexts, by_job = progressop._material(
        args[0], current, *args[1:6], latest_bindings, last_extras, include_contexts=True)
    require(latest[progress.PIN] == latest_pin and latest == snapshots[-1],
            'Last supplied review changed during exact replacement inspection')
    status = reauthor.project(snapshots[0], original_pin, old_spec, old_spec_pin, old_batch,
                              receipt['trace_batch_sha256'], latest, latest_pin, contexts)
    _repeat(old_root, files, limits)
    historyop._repeat(index_path, index_raw, paths)
    return status, latest, latest_pin, contexts, by_job, (old_root, files, limits), (index_path, index_raw, paths)


def preview(args, expected_history, old_spec_path, old_spec_pin, old_root, old_trace_pin,
            old_maximum, *, current=None, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private stale trace inspection required')
    return _context(args, current, expected_history, old_spec_path, old_spec_pin, old_root,
                    old_trace_pin, old_maximum, [Path(target)] if target is not None else [])[0]


def status_retain(*args, current=None, target, expected, verify=False, confirmed=False):
    value = preview(*args, current=current, target=target, confirmed=confirmed)
    return source._saved(value, reauthor.PIN, target, expected, reauthor.MAX_BYTES, verify)


def choices_value(status_pin, choices):
    require(matrix.pin(status_pin) and isinstance(choices, (list, tuple))
            and 1 <= len(choices) <= 10,
            'Explicit bounded stale job decision input required')
    rows = []
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == 4,
                'Explicit job, status row, prior decisions and additions required')
        number, row_pin, prior, additions = choice
        matrix.integer(number, 1, 10)
        require(matrix.pin(row_pin) and isinstance(prior, list) and isinstance(additions, list),
                'Explicit retained decision populations required')
        rows.append({'job_ordinal': number, 'status_row_sha256': row_pin,
                     'prior_decisions': prior, 'new_associations': additions})
    result = {'format': CHOICES, 'reauthor_status_sha256': status_pin, 'jobs': rows}
    require(len(canonical(result)) <= reauthor.MAX_SPEC_BYTES, 'Private reauthor choices exceed byte budget')
    return result


def _choices(value, expected, status_pin):
    matrix.exact(value, ('format', 'reauthor_status_sha256', 'jobs'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == CHOICES and value['reauthor_status_sha256'] == status_pin
            and isinstance(value['jobs'], list),
            'Exact private reauthor decision file and status digest required')
    rows = []
    for row in value['jobs']:
        matrix.exact(row, ('job_ordinal', 'status_row_sha256', 'prior_decisions', 'new_associations'))
        rows.append((row['job_ordinal'], row['status_row_sha256'], row['prior_decisions'], row['new_associations']))
    require(choices_value(status_pin, rows) == value, 'Original explicit reauthor choices differ')
    return rows


def selection_preview(args, expected_history, old_spec_path, old_spec_pin, old_root, old_trace_pin,
                      old_maximum, status_pin, choices_path, choices_pin, *,
                      current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private trace replacement decisions required')
    path = Path(choices_path)
    raw, choice_value = source._read_canonical(path, choices_pin, reauthor.MAX_SPEC_BYTES)
    require(raw == canonical(choice_value), 'Exact canonical private reauthor choices required')
    choices = _choices(choice_value, choices_pin, status_pin)
    status, latest, latest_pin, contexts, _, retained, inputs = _context(
        args, current, expected_history, old_spec_path, old_spec_pin, old_root, old_trace_pin, old_maximum,
        [path, *([Path(target)] if target is not None else [])])
    spec, _ = reauthor.specification(status, status_pin, choices)
    pin = digest(spec)
    result, _, _, _ = reauthor.reauthor(status, status_pin, latest, latest_pin, contexts, spec, pin)
    require(storage._private_bytes(path, reauthor.MAX_SPEC_BYTES) == raw,
            'Original explicit reauthor choices changed')
    _repeat(*retained)
    historyop._repeat(*inputs)
    return spec, {'selection_bytes_sha256': pin, 'reauthor_status_sha256': status_pin,
                  'reauthor_result_sha256': result[reauthor.RESULT_PIN],
                  'replacement_trace_batch_sha256': result['replacement_trace_batch_sha256'],
                  'selected_job_count': result['selected_job_count'],
                  'replacement_association_count': result['replacement_association_count'],
                  'automatic_association_performed': False, 'coverage_modified': False,
                  'execution_authorized': False, 'external_distribution_authorized': False}


def selection_retain(*args, current=None, target, expected, verify=False, confirmed=False):
    spec, receipt = selection_preview(*args, current=current, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['selection_bytes_sha256'] == expected,
            'Original exact reauthor selection preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, reauthor.MAX_SPEC_BYTES)
    require(storage._private_bytes(Path(target), reauthor.MAX_SPEC_BYTES) == raw,
            'Retained explicit reauthor selection differs')
    return receipt


def _package(status, spec, spec_pin, result, new_spec, new_batch, products, by_job,
             root, maximum, trace_maximum, history_pin, old_trace_pin):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    trace_files, trace_limits, trace_receipt = traceop._package(
        new_batch, products, by_job, new_spec, digest(new_spec), root / TRACE_DIR, trace_maximum)
    require(new_batch[batch.PIN] == result['replacement_trace_batch_sha256']
            and trace_receipt['trace_batch_sha256'] == result['replacement_trace_batch_sha256'],
            'Compatible replacement trace package differs from explicit reauthor result')
    files = {STATUS: canonical(status), SELECTION: canonical(spec), RESULT: canonical(result)}
    payload = [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
               for name, raw in sorted(files.items())]
    receipt = {'format': FORMAT, 'source_history_reproduction_sha256': history_pin,
               'original_trace_package_sha256': old_trace_pin,
               'reauthor_status_sha256': status[reauthor.PIN], 'reauthor_selection_sha256': spec_pin,
               'reauthor_result_sha256': result[reauthor.RESULT_PIN],
               'replacement_trace_package_sha256': trace_receipt[traceop.PIN],
               'replacement_trace_batch_sha256': new_batch[batch.PIN],
               'replacement_trace_directory': TRACE_DIR,
               'replacement_trace_specification_sha256': digest(new_spec),
               'replacement_review_progress_sha256': status['last_supplied_progress_sha256'],
               'selected_job_count': result['selected_job_count'],
               'replacement_association_count': result['replacement_association_count'],
               'files': payload, 'replacement_trace_files': [
                   {'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                   for name, raw in sorted(trace_files.items())],
               'maximum_package_bytes': maximum, 'maximum_replacement_trace_bytes': trace_maximum,
               'source_history_reproduced': True, 'original_trace_reproduced': True,
               'last_supplied_review_reproduced': True, 'atomic_source_snapshot_established': False,
               'compatible_trace_package_is_not_appended_coverage': True,
               **dict.fromkeys(reauthor.FALSE_FIELDS, False)}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(LIMITS) and all(0 < len(raw) <= LIMITS[name] for name, raw in files.items())
            and sum(map(len, files.values())) + sum(map(len, trace_files.values())) <= maximum,
            'Complete private replacement trace package exceeds byte budget')
    return files, trace_files, trace_limits, receipt


@replay.unchanged_sources
def _material(args, current, history_pin, old_spec_path, old_spec_pin, old_root, old_trace_pin, old_maximum,
              selection_path, selection_pin, root, maximum, trace_maximum):
    path = Path(selection_path)
    raw, spec = source._read_canonical(path, selection_pin, reauthor.MAX_SPEC_BYTES)
    require(raw == canonical(spec), 'Exact canonical explicit reauthor selection required')
    status, latest, latest_pin, contexts, by_job, retained, inputs = _context(
        args, current, history_pin, old_spec_path, old_spec_pin, old_root, old_trace_pin,
        old_maximum, [path, root])
    result, new_spec, new_batch, products = reauthor.reauthor(
        status, status[reauthor.PIN], latest, latest_pin, contexts, spec, selection_pin)
    package = _package(status, spec, selection_pin, result, new_spec, new_batch, products, by_job,
                       root, maximum, trace_maximum, history_pin, old_trace_pin)
    require(storage._private_bytes(path, reauthor.MAX_SPEC_BYTES) == raw,
            'Original explicit reauthor selection changed')
    _repeat(*retained)
    historyop._repeat(*inputs)
    return package


def package_preview(args, history_pin, old_spec_path, old_spec_pin, old_root, old_trace_pin, old_maximum,
                    selection_path, selection_pin, *, current=None, target, maximum, trace_maximum, confirmed=False):
    require(confirmed is True, 'Explicit private replacement trace package preview required')
    root = clientop._root(Path(target), verify=False)
    return _material(args, current, history_pin, old_spec_path, old_spec_pin, old_root, old_trace_pin, old_maximum,
                     selection_path, selection_pin, root, maximum, trace_maximum)[3]


def _verify_tree(root, files, trace_files, trace_limits):
    clientop.ws.private_dir(root)
    require({path.name for path in root.iterdir()} == set(LIMITS) | {TRACE_DIR},
            'Unexpected replacement trace package entry')
    child = root / TRACE_DIR
    clientop.ws.private_dir(child)
    require(not child.is_symlink() and child.resolve() == child,
            'Exact private replacement trace child directory required')
    require(all(storage._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained replacement trace provenance differs')
    _repeat(child, trace_files, trace_limits)
    require({path.name for path in root.iterdir()} == set(LIMITS) | {TRACE_DIR},
            'Replacement trace package entry population changed')


def package_retain(args, history_pin, old_spec_path, old_spec_pin, old_root, old_trace_pin, old_maximum,
                   selection_path, selection_pin, *, current=None, target, maximum, trace_maximum,
                   expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact replacement trace package preview required')
    root = clientop._root(Path(target), verify=verify)
    files, trace_files, trace_limits, receipt = _material(
        args, current, history_pin, old_spec_path, old_spec_pin, old_root, old_trace_pin, old_maximum,
        selection_path, selection_pin, root, maximum, trace_maximum)
    require(receipt[PIN] == expected, 'Original replacement trace package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        child = root / TRACE_DIR
        child.mkdir(mode=0o700)
        for name, raw in trace_files.items():
            operator._save(child / name, raw, trace_limits[name])
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    _verify_tree(root, files, trace_files, trace_limits)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'status-export', 'status-verify', 'selection-preview', 'selection-export',
                 'selection-verify', 'package-preview', 'package-export', 'package-verify'):
        q = sub.add_parser(name, allow_abbrev=False)
        historyop._flags(q)
        q.add_argument('--reproduction-sha256', required=True)
        q.add_argument('--original-trace-selection', type=Path, required=True)
        q.add_argument('--original-trace-selection-sha256', required=True)
        q.add_argument('--original-trace-package', type=Path, required=True)
        q.add_argument('--original-trace-package-sha256', required=True)
        q.add_argument('--original-trace-max-bytes', type=int, required=True)
        if name.startswith('selection-'):
            q.add_argument('--status-sha256', required=True)
            q.add_argument('--choices', type=Path, required=True)
            q.add_argument('--choices-sha256', required=True)
        if name.startswith('package-'):
            q.add_argument('--reauthor-selection', type=Path, required=True)
            q.add_argument('--reauthor-selection-sha256', required=True)
            q.add_argument('--max-package-bytes', type=int, required=True)
            q.add_argument('--replacement-trace-max-bytes', type=int, required=True)
            q.add_argument('--output', type=Path, required=True)
        elif name.endswith(('export', 'verify')):
            q.add_argument('--output', type=Path, required=True)
        if name.endswith(('export', 'verify')):
            q.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, current = historyop._arguments(a)
        params = (args, a.reproduction_sha256, a.original_trace_selection,
                  a.original_trace_selection_sha256, a.original_trace_package,
                  a.original_trace_package_sha256, a.original_trace_max_bytes)
        common = {'current': current, 'confirmed': True}
        if a.operation.startswith('selection-'):
            choices = (*params, a.status_sha256, a.choices, a.choices_sha256)
            field = 'selection_bytes_sha256'
            if a.operation == 'selection-preview':
                _, result = selection_preview(*choices, **common)
            else:
                result = selection_retain(*choices, target=a.output, expected=a.expected_sha256,
                                          verify=a.operation == 'selection-verify', **common)
        elif a.operation.startswith('package-'):
            selected = (*params, a.reauthor_selection, a.reauthor_selection_sha256)
            options = {**common, 'target': a.output, 'maximum': a.max_package_bytes,
                       'trace_maximum': a.replacement_trace_max_bytes}
            field = PIN
            if a.operation == 'package-preview':
                result = package_preview(*selected, **options)
            else:
                result = package_retain(*selected, expected=a.expected_sha256,
                                        verify=a.operation == 'package-verify', **options)
        elif a.operation.startswith('status-'):
            field = reauthor.PIN
            result = status_retain(*params, target=a.output, expected=a.expected_sha256,
                                   verify=a.operation == 'status-verify', **common)
        else:
            field = reauthor.PIN
            result = preview(*params, **common)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private trace replacement refused; inspect exact history, original trace and explicit decision bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
