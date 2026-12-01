"""Explicit opt-in API client for a verified current-worklist advisory exchange.

The exact request is previewed and retained before a separate local disclosure
declaration. Sending requires a fresh explicit confirmation and a new private
attempt directory. Neither preview, approval nor verification makes a network
request. The returned advice is independently reconciled by the original
exchange validator, and never applied to a plan or evidence declaration.
"""
import argparse
from hashlib import sha256
import os
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as retained
from . import task_context_pilot_delivery_advisory_review_handoff as handoff
from . import task_context_pilot_delivery_advisory_review_client as client

FORMAT = 'openworkgraph.delivery-advisory-worklist-client-result.v1'
ATTEMPT = 'openworkgraph.delivery-advisory-worklist-client-attempt.v1'
INSPECTION = 'openworkgraph.delivery-advisory-worklist-client-attempt-inspection.v1'
INSPECTION_PIN = 'advisory_worklist_client_attempt_inspection_sha256'
PIN = 'advisory_worklist_client_result_sha256'
REQUEST = 'request.json'
REQUEST_RECEIPT = 'request-receipt.json'
APPROVAL = 'disclosure-declaration.json'
ATTEMPT_FILE = 'attempt.json'
RESPONSE = 'response.json'
TRANSPORT_RECEIPT = 'transport-receipt.json'
RETURN_REPORT = 'return-report.json'
RECEIPT = 'result-receipt.json'
REQUEST_FILES = (REQUEST, REQUEST_RECEIPT)
RESULT_FILES = (ATTEMPT_FILE, RESPONSE, TRANSPORT_RECEIPT, RETURN_REPORT, RECEIPT)
MAX_RECEIPT = 32 * 1024
KEY_ENV = 'OWG_ADVISORY_API_KEY'
require = client.require
canonical = client.canonical


def _root(value, verify=False):
    path = Path(value)
    require(path.is_absolute() and path.resolve() == path and path.parent != path
            and not path.is_symlink(), 'Use a canonical private absolute directory')
    ws.private_dir(path.parent)
    if verify:
        ws.private_dir(path)
    else:
        require(not path.exists(), 'Use a new exclusive private directory')
    return path


def _json(path, maximum):
    raw = batch._private_bytes(path, maximum)
    value = client.decode(raw, maximum)
    require(canonical(value) == raw, 'Retained client receipt must be canonical')
    return raw, value


def _material(source, endpoint, model, max_tokens, max_handoff_bytes, additional=()):
    require(isinstance(source, (tuple, list)) and len(source) == 4,
            'Exact retained scope and exchange source required')
    scope_path, scope_pin, root, exchange_pin = source
    files, exchange_receipt = retained._retained(scope_path, scope_pin, root, exchange_pin, additional)
    envelope = client.decode(files[retained.ENVELOPE], client.MAX_HANDOFF)
    packet = canonical(envelope['packet'])
    value = handoff.prepare(packet, exchange_receipt['packet_bytes_sha256'], max_handoff_bytes)
    raw = canonical(value)
    body, receipt = client.prepare(raw, sha256(raw).hexdigest(), endpoint, model, max_tokens)
    return raw, body, receipt


def preview(source, endpoint, model, max_tokens=4096, max_handoff_bytes=handoff.MAX_HANDOFF, *, confirmed=False):
    require(confirmed is True, 'Explicit private outbound request preview required')
    _, body, receipt = _material(source, endpoint, model, max_tokens, max_handoff_bytes)
    return {'receipt': receipt, 'exact_request': client.decode(body, client.MAX_REQUEST),
            'network_request_attempted': False}


def export(source, endpoint, model, max_tokens, max_handoff_bytes, root, expected, *, confirmed=False):
    require(confirmed is True and client.pin(expected), 'Independent private request preview required')
    root = _root(root)
    _, body, receipt = _material(source, endpoint, model, max_tokens, max_handoff_bytes, (root,))
    require(receipt[client.PIN] == expected, 'Original exact outbound preview changed')
    root.mkdir(mode=0o700)
    operator._save(root / REQUEST, body, client.MAX_REQUEST)
    operator._save(root / REQUEST_RECEIPT, canonical(receipt), MAX_RECEIPT)
    ws.exact_names(root, REQUEST_FILES)
    require(batch._private_bytes(root / REQUEST, client.MAX_REQUEST) == body
            and _json(root / REQUEST_RECEIPT, MAX_RECEIPT)[1] == receipt,
            'Retained request differs from exact preview')
    return receipt


