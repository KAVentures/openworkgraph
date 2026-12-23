"""Reproduce explicit private response indexes for an exact retained evidence batch.

Every supplied response must belong to its own independently pinned packet.
Unreturned packets are retained as missing; no response is inferred from
another packet or from a filename. Only explicitly named local files are
read. The response index contains private absolute paths and is not portable.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator as batchop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-batch-response-index.v1'
INDEX_LIMIT = 256 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def specification(package_pin, bindings):
    require(matrix.pin(package_pin), 'Independent original batch package digest required')
    rows = []
    for packet_pin, response_pin, path in bindings:
        path = Path(path)
        require(path.is_absolute() and path.resolve() == path and len(str(path)) <= 4096,
                'Explicit canonical private response path required')
        require(matrix.pin(packet_pin) and matrix.pin(response_pin), 'Independent packet and response digests required')
        rows.append({'packet_sha256': packet_pin, 'response_sha256': response_pin, 'path': str(path)})
    result = {'format': SPEC, 'batch_package_sha256': package_pin, 'responses': rows}
    _index(result, digest(result), package_pin)
    return result


def _index(value, expected, package_pin):
    matrix.exact(value, ('format', 'batch_package_sha256', 'responses'))
    require(value['format'] == SPEC and matrix.pin(package_pin) and value['batch_package_sha256'] == package_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= INDEX_LIMIT, 'Independent exact batch response index required')
    rows = value['responses']
    require(isinstance(rows, list) and len(rows) <= batch.MAX_PACKETS, 'Bounded explicit response index required')
    paths, packet_pins, response_pins = [], [], []
    for row in rows:
        matrix.exact(row, ('packet_sha256', 'response_sha256', 'path'))
        require(matrix.pin(row['packet_sha256']) and matrix.pin(row['response_sha256']),
                'Independent exact response identities required')
        raw_path = row['path']
        require(isinstance(raw_path, str) and 1 <= len(raw_path) <= 4096, 'Explicit bounded response path required')
        path = Path(raw_path)
        require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
                'Canonical private response path required')
        paths.append(path)
        packet_pins.append(row['packet_sha256'])
        response_pins.append(row['response_sha256'])
    require(len(set(packet_pins)) == len(rows) and len(set(response_pins)) == len(rows),
            'Repeated response or packet binding')
    operator._separate(paths)
    return paths


def _reconcile(material, index, index_pin, package_pin):
    """Reconcile one explicit index against an already reproduced frozen batch.

    Callers must protect all index/response paths in the same disjoint
    population when reproducing material. This helper does not establish
    custody of the original batch by itself.
    """
    paths = _index(index, index_pin, package_pin)
    original, report, value, spec, plan, packets = material
    by_packet = {row['packet_sha256']: packet for row, packet in zip(plan['packets'], packets)}
    returned = []
    originals = []
    for row, path in zip(index['responses'], paths):
        pin = row['packet_sha256']
        require(pin in by_packet, 'Unknown packet in exact batch response index')
        raw, reviewed = evidenceop.read_response(path, row['response_sha256'], by_packet[pin], pin)
        originals.append((path, raw))
        returned.append({'packet_sha256': pin, 'response_sha256': row['response_sha256'], 'response': reviewed})
    result = intake.project(value, plan['queue_sha256'], plan, plan[batch.PIN],
                            spec, plan['specification_bytes_sha256'], packets, returned)
    require(all(storage._private_bytes(path, response.MAX_BYTES) == raw for path, raw in originals),
            'Original batch response bytes changed during intake')
    return result, returned, originals


def _project(args, root, package_pin, index, index_pin, extras=()):
    paths = _index(index, index_pin, package_pin)
    material, root, files, limits, receipt = batchop._retained(args, root, package_pin, [*paths, *extras])
    result, returned, _ = _reconcile(material, index, index_pin, package_pin)
    batchop._verify(root, files, limits)
    return result, material, returned


def index_preview(args, root, package_pin, bindings, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private batch response index authoring required')
    value = specification(package_pin, bindings)
    pin = digest(value)
    result, _, _ = _project(args, root, package_pin, value, pin, [target] if target is not None else [])
    return value, {'response_index_bytes_sha256': pin, 'batch_intake_sha256': result[intake.PIN],
                   'packet_count': result['packet_count'], 'returned_packet_count': result['returned_packet_count'],
                   'missing_packet_count': result['missing_packet_count'], 'question_count': result['question_count'],
                   'original_gate_resolved': False, 'execution_authorized': False}


def index_retain(args, root, package_pin, bindings, target, expected, *, verify=False, confirmed=False):
    value, receipt = index_preview(args, root, package_pin, bindings, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['response_index_bytes_sha256'] == expected,
            'Original batch response index preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, INDEX_LIMIT)
    require(storage._private_bytes(Path(target), INDEX_LIMIT) == raw, 'Retained batch response index differs')
    return receipt


@replay.unchanged_sources
def _material(args, root, package_pin, index_path, index_pin, extras=()):
    raw, index = source._read_canonical(index_path, index_pin, INDEX_LIMIT)
    result = _project(args, root, package_pin, index, index_pin, [index_path, *extras])
    require(storage._private_bytes(Path(index_path), INDEX_LIMIT) == raw,
            'Original batch response index changed')
    return result


def preview(*args, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private batch response intake required')
    return _material(*args, extras=[target] if target is not None else [])[0]


def retain(*args, target, expected, verify=False, confirmed=False):
    result = preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, intake.PIN, target, expected, intake.MAX_BYTES, verify)


def _flags(p):
    batchop._flags(p)
    p.add_argument('--batch-spec', type=Path, required=True)
    p.add_argument('--batch-spec-sha256', required=True)
    p.add_argument('--batch-root', type=Path, required=True)
    p.add_argument('--batch-package-sha256', required=True)


def _args(a):
    return (batchop._args(a), a.batch_root, a.batch_package_sha256)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('index-preview', 'index-export', 'index-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        if name.startswith('index-'):
            p.add_argument('--response', nargs=3, action='append', default=[],
                           metavar=('PACKET_SHA256', 'RESPONSE_SHA256', 'PRIVATE_PATH'))
        else:
            p.add_argument('--response-index', type=Path, required=True)
            p.add_argument('--response-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        if a.operation.startswith('index-'):
            field = 'response_index_bytes_sha256'
            if a.operation == 'index-preview':
                _, result = index_preview(*args, a.response, confirmed=True)
            else:
                result = index_retain(*args, a.response, a.output, a.expected_sha256,
                                      verify=a.operation == 'index-verify', confirmed=True)
        else:
            field = intake.PIN
            args += (a.response_index, a.response_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private batch response intake refused; inspect exact retained packet and response sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
