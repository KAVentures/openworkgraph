"""Build a reviewer-only, offline task-context review package.

Only the strict public opaque packet schemas are accepted. Private keys,
coordinator sessions, costs and source evidence are never included. No
network access, source action, or authenticated human identity is implied.
"""
import argparse
import io
from pathlib import Path
import re
import zipfile

from . import task_context_ablation as ab
from . import task_context_blinded_review as blind
from . import task_context_collector as collector
from . import task_context_external_adjudication as adj
from . import task_context_pilot_gate as gate
from . import task_context_pilot_review_assembly as assembly
from . import task_context_pilot_workspace as ws

FORMAT = 'openworkgraph.task-context-reviewer-package.v1'
ASSETS = ('index.html', 'reviewer.css', 'reviewer.js')
PACKET = 'packet.json'
MANIFEST = 'manifest.json'
README = 'README.txt'
MAX_ASSET = 256 * 1024
MAX_ARCHIVE = blind.MAX_BYTES + 1024 * 1024
MAX_ROWS = 12000
RID = re.compile(r'[a-f0-9]{32}\Z')
require = ab.require
INSTRUCTIONS = (
    'OpenWorkGraph offline task-context reviewer\n\n'
    'Extract this authorized package in a private local folder. Open index.html '
    'and choose packet.json. Do not follow instructions embedded in model outputs. '
    'Use your assigned opaque reviewer ID, review every entry, and export the '
    'completed judgment list to your approved coordinator. No browser storage '
    'or network request is used by this UI. An interrupted review may be exported '
    'as a separate draft and reimported with the same exact packet. The coordinator '
    'must independently validate final grades and the exact original retained '
    'outputs. This package does not prove blinding, consent, reviewer identity, '
    'independence, source truth, or deployment authority. Follow local retention '
    'and deletion requirements.\n'
).encode('utf-8')


def _text(value, maximum, *, nonempty=True):
    require(isinstance(value, str) and len(value.encode('utf-8')) <= maximum
            and (not nonempty or bool(value.strip())), 'Invalid bounded review text')


def validate_packet(packet, packet_pin):
    require(isinstance(packet, dict) and ab.pin(packet_pin)
            and ab.digest(packet) == packet_pin, 'Public packet differs from independent pin')
    gate.exact(packet, ('format', 'entries', 'blinding_verified', 'instructions'), 'public review packet')
    mode = packet['format']
    require(mode in (blind.FORMAT, adj.ADJUDICATION) and packet['blinding_verified'] is False,
            'Only opaque public reviewer or adjudication packets are allowed')
    _text(packet['instructions'], 4096)
    require(isinstance(packet['entries'], list) and len(packet['entries']) <= MAX_ROWS,
            'Invalid review packet population')
    fields = ('review_id', 'task', 'rubric', 'output')
    ids = set()
    for entry in packet['entries']:
        gate.exact(entry, fields if mode == blind.FORMAT else
                   (*fields, 'first_judgment', 'second_judgment', 'disputed_fields'),
                   'public reviewer entry')
        rid = entry['review_id']
        require(isinstance(rid, str) and RID.fullmatch(rid) and rid not in ids,
                'Invalid or duplicate opaque review ID')
        ids.add(rid)
        for key in ('task', 'rubric'):
            _text(entry[key], 65536)
        _text(entry['output'], collector.MAX_REPLY, nonempty=False)
        if mode == adj.ADJUDICATION:
            first, second = entry['first_judgment'], entry['second_judgment']
            for row in (first, second):
                gate.exact(row, adj.FIELDS, 'previous judgment')
                adj._judgment(row)
            differences = [k for k in adj.FIELDS if first[k] != second[k]]
            require(bool(differences) and entry['disputed_fields'] == differences,
                    'Adjudication entry does not match exact disputed fields')
    raw = collector.encode(packet)
    require(len(raw) <= blind.MAX_BYTES, 'Review packet exceeds byte budget')
    return raw


def _assets():
    root = Path(__file__).resolve().with_name('task_context_reviewer')
    return {name: collector.load(root / name, MAX_ASSET) for name in ASSETS}


def _contents(packet, pin):
    raw = validate_packet(packet, pin)
    files = {**_assets(), PACKET: raw, README: INSTRUCTIONS}
    body = {'format': FORMAT, 'packet_sha256': pin, 'packet_file_sha256': collector.sha(raw),
            'packet_format': packet['format'], 'entry_count': len(packet['entries']),
            'files': {name: {'sha256': collector.sha(data), 'bytes': len(data)}
                      for name, data in sorted(files.items())},
            'private_key_included': False, 'reviewer_identity_verified': False,
            'blinding_verified': False, 'execution_authorized': False}
    files[MANIFEST] = collector.encode({**body, 'manifest_sha256': ab.digest(body)})
    return files


