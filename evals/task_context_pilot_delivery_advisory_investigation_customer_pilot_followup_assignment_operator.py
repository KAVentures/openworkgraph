"""Author and export an explicit private candidate assignment amendment."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_view_operator as views
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_assignment as assignment
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-assignment-package.v1'
PIN = 'advisory_customer_pilot_followup_assignment_package_sha256'
DECLARATION = 'candidate-declaration.json'
NOTES = 'candidate-note-index.json'
REVIEW = 'candidate-review.json'
REPORT = 'assignment-report.json'
RECEIPT = 'assignment-receipt.json'
LIMITS = {DECLARATION: review.MAX_BYTES, NOTES: source.MAX_INDEX_BYTES, REVIEW: review.MAX_BYTES,
          REPORT: assignment.MAX_BYTES, RECEIPT: 32 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def inventory(index_path, index_pin, expected, review_args=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private assignment inventory required')
    value, base, pin = views._material(index_path, index_pin, expected, review_args, [])
    rows = assignment.row_inventory(value, expected, base, pin)
    return {'followup_sha256': expected, 'base_review_sha256': pin, 'item_count': len(rows),
            'rows': rows, 'access_authorized': False, 'execution_authorized': False}


def patch_preview(index_path, index_pin, expected, review_args, amendment_id, date, changes,
                  *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private assignment amendment authoring required')
    value, base, pin = views._material(index_path, index_pin, expected, review_args,
                                      [target] if target is not None else [])
    patch = assignment.specification(value, expected, base, pin, amendment_id, date, changes)
    patch_pin = digest(patch)
    result, candidate, reviewed = assignment.project(value, expected, base, pin, patch, patch_pin)
    return patch, {'amendment_bytes_sha256': patch_pin, 'assignment_sha256': result[assignment.PIN],
                   'candidate_review_sha256': reviewed[review.PIN], 'changed_item_count': result['changed_item_count'],
                   'candidate_adopted': False}


def patch_retain(*args, target, expected, verify=False, confirmed=False):
    patch, receipt = patch_preview(*args, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['amendment_bytes_sha256'] == expected,
            'Original assignment amendment preview changed')
    raw = canonical(patch)
    if not verify:
        operator._save(Path(target), raw, assignment.MAX_BYTES)
    require(batch._private_bytes(Path(target), assignment.MAX_BYTES) == raw,
            'Retained assignment amendment differs')
    return receipt


@replay.unchanged_sources
def _material(index_path, index_pin, expected, review_args, patch_path, patch_pin, target=None):
    raw, patch = source._read_canonical(patch_path, patch_pin, assignment.MAX_BYTES)
    extras = [patch_path] + ([target] if target is not None else [])
    value, base, pin = views._material(index_path, index_pin, expected, review_args, extras)
    result, declaration, reviewed = assignment.project(value, expected, base, pin, patch, patch_pin)
    if base is None:
        note_index = {'format': source.NOTE_SPEC, 'notes': []}
    else:
        _, note_index = source._read_canonical(review_args[2], review_args[3], source.MAX_INDEX_BYTES)
        required = {row['declaration']['note_bytes_sha256'] for row in reviewed['items']
                    if row['declaration']['state'] in review.SUBMITTED}
        paths = source._note_index(note_index, review_args[3], required)
        sizes = {row['declaration']['note_bytes_sha256']: row['retained_note_byte_count']
                 for row in reviewed['items'] if row['declaration']['state'] in review.SUBMITTED}
        for note_pin, path in paths.items():
            raw_note = batch._private_bytes(path, review.MAX_NOTE_BYTES)
            require(len(raw_note) == sizes[note_pin] and sha256(raw_note).hexdigest() == note_pin,
                    'Original retained note bytes changed')
    require(batch._private_bytes(Path(patch_path), assignment.MAX_BYTES) == raw
            and views._material(index_path, index_pin, expected, review_args, extras) == (value, base, pin),
            'Original assignment amendment sources changed')
    files = {DECLARATION: canonical(declaration), NOTES: canonical(note_index),
             REVIEW: canonical(reviewed), REPORT: canonical(result)}
    receipt = {'format': FORMAT, 'followup_sha256': expected, 'base_review_sha256': pin,
               'amendment_bytes_sha256': patch_pin, 'assignment_sha256': result[assignment.PIN],
               'candidate_declaration_bytes_sha256': digest(declaration),
               'candidate_note_index_bytes_sha256': digest(note_index),
               'candidate_review_sha256': reviewed[review.PIN],
               'declared_inspection_date': reviewed['declared_inspection_date'],
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest()}
                         for name, data in files.items()],
               'candidate_adopted': False, 'original_sources_modified': False, 'note_bytes_copied': False,
               'access_authorized': False, 'original_gate_resolved': False,
               'deployment_approved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()),
            'Candidate assignment package exceeds byte budget')
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private assignment preview required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private assignment preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(*args, target=root)
    require(receipt[PIN] == expected, 'Original candidate assignment preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, data in files.items():
            operator._save(root / name, data, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained assignment package differs from exact reproduction')
    return receipt


def _optional_review(a):
    rows = (a.declaration, a.declaration_sha256, a.note_index, a.note_index_sha256,
            a.inspection_date, a.review_sha256)
    require(all(item is None for item in rows) or all(item is not None for item in rows),
            'Complete optional original review source required')
    return rows if rows[0] is not None else None


def _parse_changes(a):
    rows = []
    for action, name in (('assign', 'assign'), ('reassign', 'reassign'),
                         ('change_due_date', 'change_due_date'), ('unassign', 'unassign')):
        for row in getattr(a, name):
            ident, previous = row[:2]
            if action in ('assign', 'reassign'):
                rows.append(assignment.change(ident, previous, action, *row[2:]))
            elif action == 'change_due_date':
                rows.append(assignment.change(ident, previous, action, due_date=row[2]))
            else:
                rows.append(assignment.change(ident, previous, action))
    # CLI actions are grouped by flag name. Canonicalize by the original
    # inventory order rather than the arbitrary order of flag families.
    original = inventory(a.index, a.index_sha256, a.followup_sha256, _optional_review(a), confirmed=True)
    order = {row['item_id']: i for i, row in enumerate(original['rows'])}
    require(all(row['item_id'] in order for row in rows), 'Assignment change names unknown item')
    return sorted(rows, key=lambda row: order[row['item_id']])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('inventory', 'patch-preview', 'patch-export', 'patch-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--followup-sha256', required=True)
        p.add_argument('--declaration', type=Path)
        p.add_argument('--declaration-sha256')
        p.add_argument('--note-index', type=Path)
        p.add_argument('--note-index-sha256')
        p.add_argument('--inspection-date')
        p.add_argument('--review-sha256')
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('patch-'):
            p.add_argument('--amendment-id', required=True)
            p.add_argument('--amendment-date', required=True)
            p.add_argument('--assign', nargs=5, action='append', default=[])
            p.add_argument('--reassign', nargs=5, action='append', default=[])
            p.add_argument('--change-due-date', nargs=3, action='append', default=[])
            p.add_argument('--unassign', nargs=2, action='append', default=[])
        elif name != 'inventory':
            p.add_argument('--amendment', type=Path, required=True)
            p.add_argument('--amendment-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.index, a.index_sha256, a.followup_sha256, _optional_review(a))
        if a.operation == 'inventory':
            result = inventory(*args, confirmed=True)
            print(canonical(result).decode('ascii') if a.show_private_json else digest(result))
            return 0
        if a.operation.startswith('patch-'):
            args += (a.amendment_id, a.amendment_date, _parse_changes(a))
            field = 'amendment_bytes_sha256'
            if a.operation == 'patch-preview':
                _, result = patch_preview(*args, confirmed=True)
            else:
                result = patch_retain(*args, target=a.output, expected=a.expected_sha256,
                                      verify=a.operation == 'patch-verify', confirmed=True)
        else:
            field = PIN
            args += (a.amendment, a.amendment_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private assignment amendment refused; inspect exact original declarations.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
