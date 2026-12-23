"""Explicit local decision and selected-review descriptor; never modify originals."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator as intakeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_decision as decision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-intake-decision-package.v1'
DESCRIPTOR = 'openworkgraph.delivery-advisory-customer-pilot-followup-selected-review-source.v1'
PIN = 'advisory_customer_pilot_followup_intake_decision_package_sha256'
REPORT = 'decision-report.json'
SOURCE = 'selected-review-source.json'
RECEIPT = 'decision-receipt.json'
LIMITS = {REPORT: decision.MAX_BYTES, SOURCE: 64 * 1024, RECEIPT: 32 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _read_material(base, intake_args, candidate_root, candidate_pin, history_args, extras):
    index, index_pin, day = intake_args
    root = clientop._root(Path(candidate_root), verify=True)
    raw, index_value = source._read_canonical(index, index_pin, intakeop.INDEX_LIMIT)
    roots = intakeop._index(index_value, index_pin, base[-1])
    protected = [index, root, *roots.values(), *extras]
    operator._separate(list(map(Path, protected)))
    value, original, selection, plan = exchangeop._material(*base, extras=protected)
    files, receipt = intakeop._material(*base, *intake_args, target=root)
    require(receipt[intakeop.PIN] == candidate_pin, 'Original candidate package preview changed')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, intakeop.LIMITS[name]) == data for name, data in files.items()),
            'Original retained candidate package differs')
    report = inspector._json(files[intakeop.REPORT], intake.MAX_BYTES)
    candidate = inspector._json(files[intakeop.REVIEW], review.MAX_BYTES)
    historical, history_pin = None, None
    if history_args is not None:
        history_index, history_index_pin, history_pin = history_args
        raw_history, index_history = source._read_canonical(history_index, history_index_pin, historyop.INDEX_LIMIT)
        bindings = historyop._index(index_history, history_index_pin, base[-1])
        # Every historical source is protected from the decision output.
        # The current intake may deliberately also appear in history.
        historical = historyop._material(base, index_history['intakes'], bindings,
                                          [history_index, root, *extras])
        require(historical[history.PIN] == history_pin
                and batch._private_bytes(Path(history_index), historyop.INDEX_LIMIT) == raw_history,
                'Original retained intake history changed')
    context = decision.context(value, base[2], original, base[3][-1], selection, base[-1],
                               report, report[intake.PIN], candidate, candidate[review.PIN],
                               historical, history_pin)
    require(batch._private_bytes(Path(index), intakeop.INDEX_LIMIT) == raw
            and exchangeop._material(*base, extras=protected) == (value, original, selection, plan),
            'Original coordinator sources changed during decision preparation')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, intakeop.LIMITS[name]) == data for name, data in files.items()),
            'Original candidate package changed during decision preparation')
    return context, root, receipt


def context_preview(base, intake_args, candidate_root, candidate_pin, *, history_args=None, confirmed=False):
    require(confirmed is True, 'Explicit private local decision context required')
    context, _, _ = _read_material(base, intake_args, candidate_root, candidate_pin, history_args, [])
    return context


def declaration_preview(base, intake_args, candidate_root, candidate_pin, decision_id,
                        coordinator, day, action, reason_path, reason_pin, acknowledgments,
                        *, history_args=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private coordinator declaration required')
    protected = [reason_path] + ([target] if target is not None else [])
    context, _, _ = _read_material(base, intake_args, candidate_root, candidate_pin, history_args, protected)
    raw = batch._private_bytes(Path(reason_path), decision.MAX_REASON_BYTES)
    value = decision.specification(context, decision_id, coordinator, day, action, reason_pin, acknowledgments)
    result = decision.project(context, value, digest(value), raw)
    require(batch._private_bytes(Path(reason_path), decision.MAX_REASON_BYTES) == raw,
            'Original private reason changed during authoring')
    return value, {'declaration_bytes_sha256': digest(value), 'decision_sha256': result[decision.PIN],
                   'context_sha256': digest(context), 'action': action,
                   'review_source_selected_for_further_inspection': result['review_source_selected_for_further_inspection']}


def declaration_retain(*args, target, expected, verify=False, history_args=None, confirmed=False):
    value, receipt = declaration_preview(*args, history_args=history_args, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['declaration_bytes_sha256'] == expected,
            'Original coordinator declaration preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, decision.MAX_BYTES)
    require(batch._private_bytes(Path(target), decision.MAX_BYTES) == raw, 'Retained coordinator declaration differs')
    return receipt


def _descriptor(base, root, candidate, result):
    if result['selected_review_sha256'] is None:
        return None
    if result['action'] == decision.ACTIONS[0]:
        declaration, declaration_pin = root / intakeop.DECLARATION, candidate['candidate_declaration_bytes_sha256']
        notes, note_pin = root / intakeop.NOTES, candidate['candidate_note_index_bytes_sha256']
        day = candidate['declared_inspection_date']
    else:
        declaration, declaration_pin, notes, note_pin, day, _ = base[3]
    return {'format': DESCRIPTOR, 'followup_sha256': base[2],
            'decision_sha256': result[decision.PIN], 'selected_review_sha256': result['selected_review_sha256'],
            'declaration_path': str(Path(declaration).absolute()), 'declaration_bytes_sha256': declaration_pin,
            'note_index_path': str(Path(notes).absolute()), 'note_index_bytes_sha256': note_pin,
            'declared_inspection_date': day, 'original_gate_resolved': False,
            'execution_authorized': False, 'external_distribution_authorized': False}


@replay.unchanged_sources
def _material(base, intake_args, candidate_root, candidate_pin, declaration_path, declaration_pin, reason_path,
              history_args, target):
    raw_decl, declared = source._read_canonical(declaration_path, declaration_pin, decision.MAX_BYTES)
    reason = batch._private_bytes(Path(reason_path), decision.MAX_REASON_BYTES)
    extras = [declaration_path, reason_path] + ([target] if target is not None else [])
    context, root, candidate = _read_material(base, intake_args, candidate_root, candidate_pin, history_args, extras)
    result = decision.project(context, declared, declaration_pin, reason)
    selected = _descriptor(base, root, candidate, result)
    if selected is not None:
        original = source.review_preview(*base[:3], Path(selected['declaration_path']),
                                         selected['declaration_bytes_sha256'], Path(selected['note_index_path']),
                                         selected['note_index_bytes_sha256'], selected['declared_inspection_date'],
                                         confirmed=True)
        require(original[review.PIN] == selected['selected_review_sha256'],
                'Selected review source cannot reproduce its exact original report')
    require(batch._private_bytes(Path(declaration_path), decision.MAX_BYTES) == raw_decl
            and batch._private_bytes(Path(reason_path), decision.MAX_REASON_BYTES) == reason,
            'Original decision sources changed')
    files = {REPORT: canonical(result)}
    if selected is not None:
        files[SOURCE] = canonical(selected)
    receipt = {'format': FORMAT, 'decision_sha256': result[decision.PIN],
               'candidate_package_sha256': candidate_pin, 'decision_declaration_bytes_sha256': declaration_pin,
               'selected_review_sha256': result['selected_review_sha256'],
               'source_descriptor_bytes_sha256': digest(selected) if selected is not None else None,
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest()}
                         for name, data in files.items()],
               'original_sources_modified': False, 'original_gate_resolved': False,
               'execution_authorized': False, 'deployment_approved': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()),
            'Private decision package exceeds byte budget')
    return files, receipt


def preview(*args, history_args=None, confirmed=False):
    require(confirmed is True, 'Explicit private coordinator decision preview required')
    return _material(*args, history_args, None)[1]


def retain(*args, target, expected, history_args=None, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private decision preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(*args, history_args, root)
    require(receipt[PIN] == expected, 'Original coordinator decision preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, data in files.items():
            operator._save(root / name, data, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained coordinator decision differs from exact reproduction')
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('context', 'declaration-preview', 'declaration-export', 'declaration-verify', 'preview', 'export', 'verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        exchangeop.review_flags(p)
        exchangeop.selection_flags(p)
        p.add_argument('--return-index', type=Path, required=True)
        p.add_argument('--return-index-sha256', required=True)
        p.add_argument('--candidate-inspection-date', required=True)
        p.add_argument('--candidate-root', type=Path, required=True)
        p.add_argument('--candidate-sha256', required=True)
        p.add_argument('--history-index', type=Path)
        p.add_argument('--history-index-sha256')
        p.add_argument('--intake-history-sha256')
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'context':
            p.add_argument('--reason', type=Path, required=True)
        if name.startswith('declaration-'):
            p.add_argument('--decision-id', required=True)
            p.add_argument('--coordinator-label', required=True)
            p.add_argument('--decision-date', required=True)
            p.add_argument('--action', choices=decision.ACTIONS, required=True)
            p.add_argument('--reason-sha256', required=True)
            p.add_argument('--acknowledge', choices=decision.ACKNOWLEDGMENTS, action='append', default=[])
        elif name != 'context':
            p.add_argument('--decision-declaration', type=Path, required=True)
            p.add_argument('--decision-declaration-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        base = (*exchangeop.review_args(a), a.selection, a.selection_sha256)
        intake_args = (a.return_index, a.return_index_sha256, a.candidate_inspection_date)
        optional = (a.history_index, a.history_index_sha256, a.intake_history_sha256)
        require(all(item is None for item in optional) or all(item is not None for item in optional),
                'Complete optional exact intake history required')
        kwargs = {'history_args': optional if optional[0] is not None else None, 'confirmed': True}
        args = (base, intake_args, a.candidate_root, a.candidate_sha256)
        if a.operation == 'context':
            result = context_preview(*args, **kwargs)
            print(canonical(result).decode('ascii') if a.show_private_json else digest(result))
            return 0
        if a.operation.startswith('declaration-'):
            require(len(a.acknowledge) == len(set(a.acknowledge)), 'Repeated concern acknowledgment')
            acknowledgments = [key for key in decision.ACKNOWLEDGMENTS if key in a.acknowledge]
            args += (a.decision_id, a.coordinator_label, a.decision_date, a.action, a.reason,
                     a.reason_sha256, acknowledgments)
            field = 'declaration_bytes_sha256'
            if a.operation == 'declaration-preview':
                _, result = declaration_preview(*args, **kwargs)
            else:
                result = declaration_retain(*args, target=a.output, expected=a.expected_sha256,
                                            verify=a.operation == 'declaration-verify', **kwargs)
        else:
            field = PIN
            args += (a.decision_declaration, a.decision_declaration_sha256, a.reason)
            if a.operation == 'preview':
                result = preview(*args, **kwargs)
            else:
                result = retain(*args, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', **kwargs)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private coordinator decision refused; inspect exact candidate and retained history sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
