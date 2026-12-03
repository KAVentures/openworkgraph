"""Standalone strict local import of untrusted incremental clarification JSON.

Raw bytes are independently pinned, parsed without duplicate keys or
nonfinite constants, and retained separately as a canonical declaration.
No question is treated as answered by structural validation.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_client_operator as clientop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

RAW_LIMIT = response.MAX_BYTES
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _save(value, receipt, target, expected, verify):
    require(matrix.pin(expected) and receipt['declaration_bytes_sha256'] == expected,
            'Original clarification declaration preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, response.MAX_BYTES)
    require(storage._private_bytes(Path(target), response.MAX_BYTES) == raw,
            'Retained clarification declaration differs')
    return receipt


def template_preview(packet_path, packet_pin, supplement_path, supplement_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private clarification response template required')
    retained = clientop._read(packet_path, packet_pin, supplement_path, supplement_pin,
                              [target] if target is not None else [])
    _, packet, _, extra = retained
    value = response.template(packet, packet_pin, extra, supplement_pin)
    clientop._repeat(packet_path, supplement_path, retained)
    return value, {'packet_sha256': packet_pin, 'supplement_sha256': supplement_pin,
                   'declaration_bytes_sha256': digest(value), 'supplemented_packet_item_count': len(value['items']),
                   'proposal_text_verified': False, 'question_answered': False,
                   'execution_authorized': False}


def template_retain(*args, target, expected, verify=False, confirmed=False):
    value, receipt = template_preview(*args, target=target, confirmed=confirmed)
    return _save(value, receipt, target, expected, verify)


def _pairs(rows):
    value = {}
    for key, item in rows:
        require(key not in value, 'Duplicate JSON key in untrusted clarification response')
        value[key] = item
    return value


def _constant(value):
    raise ValueError('Nonfinite JSON number in untrusted clarification response')


def decode_raw(raw, expected):
    require(type(raw) is bytes and 0 < len(raw) <= RAW_LIMIT and matrix.pin(expected)
            and sha256(raw).hexdigest() == expected, 'Independent exact raw clarification bytes required')
    text = raw.decode('utf-8', errors='strict')
    require(not text.startswith('\ufeff'), 'Use UTF-8 clarification JSON without byte-order mark')
    value = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    require(isinstance(value, dict), 'Clarification response must be a JSON object')
    return value


def raw_preview(packet_path, packet_pin, supplement_path, supplement_pin, raw_path, raw_pin, *,
                target=None, confirmed=False):
    require(confirmed is True, 'Explicit private untrusted clarification import required')
    retained = clientop._read(packet_path, packet_pin, supplement_path, supplement_pin,
                              [raw_path, *([target] if target is not None else [])])
    _, packet, _, extra = retained
    raw = storage._private_bytes(Path(raw_path), RAW_LIMIT)
    value = decode_raw(raw, raw_pin)
    pin = digest(value)
    result = response.project(packet, packet_pin, extra, supplement_pin, value, pin)
    require(storage._private_bytes(Path(raw_path), RAW_LIMIT) == raw,
            'Original raw clarification response changed')
    clientop._repeat(packet_path, supplement_path, retained)
    receipt = {'packet_sha256': packet_pin, 'supplement_sha256': supplement_pin,
               'raw_response_bytes_sha256': raw_pin, 'raw_response_byte_count': len(raw),
               'declaration_bytes_sha256': pin, 'canonical_declaration_byte_count': len(canonical(value)),
               'response_sha256': result[response.PIN], 'claim_count': result['claim_count'],
               'citation_count': result['citation_count'], 'proposal_text_verified': False,
               'question_answered': False, 'execution_authorized': False}
    return value, receipt


def raw_retain(*args, target, expected, verify=False, confirmed=False):
    value, receipt = raw_preview(*args, target=target, confirmed=confirmed)
    return _save(value, receipt, target, expected, verify)


def preview(packet_path, packet_pin, supplement_path, supplement_pin, declaration_path, declaration_pin, *,
            target=None, confirmed=False):
    require(confirmed is True, 'Explicit private clarification response inspection required')
    retained = clientop._read(packet_path, packet_pin, supplement_path, supplement_pin,
                              [declaration_path, *([target] if target is not None else [])])
    _, packet, _, extra = retained
    raw, value = source._read_canonical(declaration_path, declaration_pin, response.MAX_BYTES)
    result = response.project(packet, packet_pin, extra, supplement_pin, value, declaration_pin)
    require(storage._private_bytes(Path(declaration_path), response.MAX_BYTES) == raw,
            'Original canonical clarification declaration changed')
    clientop._repeat(packet_path, supplement_path, retained)
    return result


def retain(*args, target, expected, verify=False, confirmed=False):
    result = preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, response.PIN, target, expected, response.MAX_BYTES, verify)


def read_report(path, pin, packet, packet_pin, extra, extra_pin):
    raw = storage._private_bytes(Path(path), response.MAX_BYTES)
    value = inspector._json(raw, response.MAX_BYTES)
    response.validate_report(packet, packet_pin, extra, extra_pin, value, pin)
    return raw, value


def inspect(packet_path, packet_pin, supplement_path, supplement_pin, response_path, response_pin, *,
            confirmed=False):
    require(confirmed is True, 'Explicit retained private clarification response inspection required')
    retained = clientop._read(packet_path, packet_pin, supplement_path, supplement_pin, [response_path])
    _, packet, _, extra = retained
    raw, value = read_report(response_path, response_pin, packet, packet_pin, extra, supplement_pin)
    require(storage._private_bytes(Path(response_path), response.MAX_BYTES) == raw,
            'Original retained clarification response changed')
    clientop._repeat(packet_path, supplement_path, retained)
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('template-preview', 'template-export', 'template-verify',
             'raw-preview', 'raw-export', 'raw-verify', 'preview', 'export', 'verify', 'inspect')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        clientop._flags(p)
        if name.startswith('raw-'):
            p.add_argument('--raw-response', type=Path, required=True)
            p.add_argument('--raw-response-sha256', required=True)
        elif name == 'inspect':
            p.add_argument('--response', type=Path, required=True)
            p.add_argument('--response-sha256', required=True)
        elif not name.startswith('template-'):
            p.add_argument('--declaration', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = clientop._args(a)
        if a.operation.startswith('template-'):
            field = 'declaration_bytes_sha256'
            if a.operation == 'template-preview':
                _, result = template_preview(*args, confirmed=True)
            else:
                result = template_retain(*args, target=a.output, expected=a.expected_sha256,
                                         verify=a.operation == 'template-verify', confirmed=True)
        elif a.operation.startswith('raw-'):
            field = 'declaration_bytes_sha256'
            args += (a.raw_response, a.raw_response_sha256)
            if a.operation == 'raw-preview':
                _, result = raw_preview(*args, confirmed=True)
            else:
                result = raw_retain(*args, target=a.output, expected=a.expected_sha256,
                                    verify=a.operation == 'raw-verify', confirmed=True)
        else:
            field = response.PIN
            if a.operation == 'inspect':
                result = inspect(*args, a.response, a.response_sha256, confirmed=True)
            else:
                args += (a.declaration, a.declaration_sha256)
                if a.operation == 'preview':
                    result = preview(*args, confirmed=True)
                else:
                    result = retain(*args, target=a.output, expected=a.expected_sha256,
                                    verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private clarification response refused; inspect exact packet, supplement and response bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
