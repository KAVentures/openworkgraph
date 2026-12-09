"""Standalone local import of untrusted advisory response bytes.

Raw JSON is never executed, repaired or interpreted as instructions. The
authoring operation accepts a bounded exact raw byte digest, refuses
duplicate JSON keys and unsupported shapes, and writes a new canonical
declaration. It records no provider call or factual validation.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

RAW_LIMIT = response.MAX_BYTES
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _guard(packet_path, paths):
    operator._separate([Path(packet_path), *map(Path, paths)])


def template_preview(packet_path, packet_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private advisory response template required')
    _guard(packet_path, [target] if target is not None else [])
    raw, packet = evidenceop.read_packet(packet_path, packet_pin)
    value = response.template(packet, packet_pin)
    require(batch._private_bytes(Path(packet_path), evidence.MAX_BYTES) == raw, 'Original retained evidence packet changed')
    return value, {'packet_sha256': packet_pin, 'declaration_bytes_sha256': digest(value),
                   'selected_item_count': packet['selected_item_count'], 'proposal_text_verified': False,
                   'execution_authorized': False}


def _save(value, receipt, target, expected, verify):
    require(matrix.pin(expected) and receipt['declaration_bytes_sha256'] == expected,
            'Original advisory response declaration preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, response.MAX_BYTES)
    require(batch._private_bytes(Path(target), response.MAX_BYTES) == raw,
            'Retained advisory response declaration differs')
    return receipt


def template_retain(packet_path, packet_pin, target, expected, *, verify=False, confirmed=False):
    value, receipt = template_preview(packet_path, packet_pin, target=target, confirmed=confirmed)
    return _save(value, receipt, target, expected, verify)


def _pairs(rows):
    value = {}
    for key, item in rows:
        require(key not in value, 'Duplicate JSON key in untrusted advisory response')
        value[key] = item
    return value


def _constant(value):
    raise ValueError('Nonfinite JSON number in untrusted advisory response')


def decode_raw(raw, expected):
    require(type(raw) is bytes and 0 < len(raw) <= RAW_LIMIT and matrix.pin(expected)
            and sha256(raw).hexdigest() == expected, 'Independent exact raw advisory response bytes required')
    text = raw.decode('utf-8', errors='strict')
    require(not text.startswith('\ufeff'), 'Use UTF-8 advisory JSON without byte-order mark')
    value = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    require(isinstance(value, dict), 'Advisory response must be a JSON object')
    return value


def raw_preview(packet_path, packet_pin, raw_path, raw_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private untrusted advisory response import required')
    _guard(packet_path, [raw_path, *([target] if target is not None else [])])
    packet_raw, packet = evidenceop.read_packet(packet_path, packet_pin)
    raw = batch._private_bytes(Path(raw_path), RAW_LIMIT)
    value = decode_raw(raw, raw_pin)
    pin = digest(value)
    report = response.project(packet, packet_pin, value, pin)
    require(batch._private_bytes(Path(raw_path), RAW_LIMIT) == raw
            and batch._private_bytes(Path(packet_path), evidence.MAX_BYTES) == packet_raw,
            'Original raw advisory response or packet changed during import')
    receipt = {'packet_sha256': packet_pin, 'raw_response_bytes_sha256': raw_pin,
               'raw_response_byte_count': len(raw), 'declaration_bytes_sha256': pin,
               'canonical_declaration_byte_count': len(canonical(value)),
               'response_sha256': report[response.PIN], 'question_count': report['question_count'],
               'proposal_text_verified': False, 'original_gate_resolved': False,
               'execution_authorized': False}
    return value, receipt


def raw_retain(packet_path, packet_pin, raw_path, raw_pin, target, expected, *, verify=False, confirmed=False):
    value, receipt = raw_preview(packet_path, packet_pin, raw_path, raw_pin,
                                  target=target, confirmed=confirmed)
    return _save(value, receipt, target, expected, verify)


def preview(packet_path, packet_pin, declaration_path, declaration_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private advisory question review required')
    _guard(packet_path, [declaration_path, *([target] if target is not None else [])])
    packet_raw, packet = evidenceop.read_packet(packet_path, packet_pin)
    raw, declared = source._read_canonical(declaration_path, declaration_pin, response.MAX_BYTES)
    result = response.project(packet, packet_pin, declared, declaration_pin)
    require(batch._private_bytes(Path(packet_path), evidence.MAX_BYTES) == packet_raw
            and batch._private_bytes(Path(declaration_path), response.MAX_BYTES) == raw,
            'Original retained advisory response changed')
    return result


def retain(*args, target, expected, verify=False, confirmed=False):
    result = preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, response.PIN, target, expected, response.MAX_BYTES, verify)


def inspect(packet_path, packet_pin, response_path, response_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained advisory response inspection required')
    _guard(packet_path, [response_path])
    packet_raw, packet = evidenceop.read_packet(packet_path, packet_pin)
    raw, result = evidenceop.read_response(response_path, response_pin, packet, packet_pin)
    require(batch._private_bytes(Path(packet_path), evidence.MAX_BYTES) == packet_raw
            and batch._private_bytes(Path(response_path), response.MAX_BYTES) == raw,
            'Original retained advisory response changed during inspection')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('template-preview', 'template-export', 'template-verify',
             'raw-preview', 'raw-export', 'raw-verify', 'preview', 'export', 'verify', 'inspect')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--packet', type=Path, required=True)
        p.add_argument('--packet-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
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
        args = (a.packet, a.packet_sha256)
        if a.operation.startswith('template-'):
            field = 'declaration_bytes_sha256'
            if a.operation == 'template-preview':
                _, result = template_preview(*args, confirmed=True)
            else:
                result = template_retain(*args, a.output, a.expected_sha256,
                                         verify=a.operation == 'template-verify', confirmed=True)
        elif a.operation.startswith('raw-'):
            field = 'declaration_bytes_sha256'
            args += (a.raw_response, a.raw_response_sha256)
            if a.operation == 'raw-preview':
                _, result = raw_preview(*args, confirmed=True)
            else:
                result = raw_retain(*args, a.output, a.expected_sha256,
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
        parser.exit(2, 'Private advisory question response refused; inspect exact local evidence and response bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
