"""Source-bound human review of untrusted incremental clarification claims.

All reason paths are explicitly selected local files. The declaration,
amendment, reason index and output paths participate in the original
source custody guard. No source path is derived from generated text.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_intake_operator as intakeop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

NOTE_SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-reason-index.v1'
CHANGE_SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-amendment.v1'
INDEX_LIMIT = 4 * 1024 * 1024
CHANGE_LIMIT = 4 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _context(args, intake_pin, extras=()):
    result = intakeop._material(*args, extras=extras)
    review._intake(result, intake_pin)
    return result


def _save_value(value, target, expected, limit, verify):
    require(matrix.pin(expected) and digest(value) == expected, 'Original authoring preview digest changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, limit)
    require(storage._private_bytes(Path(target), limit) == raw, 'Retained authored artifact differs')
    return value


def _path(raw):
    require(isinstance(raw, str) and 1 <= len(raw) <= 4096,
            'Explicit bounded private reason path required')
    path = Path(raw)
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
            'Canonical private reason source required')
    return path


def _index(value, expected, declaration_pin, needed):
    matrix.exact(value, ('format', 'declaration_bytes_sha256', 'reasons'))
    require(value['format'] == NOTE_SPEC and value['declaration_bytes_sha256'] == declaration_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= INDEX_LIMIT, 'Independent exact clarification reason index required')
    rows = value['reasons']
    require(isinstance(rows, list) and len(rows) == len(needed),
            'Complete exact private clarification reason population required')
    paths = {}
    for row in rows:
        matrix.exact(row, ('reason_bytes_sha256', 'path'))
        pin = row['reason_bytes_sha256']
        require(matrix.pin(pin) and pin in needed and pin not in paths, 'Invalid or repeated private reason binding')
        paths[pin] = _path(row['path'])
    require(list(paths) == sorted(needed), 'Reason index must retain exact sorted digest roster')
    operator._separate(list(paths.values()))
    return paths


def reason_index(declaration, declaration_pin, bindings):
    require(matrix.pin(declaration_pin) and digest(declaration) == declaration_pin,
            'Independent exact clarification declaration required')
    needed = review.reasons_required(declaration)
    rows = []
    for pin, path in bindings:
        require(matrix.pin(pin), 'Exact private reason digest required')
        rows.append({'reason_bytes_sha256': pin, 'path': str(_path(str(path)))})
    rows.sort(key=lambda row: row['reason_bytes_sha256'])
    value = {'format': NOTE_SPEC, 'declaration_bytes_sha256': declaration_pin, 'reasons': rows}
    _index(value, digest(value), declaration_pin, needed)
    return value


def _read_reasons(paths):
    reasons = {}
    total = 0
    for pin, path in paths.items():
        raw = storage._private_bytes(path, review.MAX_REASON_BYTES)
        require(sha256(raw).hexdigest() == pin, 'Original private clarification reason changed')
        total += len(raw)
        require(total <= review.MAX_TOTAL_REASON_BYTES, 'Combined private clarification reason budget exceeded')
        reasons[pin] = raw
    return reasons


def _declaration(args, intake_pin, declaration_path, declaration_pin, extras=()):
    raw, declared = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    result = _context(args, intake_pin, [declaration_path, *extras])
    review.validate_declaration(result, intake_pin, declared, declaration_pin)
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw,
            'Original retained clarification declaration changed')
    return result, declared


def template_preview(args, intake_pin, review_id, reviewer_label, day, *, target=None, extras=(), confirmed=False):
    require(confirmed is True, 'Explicit private human clarification review required')
    result = _context(args, intake_pin, [*extras, *([target] if target is not None else [])])
    value = review.template(result, intake_pin, review_id, reviewer_label, day)
    return value, {'declaration_bytes_sha256': digest(value), 'clarification_intake_sha256': intake_pin,
                   'claim_count': result['claim_count'], 'citation_count': result['citation_count'],
                   'original_gate_resolved': False, 'execution_authorized': False}


def template_retain(*args, target, expected, extras=(), verify=False, confirmed=False):
    value, receipt = template_preview(*args, target=target, extras=extras, confirmed=confirmed)
    _save_value(value, target, expected, review.MAX_BYTES, verify)
    return receipt


def worklist(args, intake_pin, declaration_path, declaration_pin, *, extras=(), confirmed=False):
    require(confirmed is True, 'Explicit private untrusted clarification worklist required')
    value, declared = _declaration(args, intake_pin, declaration_path, declaration_pin, extras)
    return review.worklist(value, intake_pin, declared, declaration_pin)


def change_specification(declaration_pin, changes):
    require(matrix.pin(declaration_pin), 'Exact previous declaration digest required')
    result = {'format': CHANGE_SPEC, 'previous_declaration_bytes_sha256': declaration_pin,
              'changes': changes}
    _changes(result, digest(result), declaration_pin)
    return result


def _changes(value, expected, declaration_pin):
    matrix.exact(value, ('format', 'previous_declaration_bytes_sha256', 'changes'))
    require(value['format'] == CHANGE_SPEC and value['previous_declaration_bytes_sha256'] == declaration_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= CHANGE_LIMIT, 'Independent exact clarification amendment required')
    rows = value['changes']
    require(isinstance(rows, list) and 1 <= len(rows) <= review.MAX_ITEMS * 3,
            'Bounded explicit clarification amendment population required')
    return rows


def amendment_preview(args, intake_pin, declaration_path, declaration_pin, change_path, change_pin,
                      bindings, *, target=None, extras=(), confirmed=False):
    require(confirmed is True, 'Explicit private human clarification amendment required')
    raw, base = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    change_raw, change_value = source._read_canonical(change_path, change_pin, CHANGE_LIMIT)
    changes = _changes(change_value, change_pin, declaration_pin)
    # Determine the complete expected reason roster without trusting any
    # state, source reference or proposal. The authoritative model below
    # validates the entire amended declaration before using the bytes.
    expected = review.reasons_required(base)
    expected.update(row['reason_bytes_sha256'] for row in changes)
    reason_paths = {}
    for pin, path in bindings:
        require(matrix.pin(pin) and pin in expected and pin not in reason_paths,
                'Exact distinct clarification reason binding required')
        reason_paths[pin] = _path(str(path))
    require(set(reason_paths) == expected, 'Complete exact amended clarification reasons required')
    protected = [declaration_path, change_path, *reason_paths.values(), *extras, *([target] if target is not None else [])]
    result = _context(args, intake_pin, protected)
    changed = review.apply_decisions(result, intake_pin, base, declaration_pin, changes)
    pin = digest(changed)
    # Canonical index construction also refuses role aliases.
    index = reason_index(changed, pin, bindings)
    paths = _index(index, digest(index), pin, review.reasons_required(changed))
    reasons = _read_reasons(paths)
    projected = review.project(result, intake_pin, changed, pin, reasons)
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw
            and storage._private_bytes(Path(change_path), CHANGE_LIMIT) == change_raw
            and _read_reasons(paths) == reasons, 'Original human clarification amendment sources changed')
    return changed, {'declaration_bytes_sha256': pin, 'previous_declaration_bytes_sha256': declaration_pin,
                     'clarification_review_sha256': projected[review.PIN],
                     'amended_claim_count': len(changes), 'claim_count': projected['claim_count'],
                     'citation_count': projected['citation_count'], 'original_gate_resolved': False,
                     'execution_authorized': False}


def amendment_retain(*args, target, expected, extras=(), verify=False, confirmed=False):
    value, receipt = amendment_preview(*args, target=target, extras=extras, confirmed=confirmed)
    _save_value(value, target, expected, review.MAX_BYTES, verify)
    return receipt


def reason_index_preview(args, intake_pin, declaration_path, declaration_pin, bindings, *,
                         target=None, extras=(), confirmed=False):
    require(confirmed is True, 'Explicit private clarification reason index required')
    raw, declared = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    value = reason_index(declared, declaration_pin, bindings)
    pin = digest(value)
    paths = _index(value, pin, declaration_pin, review.reasons_required(declared))
    protected = [declaration_path, *paths.values(), *extras, *([target] if target is not None else [])]
    result = _context(args, intake_pin, protected)
    reasons = _read_reasons(paths)
    projected = review.project(result, intake_pin, declared, declaration_pin, reasons)
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw
            and _read_reasons(paths) == reasons, 'Original clarification declaration or reasons changed')
    return value, {'reason_index_bytes_sha256': pin, 'clarification_review_sha256': projected[review.PIN],
                   'reason_count': projected['unique_reason_count'], 'claim_count': projected['claim_count'],
                   'citation_count': projected['citation_count'], 'original_gate_resolved': False,
                   'execution_authorized': False}


def reason_index_retain(*args, target, expected, extras=(), verify=False, confirmed=False):
    value, receipt = reason_index_preview(*args, target=target, extras=extras, confirmed=confirmed)
    _save_value(value, target, expected, INDEX_LIMIT, verify)
    return receipt


@replay.unchanged_sources
def _material(args, intake_pin, declaration_path, declaration_pin, index_path, index_pin, extras=()):
    raw, declared = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    index_raw, value = source._read_canonical(index_path, index_pin, INDEX_LIMIT)
    paths = _index(value, index_pin, declaration_pin, review.reasons_required(declared))
    result = _context(args, intake_pin, [declaration_path, index_path, *paths.values(), *extras])
    reasons = _read_reasons(paths)
    report = review.project(result, intake_pin, declared, declaration_pin, reasons)
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw
            and storage._private_bytes(Path(index_path), INDEX_LIMIT) == index_raw
            and _read_reasons(paths) == reasons, 'Original retained human clarification review source changed')
    return report, result, declared, reasons


def preview(*args, target=None, extras=(), confirmed=False):
    require(confirmed is True, 'Explicit private human clarification review required')
    return _material(*args, extras=[*extras, *([target] if target is not None else [])])[0]


def retain(*args, target, expected, extras=(), verify=False, confirmed=False):
    result = preview(*args, target=target, extras=extras, confirmed=confirmed)
    return source._saved(result, review.PIN, target, expected, review.MAX_BYTES, verify)


def _flags(p):
    intakeop._flags(p)
    p.add_argument('--clarification-intake-sha256', required=True)


def _args(a):
    return intakeop._args(a), a.clarification_intake_sha256


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('template-preview', 'template-export', 'template-verify', 'worklist',
             'amendment-preview', 'amendment-export', 'amendment-verify',
             'reason-index-preview', 'reason-index-export', 'reason-index-verify',
             'preview', 'export', 'verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        if name.startswith('template-'):
            p.add_argument('--review-id', required=True)
            p.add_argument('--reviewer-label', required=True)
            p.add_argument('--declared-review-date', required=True)
        else:
            p.add_argument('--clarification-declaration', type=Path, required=True)
            p.add_argument('--clarification-declaration-sha256', required=True)
        if name.startswith('amendment-'):
            p.add_argument('--amendment', type=Path, required=True)
            p.add_argument('--amendment-sha256', required=True)
        if name.startswith(('amendment-', 'reason-index-')):
            p.add_argument('--reason', nargs=2, action='append', default=[],
                           metavar=('REASON_SHA256', 'PRIVATE_PATH'))
        if name in ('preview', 'export', 'verify'):
            p.add_argument('--clarification-reason-index', type=Path, required=True)
            p.add_argument('--clarification-reason-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        if a.operation.startswith('template-'):
            field = 'declaration_bytes_sha256'
            args += (a.review_id, a.reviewer_label, a.declared_review_date)
            if a.operation == 'template-preview':
                _, result = template_preview(*args, confirmed=True)
            else:
                result = template_retain(*args, target=a.output, expected=a.expected_sha256,
                                         verify=a.operation == 'template-verify', confirmed=True)
        else:
            args += (a.clarification_declaration, a.clarification_declaration_sha256)
            if a.operation == 'worklist':
                require(a.show_private_json, 'Explicit private JSON disclosure required for untrusted worklist')
                result = worklist(*args, confirmed=True)
                field = 'declaration_bytes_sha256'
            elif a.operation.startswith('amendment-'):
                field = 'declaration_bytes_sha256'
                args += (a.amendment, a.amendment_sha256, a.reason)
                if a.operation == 'amendment-preview':
                    _, result = amendment_preview(*args, confirmed=True)
                else:
                    result = amendment_retain(*args, target=a.output, expected=a.expected_sha256,
                                              verify=a.operation == 'amendment-verify', confirmed=True)
            elif a.operation.startswith('reason-index-'):
                field = 'reason_index_bytes_sha256'
                args += (a.reason,)
                if a.operation == 'reason-index-preview':
                    _, result = reason_index_preview(*args, confirmed=True)
                else:
                    result = reason_index_retain(*args, target=a.output, expected=a.expected_sha256,
                                                 verify=a.operation == 'reason-index-verify', confirmed=True)
            else:
                field = review.PIN
                args += (a.clarification_reason_index, a.clarification_reason_index_sha256)
                if a.operation == 'preview':
                    result = preview(*args, confirmed=True)
                else:
                    result = retain(*args, target=a.output, expected=a.expected_sha256,
                                    verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private clarification review refused; inspect exact retained intake, declaration and reasons.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
