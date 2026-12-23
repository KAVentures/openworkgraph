"""Coordinator-side return reconciliation; export an unadopted candidate review.

The candidate note index refers to original local files, not copied notes.
Existing review declarations and original pilot packages are never modified.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_return_operator as returnop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-return-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-intake-package.v1'
PIN = 'advisory_customer_pilot_followup_intake_package_sha256'
INDEX_LIMIT = 256 * 1024
DECLARATION = 'candidate-declaration.json'
NOTES = 'candidate-note-index.json'
REVIEW = 'candidate-review.json'
REPORT = 'intake-report.json'
RECEIPT = 'intake-receipt.json'
LIMITS = {DECLARATION: review.MAX_BYTES, NOTES: source.MAX_INDEX_BYTES, REVIEW: review.MAX_BYTES,
          REPORT: intake.MAX_BYTES, RECEIPT: 32 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _index(value, expected, selection_pin):
    matrix.exact(value, ('format', 'selection_sha256', 'returns'))
    require(value['format'] == SPEC and value['selection_sha256'] == selection_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= INDEX_LIMIT, 'Independent exact return index required')
    rows = value['returns']
    require(isinstance(rows, list) and len(rows) <= exchange.MAX_PACKETS,
            'Invalid return package population')
    paths = {}
    result_pins = set()
    for row in rows:
        matrix.exact(row, ('packet_sha256', 'return_sha256', 'return_root'))
        pin = row['packet_sha256']
        raw = row['return_root']
        require(matrix.pin(pin) and pin not in paths and matrix.pin(row['return_sha256'])
                and row['return_sha256'] not in result_pins and isinstance(raw, str)
                and 1 <= len(raw) <= 4096 and Path(raw).is_absolute(), 'Invalid retained return binding')
        paths[pin] = clientop._root(Path(raw), verify=True)
        result_pins.add(row['return_sha256'])
    operator._separate(list(paths.values()))
    return paths


def specification(selection_pin, bindings):
    require(matrix.pin(selection_pin), 'Exact selection digest required')
    value = {'format': SPEC, 'selection_sha256': selection_pin, 'returns': [
        {'packet_sha256': packet, 'return_sha256': pin, 'return_root': str(Path(root).absolute())}
        for packet, pin, root in bindings]}
    _index(value, digest(value), selection_pin)
    return value


def _base_notes(review_args, base):
    declaration, declaration_pin, note_index, note_index_pin, day, review_pin = review_args
    raw, index = source._read_canonical(note_index, note_index_pin, source.MAX_INDEX_BYTES)
    required = {row['declaration']['note_bytes_sha256'] for row in base['items']
                if row['declaration']['state'] in review.SUBMITTED}
    paths = source._note_index(index, note_index_pin, required)
    return paths


def _load_packets(plan, index, roots):
    roster = {packet[exchange.PIN]: packet for packet in plan['packets']}
    require(set(roots) <= set(roster), 'Return index contains an unselected reviewer packet')
    bindings = {row['packet_sha256']: row for row in index['returns']}
    records, paths = {}, {}
    for pin, packet in roster.items():
        if pin not in roots:
            continue
        report, expected, notes, note_paths = returnop.read_package(
            roots[pin], packet, pin, bindings[pin]['return_sha256'])
        records[pin] = (report, expected, notes)
        require(not set(paths) & set(note_paths), 'Returned notes reuse an exact digest')
        paths.update(note_paths)
    return records, paths


@replay.unchanged_sources
def _material(index_path, index_pin, expected, review_args, selection_path, selection_pin,
              return_index, return_index_pin, inspection_date, target=None):
    raw, index = source._read_canonical(return_index, return_index_pin, INDEX_LIMIT)
    roots = _index(index, return_index_pin, selection_pin)
    extras = [return_index, *roots.values(), *([target] if target is not None else [])]
    value, base, selection, plan = exchangeop._material(
        index_path, index_pin, expected, review_args, selection_path, selection_pin, extras)
    records, note_paths = _load_packets(plan, index, roots)
    base_paths = _base_notes(review_args, base)
    require(not set(base_paths) & set(note_paths), 'Returned note duplicates original retained note')
    report, declaration, candidate, new_notes = intake.project(
        value, expected, base, review_args[-1], selection, selection_pin, records, inspection_date)
    require(set(new_notes) == set(note_paths), 'Candidate returned note roster differs')
    combined = {**base_paths, **note_paths}
    index_value = {'format': source.NOTE_SPEC, 'notes': [
        {'note_bytes_sha256': pin, 'path': str(combined[pin])} for pin in sorted(combined)]}
    # Recheck original note sizes/digests and returned file bytes. The
    # candidate index deliberately preserves original paths without copying.
    sizes = {row['declaration']['note_bytes_sha256']: row['retained_note_byte_count']
             for row in candidate['items'] if row['declaration']['state'] in review.SUBMITTED}
    require(set(sizes) == set(combined), 'Candidate note roster differs')
    for pin, path in combined.items():
        data = batch._private_bytes(path, review.MAX_NOTE_BYTES)
        require(len(data) == sizes[pin] and sha256(data).hexdigest() == pin,
                'Candidate source note changed')
    require(batch._private_bytes(Path(return_index), INDEX_LIMIT) == raw
            and _load_packets(plan, index, roots) == (records, note_paths),
            'Original retained reviewer returns changed')
    require(exchangeop._material(index_path, index_pin, expected, review_args,
                                selection_path, selection_pin, extras) == (value, base, selection, plan),
            'Original coordinator sources changed during intake')
    files = {DECLARATION: canonical(declaration), NOTES: canonical(index_value),
             REVIEW: canonical(candidate), REPORT: canonical(report)}
    receipt = {'format': FORMAT, 'followup_sha256': expected, 'base_review_sha256': review_args[-1],
               'selection_sha256': selection_pin, 'return_index_bytes_sha256': return_index_pin,
               'intake_sha256': report[intake.PIN], 'candidate_review_sha256': candidate[review.PIN],
               'candidate_declaration_bytes_sha256': digest(declaration),
               'candidate_note_index_bytes_sha256': digest(index_value),
               'declared_inspection_date': inspection_date,
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest()}
                         for name, data in files.items()],
               'candidate_adopted': False, 'original_sources_modified': False, 'note_bytes_copied': False,
               'original_gate_resolved': False, 'deployment_approved': False,
               'execution_authorized': False, 'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()), 'Candidate intake exceeds byte budget')
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private intake preview required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private candidate intake preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(*args, target=root)
    require(receipt[PIN] == expected, 'Original candidate intake preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, data in files.items():
            operator._save(root / name, data, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained candidate intake differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def index_preview(index_path, index_pin, expected, review_args, selection_path, selection_pin,
                  bindings, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private return index authoring required')
    value = specification(selection_pin, bindings)
    pin = digest(value)
    roots = _index(value, pin, selection_pin)
    extras = [*roots.values(), *([target] if target is not None else [])]
    _, _, _, plan = exchangeop._material(index_path, index_pin, expected, review_args,
                                         selection_path, selection_pin, extras)
    records, paths = _load_packets(plan, value, roots)
    require(_load_packets(plan, value, roots) == (records, paths), 'Retained returns changed during index authoring')
    return value, {'return_index_bytes_sha256': pin, 'selection_sha256': selection_pin,
                   'retained_return_count': len(records), 'candidate_adopted': False}


def index_retain(*args, target, expected, verify=False, confirmed=False):
    value, receipt = index_preview(*args, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['return_index_bytes_sha256'] == expected,
            'Original return index preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, INDEX_LIMIT)
    require(batch._private_bytes(Path(target), INDEX_LIMIT) == raw, 'Retained return index differs')
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('index-preview', 'index-export', 'index-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        exchangeop.review_flags(p)
        exchangeop.selection_flags(p)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('index-'):
            p.add_argument('--return', dest='returns', nargs=3, action='append', default=[],
                            metavar=('PACKET_SHA256', 'RETURN_SHA256', 'ROOT'))
        else:
            p.add_argument('--return-index', type=Path, required=True)
            p.add_argument('--return-index-sha256', required=True)
            p.add_argument('--candidate-inspection-date', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (*exchangeop.review_args(a), a.selection, a.selection_sha256)
        if a.operation.startswith('index-'):
            field = 'return_index_bytes_sha256'
            args += (a.returns,)
            if a.operation == 'index-preview':
                _, result = index_preview(*args, confirmed=True)
            else:
                result = index_retain(*args, target=a.output, expected=a.expected_sha256,
                                      verify=a.operation == 'index-verify', confirmed=True)
        else:
            field = PIN
            args += (a.return_index, a.return_index_sha256, a.candidate_inspection_date)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private candidate intake refused; inspect exact original returns and coordinator sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
