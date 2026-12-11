"""Independently reproduce selected pinned trial completions for local human review.

The review packet omits declared model identities, while private custody binds
every unit to its frozen trial and original returned advice. No provider is
contacted and no human judgment is inferred. The private mapping must remain
separate from any reviewer-facing packet.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as exchange
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_query_operator as trial_query
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_adjudication as review

FORMAT = 'openworkgraph.delivery-advisory-trial-adjudication-bundle.v1'
PIN = 'advisory_trial_adjudication_bundle_sha256'
PACKET = 'review-packet.json'
CUSTODY = 'private-custody.json'
RECEIPT = 'adjudication-receipt.json'
FILES = (PACKET, CUSTODY, RECEIPT)
MAX_RECEIPT_BYTES = 16 * 1024
require = review.require
canonical = review.canonical


def _source(source):
    require(isinstance(source, (tuple, list)) and len(source) == 8,
            'Exact trial source, specification, attempt index and report custody required')
    source_path, source_pin, spec_path, spec_pin, attempt_path, attempt_pin, report_path, report_pin = source
    require(all(matrix.pin(pin) for pin in (source_pin, spec_pin, attempt_pin, report_pin)),
            'Independent exact original trial source digests required')
    return (Path(source_path), source_pin, Path(spec_path), spec_pin,
            Path(attempt_path), attempt_pin, Path(report_path), report_pin)


def _selected_material(source, selection_path, selection_pin, additional=()):
    source = _source(source)
    source_path, source_pin, spec_path, spec_pin, attempt_path, attempt_pin, report_path, report_pin = source
    selection_path = Path(selection_path)
    raw, selected = operator._canonical_file(selection_path, selection_pin, review.MAX_SELECTION_BYTES)
    review.validate_selection(selected, selection_pin)
    require(selected['frozen_specification_sha256'] == spec_pin and selected['trial_report_sha256'] == report_pin,
            'Selection differs from the exact frozen trial report')
    protected = (selection_path, *(Path(path) for path in additional))
    # Reproduce all frozen trials, not only those chosen for adjudication.
    spec_raw, spec, report_raw, report = trial_query._report(spec_path, spec_pin, report_path, report_pin)
    actual = retained._values(source_path, source_pin, spec_path, spec_pin, attempt_path, attempt_pin,
                              target=report_path, additional=protected)
    require(actual == report and actual[matrix.PIN] == report_pin,
            'Original retained trial report differs from independently reproduced matrix')
    source_raw, sources = operator._canonical_file(source_path, source_pin, retained.MAX_INDEX_BYTES)
    attempt_raw, attempts = operator._canonical_file(attempt_path, attempt_pin, retained.MAX_INDEX_BYTES)
    inventory = retained._source(sources)
    for path, role, pin in ((source_path, 'source_index', source_pin), (spec_path, 'specification', spec_pin),
                            (attempt_path, 'attempt_index', attempt_pin), (report_path, 'report', report_pin),
                            (selection_path, 'review_selection', selection_pin)):
        retained._register(inventory, path, role, pin, distinct=True)
    for path in additional:
        retained._register(inventory, path, 'protected_review_output', None, distinct=True)
    retained._attempts(attempts, spec, spec_pin, inventory)
    by_case = {row['case_id']: row for row in sources['cases']}
    by_trial = {row['trial_id']: row for row in report['trials']}
    by_attempt = {row['trial_id']: row['attempt'] for row in attempts['trials']}
    packets = {}
    selected_sources = []
    observed_files = []
    for trial_id in selected['selected_trial_ids']:
        require(trial_id in by_trial and by_trial[trial_id]['state'] == 'complete_pinned',
                'Only independently pinned completed trials may enter adjudication')
        trial = by_trial[trial_id]
        attempt = by_attempt[trial_id]
        require(attempt is not None and attempt['client_result_sha256'] == trial['client_result_sha256'],
                'Selected attempt differs from frozen pinned trial')
        case_id = trial['case_id']
        if case_id not in packets:
            case_args = retained._source_args(by_case[case_id])
            files, receipt = exchange._retained(*case_args,
                additional=retained._other_paths(inventory, (case_args[0], case_args[2])))
            envelope = client.decode(files[exchange.ENVELOPE], client.MAX_HANDOFF)
            packet = envelope['packet']
            require(matrix.digest(packet) == receipt['packet_bytes_sha256'],
                    'Original retained selected packet differs')
            packets[case_id] = packet
        result_root = Path(attempt['result_root'])
        result_raw, result = clientop._json(result_root / clientop.RECEIPT, clientop.MAX_RECEIPT)
        client._pinned(result, trial['client_result_sha256'], clientop.PIN, clientop.FORMAT)
        require(result['request_sha256'] == trial['request_sha256']
                and result['response_bytes_sha256'] == trial['response_bytes_sha256']
                and result['original_return_schema_verified'] is True
                and result['semantic_advice_verified'] is False,
                'Selected completed attempt does not bind exact returned advice')
        report_pin_for_trial = result['return_report_sha256']
        return_raw, returned = clientop._json(result_root / clientop.RETURN_REPORT, exchange.MAX_REPORT)
        review._pinned(returned, report_pin_for_trial, review.RETURN_PIN, review.RETURN)
        selected_sources.append(review.source(trial_id, packets[case_id], returned, report_pin_for_trial))
        observed_files.extend(((result_root / clientop.RECEIPT, result_raw, clientop.MAX_RECEIPT),
                               (result_root / clientop.RETURN_REPORT, return_raw, exchange.MAX_REPORT)))
    require(all(batch._private_bytes(path, limit) == observed for path, observed, limit in observed_files)
            and operator._canonical_file(selection_path, selection_pin, review.MAX_SELECTION_BYTES)[0] == raw
            and operator._canonical_file(source_path, source_pin, retained.MAX_INDEX_BYTES)[0] == source_raw
            and operator._canonical_file(attempt_path, attempt_pin, retained.MAX_INDEX_BYTES)[0] == attempt_raw
            and trial_query._report(spec_path, spec_pin, report_path, report_pin) == (spec_raw, spec, report_raw, report),
            'Original adjudication sources changed during selected material reproduction')
    return (spec, spec_pin, report, report_pin, selected, selection_pin, selected_sources)


def _prepare_values(source, selection_path, selection_pin, additional=()):
    material = _selected_material(source, selection_path, selection_pin, additional)
    packet, custody = review.prepare(*material)
    files = {PACKET: canonical(packet), CUSTODY: canonical(custody)}
    receipt = {'format': FORMAT, 'frozen_specification_sha256': material[1], 'trial_report_sha256': material[3],
               'selection_sha256': selection_pin, 'review_packet_bytes_sha256': review.digest(packet),
               'private_custody_sha256': custody[review.CUSTODY_PIN],
               'private_custody_bytes_sha256': review.digest(custody),
               'selected_review_unit_count': packet['selected_review_unit_count'],
               'declared_model_labels_omitted_from_packet': True,
               'reviewer_blinding_independently_verified': False,
               'network_request_attempted': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = review.digest(receipt)
    files[RECEIPT] = canonical(receipt)
    return material, packet, custody, files, receipt


def _root(path, verify=False):
    return clientop._root(path, verify=verify)


def preview_prepare(source, selection_path, selection_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private human adjudication preparation required')
    return _prepare_values(source, selection_path, selection_pin)[-1]


def export_prepare(source, selection_path, selection_pin, root, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private adjudication preview required')
    root = _root(root)
    _, _, _, files, receipt = _prepare_values(source, selection_path, selection_pin, (root,))
    require(receipt[PIN] == expected, 'Original adjudication preparation preview changed')
    root.mkdir(mode=0o700)
    limits = {PACKET: review.MAX_PACKET_BYTES, CUSTODY: review.MAX_PACKET_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
    for name in FILES:
        operator._save(root / name, files[name], limits[name])
    clientop.ws.exact_names(root, FILES)
    require(all(batch._private_bytes(root / name, limits[name]) == files[name] for name in FILES),
            'Retained adjudication bundle differs from original preparation')
    return receipt


def _retained(source, selection_path, selection_pin, root, expected, additional=()):
    require(matrix.pin(expected), 'Independent retained adjudication preparation digest required')
    root = _root(root, verify=True)
    clientop.ws.exact_names(root, FILES)
    material, packet, custody, files, receipt = _prepare_values(source, selection_path, selection_pin,
                                                                 (root, *additional))
    require(receipt[PIN] == expected, 'Original adjudication preparation digest differs')
    limits = {PACKET: review.MAX_PACKET_BYTES, CUSTODY: review.MAX_PACKET_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
    require(all(batch._private_bytes(root / name, limits[name]) == files[name] for name in FILES),
            'Retained review packet, private mapping or receipt differs')
    clientop.ws.exact_names(root, FILES)
    return material, packet, custody, receipt


def verify_prepare(source, selection_path, selection_pin, root, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained adjudication inspection required')
    return _retained(source, selection_path, selection_pin, root, expected)[-1]


def _template(source, selection_path, selection_pin, root, preparation_pin, reviewer, target=None):
    _, packet, custody, _ = _retained(source, selection_path, selection_pin, root, preparation_pin,
                                      () if target is None else (target,))
    value = review.declaration(packet, custody, custody[review.CUSTODY_PIN], reviewer)
    raw = canonical(value)
    require(len(raw) <= review.MAX_DECLARATION_BYTES, 'Private review declaration template exceeds byte budget')
    return {'declaration': value, 'declaration_bytes_sha256': review.digest(value), 'execution_authorized': False}


def preview_template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private human review template required')
    return _template(*args)


def export_template(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent private review template preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _template(*params, target=target)
    require(result['declaration_bytes_sha256'] == expected, 'Original review template preview changed')
    operator._save(target, canonical(result['declaration']), review.MAX_DECLARATION_BYTES)
    return expected


def _values(source, selection_path, selection_pin, root, preparation_pin,
            declaration_path, declaration_pin, target=None):
    declaration_path = Path(declaration_path)
    raw, value = operator._canonical_file(declaration_path, declaration_pin, review.MAX_DECLARATION_BYTES)
    additional = (declaration_path, *((Path(target),) if target is not None else ()))
    material, packet, custody, receipt = _retained(source, selection_path, selection_pin, root, preparation_pin,
                                                  additional)
    result = review.project(*material, packet, custody, custody[review.CUSTODY_PIN], value, declaration_pin)
    require(operator._canonical_file(declaration_path, declaration_pin, review.MAX_DECLARATION_BYTES)[0] == raw,
            'Original human review declaration changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private human adjudication inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent human adjudication preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[review.PIN] == expected, 'Original human adjudication preview changed')
    operator._save(target, canonical(result), review.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained human adjudication digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[review.PIN] == expected
            and batch._private_bytes(target, review.MAX_REPORT_BYTES) == canonical(result),
            'Retained human adjudication report differs from exact original sources')
    return result


def _pair(p, flag):
    p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--' + flag + '-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    commands = ('preview-prepare', 'export-prepare', 'verify-prepare', 'preview-template',
                'export-template', 'preview', 'export', 'verify')
    for operation in commands:
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('source-index', 'specification', 'attempt-index', 'trial-report', 'selection'):
            _pair(p, flag)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview-prepare':
            _pair(p, 'preparation-root')
        if operation.endswith('-template'):
            p.add_argument('--reviewer-label', required=True)
        if operation in ('preview', 'export', 'verify'):
            _pair(p, 'declaration')
        if operation in ('export-template', 'export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    source = (a.source_index, a.source_index_sha256, a.specification, a.specification_sha256,
              a.attempt_index, a.attempt_index_sha256, a.trial_report, a.trial_report_sha256)
    args = (source, a.selection, a.selection_sha256)
    try:
        if a.operation == 'preview-prepare':
            result = preview_prepare(*args, confirmed=True)
            pin = result[PIN]
        else:
            args = (*args, a.preparation_root, a.preparation_root_sha256)
            if a.operation == 'export-prepare':
                result = export_prepare(*args, confirmed=True)
                pin = result[PIN]
            elif a.operation == 'verify-prepare':
                result = verify_prepare(*args, confirmed=True)
                pin = result[PIN]
            elif a.operation == 'preview-template':
                result = preview_template(*args, a.reviewer_label, confirmed=True)
                pin = result['declaration_bytes_sha256']
            elif a.operation == 'export-template':
                pin = export_template(*args, a.reviewer_label, a.output, a.expected_sha256, confirmed=True)
                result = {'declaration_bytes_sha256': pin}
            else:
                args = (*args, a.declaration, a.declaration_sha256)
                if a.operation == 'preview':
                    result = preview(*args, confirmed=True)
                else:
                    action = export if a.operation == 'export' else verify
                    result = action(*args, a.output, a.expected_sha256, confirmed=True)
                pin = result[review.PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Adjudication refused; inspect exact frozen trial, selection and local human review custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