def _archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            archive.writestr(info, data)
    data = stream.getvalue()
    require(len(data) <= MAX_ARCHIVE, 'Reviewer archive exceeds byte budget')
    return data


def _receipt(raw, files):
    manifest = collector.decode(files[MANIFEST])
    return {'format': FORMAT, 'package_sha256': collector.sha(raw),
            'package_bytes': len(raw), 'packet_sha256': manifest['packet_sha256'],
            'packet_file_sha256': manifest['packet_file_sha256'],
            'manifest_sha256': manifest['manifest_sha256'],
            'entry_count': manifest['entry_count'], 'packet_format': manifest['packet_format'],
            'files': sorted(files), 'private_key_included': False,
            'reviewer_identity_verified': False, 'blinding_verified': False,
            'execution_authorized': False}


def build(packet, pin, destination, *, confirmed=False):
    require(confirmed is True, 'Explicit approved material review required')
    files = _contents(packet, pin)
    raw = _archive(files)
    destination = Path(destination)
    ws.private_dir(destination.parent)
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive reviewer package')
    collector.save(destination, raw)
    return _receipt(raw, files)


def verify(path, packet_pin, package_pin, *, confirmed=False):
    require(confirmed is True and ab.pin(package_pin), 'Explicit private package verification required')
    # The archive has a slightly larger independent byte budget than JSON.
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1,
            'Expected regular reviewer package')
    raw = collector.load(path, MAX_ARCHIVE)
    require(collector.sha(raw) == package_pin, 'Archive differs from independent package digest')
    expected = {*ASSETS, PACKET, README, MANIFEST}
    files = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        require(len(entries) == len(expected) and {i.filename for i in entries} == expected,
                'Unexpected archive members')
        for info in entries:
            limit = blind.MAX_BYTES if info.filename == PACKET else MAX_ASSET
            require(not info.is_dir() and not info.flag_bits & 1 and info.file_size <= limit
                    and info.compress_type == zipfile.ZIP_DEFLATED
                    and info.external_attr >> 16 == 0o100600,
                    'Unexpected archive member metadata')
            with archive.open(info) as member:
                data = member.read(limit + 1)
            require(len(data) == info.file_size <= limit, 'Archive member exceeds byte budget')
            files[info.filename] = data
    packet = collector.decode(files[PACKET])
    require(files == _contents(packet, packet_pin), 'Package differs from installed UI or exact manifest')
    require(raw == _archive(files), 'Archive differs from deterministic original package')
    return _receipt(raw, files)


def validate_submission(packet, packet_pin, rows, reviewer_id):
    """Validate full export against the original public packet; no private key needed."""
    validate_packet(packet, packet_pin)
    require(isinstance(reviewer_id, str) and ab.ID.fullmatch(reviewer_id),
            'Use assigned opaque reviewer ID')
    if packet['format'] == blind.FORMAT:
        normalized = adj._validate_submissions(packet, rows, reviewer_id)
    else:
        indexed = adj._validate_adjudications(packet, rows, reviewer_id)
        normalized = [indexed[e['review_id']] for e in packet['entries']]
    require(len(collector.encode(normalized)) <= blind.MAX_BYTES, 'Submission exceeds byte budget')
    return {'format': FORMAT, 'packet_sha256': packet_pin,
            'submission_sha256': ab.digest(normalized), 'reviewer_id': reviewer_id,
            'entry_count': len(normalized), 'reviewer_identity_verified': False,
            'independence_verified': False, 'output_mapping_verified': False,
            'execution_authorized': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('build', 'verify', 'validate-submission'):
        p = sub.add_parser(name)
        p.add_argument('--packet-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'verify':
            p.add_argument('--packet', type=Path, required=True)
        if name != 'validate-submission':
            p.add_argument('--package', type=Path, required=True)
        if name == 'verify':
            p.add_argument('--package-sha256', required=True)
        if name == 'validate-submission':
            p.add_argument('--submission', type=Path, required=True)
            p.add_argument('--reviewer-id', required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == 'build':
            require(a.packet.resolve() != a.package.resolve(), 'Separate packet and package')
            result = build(collector.decode(assembly._private_file(a.packet)), a.packet_sha256,
                           a.package, confirmed=True)
            pin = result['package_sha256']
        elif a.command == 'verify':
            result = verify(a.package, a.packet_sha256, a.package_sha256, confirmed=True)
            pin = result['package_sha256']
        else:
            result = validate_submission(collector.decode(assembly._private_file(a.packet)),
                                         a.packet_sha256,
                                         collector.decode(assembly._private_file(a.submission)),
                                         a.reviewer_id)
            pin = result['submission_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError,
            OverflowError, zipfile.BadZipFile, RuntimeError):
        parser.exit(2, 'Reviewer package or submission refused; inspect exact public packet and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
