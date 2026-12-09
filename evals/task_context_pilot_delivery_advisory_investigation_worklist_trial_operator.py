"""Freeze and inspect a bounded advisory pilot trial matrix without sending requests.

The source index declares exact retained cases and client configurations.
Freeze independently reproduces each selected exchange and derives each exact
request digest. A separate complete attempt roster lists one retained attempt
or an explicit absence per frozen slot. Every present attempt is inspected
using the original local client verifier. No provider is contacted.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as exchange
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as retained
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_review_handoff as handoff
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SOURCE = 'openworkgraph.delivery-advisory-trial-source-index.v1'
ATTEMPTS = 'openworkgraph.delivery-advisory-trial-attempt-index.v1'
MAX_INDEX_BYTES = 512 * 1024
require = matrix.require
canonical = matrix.canonical


def case_source(case_id, scope_path, scope_pin, exchange_root, exchange_pin):
    return {'case_id': matrix.label(case_id), 'scope': scope.pair(scope_path, scope_pin),
            'exchange': scope.pair(exchange_root, exchange_pin)}


def _register(inventory, path, role, pin, *, distinct=False):
    path = Path(scope._path(str(path)))
    require(path.resolve() == path and not path.is_symlink(),
            'Canonical private trial source path required')
    binding = (role, pin)
    if path in inventory:
        require(not distinct and inventory[path] == binding, 'Conflicting or repeated private trial source')
    inventory[path] = binding
    return path


def _pair(inventory, row, role, *, distinct=False):
    scope._pair(row)
    return _register(inventory, row['path'], role, row['sha256'], distinct=distinct)


def _source(value):
    matrix.exact(value, ('format', 'declared_study_id', 'cases', 'arms', 'replicates'))
    require(value['format'] == SOURCE, 'Explicit supported trial source index required')
    matrix.label(value['declared_study_id'])
    cases, arms = value['cases'], value['arms']
    require(isinstance(cases, list) and 1 <= len(cases) <= matrix.MAX_CASES
            and isinstance(arms, list) and 1 <= len(arms) <= matrix.MAX_ARMS,
            'Invalid declared case or arm population')
    repeats = matrix.integer(value['replicates'], 1, matrix.MAX_REPLICATES)
    require(len(cases) * len(arms) * repeats <= matrix.MAX_TRIALS, 'Declared trial population exceeds budget')
    inventory = {}
    for row in cases:
        matrix.exact(row, ('case_id', 'scope', 'exchange'))
        matrix.label(row['case_id'])
        _pair(inventory, row['scope'], 'scope')
        _pair(inventory, row['exchange'], 'exchange', distinct=True)
    matrix._names(cases, 'case_id')
    for row in arms:
        matrix.exact(row, matrix.ARM_FIELDS)
        client.endpoint(row['endpoint'])
        client.model_id(row['model'])
        client.integer(row['max_completion_tokens'], 256, 16384)
    matrix._names(arms, 'arm_id')
    require(len({tuple(row[key] for key in matrix.ARM_FIELDS[1:]) for row in arms}) == len(arms),
            'Identical client configurations cannot form distinct arms')
    operator._separate(list(inventory))
    return inventory


def source_index(study_id, cases, arms, replicates):
    value = {'format': SOURCE, 'declared_study_id': study_id, 'cases': deepcopy(list(cases)),
             'arms': deepcopy(list(arms)), 'replicates': replicates}
    _source(value)
    require(len(canonical(value)) <= MAX_INDEX_BYTES, 'Private trial source index exceeds byte budget')
    return value


def _source_args(row):
    return (Path(row['scope']['path']), row['scope']['sha256'],
            Path(row['exchange']['path']), row['exchange']['sha256'])


def _other_paths(inventory, excluded):
    excluded = {Path(path) for path in excluded}
    return tuple(path for path in inventory if path not in excluded)


def _freeze(value, inventory):
    cases, requests = [], []
    for row in value['cases']:
        source = _source_args(row)
        files, receipt = exchange._retained(*source, additional=_other_paths(inventory, (source[0], source[2])))
        envelope = client.decode(files[exchange.ENVELOPE], client.MAX_HANDOFF)
        packet = canonical(envelope['packet'])
        portable = canonical(handoff.prepare(packet, receipt['packet_bytes_sha256'], handoff.MAX_HANDOFF))
        portable_pin = client.sha256(portable).hexdigest()
        require(receipt[exchange.PIN] == source[3] and receipt['scope_sha256'] == source[1],
                'Frozen case does not bind exact retained exchange')
        cases.append(matrix.case(row['case_id'], source[1], source[3], receipt['packet_bytes_sha256'],
                                 portable_pin, receipt['selected_task_count']))
        for arm in value['arms']:
            _, request = client.prepare(portable, portable_pin, arm['endpoint'], arm['model'],
                                        arm['max_completion_tokens'])
            requests.append(matrix.request(row['case_id'], arm['arm_id'], request[client.PIN]))
    return matrix.specification(value['declared_study_id'], cases, value['arms'], value['replicates'], requests)


def _freeze_values(source_path, source_pin, target=None):
    raw, value = operator._canonical_file(source_path, source_pin, MAX_INDEX_BYTES)
    inventory = _source(value)
    _register(inventory, source_path, 'source_index', source_pin, distinct=True)
    if target is not None:
        _register(inventory, target, 'frozen_specification', None, distinct=True)
    operator._separate(list(inventory))
    frozen = _freeze(value, inventory)
    require(operator._canonical_file(source_path, source_pin, MAX_INDEX_BYTES)[0] == raw
            and _freeze(value, inventory) == frozen, 'Original case sources changed during freeze')
    return frozen


def preview_freeze(source_path, source_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private trial freeze preview required')
    value = _freeze_values(source_path, source_pin)
    return {'specification': value, 'specification_bytes_sha256': matrix.digest(value),
            'frozen_trial_count': len(matrix.trials(value, matrix.digest(value))),
            'network_request_attempted': False}


def export_freeze(source_path, source_pin, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private trial freeze preview required')
    value = _freeze_values(source_path, source_pin, target)
    require(matrix.digest(value) == expected, 'Original frozen trial specification changed')
    operator._save(target, canonical(value), matrix.MAX_SPEC_BYTES)
    return expected


def verify_freeze(source_path, source_pin, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained trial specification required')
    value = _freeze_values(source_path, source_pin, target)
    require(matrix.digest(value) == expected and batch._private_bytes(target, matrix.MAX_SPEC_BYTES) == canonical(value),
            'Retained trial specification differs from exact original case reproduction')
    return value


def absent(trial_id):
    return {'trial_id': trial_id, 'attempt': None}


def attempt(trial_id, request_root, request_pin, approval_path, approval_pin, result_root, result_pin=None):
    require(result_pin is None or matrix.pin(result_pin), 'Independent completion pin or explicit null required')
    return {'trial_id': trial_id, 'attempt': {
        'request': scope.pair(request_root, request_pin), 'approval': scope.pair(approval_path, approval_pin),
        'result_root': scope._path(str(result_root)), 'client_result_sha256': result_pin}}


def _attempts(value, specification, spec_pin, inventory):
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'trials'))
    require(value['format'] == ATTEMPTS and value['frozen_specification_sha256'] == spec_pin,
            'Attempt roster does not bind exact frozen specification')
    slots = matrix.trials(specification, spec_pin)
    rows = value['trials']
    require(isinstance(rows, list) and len(rows) == len(slots),
            'Every frozen trial requires one explicit attempt or null')
    for slot, row in zip(slots, rows):
        matrix.exact(row, ('trial_id', 'attempt'))
        require(row['trial_id'] == slot['trial_id'], 'Attempt roster differs from exact frozen slot order')
        item = row['attempt']
        if item is None:
            continue
        matrix.exact(item, ('request', 'approval', 'result_root', 'client_result_sha256'))
        _pair(inventory, item['request'], 'request')
        _pair(inventory, item['approval'], 'approval')
        require(item['request']['sha256'] == slot['request_sha256']
                and (item['client_result_sha256'] is None or matrix.pin(item['client_result_sha256'])),
                'Attempt does not bind exact frozen request and optional independent result pin')
        _register(inventory, item['result_root'], 'result_root', item['client_result_sha256'], distinct=True)
    operator._separate(list(inventory))
    return slots


def attempt_index(specification, spec_pin, rows):
    value = {'format': ATTEMPTS, 'frozen_specification_sha256': spec_pin, 'trials': deepcopy(list(rows))}
    _attempts(value, specification, spec_pin, {})
    require(len(canonical(value)) <= MAX_INDEX_BYTES, 'Private trial attempt index exceeds byte budget')
    return value


def _observe(source, slot, item, inventory):
    request_pin = slot['request_sha256']
    trial_id = slot['trial_id']
    if item is None:
        return matrix.observation(trial_id, request_pin, 'no_retained_attempt')
    request_root = Path(item['request']['path'])
    approval_path = Path(item['approval']['path'])
    approval_pin = item['approval']['sha256']
    result_root = Path(item['result_root'])
    result_pin = item['client_result_sha256']
    protected = _other_paths(inventory, (source[0], source[2], request_root, approval_path, result_root))
    inspection = retained.inspect_attempt(source, request_root, request_pin, handoff.MAX_HANDOFF,
                                         approval_path, approval_pin, result_root,
                                         expected=result_pin, confirmed=True, additional=protected)
    client._pinned(inspection, inspection[retained.INSPECTION_PIN], retained.INSPECTION_PIN, retained.INSPECTION)
    require(inspection['scope_sha256'] == source[1] and inspection['retained_exchange_sha256'] == source[3]
            and inspection['request_sha256'] == request_pin and inspection['approval_sha256'] == approval_pin
            and inspection['execution_authorized'] is False
            and inspection['nontransmission_established'] is False,
            'Original attempt inspection differs from exact frozen trial')
    state = inspection['outcome']
    args = {'inspection_pin': inspection[retained.INSPECTION_PIN], 'approval_pin': approval_pin}
    if state == 'complete_local_receipt_reproduced':
        state = 'complete_pinned' if inspection['complete_receipt_independently_pinned'] else 'complete_unpinned'
        if state == 'complete_pinned':
            require(result_pin == inspection['complete_result_sha256'], 'Independent frozen trial result digest differs')
            # The inspector independently reproduced every retained stage
            # and checks each stage's exact byte hash. Read the transport
            # and final receipt only under those same observed byte pins.
            observed = {row['name']: row['verified_bytes_sha256'] for row in inspection['stages']}
            raw_result, result = retained._json(result_root / retained.RECEIPT, retained.MAX_RECEIPT)
            raw_transport, transport = retained._json(result_root / retained.TRANSPORT_RECEIPT, retained.MAX_RECEIPT)
            require(client.sha256(raw_result).hexdigest() == observed[retained.RECEIPT]
                    and client.sha256(raw_transport).hexdigest() == observed[retained.TRANSPORT_RECEIPT],
                    'Retained trial stage changed after inspection')
            client._pinned(result, result_pin, retained.PIN, retained.FORMAT)
            transport_pin = result['transport_receipt_sha256']
            client._pinned(transport, transport_pin, client.RESULT_PIN, client.RESULT)
            require(result['request_sha256'] == request_pin and result['approval_sha256'] == approval_pin
                    and result['scope_sha256'] == source[1] and result['retained_exchange_sha256'] == source[3]
                    and result['response_bytes_sha256'] == transport['response_bytes_sha256']
                    and result['original_return_schema_verified'] is True,
                    'Completed trial receipt differs from inspected original request')
            args.update(result_pin=result_pin, transport_pin=transport_pin, response_pin=result['response_bytes_sha256'],
                        elapsed_ms=transport['local_transport_elapsed_ms'], usage=transport['provider_declared_usage'])
    return matrix.observation(trial_id, request_pin, state, **args)


def _pass(source_index, spec, spec_pin, attempts, slots, inventory):
    require(_freeze(source_index, inventory) == spec, 'Frozen specification does not reproduce original case sources')
    sources = {row['case_id']: _source_args(row) for row in source_index['cases']}
    observations = [_observe(sources[slot['case_id']], slot, row['attempt'], inventory)
                    for slot, row in zip(slots, attempts['trials'])]
    return matrix.project(spec, spec_pin, observations)


def _values(source_path, source_pin, spec_path, spec_pin, attempt_path, attempt_pin, target=None, additional=()):
    source_raw, sources = operator._canonical_file(source_path, source_pin, MAX_INDEX_BYTES)
    spec_raw, spec = operator._canonical_file(spec_path, spec_pin, matrix.MAX_SPEC_BYTES)
    matrix.validate(spec, spec_pin)
    attempt_raw, attempts = operator._canonical_file(attempt_path, attempt_pin, MAX_INDEX_BYTES)
    inventory = _source(sources)
    for path, role, pin in ((source_path, 'source_index', source_pin), (spec_path, 'specification', spec_pin),
                            (attempt_path, 'attempt_index', attempt_pin)):
        _register(inventory, path, role, pin, distinct=True)
    if target is not None:
        _register(inventory, target, 'report', None, distinct=True)
    for path in additional:
        _register(inventory, path, 'protected_additional', None, distinct=True)
    slots = _attempts(attempts, spec, spec_pin, inventory)
    args = (sources, spec, spec_pin, attempts, slots, inventory)
    result = _pass(*args)
    require(_pass(*args) == result
            and operator._canonical_file(source_path, source_pin, MAX_INDEX_BYTES)[0] == source_raw
            and operator._canonical_file(spec_path, spec_pin, matrix.MAX_SPEC_BYTES)[0] == spec_raw
            and operator._canonical_file(attempt_path, attempt_pin, MAX_INDEX_BYTES)[0] == attempt_raw,
            'Original trial matrix source population changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private trial matrix inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent private trial matrix preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[matrix.PIN] == expected, 'Original trial matrix preview changed')
    operator._save(target, canonical(result), matrix.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained trial matrix digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[matrix.PIN] == expected
            and batch._private_bytes(target, matrix.MAX_REPORT_BYTES) == canonical(result),
            'Retained trial matrix differs from exact recomputation')
    return result


def _pair_flags(parser, flag):
    parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--' + flag + '-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview-freeze', 'export-freeze', 'verify-freeze', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        _pair_flags(p, 'source-index')
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if not name.endswith('-freeze'):
            _pair_flags(p, 'specification')
            _pair_flags(p, 'attempt-index')
        if name.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = (a.source_index, a.source_index_sha256)
        if a.operation == 'preview-freeze':
            result = preview_freeze(*args, confirmed=True)
            pin = result['specification_bytes_sha256']
        elif a.operation == 'export-freeze':
            pin = export_freeze(*args, a.output, a.expected_sha256, confirmed=True)
            result = {'specification_bytes_sha256': pin}
        elif a.operation == 'verify-freeze':
            result = verify_freeze(*args, a.output, a.expected_sha256, confirmed=True)
            pin = matrix.digest(result)
        else:
            args = (*args, a.specification, a.specification_sha256, a.attempt_index, a.attempt_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, a.output, a.expected_sha256, confirmed=True)
            pin = result[matrix.PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Trial matrix refused; inspect exact original frozen sources and retained attempt custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
