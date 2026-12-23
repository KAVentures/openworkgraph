"""Strict offline import of explicitly selected raw multi-job clarification returns.

The original portable package and any independently available packet
context are verified first. Every new raw response path is independent
and must match its supplied byte digest. Outputs are a separate private
package with original raw bytes, canonical declarations and standard
response reports for later human review. No original file is modified.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_response_operator as responseop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical


@replay.unchanged_sources
def _material(root, handoff_pin, original_packets, bindings, maximum, extras=()):
    require(isinstance(bindings, (list, tuple)) and bool(bindings),
            'Explicit retained raw return bindings required')
    paths = []
    for row in bindings:
        require(isinstance(row, (tuple, list)) and len(row) == 3,
                'Complete explicit returned job ordinal, raw response path and byte digest required')
        paths.append(Path(row[1]))
    manifest, pairs, retained = handoffop._read(root, handoff_pin, original_packets, [*paths, *extras])
    require(len(bindings) <= manifest['job_count'], 'Returned binding population exceeds original handoff')
    retained_raw = []
    values = []
    for ordinal, path, pin in bindings:
        raw = storage._private_bytes(Path(path), responseop.RAW_LIMIT)
        values.append((ordinal, raw, pin))
        retained_raw.append((Path(path), raw))
    files, limits, result = returns.project(manifest, handoff_pin, pairs, values, maximum)
    require(all(storage._private_bytes(path, responseop.RAW_LIMIT) == raw for path, raw in retained_raw),
            'Original returned raw clarification changed during import')
    handoffop._repeat(retained)
    return files, limits, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private raw handoff return preview required')
    return _material(*args)[2]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact handoff return preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, result = _material(*args, extras=[root])
    require(result[returns.PIN] == expected, 'Original raw handoff return preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Retained raw handoff return package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(limits))
    return result


def _archive(root, expected, manifest, handoff_pin, pairs):
    root = clientop._root(Path(root), verify=True)
    raw = storage._private_bytes(root / returns.RECEIPT, returns.MAX_RECEIPT_BYTES)
    result = inspector._json(raw, returns.MAX_RECEIPT_BYTES)
    selected, limits = returns.retained_roster(manifest, handoff_pin, result, expected)
    clientop.ws.exact_names(root, tuple(limits))
    files = {name: storage._private_bytes(root / name, limit) for name, limit in limits.items()}
    require(files[returns.RECEIPT] == raw, 'Original archived return receipt changed')
    values = [(ordinal, files[returns._name('raw-response', ordinal)], pin)
              for ordinal, pin in selected]
    rebuilt, rebuilt_limits = returns.validate(manifest, handoff_pin, pairs, values,
                                               result['max_total_bytes'], result, expected)
    require(files == rebuilt and limits == rebuilt_limits,
            'Archived raw, canonical declaration or response bytes differ')
    retained = (root, limits, files)
    _repeat_archive(retained)
    return result, retained


def _repeat_archive(retained):
    root, limits, files = retained
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Original archived return package changed')
    clientop.ws.exact_names(root, tuple(limits))


def inspect(root, handoff_pin, original_packets, archive_root, archive_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained return inspection required')
    manifest, pairs, retained = handoffop._read(root, handoff_pin, original_packets, [archive_root])
    result, archived = _archive(archive_root, archive_pin, manifest, handoff_pin, pairs)
    _repeat_archive(archived)
    handoffop._repeat(retained)
    return result


def _resume_material(root, handoff_pin, original_packets, archive_root, archive_pin,
                     bindings, maximum, extras=()):
    require(isinstance(bindings, (list, tuple)) and bool(bindings),
            'Explicit newly returned raw bindings required')
    paths = []
    for row in bindings:
        require(isinstance(row, (list, tuple)) and len(row) == 3,
                'Complete new raw response path binding required')
        paths.append(Path(row[1]))
    manifest, pairs, retained = handoffop._read(
        root, handoff_pin, original_packets, [archive_root, *paths, *extras])
    previous, archived = _archive(archive_root, archive_pin, manifest, handoff_pin, pairs)
    values = []
    raw_files = []
    for ordinal, path, pin in bindings:
        raw = storage._private_bytes(Path(path), responseop.RAW_LIMIT)
        values.append((ordinal, raw, pin))
        raw_files.append((Path(path), raw))
    files, limits, result = returns.resume(manifest, handoff_pin, pairs, previous, archive_pin,
                                           archived[2], values, maximum)
    require(all(storage._private_bytes(path, responseop.RAW_LIMIT) == raw for path, raw in raw_files),
            'Original newly returned raw response changed')
    _repeat_archive(archived)
    handoffop._repeat(retained)
    return files, limits, result


def resume_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private late return preview required')
    return _resume_material(*args)[2]


def resume_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact late return preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, result = _resume_material(*args, extras=[root])
    require(result[returns.PIN] == expected, 'Original late return preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Retained resumed return package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(limits))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify', 'resume-preview', 'resume-export', 'resume-verify', 'inspect'):
        p = sub.add_parser(name, allow_abbrev=False)
        handoffop._recipient_flags(p)
        if name.startswith('resume-') or name == 'inspect':
            p.add_argument('--previous-returns', type=Path, required=True)
            p.add_argument('--previous-returns-sha256', required=True)
        if name == 'inspect':
            handoffop._confirmation(p)
            continue
        p.add_argument('--return', dest='bindings', nargs=3, action='append', required=True,
                       metavar=('JOB_ORDINAL', 'RAW_RESPONSE_PATH', 'RAW_RESPONSE_BYTES_SHA256'))
        p.add_argument('--max-total-bytes', type=int, required=True)
        handoffop._confirmation(p)
        if name.endswith(('export', 'verify')):
            handoffop._output(p)
    a = parser.parse_args(argv)
    try:
        common = (a.handoff, a.handoff_sha256, a.original_packet)
        if a.operation == 'inspect':
            result = inspect(*common, a.previous_returns, a.previous_returns_sha256, confirmed=True)
            print(canonical(result).decode('ascii') if a.show_private_json else result[returns.PIN])
            return 0
        bindings = [(int(ordinal), Path(path), pin) for ordinal, path, pin in a.bindings]
        if a.operation.startswith('resume-'):
            args = (*common, a.previous_returns, a.previous_returns_sha256, bindings, a.max_total_bytes)
            if a.operation == 'resume-preview':
                result = resume_preview(*args, confirmed=True)
            else:
                result = resume_retain(*args, target=a.output, expected=a.expected_sha256,
                                       verify=a.operation == 'resume-verify', confirmed=True)
            print(canonical(result).decode('ascii') if a.show_private_json else result[returns.PIN])
            return 0
        args = (*common, bindings, a.max_total_bytes)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[returns.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private raw handoff return refused; inspect exact job, packet and raw response bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
