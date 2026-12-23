"""Reproduce the exact retained batch intake history from private response indexes.

Every declared checkpoint belongs to the same frozen batch. Response files
may be reused across snapshots by exact reference. No previously retained
response or question is overwritten; source index paths remain private.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator as batchop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_intake_operator as intakeop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as dates
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_history as history
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-batch-history-index.v1'
INDEX_LIMIT = 128 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _index(value, expected, package_pin):
    matrix.exact(value, ('format', 'batch_package_sha256', 'snapshots'))
    require(value['format'] == SPEC and matrix.pin(package_pin)
            and value['batch_package_sha256'] == package_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= INDEX_LIMIT, 'Independent exact batch history index required')
    rows = value['snapshots']
    require(isinstance(rows, list) and 2 <= len(rows) <= history.MAX_SNAPSHOTS,
            'Two to eight ordered retained batch intake sources required')
    paths = []
    pins = []
    for row in rows:
        matrix.exact(row, ('response_index_path', 'response_index_bytes_sha256',
                          'declared_inspection_date', 'intake_sha256'))
        raw = row['response_index_path']
        require(isinstance(raw, str) and 1 <= len(raw) <= 4096,
                'Explicit bounded private response index path required')
        path = Path(raw)
        require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
                'Canonical private response index path required')
        require(matrix.pin(row['response_index_bytes_sha256']) and matrix.pin(row['intake_sha256']),
                'Independent exact response index and intake digests required')
        dates._date(row['declared_inspection_date'])
        paths.append(path)
        pins.append(row['intake_sha256'])
    require(len(set(pins)) == len(rows), 'Repeated exact retained batch intake digest')
    operator._separate(paths)
    return paths


def specification(package_pin, bindings):
    rows = [{'response_index_path': str(Path(path)), 'response_index_bytes_sha256': index_pin,
             'declared_inspection_date': day, 'intake_sha256': intake_pin}
            for path, index_pin, day, intake_pin in bindings]
    result = {'format': SPEC, 'batch_package_sha256': package_pin, 'snapshots': rows}
    _index(result, digest(result), package_pin)
    return result


def _project(args, root, package_pin, index, index_pin, extras=()):
    paths = _index(index, index_pin, package_pin)
    original_indexes = []
    response_paths = set()
    for row, path in zip(index['snapshots'], paths):
        raw, value = source._read_canonical(path, row['response_index_bytes_sha256'], intakeop.INDEX_LIMIT)
        bindings = intakeop._index(value, row['response_index_bytes_sha256'], package_pin)
        response_paths.update(bindings)
        original_indexes.append((path, raw, value))
    # Protect the union of every index and response path together with
    # every original pilot/round/batch source, not only one checkpoint.
    # An unchanged response may be referenced by multiple checkpoints.
    protected = [*paths, *sorted(response_paths), *map(Path, extras)]
    operator._separate(protected)
    material, retained_root, files, limits, receipt = batchop._retained(
        args, root, package_pin, protected)
    snapshots = []
    read_population = {}
    for row, (_, _, value) in zip(index['snapshots'], original_indexes):
        result, _, originals = intakeop._reconcile(
            material, value, row['response_index_bytes_sha256'], package_pin)
        require(result[intake.PIN] == row['intake_sha256'], 'Original retained batch intake preview changed')
        for path, raw in originals:
            require(path not in read_population or read_population[path] == raw,
                    'Shared retained response changed between history checkpoints')
            read_population[path] = raw
        snapshots.append({'declared_inspection_date': row['declared_inspection_date'],
                          'intake': result, 'intake_sha256': result[intake.PIN]})
    _, _, value, spec, plan, _ = material
    report = history.project(plan, plan[batch.PIN], spec, plan['specification_bytes_sha256'],
                             value, plan['queue_sha256'], snapshots)
    # Reproduce the frozen source population once more with the same full
    # guard, then independently reconcile every original checkpoint again.
    # No memoization persists between operations, and no source is trusted
    # solely from a cached logical digest. This is not atomic isolation.
    rebuilt, root_again, files_again, limits_again, receipt_again = batchop._retained(
        args, root, package_pin, protected)
    require((rebuilt, root_again, files_again, limits_again, receipt_again) ==
            (material, retained_root, files, limits, receipt),
            'Original frozen batch changed during history inspection')
    for row, (path, raw, value), snapshot in zip(index['snapshots'], original_indexes, snapshots):
        require(storage._private_bytes(path, intakeop.INDEX_LIMIT) == raw,
                'Original retained response index changed')
        result, _, originals = intakeop._reconcile(
            rebuilt, value, row['response_index_bytes_sha256'], package_pin)
        require(result == snapshot['intake'] and
                all(read_population.get(path) == content for path, content in originals),
                'Original retained batch history changed during inspection')
    require(all(storage._private_bytes(path, intakeop.INDEX_LIMIT) == raw
                for path, raw, _ in original_indexes),
            'Original retained response index changed')
    batchop._verify(retained_root, files, limits)
    return report, snapshots


def index_preview(args, root, package_pin, bindings, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private batch history index authoring required')
    value = specification(package_pin, bindings)
    pin = digest(value)
    report, _ = _project(args, root, package_pin, value, pin, [target] if target is not None else [])
    return value, {'history_index_bytes_sha256': pin, 'history_sha256': report[history.PIN],
                   'snapshot_count': report['snapshot_count'], 'current_intake_sha256': report['current_intake_sha256'],
                   'original_gate_resolved': False, 'execution_authorized': False}


def index_retain(args, root, package_pin, bindings, target, expected, *, verify=False, confirmed=False):
    value, receipt = index_preview(args, root, package_pin, bindings, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['history_index_bytes_sha256'] == expected,
            'Original batch history index preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, INDEX_LIMIT)
    require(storage._private_bytes(Path(target), INDEX_LIMIT) == raw,
            'Retained batch history index differs')
    return receipt


@replay.unchanged_sources
def _material(args, root, package_pin, index_path, index_pin, extras=()):
    raw, index = source._read_canonical(index_path, index_pin, INDEX_LIMIT)
    report, snapshots = _project(args, root, package_pin, index, index_pin, [index_path, *extras])
    require(storage._private_bytes(Path(index_path), INDEX_LIMIT) == raw,
            'Original retained batch history index changed')
    return report, snapshots


def preview(*args, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private batch history inspection required')
    return _material(*args, extras=[target] if target is not None else [])[0]


def retain(*args, target, expected, verify=False, confirmed=False):
    report = preview(*args, target=target, confirmed=confirmed)
    return source._saved(report, history.PIN, target, expected, history.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('index-preview', 'index-export', 'index-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        intakeop._flags(p)
        if name.startswith('index-'):
            p.add_argument('--snapshot', nargs=4, action='append', required=True,
                           metavar=('RESPONSE_INDEX', 'INDEX_SHA256', 'DATE', 'INTAKE_SHA256'))
        else:
            p.add_argument('--history-index', type=Path, required=True)
            p.add_argument('--history-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = intakeop._args(a)
        if a.operation.startswith('index-'):
            field = 'history_index_bytes_sha256'
            if a.operation == 'index-preview':
                _, result = index_preview(*args, a.snapshot, confirmed=True)
            else:
                result = index_retain(*args, a.snapshot, a.output, a.expected_sha256,
                                      verify=a.operation == 'index-verify', confirmed=True)
        else:
            field = history.PIN
            args += (a.history_index, a.history_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private batch history refused; inspect exact retained batch and response sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
