"""Standalone reviewer return packages from exact local packet and note files."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_return as returned
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

REPORT = 'return-report.json'
NOTE_INDEX_SPEC = 'openworkgraph.delivery-advisory-customer-pilot-reviewer-note-index.v1'
MAX_INDEX_BYTES = 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def template_preview(packet_path, packet_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit local reviewer return authoring required')
    if target is not None:
        operator._separate([Path(packet_path), Path(target)])
    _, packet = exchangeop.read_packet(packet_path, packet_pin)
    value = returned.template(packet, packet_pin)
    return value, {'packet_sha256': packet_pin, 'declaration_bytes_sha256': digest(value),
                   'item_count': packet['item_count'], 'review_submitted': False}


def template_retain(packet_path, packet_pin, target, expected, *, verify=False, confirmed=False):
    value, receipt = template_preview(packet_path, packet_pin, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['declaration_bytes_sha256'] == expected,
            'Original reviewer return template changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, returned.MAX_BYTES)
    require(batch._private_bytes(Path(target), returned.MAX_BYTES) == raw,
            'Retained return template differs')
    return receipt


def _paths(index, index_pin, required):
    matrix.exact(index, ('format', 'notes'))
    require(index['format'] == NOTE_INDEX_SPEC and matrix.pin(index_pin) and digest(index) == index_pin,
            'Independent exact reviewer note index required')
    rows = index['notes']
    require(isinstance(rows, list) and len(rows) == len(required), 'Complete reviewer note roster required')
    paths = {}
    for row in rows:
        matrix.exact(row, ('note_bytes_sha256', 'path'))
        pin = row['note_bytes_sha256']
        raw = row['path']
        require(pin in required and pin not in paths and isinstance(raw, str)
                and 1 <= len(raw) <= 4096 and Path(raw).is_absolute(), 'Invalid reviewer note identity or path')
        paths[pin] = Path(raw)
    require(set(paths) == required, 'Exact submitted reviewer note population differs')
    return paths


def _notes(paths):
    result = {}
    total = 0
    for pin, path in paths.items():
        raw = batch._private_bytes(path, review.MAX_NOTE_BYTES)
        total += returned._note(raw, pin)
        require(total <= returned.MAX_NOTE_TOTAL, 'Return note byte budget exceeded')
        result[pin] = raw
    return result


def note_index_preview(packet_path, packet_pin, declaration_path, declaration_pin, notes,
                       *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit local reviewer note index authoring required')
    raw_packet, packet = exchangeop.read_packet(packet_path, packet_pin)
    raw_decl, declaration = source._read_canonical(declaration_path, declaration_pin, returned.MAX_BYTES)
    required = returned.validate_declaration(packet, packet_pin, declaration, declaration_pin)
    value = {'format': NOTE_INDEX_SPEC, 'notes': [
        {'note_bytes_sha256': pin, 'path': str(Path(path).absolute())} for pin, path in notes]}
    paths = _paths(value, digest(value), required)
    operator._separate([Path(packet_path), Path(declaration_path), *paths.values(),
                        *([Path(target)] if target is not None else [])])
    material = _notes(paths)
    require(_notes(paths) == material
            and batch._private_bytes(Path(packet_path), exchange.MAX_BYTES) == raw_packet
            and batch._private_bytes(Path(declaration_path), returned.MAX_BYTES) == raw_decl,
            'Original reviewer note index sources changed')
    return value, {'packet_sha256': packet_pin, 'declaration_sha256': declaration_pin,
                   'note_index_bytes_sha256': digest(value), 'note_count': len(material),
                   'note_bytes_total': sum(len(raw) for raw in material.values()), 'review_submitted': False}


def note_index_retain(*args, target, expected, verify=False, confirmed=False):
    value, receipt = note_index_preview(*args, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['note_index_bytes_sha256'] == expected,
            'Original reviewer note index preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, MAX_INDEX_BYTES)
    require(batch._private_bytes(Path(target), MAX_INDEX_BYTES) == raw, 'Retained reviewer note index differs')
    return receipt


@replay.unchanged_sources
def _material(packet_path, packet_pin, declaration_path, declaration_pin, note_index, note_index_pin, target=None):
    raw_packet, packet = exchangeop.read_packet(packet_path, packet_pin)
    raw_decl, declaration = source._read_canonical(declaration_path, declaration_pin, returned.MAX_BYTES)
    raw_index, index = source._read_canonical(note_index, note_index_pin, MAX_INDEX_BYTES)
    required = returned.validate_declaration(packet, packet_pin, declaration, declaration_pin)
    paths = _paths(index, note_index_pin, required)
    operator._separate([Path(packet_path), Path(declaration_path), Path(note_index), *paths.values(),
                        *([Path(target)] if target is not None else [])])
    notes = _notes(paths)
    result = returned.project(packet, packet_pin, declaration, declaration_pin, notes)
    require(_notes(paths) == notes
            and batch._private_bytes(Path(packet_path), exchange.MAX_BYTES) == raw_packet
            and batch._private_bytes(Path(declaration_path), returned.MAX_BYTES) == raw_decl
            and batch._private_bytes(Path(note_index), MAX_INDEX_BYTES) == raw_index,
            'Original reviewer return sources changed')
    files = {REPORT: canonical(result)}
    for row in result['rows']:
        if row['note_filename'] is not None:
            files[row['note_filename']] = notes[row['note_bytes_sha256']]
    return packet, result, files


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private reviewer return preview required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private return preview required')
    root = clientop._root(Path(target), verify=verify)
    packet, result, files = _material(*args, target=root)
    require(result[returned.PIN] == expected, 'Original reviewer return preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, returned.MAX_BYTES if name == REPORT else review.MAX_NOTE_BYTES)
    material = read_package(root, packet, packet[exchange.PIN], expected)
    require(material[0] == result, 'Retained reviewer return report differs')
    return result


def read_package(root, packet, packet_pin, expected):
    root = clientop._root(Path(root), verify=True)
    raw = batch._private_bytes(root / REPORT, returned.MAX_BYTES)
    report = inspector._json(raw, returned.MAX_BYTES)
    require(report.get(returned.PIN) == expected and matrix.pin(expected),
            'Independent exact reviewer return package required')
    # Never use an untrusted filename from the report to open a file.
    # Derive it only from an exact original packet item identity.
    exchange.validate_packet(packet, packet_pin)
    require(isinstance(report['rows'], list) and
            [row['review_item_id'] for row in report['rows']] == [row['review_item_id'] for row in packet['items']],
            'Return packet item population differs')
    notes, paths = {}, {}
    total = 0
    for row in report['rows']:
        if row['state'] == 'pending':
            require(row['note_filename'] is None, 'Pending return cannot retain a note filename')
            continue
        name = returned.note_filename(row['review_item_id'])
        require(row['note_filename'] == name and matrix.pin(row['note_bytes_sha256'])
                and row['note_bytes_sha256'] not in notes, 'Unexpected or duplicate return note identity')
        path = root / name
        data = batch._private_bytes(path, review.MAX_NOTE_BYTES)
        pin = row['note_bytes_sha256']
        total += returned._note(data, pin)
        require(total <= returned.MAX_NOTE_TOTAL, 'Return note byte budget exceeded')
        notes[pin], paths[pin] = data, path
    names = (REPORT, *[path.name for path in paths.values()])
    clientop.ws.exact_names(root, names)
    returned.validate_report(packet, packet_pin, report, expected, notes)
    require(batch._private_bytes(root / REPORT, returned.MAX_BYTES) == raw and _notes(paths) == notes,
            'Retained reviewer return changed during inspection')
    clientop.ws.exact_names(root, names)
    return report, expected, notes, paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('template-preview', 'template-export', 'template-verify',
             'note-index-preview', 'note-index-export', 'note-index-verify',
             'preview', 'export', 'verify', 'inspect')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--packet', type=Path, required=True)
        p.add_argument('--packet-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name == 'inspect':
            p.add_argument('--return-root', type=Path, required=True)
            p.add_argument('--return-sha256', required=True)
            continue
        if not name.startswith('template-'):
            p.add_argument('--declaration', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
        if name.startswith('note-index-'):
            p.add_argument('--note', nargs=2, action='append', default=[], metavar=('BYTES_SHA256', 'PATH'))
        elif not name.startswith('template-'):
            p.add_argument('--note-index', type=Path, required=True)
            p.add_argument('--note-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.packet, a.packet_sha256)
        if a.operation == 'inspect':
            _, packet = exchangeop.read_packet(*args)
            operator._separate([a.packet, a.return_root])
            result = read_package(a.return_root, packet, a.packet_sha256, a.return_sha256)[0]
            field = returned.PIN
        elif a.operation.startswith('template-'):
            field = 'declaration_bytes_sha256'
            if a.operation == 'template-preview':
                _, result = template_preview(*args, confirmed=True)
            else:
                result = template_retain(*args, a.output, a.expected_sha256,
                                         verify=a.operation == 'template-verify', confirmed=True)
        elif a.operation.startswith('note-index-'):
            field = 'note_index_bytes_sha256'
            args += (a.declaration, a.declaration_sha256, a.note)
            if a.operation == 'note-index-preview':
                _, result = note_index_preview(*args, confirmed=True)
            else:
                result = note_index_retain(*args, target=a.output, expected=a.expected_sha256,
                                           verify=a.operation == 'note-index-verify', confirmed=True)
        else:
            field = returned.PIN
            args += (a.declaration, a.declaration_sha256, a.note_index, a.note_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private reviewer return refused; inspect exact local packet and note sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
