"""Reproduce the exact private follow-up inventory and optional human declarations."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

NOTE_SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-note-index.v1'
MAX_INDEX_BYTES = 4 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


@replay.unchanged_sources
def _sources(index_path, index_pin, extras=()):
    raw = batch._private_bytes(Path(index_path), historyop.MAX_INDEX_BYTES)
    index = inspector._json(raw, historyop.MAX_INDEX_BYTES)
    roots = historyop._index(index, index_pin)
    paths = [Path(index_path), *roots, *map(Path, extras)]
    operator._separate(paths)
    inputs = [historyop._load(root, row['package_sha256']) for root, row in zip(roots, index['snapshots'])]
    result = followup.project(inputs)
    require(batch._private_bytes(Path(index_path), historyop.MAX_INDEX_BYTES) == raw,
            'Original history index changed during follow-up')
    for root, row, original in zip(roots, index['snapshots'], inputs):
        require(historyop._load(root, row['package_sha256']) == original,
                'Original retained package changed during follow-up')
    return result, paths


def preview(index_path, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private local follow-up required')
    return _sources(index_path, index_pin)[0]


def _read_canonical(path, pin, maximum):
    raw = batch._private_bytes(Path(path), maximum)
    require(matrix.pin(pin) and sha256(raw).hexdigest() == pin, 'Exact canonical source byte digest required')
    return raw, inspector._json(raw, maximum)


def _note_index(value, expected, required):
    matrix.exact(value, ('format', 'notes'))
    require(value['format'] == NOTE_SPEC and digest(value) == expected, 'Exact note index required')
    rows = value['notes']
    require(isinstance(rows, list) and len(rows) == len(required), 'Complete note index required')
    found = {}
    for row in rows:
        matrix.exact(row, ('note_bytes_sha256', 'path'))
        pin = row['note_bytes_sha256']
        raw = row['path']
        require(pin in required and pin not in found and isinstance(raw, str)
                and 1 <= len(raw) <= 4096 and Path(raw).is_absolute(), 'Invalid note identity or path')
        found[pin] = Path(raw)
    require(set(found) == required, 'Exact submitted note population differs')
    return found


@replay.unchanged_sources
def _review(index_path, index_pin, followup_pin, declaration_path, declaration_pin,
            note_index_path, note_index_pin, inspection_date, target=None):
    raw_decl, declaration = _read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    raw_notes, notes = _read_canonical(note_index_path, note_index_pin, MAX_INDEX_BYTES)
    required = {row['note_bytes_sha256'] for row in declaration['rows'] if row['state'] in review.SUBMITTED}
    note_paths = _note_index(notes, note_index_pin, required)
    extras = [declaration_path, note_index_path, *note_paths.values()]
    if target is not None:
        extras.append(target)
    result, paths = _sources(index_path, index_pin, extras)
    require(result[followup.PIN] == followup_pin, 'Original follow-up preview changed')
    review.validate(result, followup_pin, declaration, declaration_pin)
    retained = {}
    total = 0
    for pin, path in note_paths.items():
        data = batch._private_bytes(path, review.MAX_NOTE_BYTES)
        require(sha256(data).hexdigest() == pin, 'Exact declared review note bytes differ')
        total += len(data)
        require(total <= review.MAX_TOTAL_NOTE_BYTES, 'Combined note byte budget exceeded')
        retained[pin] = len(data)
    outcome = review.project(result, followup_pin, declaration, declaration_pin, retained, inspection_date)
    # Reopen by exact digest; do not retain raw note content in the report.
    for pin, path in note_paths.items():
        data = batch._private_bytes(path, review.MAX_NOTE_BYTES)
        require(len(data) == retained[pin] and sha256(data).hexdigest() == pin,
                'Review note changed during local inspection')
    require(batch._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw_decl
            and batch._private_bytes(Path(note_index_path), MAX_INDEX_BYTES) == raw_notes,
            'Original review declaration changed during inspection')
    return outcome


def review_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private human review inspection required')
    return _review(*args)


def _saved(value, pin_field, target, expected, limit, verify):
    require(matrix.pin(expected) and value[pin_field] == expected, 'Original preview digest differs')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, limit)
    require(batch._private_bytes(Path(target), limit) == raw, 'Retained private artifact bytes differ')
    return value


def retain(index_path, index_pin, target, expected, *, verify=False, confirmed=False):
    require(confirmed is True, 'Explicit private follow-up export or verification required')
    result, _ = _sources(index_path, index_pin, [target])
    return _saved(result, followup.PIN, target, expected, followup.MAX_BYTES, verify)


def retain_review(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True, 'Explicit private review export or verification required')
    result = _review(*args, target=target)
    return _saved(result, review.PIN, target, expected, review.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify', 'template', 'review-preview', 'review-export', 'review-verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('review-') or name == 'template':
            p.add_argument('--followup-sha256', required=True)
        if name.startswith('review-'):
            p.add_argument('--declaration', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
            p.add_argument('--note-index', type=Path, required=True)
            p.add_argument('--note-index-sha256', required=True)
            p.add_argument('--inspection-date', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.index, a.index_sha256)
        if a.operation == 'template':
            result = preview(*args, confirmed=True)
            require(result[followup.PIN] == a.followup_sha256, 'Original follow-up preview differs')
            value = review.template(result, a.followup_sha256)
            require(a.show_private_json, 'Explicit private template output required')
            print(canonical(value).decode('ascii'))
            return 0
        if a.operation.startswith('review-'):
            args += (a.followup_sha256, a.declaration, a.declaration_sha256,
                     a.note_index, a.note_index_sha256, a.inspection_date)
            field = review.PIN
            if a.operation == 'review-preview':
                result = review_preview(*args, confirmed=True)
            else:
                result = retain_review(*args, target=a.output, expected=a.expected_sha256,
                                       verify=a.operation == 'review-verify', confirmed=True)
        else:
            field = followup.PIN
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, a.output, a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private pilot follow-up refused; inspect exact local sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