def _request(source, root, expected, max_handoff_bytes, additional=()):
    root = _root(root, verify=True)
    operator._separate([root, *(Path(path) for path in additional)])
    ws.exact_names(root, REQUEST_FILES)
    _, receipt = _json(root / REQUEST_RECEIPT, MAX_RECEIPT)
    client._pinned(receipt, expected, client.PIN, client.FORMAT)
    raw, body, actual = _material(source, receipt['endpoint'], receipt['model'],
                                  receipt['max_completion_tokens'], max_handoff_bytes, (root, *additional))
    require(actual == receipt and batch._private_bytes(root / REQUEST, client.MAX_REQUEST) == body,
            'Retained outbound bytes differ from independent original exchange')
    return raw, body, actual


def verify_request(source, root, expected, max_handoff_bytes=handoff.MAX_HANDOFF, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained request inspection required')
    return _request(source, root, expected, max_handoff_bytes)[2]


def declare(source, root, request_pin, max_handoff_bytes, reviewer, declared_date, target, *, confirmed=False):
    require(confirmed is True, 'Explicit review of exact outbound bytes and destination required')
    _, _, request = _request(source, root, request_pin, max_handoff_bytes, (target,))
    value = client.approval(request, request_pin, reviewer, declared_date, confirmed=True)
    operator._save(target, canonical(value), MAX_RECEIPT)
    return value


def _approved(source, root, request_pin, max_handoff_bytes, approval_path, approval_pin, additional=()):
    approval_path = Path(approval_path)
    operator._separate([approval_path, *(Path(path) for path in additional)])
    raw, value = _json(approval_path, MAX_RECEIPT)
    material = _request(source, root, request_pin, max_handoff_bytes, (approval_path, *additional))
    client.validate_approval(material[2], request_pin, value, approval_pin)
    require(_json(approval_path, MAX_RECEIPT)[0] == raw, 'Disclosure declaration changed during inspection')
    return material, value


def _attempt(source, request_pin, approval_pin):
    return client._sign({'format': ATTEMPT, 'scope_sha256': source[1],
                        'retained_exchange_sha256': source[3], 'request_sha256': request_pin,
                        'approval_sha256': approval_pin, 'request_may_have_been_transmitted': True,
                        'automatic_retry_authorized': False, 'execution_authorized': False},
                        'attempt_sha256')


def _transport_receipt(request, approval_pin, transport_receipt, response):
    """Check retained response correspondence, not provider delivery."""
    transport_pin = transport_receipt[client.RESULT_PIN]
    client._pinned(transport_receipt, transport_pin, client.RESULT_PIN, client.RESULT)
    require(transport_receipt['request_sha256'] == request[client.PIN]
            and transport_receipt['approval_sha256'] == approval_pin
            and transport_receipt['packet_bytes_sha256'] == request['packet_bytes_sha256']
            and transport_receipt['response_bytes_sha256'] == sha256(response).hexdigest()
            and transport_receipt['response_byte_count'] == len(response)
            and client.pin(transport_receipt['provider_response_bytes_sha256'])
            and transport_receipt['provider_request_attempted'] is True
            and all(transport_receipt[key] is False for key in ('provider_identity_verified',
                'provider_delivery_independently_verified', 'original_return_schema_verified',
                'semantic_advice_verified', 'execution_authorized'))
,
            'Retained transport receipt does not bind exact request and response')
    return transport_pin


def _receipt(source, request, approval_pin, attempt, transport_receipt, response, report):
    transport_pin = _transport_receipt(request, approval_pin, transport_receipt, response)
    require(report['packet_bytes_sha256'] == request['packet_bytes_sha256']
            and report['response_bytes_sha256'] == sha256(response).hexdigest()
            and report['scope_sha256'] == source[1] and report['retained_exchange_sha256'] == source[3],
            'Original returned advice does not bind retained client attempt')
    return client._sign({'format': FORMAT, 'scope_sha256': source[1], 'retained_exchange_sha256': source[3],
                         'request_sha256': request[client.PIN], 'approval_sha256': approval_pin,
                         'attempt_sha256': attempt['attempt_sha256'], 'transport_receipt_sha256': transport_pin,
                         'response_bytes_sha256': sha256(response).hexdigest(), 'return_report_sha256': report[exchange.PIN],
                         'selected_task_count': report['selected_task_count'],
                         'original_return_schema_verified': True, 'semantic_advice_verified': False,
                         'provider_identity_verified': False, 'provider_delivery_independently_verified': False,
                         'raw_provider_envelope_retained': False, 'human_review_declared': False,
                         'execution_authorized': False}, PIN)


def _review(source, request_root, approval_path, root, response_pin):
    return retained._review_material(*source, root / RESPONSE, response_pin, target=root / RETURN_REPORT,
                                    additional=(request_root, approval_path))[0]


def send(source, request_root, request_pin, max_handoff_bytes, approval_path, approval_pin,
         root, api_key, *, timeout=60, confirmed=False, transport=None):
    """Make one explicitly confirmed attempt. Partial output blocks same-root retries."""
    require(confirmed is True, 'Explicit external transmission confirmation required')
    root = _root(root)
    material, approval = _approved(source, request_root, request_pin, max_handoff_bytes,
                                   approval_path, approval_pin, (root,))
    raw, body, request = material
    client.integer(timeout, 1, 120)
    client.credential(api_key)
    client._reject_credential(body, api_key, client.MAX_REQUEST)
    client._reject_credential(raw, api_key, client.MAX_HANDOFF)
    attempt = _attempt(source, request_pin, approval_pin)
    root.mkdir(mode=0o700)
    # A marker is written before the network boundary. A failed operation
    # might have transmitted data; never infer non-delivery or retry.
    operator._save(root / ATTEMPT_FILE, canonical(attempt), MAX_RECEIPT)
    content, transport_receipt = client.send(raw, request['handoff_bytes_sha256'], request, request_pin,
                                              approval, approval_pin, api_key, timeout=timeout,
                                              confirmed=True, transport=transport)
    response_pin = sha256(content).hexdigest()
    operator._save(root / RESPONSE, content, client.MAX_CONTENT)
    operator._save(root / TRANSPORT_RECEIPT, canonical(transport_receipt), MAX_RECEIPT)
    report = _review(source, request_root, approval_path, root, response_pin)
    operator._save(root / RETURN_REPORT, canonical(report), retained.MAX_REPORT)
    require(_approved(source, request_root, request_pin, max_handoff_bytes, approval_path,
                      approval_pin, (root,)) == (material, approval),
            'Original retained outbound request changed during attempt')
    result = _receipt(source, request, approval_pin, attempt, transport_receipt, content, report)
    ws.exact_names(root, RESULT_FILES[:-1])
    operator._save(root / RECEIPT, canonical(result), MAX_RECEIPT)
    ws.exact_names(root, RESULT_FILES)
    return result


def verify(source, request_root, request_pin, max_handoff_bytes, approval_path, approval_pin,
           root, expected, *, confirmed=False):
    """Reproduce retained local correspondence; never recontact the provider."""
    require(confirmed is True and client.pin(expected), 'Independent retained client result digest required')
    root = _root(root, verify=True)
    ws.exact_names(root, RESULT_FILES)
    material, approval = _approved(source, request_root, request_pin, max_handoff_bytes,
                                   approval_path, approval_pin, (root,))
    _, _, request = material
    attempt = _attempt(source, request_pin, approval_pin)
    require(_json(root / ATTEMPT_FILE, MAX_RECEIPT)[1] == attempt, 'Retained attempt marker differs')
    content = batch._private_bytes(root / RESPONSE, client.MAX_CONTENT)
    response_pin = sha256(content).hexdigest()
    _, transport_receipt = _json(root / TRANSPORT_RECEIPT, MAX_RECEIPT)
    report = _review(source, request_root, approval_path, root, response_pin)
    require(batch._private_bytes(root / RETURN_REPORT, retained.MAX_REPORT) == canonical(report),
            'Retained original return report differs')
    result = _receipt(source, request, approval_pin, attempt, transport_receipt, content, report)
    require(result[PIN] == expected and _json(root / RECEIPT, MAX_RECEIPT)[1] == result
            and _approved(source, request_root, request_pin, max_handoff_bytes, approval_path,
                          approval_pin, (root,)) == (material, approval)
            and batch._private_bytes(root / RESPONSE, client.MAX_CONTENT) == content,
            'Retained client result differs from local recomputation')
    ws.exact_names(root, RESULT_FILES)
    return result


def inspect_attempt(source, request_root, request_pin, max_handoff_bytes, approval_path, approval_pin,
                    root, *, expected=None, confirmed=False):
    """Inspect an existing private attempt without sending or retrying.

    Missing files do not establish non-transmission. A response alone is
    unverified. A complete receipt is independently pinned only if the
    caller separately supplies its exact digest. Unexpected file names
    and raw provider/advice text are not returned.
    """
    require(confirmed is True and (expected is None or client.pin(expected)),
            'Explicit private attempt inspection required')
    root = _root(root, verify=True)
    material, approval = _approved(source, request_root, request_pin, max_handoff_bytes,
                                   approval_path, approval_pin, (root,))
    _, _, request = material
    names = set()
    for path in root.iterdir():
        names.add(path.name)
        require(len(names) <= 10000, 'Attempt directory entry budget exceeded')
    attempt = _attempt(source, request_pin, approval_pin)
    stages = []
    verified = {}
    stopped = False
    invalid = False
    for name in RESULT_FILES:
        row = {'name': name, 'state': 'absent', 'verified_bytes_sha256': None}
        if name not in names:
            stopped = True
        elif stopped:
            row['state'] = 'present_unverified_predecessor'
        else:
            try:
                if name == ATTEMPT_FILE:
                    raw, value = _json(root / name, MAX_RECEIPT)
                    require(value == attempt, 'Retained attempt marker differs')
                elif name == RESPONSE:
                    raw = batch._private_bytes(root / name, client.MAX_CONTENT)
                    value = client.decode(raw, client.MAX_CONTENT)
                    require(isinstance(value, dict)
                            and value.get('packet_bytes_sha256') == request['packet_bytes_sha256'],
                            'Retained response does not bind exact packet')
                    # The next stage must verify correspondence of these
                    # bytes with the local transport receipt. Neither stage
                    # independently proves where the response originated.
                    verified['response'] = raw
                elif name == TRANSPORT_RECEIPT:
                    raw, value = _json(root / name, MAX_RECEIPT)
                    _transport_receipt(request, approval_pin, value, verified['response'])
                    verified['transport'] = value
                elif name == RETURN_REPORT:
                    raw = batch._private_bytes(root / name, retained.MAX_REPORT)
                    value = _review(source, request_root, approval_path, root,
                                    sha256(verified['response']).hexdigest())
                    require(raw == canonical(value), 'Retained original return report differs')
                    verified['report'] = value
                else:
                    raw, value = _json(root / name, MAX_RECEIPT)
                    actual = _receipt(source, request, approval_pin, attempt, verified['transport'],
                                      verified['response'], verified['report'])
                    require(actual == value and (expected is None or actual[PIN] == expected),
                            'Retained complete attempt receipt differs')
                    verified['result'] = value
                row['state'] = ('packet_binding_checked_only' if name == RESPONSE else 'locally_reproduced')
                row['verified_bytes_sha256'] = sha256(raw).hexdigest()
            except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
                row['state'] = 'invalid'
                stopped = invalid = True
        stages.append(row)
    unexpected = len(names - set(RESULT_FILES))
    complete = 'result' in verified and unexpected == 0
    if unexpected:
        outcome = 'unexpected_entries'
    elif invalid:
        outcome = 'invalid_retained_stage'
    elif complete:
        outcome = 'complete_local_receipt_reproduced'
    elif not names:
        outcome = 'empty_attempt_directory'
    else:
        outcome = 'incomplete_attempt'
    require({path.name for path in root.iterdir()} == names
            and _approved(source, request_root, request_pin, max_handoff_bytes, approval_path,
                          approval_pin, (root,)) == (material, approval),
            'Retained attempt inputs changed during inspection')
    # Recheck exact bytes of each observed stage, including the final receipt.
    limits = {ATTEMPT_FILE: MAX_RECEIPT, RESPONSE: client.MAX_CONTENT,
              TRANSPORT_RECEIPT: MAX_RECEIPT, RETURN_REPORT: retained.MAX_REPORT, RECEIPT: MAX_RECEIPT}
    for row in stages:
        if row['verified_bytes_sha256'] is not None:
            require(sha256(batch._private_bytes(root / row['name'], limits[row['name']])).hexdigest()
                    == row['verified_bytes_sha256'], 'Retained attempt stage changed during inspection')
    result = {'format': INSPECTION, 'scope_sha256': source[1], 'retained_exchange_sha256': source[3],
              'request_sha256': request_pin, 'approval_sha256': approval_pin, 'outcome': outcome,
              'stages': stages, 'unexpected_entry_count': unexpected,
              'complete_local_receipt_reproduced': complete,
              'complete_receipt_independently_pinned': complete and expected is not None,
              'complete_result_sha256': verified['result'][PIN] if complete else None,
              'request_may_have_been_transmitted': True,
              'provider_delivery_independently_verified': False, 'nontransmission_established': False,
              'automatic_retry_authorized': False, 'files_changed': False, 'execution_authorized': False}
    return client._sign(result, INSPECTION_PIN)


def _pair(p, flag):
    p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--' + flag + '-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify-request', 'declare', 'send', 'verify', 'inspect-attempt'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('scope', 'exchange-root'):
            _pair(p, flag)
        p.add_argument('--max-handoff-bytes', type=int, default=handoff.MAX_HANDOFF)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('preview', 'export'):
            p.add_argument('--endpoint', required=True)
            p.add_argument('--model', required=True)
            p.add_argument('--max-completion-tokens', type=int, default=4096)
        if operation != 'preview':
            _pair(p, 'request-root')
        if operation == 'declare':
            p.add_argument('--reviewer-label', required=True)
            p.add_argument('--declared-date', required=True)
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--confirm-exact-disclosure', action='store_true', required=True)
        if operation in ('send', 'verify', 'inspect-attempt'):
            _pair(p, 'disclosure-declaration')
            p.add_argument('--result-root', type=Path, required=True)
        if operation == 'send':
            p.add_argument('--confirm-external-transmission', action='store_true', required=True)
            p.add_argument('--timeout', type=int, default=60)
        if operation in ('verify', 'inspect-attempt'):
            p.add_argument('--expected-sha256', required=operation == 'verify')
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    source = (a.scope, a.scope_sha256, a.exchange_root, a.exchange_root_sha256)
    try:
        if a.operation in ('preview', 'export'):
            args = (source, a.endpoint, a.model, a.max_completion_tokens, a.max_handoff_bytes)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
                pin = result['receipt'][client.PIN]
            else:
                result = export(*args, a.request_root, a.request_root_sha256, confirmed=True)
                pin = result[client.PIN]
        else:
            args = (source, a.request_root, a.request_root_sha256, a.max_handoff_bytes)
            if a.operation == 'verify-request':
                result = verify_request(*args, confirmed=True)
                pin = result[client.PIN]
            elif a.operation == 'declare':
                result = declare(*args, a.reviewer_label, a.declared_date, a.output,
                                 confirmed=a.confirm_exact_disclosure)
                pin = result[client.APPROVAL_PIN]
            else:
                args = (*args, a.disclosure_declaration, a.disclosure_declaration_sha256, a.result_root)
                if a.operation == 'send':
                    result = send(*args, os.environ.get(KEY_ENV), timeout=a.timeout,
                                  confirmed=a.confirm_external_transmission)
                elif a.operation == 'inspect-attempt':
                    result = inspect_attempt(*args, expected=a.expected_sha256, confirmed=True)
                else:
                    result = verify(*args, a.expected_sha256, confirmed=True)
                pin = result[INSPECTION_PIN if a.operation == 'inspect-attempt' else PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory client operation refused or incomplete; an attempt marker may indicate possible transmission. Do not retry automatically.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
