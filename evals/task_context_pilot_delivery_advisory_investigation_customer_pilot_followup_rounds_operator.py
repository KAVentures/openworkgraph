"""Reproduce an explicitly ordered chain of retained local reviewer rounds.

The index binds existing artifacts; it never discovers a reviewer, writes an
active pointer, changes a declaration, or invokes a provider. Candidate and
decision packages must be independently retained and reproduced.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_view_operator as views
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_assignment_operator as assignmentop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator as intakeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_decision_operator as decisionop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_assignment as assignment
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_decision as decision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-rounds-index.v1'
INDEX_LIMIT = 256 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _path(raw):
    require(isinstance(raw, str) and 1 <= len(raw) <= 4096 and Path(raw).is_absolute(),
            'Explicit absolute retained source path required')
    return Path(raw)


def _pin(raw):
    require(matrix.pin(raw), 'Independent exact retained source digest required')
    return raw


def _pair(value, field='bytes_sha256'):
    matrix.exact(value, ('path', field))
    return _path(value['path']), _pin(value[field])


def _package(value):
    matrix.exact(value, ('root', 'package_sha256'))
    return _path(value['root']), _pin(value['package_sha256'])


def _review_args(value):
    if value is None:
        return None
    matrix.exact(value, ('declaration', 'note_index', 'inspection_date', 'review_sha256'))
    review._date(value['inspection_date'])
    return (*_pair(value['declaration']), *_pair(value['note_index']),
            value['inspection_date'], _pin(value['review_sha256']))


def _row(value):
    matrix.exact(value, ('assignment', 'selection', 'return_index', 'candidate_inspection_date',
                         'candidate_package', 'intake_history', 'decision_declaration',
                         'reason', 'decision_package'))
    assigned = value['assignment']
    if assigned is not None:
        matrix.exact(assigned, ('amendment', 'package'))
        assigned = (*_pair(assigned['amendment']), *_package(assigned['package']))
    review._date(value['candidate_inspection_date'])
    historic = value['intake_history']
    if historic is not None:
        matrix.exact(historic, ('index', 'history_sha256'))
        historic = (*_pair(historic['index']), _pin(historic['history_sha256']))
    return {'assignment': assigned, 'selection': _pair(value['selection']),
            'intake_args': (*_pair(value['return_index']), value['candidate_inspection_date']),
            'candidate_package': _package(value['candidate_package']), 'history': historic,
            'decision_declaration': _pair(value['decision_declaration']),
            'reason': _path(value['reason']), 'decision_package': _package(value['decision_package'])}


def specification(followup_pin, initial_review, roster):
    value = {'format': SPEC, 'followup_sha256': followup_pin, 'initial_review': initial_review,
             'rounds': list(roster)}
    _index(value, digest(value), followup_pin)
    return value


def _index(value, expected, followup_pin):
    matrix.exact(value, ('format', 'followup_sha256', 'initial_review', 'rounds'))
    require(value['format'] == SPEC and value['followup_sha256'] == followup_pin
            and matrix.pin(followup_pin) and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= INDEX_LIMIT, 'Independent exact round index required')
    rows = value['rounds']
    require(isinstance(rows, list) and 1 <= len(rows) <= rounds.MAX_ROUNDS,
            'Bounded explicit round population required')
    bindings = [_row(row) for row in rows]
    initial = _review_args(value['initial_review'])
    require(initial is not None or bindings[0]['assignment'] is not None,
            'First round needs an original review or an initial assignment amendment')
    roots = [root for row in bindings for root in
             ([row['candidate_package'][0], row['decision_package'][0]]
              + ([row['assignment'][2]] if row['assignment'] is not None else []))]
    operator._separate(roots)
    return initial, bindings


def _guard(protected, sources):
    # Round-to-round source reuse is permitted, particularly original notes.
    # An index/output must never be contained in any protected source root.
    for source_path in sources:
        operator._separate([*protected, source_path])


def _retained(root, files, limits):
    root = clientop._root(Path(root), verify=True)
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, limits[name]) == data for name, data in files.items()),
            'Retained round package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))


def _from_descriptor(raw):
    descriptor = inspector._json(raw, decisionop.LIMITS[decisionop.SOURCE])
    require(descriptor['format'] == decisionop.DESCRIPTOR
            and descriptor['original_gate_resolved'] is False
            and descriptor['execution_authorized'] is False,
            'Exact nonauthorizing selected review source required')
    return (_path(descriptor['declaration_path']), _pin(descriptor['declaration_bytes_sha256']),
            _path(descriptor['note_index_path']), _pin(descriptor['note_index_bytes_sha256']),
            descriptor['declared_inspection_date'], _pin(descriptor['selected_review_sha256']))


def _assigned(base, original_args, row, protected):
    if row is None:
        require(original_args is not None, 'Original review required without assignment amendment')
        _, original, original_pin = views._material(*base, original_args, protected)
        return original_args, original, original_pin, None, None, None
    path, pin, root, package_pin = row
    _guard(protected, [path, root])
    _, patch = source._read_canonical(path, pin, assignment.MAX_BYTES)
    files, receipt = assignmentop._material(*base, original_args, path, pin, target=root)
    require(receipt[assignmentop.PIN] == package_pin, 'Original assignment package preview changed')
    _retained(root, files, assignmentop.LIMITS)
    assigned_args = (root / assignmentop.DECLARATION, receipt['candidate_declaration_bytes_sha256'],
                     root / assignmentop.NOTES, receipt['candidate_note_index_bytes_sha256'],
                     receipt['declared_inspection_date'], receipt['candidate_review_sha256'])
    _, assigned, assigned_pin = views._material(*base, assigned_args, protected)
    require(assigned == inspector._json(files[assignmentop.REVIEW], review.MAX_BYTES),
            'Retained assigned review differs from exact reproduction')
    report = inspector._json(files[assignmentop.REPORT], assignment.MAX_BYTES)
    return assigned_args, assigned, assigned_pin, patch, pin, report


def _intake(base, assigned_args, row, protected):
    selection_path, selection_pin = row['selection']
    index_path, index_pin, day = row['intake_args']
    candidate_root, candidate_pin = row['candidate_package']
    _, index = source._read_canonical(index_path, index_pin, intakeop.INDEX_LIMIT)
    roots = intakeop._index(index, index_pin, selection_pin)
    _guard(protected, [selection_path, index_path, candidate_root, *roots.values()])
    exchange_base = (*base, assigned_args, selection_path, selection_pin)
    _, _, selection, _ = exchangeop._material(*exchange_base, extras=[*protected, index_path,
                                                                       candidate_root, *roots.values()])
    files, receipt = intakeop._material(*exchange_base, *row['intake_args'], target=candidate_root)
    require(receipt[intakeop.PIN] == candidate_pin, 'Original candidate intake package preview changed')
    _retained(candidate_root, files, intakeop.LIMITS)
    report = inspector._json(files[intakeop.REPORT], intake.MAX_BYTES)
    candidate = inspector._json(files[intakeop.REVIEW], review.MAX_BYTES)
    history_args = row['history']
    historic = None
    if history_args is not None:
        path, pin, expected = history_args
        raw, value = source._read_canonical(path, pin, historyop.INDEX_LIMIT)
        bindings = historyop._index(value, pin, selection_pin)
        _guard(protected, [path])
        historic = historyop._material(exchange_base, value['intakes'], bindings, [path, *protected])
        require(historic[history.PIN] == expected
                and batch._private_bytes(path, historyop.INDEX_LIMIT) == raw,
                'Original retained round intake history changed')
    return exchange_base, selection, selection_pin, report, candidate, historic


def _round_material(base, original_args, row, protected):
    assigned_args, assigned, assigned_pin, patch, patch_pin, assignment_report = _assigned(
        base, original_args, row['assignment'], protected)
    exchange_base, selection, selection_pin, report, candidate, historic = _intake(
        base, assigned_args, row, protected)
    decl_path, decl_pin = row['decision_declaration']
    reason_path = row['reason']
    decision_root, decision_pin = row['decision_package']
    _guard(protected, [decl_path, reason_path, decision_root])
    raw_decl, declared = source._read_canonical(decl_path, decl_pin, decision.MAX_BYTES)
    reason = batch._private_bytes(reason_path, decision.MAX_REASON_BYTES)
    candidate_root, candidate_pin = row['candidate_package']
    files, receipt = decisionop._material(exchange_base, row['intake_args'], candidate_root, candidate_pin,
                                          decl_path, decl_pin, reason_path, row['history'], decision_root)
    require(receipt[decisionop.PIN] == decision_pin, 'Original coordinator decision package preview changed')
    _retained(decision_root, files, decisionop.LIMITS)
    verdict = inspector._json(files[decisionop.REPORT], decision.MAX_BYTES)
    next_args = _from_descriptor(files[decisionop.SOURCE]) if decisionop.SOURCE in files else None
    require((next_args is None) == (verdict['selected_review_sha256'] is None),
            'Retained selected source presence differs')
    if next_args is not None:
        _, selected, selected_pin = views._material(*base, next_args, protected)
        require(selected_pin == verdict['selected_review_sha256'], 'Retained selected review differs')
    require(batch._private_bytes(decl_path, decision.MAX_BYTES) == raw_decl
            and batch._private_bytes(reason_path, decision.MAX_REASON_BYTES) == reason,
            'Original round decision declaration or reason changed')
    return {'assignment_patch': patch, 'assignment_patch_sha256': patch_pin,
            'assignment_report': assignment_report, 'assigned_review': assigned,
            'assigned_review_sha256': assigned_pin, 'selection': selection,
            'selection_sha256': selection_pin, 'intake_report': report,
            'candidate_review': candidate, 'candidate_review_sha256': candidate[review.PIN],
            'intake_history': historic, 'intake_history_sha256': historic[history.PIN] if historic is not None else None,
            'decision_declaration': declared, 'decision_declaration_sha256': decl_pin,
            'reason_bytes': reason, 'decision_report': verdict}, next_args


@replay.unchanged_sources
def _material(base, initial_args, bindings, protected):
    value, original, original_pin = views._material(*base, initial_args, protected)
    previous = initial_args
    materials = []
    for ordinal, row in enumerate(bindings, 1):
        require(ordinal == 1 or previous is not None, 'A deferred selection terminates the retained round chain')
        material, selected = _round_material(base, previous, row, protected)
        materials.append((material, selected))
        previous = selected
    report = rounds.project(value, base[2], original, original_pin, [row[0] for row in materials])
    # Repeat exact reads, including the original selected source descriptors.
    # This is not a claim of atomic snapshot isolation against concurrent writes.
    require(views._material(*base, initial_args, protected) == (value, original, original_pin),
            'Initial round source changed')
    previous = initial_args
    for row, prior in zip(bindings, materials):
        require(_round_material(base, previous, row, protected) == prior,
                'Original retained round changed during inspection')
        previous = prior[1]
    return report


def index_preview(index_path, index_pin, expected, initial_review, roster, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private local round index authoring required')
    value = specification(expected, initial_review, roster)
    pin = digest(value)
    initial, bindings = _index(value, pin, expected)
    protected = [target] if target is not None else []
    report = _material((index_path, index_pin, expected), initial, bindings, protected)
    return value, {'round_index_bytes_sha256': pin, 'rounds_sha256': report[rounds.PIN],
                   'round_count': report['round_count'], 'final_selected_review_sha256': report['final_selected_review_sha256'],
                   'original_gate_resolved': False, 'execution_authorized': False}


def index_retain(*args, target, expected, verify=False, confirmed=False):
    value, receipt = index_preview(*args, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['round_index_bytes_sha256'] == expected,
            'Original round index preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, INDEX_LIMIT)
    require(batch._private_bytes(Path(target), INDEX_LIMIT) == raw, 'Retained round index differs')
    return receipt


def preview(index_path, index_pin, expected, round_index, round_index_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private review round inspection required')
    raw, index = source._read_canonical(round_index, round_index_pin, INDEX_LIMIT)
    initial, bindings = _index(index, round_index_pin, expected)
    protected = [round_index] + ([target] if target is not None else [])
    result = _material((index_path, index_pin, expected), initial, bindings, protected)
    require(batch._private_bytes(Path(round_index), INDEX_LIMIT) == raw, 'Original retained round index changed')
    return result


def retain(*args, target, expected, verify=False, confirmed=False):
    result = preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, rounds.PIN, target, expected, rounds.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--followup-sha256', required=True)
        p.add_argument('--round-index', type=Path, required=True)
        p.add_argument('--round-index-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.index, a.index_sha256, a.followup_sha256, a.round_index, a.round_index_sha256)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[rounds.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private review rounds refused; inspect exact retained local sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
