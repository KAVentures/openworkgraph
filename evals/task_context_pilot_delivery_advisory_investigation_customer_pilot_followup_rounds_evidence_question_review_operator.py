"""Source-reproduced private human question review and guarded amendment authoring.

The worklist contains untrusted proposal text. Review declarations store only
explicit human dispositions and reason digests. Neither text nor a decision
confers permissions. Reason indexes are private absolute source paths.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_intake_operator as intakeop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_validate as validator
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

NOTE_SPEC = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-question-reason-index.v1'
INDEX_LIMIT = 4 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _context_full(args, intake_pin, extras=()):
    result, material, returned = intakeop._material(*args, extras=extras)
    original, report, value, spec, plan, packets = material
    validator.validate(result, intake_pin, plan=plan, spec=spec, queue_value=value)
    return result, material


def _context(args, intake_pin, extras=()):
    return _context_full(args, intake_pin, extras)[0]


def _save_value(value, target, expected, limit, verify):
    require(matrix.pin(expected) and digest(value) == expected, 'Original authoring preview digest changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, limit)
    require(storage._private_bytes(Path(target), limit) == raw, 'Retained authored declaration differs')
    return value


def template_preview(args, intake_pin, review_id, reviewer_label, date, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private human question review required')
    result = _context(args, intake_pin, [target] if target is not None else [])
    value = review.template(result, intake_pin, review_id, reviewer_label, date)
    return value, {'declaration_bytes_sha256': digest(value), 'question_count': result['question_count'],
                   'frozen_inventory_count': result['frozen_inventory_count'],
                   'original_gate_resolved': False, 'execution_authorized': False}


def template_retain(args, intake_pin, review_id, reviewer_label, date, target, expected, *, verify=False, confirmed=False):
    value, receipt = template_preview(args, intake_pin, review_id, reviewer_label, date,
                                      target=target, confirmed=confirmed)
    _save_value(value, target, expected, review.MAX_BYTES, verify)
    return receipt


def _declaration(args, intake_pin, declaration_path, declaration_pin, extras=()):
    raw, declared = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    result = _context(args, intake_pin, [declaration_path, *extras])
    review._validate_declaration(result, intake_pin, declared, declaration_pin)
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw,
            'Original retained human declaration changed')
    return result, declared


def worklist(args, intake_pin, declaration_path, declaration_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private untrusted question worklist inspection required')
    value, declared = _declaration(args, intake_pin, declaration_path, declaration_pin)
    return review.worklist(value, intake_pin, declared, declaration_pin)


def _paths(index, index_pin, declaration_pin, needed):
    matrix.exact(index, ('format', 'declaration_bytes_sha256', 'reasons'))
    require(index['format'] == NOTE_SPEC and index['declaration_bytes_sha256'] == declaration_pin
            and matrix.pin(index_pin) and digest(index) == index_pin
            and len(canonical(index)) <= INDEX_LIMIT, 'Independent exact private reason index required')
    rows = index['reasons']
    require(isinstance(rows, list) and len(rows) == len(needed), 'Complete exact private reason population required')
    paths = {}
    for row in rows:
        matrix.exact(row, ('reason_bytes_sha256', 'path'))
        pin = row['reason_bytes_sha256']
        raw = row['path']
        require(pin in needed and pin not in paths and isinstance(raw, str) and 1 <= len(raw) <= 4096,
                'Invalid or repeated private reason binding')
        path = Path(raw)
        require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
                'Canonical private reason source required')
        paths[pin] = path
    require(list(paths) == sorted(needed), 'Private reason index must retain exact sorted digest roster')
    operator._separate(list(paths.values()))
    return paths


def reason_index(declaration, declaration_pin, bindings):
    require(matrix.pin(declaration_pin) and digest(declaration) == declaration_pin,
            'Independent exact human declaration digest required')
    needed = {row['reason_bytes_sha256'] for row in declaration['questions'] if row['state'] != review.STATES[0]}
    rows = []
    for pin, path in bindings:
        require(matrix.pin(pin), 'Exact reason byte digest required')
        path = Path(path)
        require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
                'Canonical private reason source required')
        rows.append({'reason_bytes_sha256': pin, 'path': str(path)})
    rows.sort(key=lambda row: row['reason_bytes_sha256'])
    value = {'format': NOTE_SPEC, 'declaration_bytes_sha256': declaration_pin, 'reasons': rows}
    _paths(value, digest(value), declaration_pin, needed)
    return value


def _read_reasons(paths):
    reasons = {}
    total = 0
    for pin, path in paths.items():
        raw = storage._private_bytes(path, review.MAX_REASON_BYTES)
        require(sha256(raw).hexdigest() == pin, 'Original private reason bytes changed')
        total += len(raw)
        require(total <= review.MAX_TOTAL_REASON_BYTES, 'Private review reasons exceed total byte budget')
        reasons[pin] = raw
    return reasons


def reason_index_preview(args, intake_pin, declaration_path, declaration_pin, bindings, *,
                         target=None, confirmed=False):
    require(confirmed is True, 'Explicit private reason index authoring required')
    raw, declared = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    value = reason_index(declared, declaration_pin, bindings)
    pin = digest(value)
    needed = {row['reason_bytes_sha256'] for row in declared['questions'] if row['state'] != review.STATES[0]}
    paths = _paths(value, pin, declaration_pin, needed)
    extras = [declaration_path, *paths.values(), *([target] if target is not None else [])]
    result = _context(args, intake_pin, extras)
    reasons = _read_reasons(paths)
    projected = review.project(result, intake_pin, declared, declaration_pin, reasons)
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw
            and _read_reasons(paths) == reasons, 'Original private human declaration or reasons changed')
    return value, {'reason_index_bytes_sha256': pin, 'review_sha256': projected[review.PIN],
                   'reason_count': projected['unique_reason_count'],
                   'question_count': projected['question_count'],
                   'original_gate_resolved': False, 'execution_authorized': False}


def reason_index_retain(args, intake_pin, declaration_path, declaration_pin, bindings, target, expected, *,
                        verify=False, confirmed=False):
    value, receipt = reason_index_preview(args, intake_pin, declaration_path, declaration_pin,
                                          bindings, target=target, confirmed=confirmed)
    _save_value(value, target, expected, INDEX_LIMIT, verify)
    return receipt


def amendment_preview(args, intake_pin, declaration_path, declaration_pin, changes, bindings, *,
                      target=None, confirmed=False):
    require(confirmed is True, 'Explicit human question disposition amendment required')
    before, base = _declaration(args, intake_pin, declaration_path, declaration_pin,
                                [target] if target is not None else [])
    changed = review.apply_decisions(before, intake_pin, base, declaration_pin, changes)
    pin = digest(changed)
    index = reason_index(changed, pin, bindings)
    needed = {row['reason_bytes_sha256'] for row in changed['questions'] if row['state'] != review.STATES[0]}
    paths = _paths(index, digest(index), pin, needed)
    extras = [declaration_path, *paths.values(), *([target] if target is not None else [])]
    # Reproduce all original input bindings with all private reason paths in
    # the disjoint population, not just against the declaration file.
    result = _context(args, intake_pin, extras)
    require(result == before, 'Original retained intake changed during amendment')
    reasons = _read_reasons(paths)
    reviewed = review.project(result, intake_pin, changed, pin, reasons)
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == canonical(base)
            and _read_reasons(paths) == reasons, 'Original human declaration or reasons changed during amendment')
    return changed, {'declaration_bytes_sha256': pin, 'previous_declaration_bytes_sha256': declaration_pin,
                     'review_sha256': reviewed[review.PIN], 'amended_question_count': len(changes),
                     'question_count': reviewed['question_count'], 'original_gate_resolved': False,
                     'execution_authorized': False}


def amendment_retain(args, intake_pin, declaration_path, declaration_pin, changes, bindings, target, expected, *,
                     verify=False, confirmed=False):
    value, receipt = amendment_preview(args, intake_pin, declaration_path, declaration_pin, changes,
                                       bindings, target=target, confirmed=confirmed)
    _save_value(value, target, expected, review.MAX_BYTES, verify)
    return receipt


@replay.unchanged_sources
def _material(args, intake_pin, declaration_path, declaration_pin, index_path, index_pin, extras=(), *, include_batch=False):
    raw, declared = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    index_raw, index = source._read_canonical(index_path, index_pin, INDEX_LIMIT)
    needed = {row['reason_bytes_sha256'] for row in declared['questions'] if row['state'] != review.STATES[0]}
    paths = _paths(index, index_pin, declaration_pin, needed)
    protected = [declaration_path, index_path, *paths.values(), *extras]
    if include_batch:
        result, batch_material = _context_full(args, intake_pin, protected)
    else:
        result = _context(args, intake_pin, protected)
    reasons = _read_reasons(paths)
    report = review.project(result, intake_pin, declared, declaration_pin, reasons)
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw
            and storage._private_bytes(Path(index_path), INDEX_LIMIT) == index_raw
            and _read_reasons(paths) == reasons, 'Original retained human review source changed')
    retained = report, result, declared, reasons
    return (retained, batch_material) if include_batch else retained


def preview(*args, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private human question review preview required')
    return _material(*args, extras=[target] if target is not None else [])[0]


def retain(*args, target, expected, verify=False, confirmed=False):
    report = preview(*args, target=target, confirmed=confirmed)
    return source._saved(report, review.PIN, target, expected, review.MAX_BYTES, verify)


def _flags(p):
    intakeop._flags(p)
    p.add_argument('--response-index', type=Path, required=True)
    p.add_argument('--response-index-sha256', required=True)
    p.add_argument('--intake-sha256', required=True)


def _args(a):
    return (*intakeop._args(a), a.response_index, a.response_index_sha256)


def _changes(rows):
    return [{'question_sha256': ident, 'previous_declaration_row_sha256': previous,
             'state': state, 'reason_bytes_sha256': reason,
             'related_question_sha256': None if related == '-' else related}
            for ident, previous, state, reason, related in rows]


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
            p.add_argument('--declaration', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
        if name.startswith('amendment-'):
            p.add_argument('--decision', nargs=5, action='append', required=True,
                           metavar=('QUESTION', 'PREVIOUS_ROW', 'STATE', 'REASON', 'RELATED_OR_DASH'))
        if name.startswith(('amendment-', 'reason-index-')):
            p.add_argument('--reason', nargs=2, action='append', default=[],
                           metavar=('REASON_SHA256', 'PRIVATE_PATH'))
        if name in ('preview', 'export', 'verify'):
            p.add_argument('--reason-index', type=Path, required=True)
            p.add_argument('--reason-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (_args(a), a.intake_sha256)
        if a.operation.startswith('template-'):
            field = 'declaration_bytes_sha256'
            args += (a.review_id, a.reviewer_label, a.declared_review_date)
            if a.operation == 'template-preview':
                _, result = template_preview(*args, confirmed=True)
            else:
                result = template_retain(*args, a.output, a.expected_sha256,
                                         verify=a.operation == 'template-verify', confirmed=True)
        else:
            args += (a.declaration, a.declaration_sha256)
            if a.operation == 'worklist':
                require(a.show_private_json, 'Explicit private JSON disclosure required for untrusted worklist')
                result = worklist(*args, confirmed=True)
                field = 'declaration_bytes_sha256'
            elif a.operation.startswith('amendment-'):
                field = 'declaration_bytes_sha256'
                args += (_changes(a.decision), a.reason)
                if a.operation == 'amendment-preview':
                    _, result = amendment_preview(*args, confirmed=True)
                else:
                    result = amendment_retain(*args, a.output, a.expected_sha256,
                                              verify=a.operation == 'amendment-verify', confirmed=True)
            elif a.operation.startswith('reason-index-'):
                field = 'reason_index_bytes_sha256'
                args += (a.reason,)
                if a.operation == 'reason-index-preview':
                    _, result = reason_index_preview(*args, confirmed=True)
                else:
                    result = reason_index_retain(*args, a.output, a.expected_sha256,
                                                 verify=a.operation == 'reason-index-verify', confirmed=True)
            else:
                field = review.PIN
                args += (a.reason_index, a.reason_index_sha256)
                if a.operation == 'preview':
                    result = preview(*args, confirmed=True)
                else:
                    result = retain(*args, target=a.output, expected=a.expected_sha256,
                                    verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private question review refused; inspect exact human declaration, reasons and retained evidence.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
